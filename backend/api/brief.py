"""Brief du matin pour la direction : ce que l'IA a traité, ce qui attend un humain, les risques du jour.

Texte déterministe (aucun LLM) : chaque chiffre vient du moteur, des files du cockpit, des rappels et de
l'outbox. En production, une tâche planifiée appelle POST /api/brief/send chaque matin à 8 h ; dans la démo,
le bouton du bureau fait la même chose. Le mail part, comme tout envoi, vers le destinataire démo.
"""
import datetime as D
import time

from fastapi import APIRouter, HTTPException

from backend import config, outbox
from backend.agent import callbacks
from backend.api import cockpit
from backend.engine.data import day, get_data
from backend.engine.reality import reality_check
from backend.models import OutboxMessage

router = APIRouter()

DESTINATAIRE = "direction@brevane-fc.fr"  # destinataire prévu ; l'outbox le remplace toujours par l'adresse démo
_FILE_KIND = {"rec": "payment reminders", "ren": "renewal offers", "fac": "invoices", "dev": "quotes",
              "rel": "quote follow-ups"}
_LAST_SEND = [0.0]
MIN_INTERVAL_S = 60  # un brief par minute au plus (protège le quota d'envoi)


def _eur(x: float) -> str:
    return f"€{x:,.0f}"


def _n(x: int) -> str:
    return f"{x:,}"


def _activite() -> list[str]:
    """Ce que l'IA et l'équipe ont traité sur les dernières 24 h (rappels et envois réels)."""
    since = D.datetime.now() - D.timedelta(hours=24)
    rappels = [r for r in callbacks.RAPPELS.values() if r.debut.replace(tzinfo=None) >= since]
    a_rappeler = sum(1 for r in rappels if r.statut == "a_rappeler")
    sent = [m for m in outbox.OUTBOX if m.livre and m.envoye_le.replace(tzinfo=None) >= since
            and not (m.action_id or "").startswith("brief-")]
    lines = [f"Calls taken by the AI while the line was full: {len(rappels)}"
             + (f", {a_rappeler} to call back." if rappels else ".")]
    by_kind: dict[str, int] = {}
    relance_eur = 0.0
    queues = {f: {a.id: a for a in cockpit._queue(f)} for f in cockpit.FILES}
    for m in sent:
        prefix = (m.action_id or "").split("-", 1)[0]
        kind = _FILE_KIND.get(prefix, "replies and quotes sent to customers")
        by_kind[kind] = by_kind.get(kind, 0) + 1
        if prefix == "rec":
            a = queues["recouvrement"].get(m.action_id) if m.action_id else None
            relance_eur += a.montant_eur if a else 0
    if sent:
        detail = ", ".join(f"{n} {k}" for k, n in sorted(by_kind.items(), key=lambda x: -x[1]))
        lines.append(f"Messages sent: {len(sent)} ({detail}).")
        if relance_eur:
            lines.append(f"Invoices chased: {_eur(relance_eur)} incl. VAT.")
    else:
        lines.append("No message sent in the last 24 hours.")
    if cockpit.relance_auto_active():
        from backend.api import relances  # import tardif : relances importe cockpit

        auto = sum(1 for m in sent if getattr(m, "auto", False))
        lines.append(f"Automatic payment reminders, renewal offers, quotes and quote follow-ups: {_n(auto)} sent, "
                     f"{_n(len(relances.en_attente()))} waiting for the next batches.")
    echecs = sum(1 for m in outbox.OUTBOX if not m.livre and m.envoye_le.replace(tzinfo=None) >= since)
    if echecs:
        lines.append(f"Messages that failed to send, to check: {echecs}.")
    return lines


def _a_decider() -> list[str]:
    rec = [a for a in cockpit._queue("recouvrement") if a.statut == "a_faire" and not cockpit.part_seule(a)]
    med = [a for a in rec if cockpit._palier(a) == "mise_en_demeure"]
    dev = [a for a in cockpit._queue("devis")
           if a.statut == "a_faire" and not cockpit.part_seule(a) and cockpit.validation_requise(a)]
    a_rappeler = sum(1 for r in callbacks.RAPPELS.values() if r.statut == "a_rappeler")
    lines = [f"Formal notices ready, to be approved by name: {_n(len(med))} ({_eur(sum(a.montant_eur for a in med))} incl. VAT)."
             ] if med else []
    lines += [f"Quotes to approve before sending: {len(dev)} ({_eur(sum(a.montant_eur for a in dev))} excl. VAT)."]
    if a_rappeler:
        lines.append(f"Customers to call back: {a_rappeler}.")
    return lines


