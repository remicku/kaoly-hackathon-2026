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
from backend.models import OutboxMessage

router = APIRouter()

DESTINATAIRE = "direction@brevane-fc.fr"  # destinataire prévu ; l'outbox le remplace toujours par l'adresse démo
_JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
_FILE_KIND = {"rec": "relances de paiement", "ren": "propositions de renouvellement", "fac": "factures",
              "dev": "devis"}
_LAST_SEND = [0.0]
MIN_INTERVAL_S = 60  # un brief par minute au plus (protège le quota d'envoi)


def _eur(x: float) -> str:
    return f"{x:,.0f} €".replace(",", " ")


def _n(x: int) -> str:
    return f"{x:,}".replace(",", " ")


def _activite() -> list[str]:
    """Ce que l'IA et l'équipe ont traité sur les dernières 24 h (rappels et envois réels)."""
    since = D.datetime.now() - D.timedelta(hours=24)
    rappels = [r for r in callbacks.RAPPELS.values() if r.debut.replace(tzinfo=None) >= since]
    a_rappeler = sum(1 for r in rappels if r.statut == "a_rappeler")
    sent = [m for m in outbox.OUTBOX if m.livre and m.envoye_le.replace(tzinfo=None) >= since
            and not (m.action_id or "").startswith("brief-")]
    lines = [f"Appels pris par l'IA quand la ligne était pleine : {len(rappels)}"
             + (f", dont {a_rappeler} à rappeler." if rappels else ".")]
    by_kind: dict[str, int] = {}
    relance_eur = 0.0
    queues = {f: {a.id: a for a in cockpit._queue(f)} for f in cockpit.FILES}
    for m in sent:
        prefix = (m.action_id or "").split("-", 1)[0]
        kind = _FILE_KIND.get(prefix, "réponses et devis envoyés aux clients")
        by_kind[kind] = by_kind.get(kind, 0) + 1
        if prefix == "rec":
            a = queues["recouvrement"].get(m.action_id) if m.action_id else None
            relance_eur += a.montant_eur if a else 0
    if sent:
        detail = ", ".join(f"{n} {k}" for k, n in sorted(by_kind.items(), key=lambda x: -x[1]))
        lines.append(f"Messages envoyés : {len(sent)} ({detail}).")
        if relance_eur:
            lines.append(f"Montant des factures relancées : {_eur(relance_eur)} TTC.")
    else:
        lines.append("Aucun message envoyé sur les dernières 24 heures.")
    if cockpit.relance_auto_active():
        auto = sum(1 for m in sent if getattr(m, "auto", False))
        attente = sum(1 for a in cockpit._queue("recouvrement") if a.statut == "a_faire")
        lines.append(f"Relances automatiques de paiement : {_n(auto)} parties, {_n(attente)} en attente des "
                     "prochains lots.")
    echecs = sum(1 for m in outbox.OUTBOX if not m.livre and m.envoye_le.replace(tzinfo=None) >= since)
    if echecs:
        lines.append(f"Envois non partis à vérifier : {echecs}.")
    return lines


def _a_decider() -> list[str]:
    rec = [a for a in cockpit._queue("recouvrement") if a.statut == "a_faire" and not cockpit.part_seule(a)]
    med = [a for a in rec if cockpit._palier(a) == "mise_en_demeure"]
    dev = [a for a in cockpit._queue("devis") if a.statut == "a_faire" and cockpit.validation_requise(a)]
    a_rappeler = sum(1 for r in callbacks.RAPPELS.values() if r.statut == "a_rappeler")
    lines = [f"Mises en demeure prêtes, à valider nominativement : {_n(len(med))} ({_eur(sum(a.montant_eur for a in med))} TTC)."
             ] if med else []
    lines += [f"Devis de plus de {_eur(config.QUOTE_AUTO_SEND_MAX_HT)} HT à valider : {len(dev)} "
             f"({_eur(sum(a.montant_eur for a in dev))} HT)."]
    if a_rappeler:
        lines.append(f"Clients à rappeler : {a_rappeler}.")
    return lines


