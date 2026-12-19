"""The week's planning (planned visits): visits by day, technician, state of the expected part.

For dispatch: each visit says whether its part was received, is already in the technician's van, is available in
the branch warehouse (to load) or is nowhere to be found (to order), and whether the technician is away that day
(HR planning). Everything comes from the files; no generated text.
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


def _part(r: dict, site: str) -> dict | None:
    ref = r["piece_attendue"]
    if not ref:
        return None
    d = get_data()
    van = _vans().get((r["technicien"], ref), 0)
    stock = _warehouse().get(ref, {}).get(site, 0)
    if r["statut"] != "en_attente_piece":
        state = "received"
    elif van > 0:
        state = "in_van"
    elif stock > 0:
        state = "in_warehouse"
    else:
        state = "missing"
    return {"ref": ref, "label": d.cat.get(ref, {}).get("libelle") or ref, "state": state,
            "in_van": van, "in_warehouse": stock}


def _visit(r: dict) -> dict:
    d = get_data()
    site = _SITE.get(r["agence"], r["agence"])
    tech = _staff().get(r["technicien"], {})
    absence = _absences().get((r["date_prevue"], r["technicien"]))
    e = d.eq.get(r["equipement_id"]) if r["equipement_id"] else None
    part = _part(r, site)
    alerts = []
    if absence:
        alerts.append(f"Technician {_ABSENCE.get(absence, absence)} that day: reassign")
    if part and part["state"] == "missing":
        alerts.append("Part not in stock: order it or reschedule")
    elif part and part["state"] == "in_warehouse":
        alerts.append("Part in the warehouse: load it into the van")
    return {
        "visit_id": r["planif_id"], "date": r["date_prevue"], "slot": r["creneau_prevu"], "site": site,
        "client": {"id": r["client_ref"], "name": r["client_nom"]},
        "equipment": ({"id": e["equipement_id"], "type": e["type"], "brand": e["marque"], "model": e["modele"]}
                      if e else None),
        "type": r["type"], "priority": r["priorite"], "status": r["statut"],
        "technician": {"staff_id": r["technicien"],
                       "name": " ".join(x for x in (tech.get("prenom"), tech.get("nom")) if x) or r["technicien"],
                       "absence": _ABSENCE.get(absence, absence) if absence else None},
        "part": part, "alerts": alerts,
        "origin": r["intervention_origine"] or None, "note": r["notes_dispatch"] or None,
    }


@router.get("/api/planning")
def planning() -> dict:
    """Every planned visit, sorted by day and time slot, with a summary per day."""
    visits = sorted((_visit(r) for r in get_data().planned_jobs), key=lambda v: (v["date"], v["slot"], v["visit_id"]))
    by_day: dict[str, list[dict]] = {}
    for v in visits:
        by_day.setdefault(v["date"], []).append(v)
    days = []
    for date, vs in sorted(by_day.items()):
        days.append({"date": date, "count": len(vs), "urgent": sum(v["priority"] == "P1" for v in vs),
                     "alerts": sum(bool(v["alerts"]) for v in vs),
                     "technicians": len({v["technician"]["staff_id"] for v in vs})})
    states = Counter(v["part"]["state"] for v in visits if v["part"])
    return {"today": config.TODAY.isoformat(), "days": days, "visits": visits,
            "parts": dict(states), "to_handle": sum(bool(v["alerts"]) for v in visits)}
