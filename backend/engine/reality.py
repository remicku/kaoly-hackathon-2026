"""Ce que disent les entretiens, contre ce que montrent les données.

Chaque affirmation est une citation exacte d'un entretien (`data/context-en/entretiens/`) ; le chiffre mesuré et le
verdict sont recalculés ici depuis les fichiers bruts (mêmes règles que `research/audit_brevane.py`).
"""
from __future__ import annotations

import datetime as D
import re
import statistics as S

from backend.engine.data import BrevaneData, day, num
from backend.engine.receivables import _all_invoices, dso

WRONG, CONFIRMED, OVERSTATED = "wrong", "confirmed", "overstated"

# Appels de suivi (« quand arrive le technicien / la pièce ? ») : motif explicite, ou motif vide / « autre » avec une
# note qui le dit. Borne basse : 30 % des motifs sont vides.
_SUIVI = re.compile(r"quand passe|tech en retard|attend pièce|où en est|pas de date|relance", re.I)
_GWP = {"R404A": 3922, "R134a": 1430, "R452A": 2140, "R449A": 1397, "R290": 3, "R744": 1}


def _pct(a: int, b: int) -> float:
    return 100 * a / b if b else 0.0


def _claim(qui: str, source: str, citation: str, mesure: str, detail: str, verdict: str) -> dict:
    return {"qui": qui, "source": f"data/context-en/entretiens/{source}", "citation": citation,
            "mesure": mesure, "detail": detail, "verdict": verdict}


def _dso(d: BrevaneData, today: D.date) -> dict:
    v = dso(d, today)
    return _claim("CFO", "02_daf.md", "Our DSO is around 50 days.", f"{v:.0f} days",
                  "outstanding receivables ÷ last 12 months of invoicing × 365, Paris and Lyon",
                  CONFIRMED if abs(v - 50) <= 7 else WRONG)


def _chaines(d: BrevaneData) -> dict:
    lag: dict[bool, list[int]] = {True: [], False: []}
    for x in _all_invoices(d):
        if x["site"] == "Paris" and x["regle_le"] and x["date"]:
            lag[bool(x["chaine"])].append((x["regle_le"] - x["date"]).days)
    ch, ind = S.median(lag[True]), S.median(lag[False])
    return _claim("CFO", "02_daf.md", "The chains aren't financing us, we are financing them.",
                  f"{ch:.0f} days vs {ind:.0f}",
                  f"median time from invoice to payment, chains vs independent restaurants (Paris, "
                  f"{len(lag[True]) + len(lag[False]):,} paid invoices)",
                  CONFIRMED if ch > 1.5 * ind else WRONG)


def _lundi(d: BrevaneData) -> dict:
    mon = [r for r in d.appels if D.datetime.fromisoformat(r["date_heure"]).weekday() == 0
           and 8 <= int(r["date_heure"][11:13]) < 10]
    p = _pct(sum(r["decroche"] == "non" for r in mon), len(mon))
    return _claim("Customer service manager", "04_responsable_service_client.md",
                  "On Mondays between 8 a.m. and 10 a.m., we lose one call out of three.", f"{p:.0f}% lost",
                  f"{len(mon):,} calls on Monday 8–10 a.m. in the Aircall export",
                  CONFIRMED if abs(p - 33.3) <= 5 else WRONG)


def _suivi(d: BrevaneData) -> dict:
    ans = [r for r in d.appels if r["decroche"] == "oui"]
    n = sum(1 for r in ans if r["motif"] == "suivi_intervention"
            or (r["motif"] in ("", "autre") and _SUIVI.search(r["note"] or "")))
    p = _pct(n, len(ans))
    return _claim("Customer service manager", "04_responsable_service_client.md",
                  "Half of the calls are to find out when the technician is coming.", f"at least {p:.0f}%",
                  f"{n:,} of {len(ans):,} answered calls (reason or advisor's note); 30% of reasons are left empty",
                  CONFIRMED if p >= 45 else OVERSTATED if p >= 20 else WRONG)


def _devis(d: BrevaneData) -> dict:
    lag = [(e - s).days for r in d.devis
           if (s := day(r["date_demande"])) and (e := day(r["date_envoi"]))]
    m = S.median(lag)
    return _claim("Field sales rep", "12_commercial_terrain.md", "Our quotes go out in 48 hours.",
                  f"{m:.0f} days", f"median from request to sending, {len(lag):,} quotes",
                  CONFIRMED if m <= 2 else WRONG)


def _fluides(d: BrevaneData) -> dict:
    known = {"Vénissieux": 0, "Gennevilliers": 0}
    unknown = dict(known)
    for e in d.parc:
        if e["fluide"] not in _GWP or e["agence"] not in known:
            continue
        known[e["agence"]] += 1
        unknown[e["agence"]] += num(e["charge_kg"]) is None
    ly, idf = _pct(unknown["Vénissieux"], known["Vénissieux"]), _pct(unknown["Gennevilliers"], known["Gennevilliers"])
    return _claim("Quality and safety manager", "14_responsable_qhse.md",
                  "In Lyon, a third of the charges are not filled in.", f"{ly:.0f}% in Lyon",
                  f"refrigerant charge missing in the fleet file: Lyon {ly:.1f}%, Paris {idf:.1f}%",
                  CONFIRMED if abs(ly - 33.3) <= 7 else WRONG)


def reality_check(d: BrevaneData, today: D.date) -> list[dict]:
    """Six affirmations des entretiens, chacune avec le chiffre recalculé et un verdict déduit de ce chiffre."""
    return [_dso(d, today), _chaines(d), _lundi(d), _suivi(d), _devis(d), _fluides(d)]
