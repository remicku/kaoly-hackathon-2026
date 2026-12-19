"""Fiche client complète : tout le dossier d'un client sur une page, Paris (Sellsy, Sage) et Lyon (EBP) réunis.

Pour le conseiller qui rappelle un client (carte Rappels) ou qui décroche lui-même : contrats, équipements et
couverture, interventions à venir et récentes, factures ouvertes, devis, contrôles d'étanchéité, actions en
cours dans le cockpit et appels pris par l'IA. Tout vient du moteur ; rien n'est saisi à la main.
"""
import re

from fastapi import APIRouter, HTTPException

from backend import config
from backend.agent import callbacks
from backend.api import cockpit
from backend.engine.data import contract_end, day, get_data, num
from backend.engine.identity import client_city, find_by_phone, get_client, primary_account, search_clients
from backend.engine.service import account_status, equipments, intervention_status, leak_check_status

router = APIRouter()


def _resume(d, c) -> dict:
    return {**c.model_dump(), "ville": client_city(d, c.id)}


@router.get("/api/clients/search")
def search(q: str, limit: int = 8) -> list[dict]:
    """Recherche par téléphone (tous formats), nom, enseigne, ville, code postal ou SIRET."""
    d = get_data()
    q = (q or "").strip()
    if len(q) < 2:
        return []
    limit = max(1, min(limit, 20))
    found = []
    if len(re.sub(r"\D", "", q)) >= 9:
        found += find_by_phone(d, q)
    found += search_clients(d, q, limit=limit)
    seen, out = set(), []
    for c in found:
        if c.id not in seen:
            seen.add(c.id)
            out.append(_resume(d, c))
    return out[:limit]


def _contrats(d, client_id: str) -> list[dict]:
    out = []
    for c in d.ct_by_client.get(client_id, []):
        fin = contract_end(c)
        out.append({"contrat_id": c["contrat_id"], "formule": c["formule"], "statut": c["statut"],
                    "reconduction": c["reconduction"], "date_debut": day(c["date_debut"]),
                    "date_fin": fin, "prix_annuel_ht": num(c["prix_annuel_ht"]),
                    "nb_equipements": int(c["nb_equipements"] or 0)})
    return sorted(out, key=lambda x: x["date_fin"] or config.TODAY, reverse=True)


def _historique(d, client_id: str, limit: int = 6) -> list[dict]:
    """Dernières interventions réalisées (Sage pour Paris, EBP pour Lyon)."""
    rows = []
    for r in d.idf:
        if r["client_ref"] == client_id:
            when = day(r["debut_intervention"]) or day(r["date_demande"])
            rows.append({"reference": r["intervention_id"], "date": when, "type": r["type"],
                         "statut": r["statut"], "equipement_id": r["equipement_id"] or None,
                         "resultat": r["resultat"] or None, "compte_rendu": r["compte_rendu"] or None})
    for r in d.ly:
        if r["Code client"] == client_id:
            when = day(r["Date interv"]) or day(r["Date demande"])
            rows.append({"reference": r["N° bon"], "date": when, "type": r["Type"], "statut": r["Etat"],
                         "equipement_id": r["Matériel"] or None, "resultat": r["Résultat"] or None,
                         "compte_rendu": r["Observations"] or None})
    rows = [x for x in rows if x["date"] and x["date"] <= config.TODAY]
    return sorted(rows, key=lambda x: x["date"], reverse=True)[:limit]


@router.get("/api/clients/{client_id}")
def sheet(client_id: str) -> dict:
    d = get_data()
    c = primary_account(d, client_id) if get_client(d, client_id) else None
    if c is None:
        raise HTTPException(404, "Customer not found.")
    if c.id != client_id:  # on affiche la fiche demandée, en signalant le compte principal
        c = get_client(d, client_id).model_copy(update={"autres_comptes": [c.id, *[x for x in c.autres_comptes
                                                                                   if x != client_id]]})
    today = config.TODAY
    actions = [{"id": a.id, "file": a.file, "titre": a.titre, "montant_eur": a.montant_eur,
                "echeance": a.echeance, "raison": a.raison}
               for f in cockpit.FILES for a in cockpit._queue(f)
               if a.client.id == client_id and a.statut == "a_faire"]
    rappels = [r for r in callbacks.RAPPELS.values() if r.client and r.client.id == client_id]
    return {
        "client": _resume(d, c),
        "contrats": _contrats(d, client_id),
        "equipements": equipments(d, client_id),
        "interventions_a_venir": intervention_status(d, client_id, today),
        "interventions_recentes": _historique(d, client_id),
        "compte": account_status(d, client_id, today),
        "controles_fluides": leak_check_status(d, client_id, today),
        "actions_en_cours": actions,
        "rappels": sorted(rappels, key=lambda r: r.debut, reverse=True),
    }
