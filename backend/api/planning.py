"""Planning de la semaine (interventions planifiées) : visites par jour, technicien, état de la pièce attendue.

Pour le dispatch : chaque visite dit si sa pièce est reçue, déjà dans la camionnette du technicien, disponible au
magasin de l'agence (à charger) ou introuvable (à commander), et si le technicien est absent ce jour-là
(planning RH). Tout vient des fichiers ; aucun texte généré.
"""
import csv
import functools
from collections import Counter

from fastapi import APIRouter

from backend import config
from backend.engine.data import DATA_DIR, day, get_data

router = APIRouter()

_SITE = {"Gennevilliers": "Paris", "Vénissieux": "Lyon"}
_ABSENCE = {"conge": "on leave", "maladie": "off sick", "formation": "in training"}


def _rows(path: str) -> list[dict]:
    with open(DATA_DIR / path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@functools.cache
def _staff() -> dict[str, dict]:
    return {r["matricule"]: r for r in _rows("rh/salaries.csv")}


@functools.cache
def _absences() -> dict[tuple[str, str], str]:
    return {(r["date"], r["matricule"]): r["statut"] for r in _rows("rh/planning_techniciens.csv")
            if r["statut"] != "travail"}


@functools.cache
def _warehouse() -> dict[str, dict[str, int]]:
    out = {}
    for r in _rows("stock/stock_magasins.csv"):
        out[r["ref"]] = {"Paris": int(r["stock_gennevilliers"] or 0), "Lyon": int(r["stock_venissieux"] or 0)}
    return out


@functools.cache
def _vans() -> dict[tuple[str, str], int]:
    return {(r["technicien"], r["ref"]): int(r["quantite"] or 0) for r in _rows("stock/stock_vehicules.csv")}


def _piece(r: dict, site: str) -> dict | None:
    ref = r["piece_attendue"]
    if not ref:
        return None
    d = get_data()
    van = _vans().get((r["technicien"], ref), 0)
    stock = _warehouse().get(ref, {}).get(site, 0)
    if r["statut"] != "en_attente_piece":
        etat = "received"
    elif van > 0:
        etat = "in_van"
    elif stock > 0:
        etat = "in_warehouse"
    else:
        etat = "missing"
    return {"ref": ref, "libelle": d.cat.get(ref, {}).get("libelle") or ref, "etat": etat,
            "en_camion": van, "au_magasin": stock}


def _visit(r: dict) -> dict:
    d = get_data()
    site = _SITE.get(r["agence"], r["agence"])
    tech = _staff().get(r["technicien"], {})
    absence = _absences().get((r["date_prevue"], r["technicien"]))
    e = d.eq.get(r["equipement_id"]) if r["equipement_id"] else None
    piece = _piece(r, site)
    alertes = []
    if absence:
        alertes.append(f"Technician {_ABSENCE.get(absence, absence)} that day: reassign")
    if piece and piece["etat"] == "missing":
        alertes.append("Part not in stock: order it or reschedule")
    elif piece and piece["etat"] == "in_warehouse":
        alertes.append("Part in the warehouse: load it into the van")
    return {
        "planif_id": r["planif_id"], "date": r["date_prevue"], "creneau": r["creneau_prevu"], "site": site,
        "client": {"id": r["client_ref"], "nom": r["client_nom"]},
        "equipement": ({"id": e["equipement_id"], "type": e["type"], "marque": e["marque"], "modele": e["modele"]}
                       if e else None),
        "type": r["type"], "priorite": r["priorite"], "statut": r["statut"],
        "technicien": {"matricule": r["technicien"],
                       "nom": " ".join(x for x in (tech.get("prenom"), tech.get("nom")) if x) or r["technicien"],
                       "absence": _ABSENCE.get(absence, absence) if absence else None},
        "piece": piece, "alertes": alertes,
        "origine": r["intervention_origine"] or None, "note": r["notes_dispatch"] or None,
    }


@router.get("/api/planning")
def planning() -> dict:
    """Toutes les visites planifiées, triées par jour et créneau, avec un résumé par jour."""
    visites = sorted((_visit(r) for r in get_data().planif), key=lambda v: (v["date"], v["creneau"], v["planif_id"]))
    par_jour: dict[str, list[dict]] = {}
    for v in visites:
        par_jour.setdefault(v["date"], []).append(v)
    jours = []
    for date, vs in sorted(par_jour.items()):
        jours.append({"date": date, "nb": len(vs), "urgentes": sum(v["priorite"] == "P1" for v in vs),
                      "alertes": sum(bool(v["alertes"]) for v in vs),
                      "techniciens": len({v["technicien"]["matricule"] for v in vs})})
    etats = Counter(v["piece"]["etat"] for v in visites if v["piece"])
    return {"aujourdhui": config.TODAY.isoformat(), "jours": jours, "visites": visites,
            "pieces": dict(etats), "a_traiter": sum(bool(v["alertes"]) for v in visites)}