def _risques(today: D.date) -> list[str]:
    d = get_data()
    lines: list[str] = []
    attente = [r for r in d.planif if day(r["date_prevue"]) == today and r["statut"] == "en_attente_piece"]
    for r in attente[:5]:
        piece = d.cat.get(r["piece_attendue"], {}).get("libelle") or r["piece_attendue"] or "part"
        lines.append(f"Visit today with the part not received: {r['client_nom']} ({r['agence']}, "
                     f"{r['creneau_prevu']}), {piece}.")
    if len(attente) > 5:
        lines.append(f"… and {len(attente) - 5} other visits today waiting for a part.")
    soon = [a for a in cockpit._queue("renouvellements")
            if a.statut == "a_faire" and a.echeance and a.echeance <= today + D.timedelta(days=7)]
    for a in soon[:3]:
        lines.append(f"Contract expiring on {a.echeance:%b %-d} with no renewal offer sent: {a.client.nom} "
                     f"({_eur(a.montant_eur)} a year).")
    if len(soon) > 3:
        lines.append(f"… and {len(soon) - 3} other contracts expiring this week.")
    rec = sorted((a for a in cockpit._queue("recouvrement") if a.statut == "a_faire"),
                 key=lambda a: -a.montant_eur)[:3]
    for a in rec:
        retard = (today - a.echeance).days if a.echeance else 0
        chaine = " (chain: go through head office)" if "chain " in a.raison else ""
        lines.append(f"Large overdue invoice: {a.client.nom}, {_eur(a.montant_eur)} incl. VAT, "
                     f"{retard} days overdue{chaine}.")
    fac = [a for a in cockpit._queue("factures")
           if a.statut == "a_faire" and a.echeance and a.echeance <= today + D.timedelta(days=7)]
    if fac:
        lines.append(f"Invoices to issue within 7 days before the 6-week limit: {len(fac)} "
                     f"({_eur(sum(a.montant_eur for a in fac))} excl. VAT).")
    return lines or ["No particular risk detected this morning."]


def _files() -> list[str]:
    out = []
    labels = {"factures": ("Invoices to issue", "excl. VAT"), "recouvrement": ("Collection", "incl. VAT"),
              "renouvellements": ("Renewals within 90 days", "a year"), "devis": ("Quotes to send", "excl. VAT"),
              "relances": ("Quote follow-ups", "excl. VAT")}
    for q in cockpit.queues():
        label, unit = labels[q["file"]]
        line = f"{label}: {_n(q['nb'])} for a human ({_eur(q['montant_eur'])} {unit})"
        if q.get("auto"):
            line += f", {_n(q['auto'])} handled automatically"
        out.append(line + ".")
    return out


