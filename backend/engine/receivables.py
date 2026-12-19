"""Créances : factures ouvertes (Sage Paris + EBP Lyon), DSO et file de recouvrement.

Logique reprise de `creances()` dans research/audit_brevane.py. L'export du 2026-12-01 est la
photo de référence : une facture est ouverte si elle n'a pas de date de règlement dans l'export.
"""
import datetime as D
from typing import Literal

from backend.engine.data import BrevaneData, add_years, day, num
from backend.engine.identity import get_client
from backend.models import Action

try:
    from backend.engine.followups import is_reminder_blocked
except ImportError:  # A5 pas encore fusionné : aucune relance bloquée
    def is_reminder_blocked(*_) -> bool:
        return False


Step = Literal["courtois", "rappel", "appel", "mise_en_demeure"]

STEP_LABELS: dict[str, str] = {
    "courtois": "mail courtois",
    "rappel": "rappel",
    "appel": "appel",
    "mise_en_demeure": "mise en demeure",
}


def reminder_step(jours_retard: int) -> Step:
    """Palier de relance : J+1 mail courtois, J+15 rappel, J+30 appel, J+45 mise en demeure."""
    if jours_retard < 1:
        raise ValueError(f"facture non échue ({jours_retard} jours de retard)")
    if jours_retard < 15:
        return "courtois"
    if jours_retard < 30:
        return "rappel"
    if jours_retard < 45:
        return "appel"
    return "mise_en_demeure"


# ---------------------------------------------------------------- factures
def _paris_client_resolver(d: BrevaneData):
    """Sage : ~3 % des factures n'ont pas de `client_ref`, seulement `client_libelle`.
    On retrouve le client par le contrat, puis l'intervention, puis la raison sociale."""
    by_intervention = {r["intervention_id"]: r["client_ref"] for r in d.idf}
    by_name: dict[str, list[str]] = {}
    for r in d.cli:
        by_name.setdefault(r["raison_sociale"], []).append(r["id_client"])

    def resolve(r: dict) -> str:
        if r["client_ref"]:
            return r["client_ref"]
        c = d.ctd.get(r["contrat_id"]) if r["contrat_id"] else None
        if c:
            return c["client_ref"]
        if r["intervention_id"] in by_intervention:
            return by_intervention[r["intervention_id"]]
        return sorted(by_name.get(r["client_libelle"], [""]))[0]

    return resolve


def _all_invoices(d: BrevaneData) -> list[dict]:
    """Toutes les factures (réglées ou non), normalisées ; calculé une fois par jeu de données."""
    cached = d.__dict__.get("_all_invoices")
    if cached is not None:
        return cached
    resolve = _paris_client_resolver(d)
    rows: list[dict] = []
    for r in d.fi:
        rows.append({
            "numero": r["numero"], "site": "Paris", "client_id": resolve(r),
            "date": day(r["date_facture"]), "echeance": day(r["date_echeance"]),
            "ttc": float(r["montant_ttc"]), "relances": int(r["nb_relances"] or 0),
            "nature": r["nature"], "regle_le": day(r["date_reglement"])})
    for r in d.fl:
        rows.append({
            "numero": r["N° pièce"], "site": "Lyon", "client_id": r["Code client"],
            "date": day(r["Date"]), "echeance": day(r["Echéance"]),
            "ttc": num(r["Total TTC"]) or 0.0, "relances": int(r["Relances"] or 0),
            "nature": r["Nature"].lower(), "regle_le": day(r["Réglée le"])})
    for x in rows:
        ref = get_client(d, x["client_id"])
        x["chaine"] = ref.enseigne if ref else None   # enseigne_groupe (Sellsy) ; aucune à Lyon
    d.__dict__["_all_invoices"] = rows
    return rows


def open_invoices(d: BrevaneData) -> list[dict]:
    """Factures non réglées, Paris et Lyon : numero, site, client_id, date, echeance, ttc,
    relances, nature, chaine (enseigne du groupe ou None)."""
    return [{k: v for k, v in x.items() if k != "regle_le"} for x in _all_invoices(d) if x["regle_le"] is None]


def dso(d: BrevaneData, today: D.date) -> float:
    """Délai de paiement : encours TTC ÷ CA TTC des 12 derniers mois × 365."""
    start = add_years(today, -1) + D.timedelta(days=1)
    encours = sum(x["ttc"] for x in open_invoices(d))
    ca12 = sum(x["ttc"] for x in _all_invoices(d) if x["date"] and x["date"] >= start)
    return encours / ca12 * 365 if ca12 else 0.0


# ---------------------------------------------------------------- file recouvrement
def _raison(inv: dict, retard: int, step: str) -> str:
    parts = ["jamais relancée" if inv["relances"] == 0 else
             f"déjà relancée {inv['relances']} fois"]
    parts.append(f"{retard} jours de retard")
    palier = f"palier : {STEP_LABELS[step]}"
    if step == "mise_en_demeure":
        palier += " (validation humaine obligatoire)"
    parts.append(palier)
    if inv["chaine"]:
        parts.append(f"chaîne {inv['chaine']} : passer par le siège, sans menace")
    return " · ".join(parts)


def collection_actions(d: BrevaneData, today: D.date) -> list[Action]:
    """Factures échues à relancer : jamais relancées d'abord, puis par montant décroissant."""
    out: list[tuple[tuple, Action]] = []
    for inv in open_invoices(d):
        retard = (today - inv["echeance"]).days
        if retard < 1 or is_reminder_blocked(inv["numero"], today):
            continue
        client = get_client(d, inv["client_id"])
        if client is None:
            continue
        step = reminder_step(retard)
        action = Action(
            id=f"rec-{inv['numero']}",
            file="recouvrement",
            client=client,
            titre=f"Relancer la facture {inv['numero']} ({STEP_LABELS[step]})",
            montant_eur=round(inv["ttc"], 2),
            echeance=inv["echeance"],
            sources={"facture": inv["numero"]},
            raison=_raison(inv, retard, step),
        )
        out.append(((inv["relances"] != 0, -inv["ttc"], inv["numero"]), action))
    out.sort(key=lambda t: t[0])
    return [a for _, a in out]
