"""What the interviews say, against what the data shows.

Each claim is an exact quote from an interview (`data/context-en/entretiens/`); the measured figure and the
verdict are recomputed here from the raw files (same rules as `research/audit_brevane.py`).
"""
from __future__ import annotations

import datetime as D
import re
import statistics as S

from backend.engine.data import BrevaneData, day, num
from backend.engine.receivables import _all_invoices, dso

WRONG, CONFIRMED, OVERSTATED = "wrong", "confirmed", "overstated"

# Follow-up calls ("when is the technician / the part coming?"): explicit reason, or an empty / "autre" reason with
# an advisor's note saying so. The pattern matches the French notes of the Aircall export. Lower bound: 30% of
# reasons are empty.
_FOLLOWUP_NOTE = re.compile(r"quand passe|tech en retard|attend pièce|où en est|pas de date|relance", re.I)
_GWP = {"R404A": 3922, "R134a": 1430, "R452A": 2140, "R449A": 1397, "R290": 3, "R744": 1}


def _pct(a: int, b: int) -> float:
    return 100 * a / b if b else 0.0


def _claim(who: str, source: str, quote_text: str, measured: str, detail: str, verdict: str) -> dict:
    return {"who": who, "source": f"data/context-en/entretiens/{source}", "quote": quote_text,
            "measured": measured, "detail": detail, "verdict": verdict}


def _dso(d: BrevaneData, today: D.date) -> dict:
    v = dso(d, today)
    return _claim("CFO", "02_daf.md", "Our DSO is around 50 days.", f"{v:.0f} days",
                  "outstanding receivables ÷ last 12 months of invoicing × 365, Paris and Lyon",
                  CONFIRMED if abs(v - 50) <= 7 else WRONG)


def _chains(d: BrevaneData) -> dict:
    lag: dict[bool, list[int]] = {True: [], False: []}
    for x in _all_invoices(d):
        if x["site"] == "Paris" and x["paid_on"] and x["date"]:
            lag[bool(x["chain"])].append((x["paid_on"] - x["date"]).days)
    ch, ind = S.median(lag[True]), S.median(lag[False])
    return _claim("CFO", "02_daf.md", "The chains aren't financing us, we are financing them.",
                  f"{ch:.0f} days vs {ind:.0f}",
                  f"median time from invoice to payment, chains vs independent restaurants (Paris, "
                  f"{len(lag[True]) + len(lag[False]):,} paid invoices)",
                  CONFIRMED if ch > 1.5 * ind else WRONG)


def _monday_calls(d: BrevaneData) -> dict:
    mon = [r for r in d.calls if D.datetime.fromisoformat(r["date_heure"]).weekday() == 0
           and 8 <= int(r["date_heure"][11:13]) < 10]
    p = _pct(sum(r["decroche"] == "non" for r in mon), len(mon))
    return _claim("Customer service manager", "04_responsable_service_client.md",
                  "On Mondays between 8 a.m. and 10 a.m., we lose one call out of three.", f"{p:.0f}% lost",
                  f"{len(mon):,} calls on Monday 8–10 a.m. in the Aircall export",
                  CONFIRMED if abs(p - 33.3) <= 5 else WRONG)


def _followup_calls(d: BrevaneData) -> dict:
    answered = [r for r in d.calls if r["decroche"] == "oui"]
    n = sum(1 for r in answered if r["motif"] == "suivi_intervention"
            or (r["motif"] in ("", "autre") and _FOLLOWUP_NOTE.search(r["note"] or "")))
    p = _pct(n, len(answered))
    return _claim("Customer service manager", "04_responsable_service_client.md",
                  "Half of the calls are to find out when the technician is coming.", f"at least {p:.0f}%",
                  f"{n:,} of {len(answered):,} answered calls (reason or advisor's note); 30% of reasons are left empty",
                  CONFIRMED if p >= 45 else OVERSTATED if p >= 20 else WRONG)


def _quote_lead_time(d: BrevaneData) -> dict:
    lag = [(e - s).days for r in d.quote_rows
           if (s := day(r["date_demande"])) and (e := day(r["date_envoi"]))]
    m = S.median(lag)
    return _claim("Field sales rep", "12_commercial_terrain.md", "Our quotes go out in 48 hours.",
                  f"{m:.0f} days", f"median from request to sending, {len(lag):,} quotes",
                  CONFIRMED if m <= 2 else WRONG)


def _refrigerant_charges(d: BrevaneData) -> dict:
    known = {"Vénissieux": 0, "Gennevilliers": 0}
    unknown = dict(known)
    for e in d.fleet:
        if e["fluide"] not in _GWP or e["agence"] not in known:
            continue
        known[e["agence"]] += 1
        unknown[e["agence"]] += num(e["charge_kg"]) is None
    lyon_pct, paris_pct = _pct(unknown["Vénissieux"], known["Vénissieux"]), _pct(unknown["Gennevilliers"], known["Gennevilliers"])
    return _claim("Quality and safety manager", "14_responsable_qhse.md",
                  "In Lyon, a third of the charges are not filled in.", f"{lyon_pct:.0f}% in Lyon",
                  f"refrigerant charge missing in the fleet file: Lyon {lyon_pct:.1f}%, Paris {paris_pct:.1f}%",
                  CONFIRMED if abs(lyon_pct - 33.3) <= 7 else WRONG)


def reality_check(d: BrevaneData, today: D.date) -> list[dict]:
    """Six interview claims, each with the recomputed figure and a verdict derived from that figure."""
    return [_dso(d, today), _chains(d), _monday_calls(d), _followup_calls(d), _quote_lead_time(d), _refrigerant_charges(d)]