def _risques(today: D.date) -> list[str]:
    d = get_data()
    lines: list[str] = []
    attente = [r for r in d.planif if day(r["date_prevue"]) == today and r["statut"] == "en_attente_piece"]
    for r in attente[:5]:
        piece = d.cat.get(r["piece_attendue"], {}).get("libelle") or r["piece_attendue"] or "pièce"
        lines.append(f"Intervention aujourd'hui sans pièce reçue : {r['client_nom']} ({r['agence']}, "
                     f"{r['creneau_prevu']}), {piece}.")
    if len(attente) > 5:
        lines.append(f"… et {len(attente) - 5} autres interventions du jour en attente de pièce.")
    soon = [a for a in cockpit._queue("renouvellements")
            if a.statut == "a_faire" and a.echeance and a.echeance <= today + D.timedelta(days=7)]
    for a in soon[:3]:
        lines.append(f"Contrat qui expire le {a.echeance:%d/%m} sans proposition envoyée : {a.client.nom} "
                     f"({_eur(a.montant_eur)} par an).")
    if len(soon) > 3:
        lines.append(f"… et {len(soon) - 3} autres contrats qui expirent cette semaine.")
    rec = sorted((a for a in cockpit._queue("recouvrement") if a.statut == "a_faire"),
                 key=lambda a: -a.montant_eur)[:3]
    for a in rec:
        retard = (today - a.echeance).days if a.echeance else 0
        chaine = " (chaîne : passer par le siège)" if "chaîne" in a.raison else ""
        lines.append(f"Grosse créance en retard : {a.client.nom}, {_eur(a.montant_eur)} TTC, "
                     f"{retard} jours de retard{chaine}.")
    fac = [a for a in cockpit._queue("factures")
           if a.statut == "a_faire" and a.echeance and a.echeance <= today + D.timedelta(days=7)]
    if fac:
        lines.append(f"Factures à émettre avant la limite des 6 semaines dans les 7 jours : {len(fac)} "
                     f"({_eur(sum(a.montant_eur for a in fac))} HT).")
    return lines or ["Aucun risque particulier détecté ce matin."]


def _files() -> list[str]:
    out = []
    labels = {"factures": ("Factures à émettre", "HT"), "recouvrement": ("Recouvrement", "TTC"),
              "renouvellements": ("Renouvellements à 90 jours", "par an"), "devis": ("Devis à envoyer", "HT")}
    for q in cockpit.queues():
        label, unit = labels[q["file"]]
        out.append(f"{label} : {_n(q['nb'])} ({_eur(q['montant_eur'])} {unit}).")
    return out


def compose(today: D.date | None = None) -> dict:
    today = today or config.TODAY
    sections = {"Ce qui a été traité": _activite(), "À décider par un humain": _a_decider(),
                "Les risques du jour": _risques(today), "Les files du matin": _files()}
    objet = f"Brief du matin · {_JOURS[today.weekday()]} {today:%d/%m/%Y}"
    parts = ["Bonjour,", "", "Voici le point de ce matin, calculé sur les données de Paris et de Lyon.", ""]
    for i, (titre, lines) in enumerate(sections.items(), 1):
        parts.append(f"{i}. {titre}")
        parts += [f"- {x}" for x in lines]
        parts.append("")
    if config.PUBLIC_URL:
        parts += [f"Tout traiter depuis le bureau : {config.PUBLIC_URL}", ""]
    parts.append("Brévane 2.0")
    return {"objet": objet, "corps": "\n".join(parts), "sections": sections}


@router.get("/api/brief")
def brief_preview() -> dict:
    """Aperçu du brief du matin (objet, texte, sections)."""
    return compose()


@router.post("/api/brief/send", response_model=OutboxMessage)
async def brief_send() -> OutboxMessage:
    """Envoie le brief du matin à la direction (en démo : à l'adresse démo). Une fois par minute au plus."""
    now = time.monotonic()
    if now - _LAST_SEND[0] < MIN_INTERVAL_S:
        raise HTTPException(429, "Le brief vient d'être envoyé. Réessayez dans une minute.")
    b = compose()
    m = await outbox.send("email", DESTINATAIRE, b["objet"], b["corps"], action_id=f"brief-{config.TODAY.isoformat()}")
    if m.livre:
        _LAST_SEND[0] = now
    return m
