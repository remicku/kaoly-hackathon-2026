"""Facture d'une intervention à émettre : les lignes qui expliquent le montant attendu de billing.py.

Mêmes règles que expected_idf / expected_ly (grille 2026, conditions des contrats) : chaque ligne dit ce qui
est facturé et ce qui est inclus dans le contrat. Le total est toujours égal au montant de l'action
« factures » du cockpit (testé sur toute la file).
"""
import datetime as D

from backend.engine import billing
from backend.engine.data import BrevaneData, day, idf_formule, labor, ly_formule, minutes
from backend.engine.identity import get_client
from backend.models import ClientRef, QuoteLine
from pydantic import BaseModel

TVA = 0.20
DELAI_PAIEMENT_J = 30  # échéance de 30 jours, celle de plus de 90 % des factures Sage et EBP


class Facture(BaseModel):
    numero: str
    reference: str              # intervention_id (Paris) ou N° bon (Lyon)
    client: ClientRef
    site: str
    nature: str                 # « Dépannage », « Revisite »…
    date_intervention: D.date
    formule: str | None
    lignes: list[QuoteLine]
    total_ht: float
    tva: float
    total_ttc: float
    date_facture: D.date
    echeance: D.date


_NATURE = {"depannage": "Dépannage", "revisite": "Visite de retour", "controle_etancheite": "Contrôle d'étanchéité",
           "absent": "Déplacement (client absent)"}


def _ligne(libelle: str, qte: float, pu: float, source: str, inclus: bool = False) -> QuoteLine:
    return QuoteLine(libelle=libelle, quantite=qte, prix_unitaire_ht=round(pu, 2),
                     total_ht=0.0 if inclus else round(qte * pu, 2), source=source)


def _row(d: BrevaneData, ref: str) -> tuple[str, dict] | None:
    for r in d.idf:
        if r["intervention_id"] == ref:
            return "Paris", r
    for r in d.ly:
        if r["N° bon"] == ref:
            return "Lyon", r
    return None


def _kind(site: str, r: dict) -> str | None:
    if site == "Paris":
        if r["statut"] == "terminee":
            return r["type"]
        return "absent" if r["statut"] == "client_absent" and r["type"] == "depannage" else None
    if r["Etat"] == "TERMINEE":
        return {"DEP": "depannage", "RETOUR": "revisite", "CTRL FLUIDE": "controle_etancheite"}.get(r["Type"])
    return "absent" if r["Etat"] == "CLIENT ABSENT" and r["Type"] == "DEP" else None


def build_invoice(d: BrevaneData, ref: str, today: D.date) -> Facture | None:
    """Facture détaillée d'une intervention (None si la référence est inconnue ou non facturable)."""
    found = _row(d, ref)
    if not found:
        return None
    site, r = found
    kind = _kind(site, r)
    if kind not in _NATURE:
        return None
    when = day(r["debut_intervention"] if site == "Paris" else r["Date interv"])
    if when is None:
        return None
    if site == "Paris":
        formule = idf_formule(d, r, when)
        mins = int(r["duree_sur_site_min"] or 0)
        client = get_client(d, r["client_ref"])
    else:
        formule, _ = ly_formule(d, r, when)
        mins = minutes(r["Durée"]) or 0
        client = get_client(d, r["Code client"])
    if client is None:
        return None
    rate, travel, ctrl, absent = billing._GRILLE[site]
    inclus = f"inclus dans votre contrat {formule}" if formule else ""
    src = f"grille 2026 {site}"
    lignes: list[QuoteLine] = []

    if kind == "controle_etancheite":
        lignes.append(_ligne("Forfait contrôle d'étanchéité" + (f" ({inclus})" if formule else ""), 1, ctrl, src,
                             inclus=bool(formule)))
    elif kind == "absent":
        lignes.append(_ligne("Déplacement, client absent" + (f" ({inclus})" if formule else ""), 1, absent, src,
                             inclus=bool(formule)))
    else:
        if kind == "depannage":
            travel_inclus = formule is not None
            lignes.append(_ligne("Déplacement" + (f" ({inclus})" if travel_inclus else ""), 1, travel, src,
                                 inclus=travel_inclus))
        mo = labor(mins, rate)
        heures = round(mo / rate, 2) if rate else 0
        mo_inclus = formule in ("Confort", "Premium") or (formule == "Essentiel" and kind == "revisite")
        lignes.append(_ligne(f"Main d'œuvre : {mins} min sur site, facturée par demi-heure entamée, 1 h minimum"
                             + (f" ({inclus})" if mo_inclus else ""), heures, rate, src, inclus=mo_inclus))
        pieces_inclus = formule == "Premium"
        for p in d.pu_by_int.get(ref, []):
            cat = d.cat.get(p["ref_piece"])
            if not cat:
                continue
            q = float(p["quantite"] or 1)
            lignes.append(_ligne(f"{cat['libelle']} (réf. {cat['ref']})" + (f" ({inclus})" if pieces_inclus else ""),
                                 q, float(cat["prix_vente_ht"]), f"catalogue:{cat['ref']}", inclus=pieces_inclus))

    total = round(sum(l.total_ht for l in lignes), 2)
    tva = round(total * TVA, 2)
    return Facture(numero=f"F-{ref}", reference=ref, client=client, site=site, nature=_NATURE[kind],
                   date_intervention=when, formule=formule, lignes=lignes, total_ht=total, tva=tva,
                   total_ttc=round(total + tva, 2), date_facture=today,
                   echeance=today + D.timedelta(days=DELAI_PAIEMENT_J))
