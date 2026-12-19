"""Contrôles d'étanchéité à faire et réclamations de garantie constructeur.

- Contrôles : équipements soumis (plus de 5 t éq. CO2) jamais contrôlés ou en retard, d'après le parc et les
  interventions (même règle que l'agent : 12 mois au-delà de 5 t, 6 mois au-delà de 50 t). Hors contrat, le
  contrôle est facturable (145 € Paris, 135 € Lyon).
- Garanties : les 84 demandes de `stock/garanties_constructeur.csv`, avec leur ancienneté ; celles en attente
  sont à relancer chez le fabricant, les refus « hors délai » sont de l'argent perdu.
"""
import csv
import datetime as D
import functools
import statistics

from fastapi import APIRouter

from backend import config
from backend.engine.data import DATA_DIR, day, get_data, num
from backend.engine.identity import get_client
from backend.engine.service import leak_check_status

router = APIRouter()

_GAR_STATUT = {"acceptée": "accepted", "en attente": "pending", "refusée": "refused",
               "refusée (hors délai)": "refused_late"}


@functools.lru_cache(maxsize=4)
def _controles(today: D.date) -> list[dict]:
    d = get_data()
    out = []
    for cid in d.parc_by_client:
        statuts = [x for x in leak_check_status(d, cid, today) if x["statut"] in ("en_retard", "jamais")]
        if not statuts:
            continue
        client = get_client(d, cid)
        if client is None:
            continue
        for x in statuts:
            last = D.date.fromisoformat(x["dernier_controle"]) if x["dernier_controle"] else None
            due = (last + D.timedelta(days=182 if x["periodicite_mois"] == 6 else 365)) if last else None
            e = d.eq.get(x["equipement_id"], {})
            out.append({**x, "client": {"id": client.id, "nom": client.nom, "site": client.site},
                        "marque": e.get("marque"), "modele": e.get("modele"),
                        "echeance": due.isoformat() if due else None,
                        "jours_retard": (today - due).days if due else None})
    # jamais contrôlés d'abord (risque réglementaire), puis le plus gros retard, puis la plus grosse charge
    out.sort(key=lambda x: (x["statut"] != "jamais", -(x["jours_retard"] or 0), -(x["teq_co2"] or 0)))
    return out


@router.get("/api/controles")
def controles(limit: int = 300) -> dict:
    items = _controles(config.TODAY)
    hors_contrat = [x for x in items if not x["sous_contrat"]]
    return {"resume": {"nb": len(items), "jamais": sum(x["statut"] == "jamais" for x in items),
                       "en_retard": sum(x["statut"] == "en_retard" for x in items),
                       "sous_contrat": len(items) - len(hors_contrat),
                       "facturable_eur": sum(x["prix_controle_ht"] for x in hors_contrat)},
            "items": items[:max(1, min(limit, 2000))]}


@functools.cache
def _garanties_rows() -> list[dict]:
    with open(DATA_DIR / "stock/garanties_constructeur.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@functools.cache
def _client_of_intervention() -> dict[str, str]:
    d = get_data()
    out = {r["intervention_id"]: r["client_ref"] for r in d.idf}
    out.update({r["N° bon"]: r["Code client"] for r in d.ly})
    return out


@router.get("/api/garanties")
def garanties() -> dict:
    d, today = get_data(), config.TODAY
    items = []
    for r in _garanties_rows():
        asked = day(r["date_demande"])
        cid = _client_of_intervention().get(r["intervention_id"])
        client = get_client(d, cid) if cid else None
        e = d.eq.get(r["equipement_id"], {})
        items.append({
            "demande_id": r["demande_id"], "statut": _GAR_STATUT.get(r["statut"], r["statut"]),
            "fabricant": r["fabricant"], "ref_piece": r["ref_piece"],
            "piece": d.cat.get(r["ref_piece"], {}).get("libelle") or r["ref_piece"],
            "date_demande": asked.isoformat() if asked else None,
            "age_jours": (today - asked).days if asked else None,
            "montant_reclame_ht": num(r["montant_reclame_ht"]) or 0.0, "avoir_ht": num(r["avoir_ht"]) or 0.0,
            "intervention_id": r["intervention_id"], "equipement_id": r["equipement_id"] or None,
            "equipement": " ".join(x for x in (e.get("type"), e.get("marque"), e.get("modele")) if x) or None,
            "client": {"id": client.id, "nom": client.nom, "site": client.site} if client else None,
        })
    ordre = {"pending": 0, "refused_late": 1, "refused": 2, "accepted": 3}
    items.sort(key=lambda x: (ordre.get(x["statut"], 9), -(x["age_jours"] or 0)))
    pend = [x for x in items if x["statut"] == "pending"]
    late = [x for x in items if x["statut"] == "refused_late"]
    return {"resume": {"nb": len(items), "en_attente": len(pend),
                       "en_attente_eur": round(sum(x["montant_reclame_ht"] for x in pend), 2),
                       "age_median_jours": statistics.median([x["age_jours"] for x in pend]) if pend else None,
                       "refus_hors_delai": len(late),
                       "perdu_hors_delai_eur": round(sum(x["montant_reclame_ht"] for x in late), 2),
                       "avoirs_eur": round(sum(x["avoir_ht"] for x in items), 2)},
            "items": items}