def _donnees(today: D.date) -> dict:
    """Mêmes chiffres que le texte, structurés pour la page du brief (tuiles, risques, files)."""
    d = get_data()
    since = D.datetime.now() - D.timedelta(hours=24)
    rappels = [r for r in callbacks.RAPPELS.values() if r.debut.replace(tzinfo=None) >= since]
    sent = [m for m in outbox.OUTBOX if m.livre and m.envoye_le.replace(tzinfo=None) >= since
            and not (m.action_id or "").startswith("brief-")]
    rec_all = [a for a in cockpit._queue("recouvrement") if a.statut == "a_faire"]
    rec_humain = [a for a in rec_all if not cockpit.part_seule(a)]
    med = [a for a in rec_humain if cockpit._palier(a) == "mise_en_demeure"]
    dev = [a for a in cockpit._queue("devis")
           if a.statut == "a_faire" and not cockpit.part_seule(a) and cockpit.validation_requise(a)]
    decisions = []
    if med:
        decisions.append({"titre": "Formal notices to approve by name", "nb": len(med),
                          "montant_eur": round(sum(a.montant_eur for a in med), 2), "unite": "incl. VAT",
                          "lien": "/travail/recouvrement"})
    if dev:
        decisions.append({"titre": "Quotes to approve before sending", "nb": len(dev),
                          "montant_eur": round(sum(a.montant_eur for a in dev), 2), "unite": "excl. VAT",
                          "lien": "/travail/devis"})
    a_rappeler = sum(1 for r in callbacks.RAPPELS.values() if r.statut == "a_rappeler")
    if a_rappeler:
        decisions.append({"titre": "Customers to call back", "nb": a_rappeler, "montant_eur": None, "unite": None,
                          "lien": "/rappels"})
    risques = []
    for r in d.planif:
        if day(r["date_prevue"]) == today and r["statut"] == "en_attente_piece":
            piece = d.cat.get(r["piece_attendue"], {}).get("libelle") or r["piece_attendue"] or "part"
            risques.append({"type": "Part missing", "titre": r["client_nom"],
                            "detail": f"visit today {r['creneau_prevu']}, waiting for {piece}", "montant_eur": None,
                            "lien": f"/clients/{r['client_ref']}"})
    for a in [a for a in cockpit._queue("renouvellements") if a.statut == "a_faire" and a.echeance
              and a.echeance <= today + D.timedelta(days=7)]:
        risques.append({"type": "Contract expiring", "titre": a.client.nom,
                        "detail": f"expires on {a.echeance:%b %-d}, no renewal offer sent", "montant_eur": a.montant_eur,
                        "unite": "a year", "lien": "/travail/renouvellements"})
    for a in sorted(rec_all, key=lambda a: -a.montant_eur)[:3]:
        retard = (today - a.echeance).days if a.echeance else 0
        risques.append({"type": "Overdue invoice", "titre": a.client.nom,
                        "detail": f"{a.sources['facture']}, {retard} days overdue"
                                  + (" · chain: go through head office" if "chain " in a.raison else ""),
                        "montant_eur": a.montant_eur, "unite": "incl. VAT", "lien": f"/clients/{a.client.id}"})
    fac = [a for a in cockpit._queue("factures") if a.statut == "a_faire" and a.echeance
           and a.echeance <= today + D.timedelta(days=7)]
    if fac:
        risques.append({"type": "Invoice deadline", "titre": f"{len(fac)} invoices to issue this week",
                        "detail": "before the 6-week limit", "montant_eur": round(sum(a.montant_eur for a in fac), 2),
                        "unite": "excl. VAT", "lien": "/travail/factures"})
    return {
        "kpis": {"appels_ia": len(rappels), "a_rappeler": a_rappeler, "messages_envoyes": len(sent),
                 "relances_auto": sum(1 for m in sent if getattr(m, "auto", False)),
                 "decisions": sum(x["nb"] for x in decisions),
                 "a_encaisser_eur": round(sum(a.montant_eur for a in rec_all), 2),
                 "factures_en_retard": len(rec_all)},
        "decisions": decisions,
        "risques": risques,
        "files": [{**q, "lien": f"/travail/{q['file']}"} for q in cockpit.queues()],
        "relance_auto": cockpit.relance_auto_active(),
    }


def compose(today: D.date | None = None) -> dict:
    today = today or config.TODAY
    sections = {"What was handled": _activite(), "Waiting for a human decision": _a_decider(),
                "Today's risks": _risques(today), "This morning's queues": _files()}
    objet = f"Morning brief · {today:%A, %B %-d, %Y}"
    parts = ["Good morning,", "", "Here is this morning's update, computed from the Paris and Lyon data.", ""]
    for i, (titre, lines) in enumerate(sections.items(), 1):
        parts.append(f"{i}. {titre}")
        parts += [f"- {x}" for x in lines]
        parts.append("")
    if config.PUBLIC_URL:
        parts += [f"Handle everything from the office app: {config.PUBLIC_URL}", ""]
    parts.append("Brévane 2.0")
    return {"objet": objet, "corps": "\n".join(parts), "sections": sections, "donnees": _donnees(today)}


@router.get("/api/brief")
def brief_preview() -> dict:
    """Aperçu du brief du matin (objet, texte, sections)."""
    return compose()


@router.get("/api/brief/reality")
def brief_reality() -> list[dict]:
    """Ce que disent les entretiens contre ce que montrent les données (chiffres recalculés par le moteur)."""
    return reality_check(get_data(), config.TODAY)


@router.post("/api/brief/send", response_model=OutboxMessage)
async def brief_send() -> OutboxMessage:
    """Envoie le brief du matin à la direction (en démo : à l'adresse démo). Une fois par minute au plus."""
    now = time.monotonic()
    if now - _LAST_SEND[0] < MIN_INTERVAL_S:
        raise HTTPException(429, "The brief was just sent. Try again in a minute.")
    b = compose()
    m = await outbox.send("email", DESTINATAIRE, b["objet"], b["corps"], action_id=f"brief-{config.TODAY.isoformat()}")
    if m.livre:
        _LAST_SEND[0] = now
    return m
