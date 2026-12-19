"""Leak checks to do and manufacturer warranty claims.

- Leak checks: equipment subject to checks (over 5 t CO2 eq.) never checked or overdue, from the fleet file and
  the visits (same rule as the agent: every 12 months above 5 t, every 6 months above 50 t). Without a contract,
  the check is billable (€145 in Paris, €135 in Lyon).
- Warranties: the 84 claims of `stock/garanties_constructeur.csv`, with their age; pending ones must be chased
  with the manufacturer, refusals for late filing are lost money.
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

# Claim statuses of the warranty file (French values of the dataset) -> English statuses.
_WARRANTY_STATUS = {"acceptée": "accepted", "en attente": "pending", "refusée": "refused",
                    "refusée (hors délai)": "refused_late"}


@functools.lru_cache(maxsize=4)
def _leak_checks(today: D.date) -> list[dict]:
    d = get_data()
    out = []
    for cid in d.fleet_by_client:
        due_checks = [x for x in leak_check_status(d, cid, today) if x["status"] in ("overdue", "never")]
        if not due_checks:
            continue
        client = get_client(d, cid)
        if client is None:
            continue
        for x in due_checks:
            last = D.date.fromisoformat(x["last_check"]) if x["last_check"] else None
            due = (last + D.timedelta(days=182 if x["interval_months"] == 6 else 365)) if last else None
            e = d.eq.get(x["equipment_id"], {})
            out.append({**x, "client": {"id": client.id, "name": client.name, "site": client.site},
                        "brand": e.get("marque"), "model": e.get("modele"),
                        "due_date": due.isoformat() if due else None,
                        "days_late": (today - due).days if due else None})
    # never checked first (regulatory risk), then the longest delay, then the largest charge
    out.sort(key=lambda x: (x["status"] != "never", -(x["days_late"] or 0), -(x["teq_co2"] or 0)))
    return out


@router.get("/api/leak-checks")
def leak_checks(limit: int = 300) -> dict:
    items = _leak_checks(config.TODAY)
    outside_contract = [x for x in items if not x["under_contract"]]
    return {"summary": {"count": len(items), "never": sum(x["status"] == "never" for x in items),
                        "overdue": sum(x["status"] == "overdue" for x in items),
                        "under_contract": len(items) - len(outside_contract),
                        "billable_eur": sum(x["check_price_excl_vat"] for x in outside_contract)},
            "items": items[:max(1, min(limit, 2000))]}


@functools.cache
def _warranty_rows() -> list[dict]:
    with open(DATA_DIR / "stock/garanties_constructeur.csv", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@functools.cache
def _client_of_intervention() -> dict[str, str]:
    d = get_data()
    out = {r["intervention_id"]: r["client_ref"] for r in d.jobs_paris}
    out.update({r["N° bon"]: r["Code client"] for r in d.jobs_lyon})
    return out


@router.get("/api/warranties")
def warranties() -> dict:
    d, today = get_data(), config.TODAY
    items = []
    for r in _warranty_rows():
        asked = day(r["date_demande"])
        cid = _client_of_intervention().get(r["intervention_id"])
        client = get_client(d, cid) if cid else None
        e = d.eq.get(r["equipement_id"], {})
        items.append({
            "claim_id": r["demande_id"], "status": _WARRANTY_STATUS.get(r["statut"], r["statut"]),
            "manufacturer": r["fabricant"], "part_ref": r["ref_piece"],
            "part": d.cat.get(r["ref_piece"], {}).get("libelle") or r["ref_piece"],
            "requested_on": asked.isoformat() if asked else None,
            "age_days": (today - asked).days if asked else None,
            "claimed_excl_vat": num(r["montant_reclame_ht"]) or 0.0, "credit_excl_vat": num(r["avoir_ht"]) or 0.0,
            "intervention_id": r["intervention_id"], "equipment_id": r["equipement_id"] or None,
            "equipment": " ".join(x for x in (e.get("type"), e.get("marque"), e.get("modele")) if x) or None,
            "client": {"id": client.id, "name": client.name, "site": client.site} if client else None,
        })
    order = {"pending": 0, "refused_late": 1, "refused": 2, "accepted": 3}
    items.sort(key=lambda x: (order.get(x["status"], 9), -(x["age_days"] or 0)))
    pending = [x for x in items if x["status"] == "pending"]
    late = [x for x in items if x["status"] == "refused_late"]
    return {"summary": {"count": len(items), "pending": len(pending),
                        "pending_eur": round(sum(x["claimed_excl_vat"] for x in pending), 2),
                        "median_age_days": statistics.median([x["age_days"] for x in pending]) if pending else None,
                        "refused_late": len(late),
                        "lost_late_eur": round(sum(x["claimed_excl_vat"] for x in late), 2),
                        "credits_eur": round(sum(x["credit_excl_vat"] for x in items), 2)},
            "items": items}
