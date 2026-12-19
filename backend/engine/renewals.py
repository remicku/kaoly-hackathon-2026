"""Renewals of contracts that renew on request: expiry date, send date (D−60), plan.

Logic taken from `contracts()` in research/audit_brevane.py.
"""
import collections as C
import datetime as D

from backend.engine.data import BrevaneData, add_years, day
from backend.engine.identity import get_client
from backend.models import Action

SEND_BEFORE_DAYS = 60          # renewal offer sent at D−60
UPGRADE_MIN_BREAKDOWNS = 3     # Essentiel -> Confort from 3 breakdown calls in 12 months


def next_renewal(contract: dict, today: D.date) -> D.date:
    """Next expiry: `dernier_renouvellement` (or `date_debut`) + 1 year, moved past `today`."""
    a = add_years(day(contract["dernier_renouvellement"]) or day(contract["date_debut"]), 1)
    while a <= today:
        a = add_years(a, 1)
    return a


def _breakdowns_12_months(d: BrevaneData, today: D.date) -> C.Counter:
    """Completed breakdown calls per customer over the last 12 months (Paris + Lyon), as in `prospects()`.
    Under Essentiel, every breakdown call is invoiced (labour + parts)."""
    start = add_years(today, -1) + D.timedelta(days=1)
    cnt: C.Counter = C.Counter()
    for r in d.jobs_paris:
        if r["type"] == "depannage" and r["statut"] == "terminee":
            when = day(r["debut_intervention"])
            if when and start <= when <= today:
                cnt[r["client_ref"]] += 1
    for r in d.jobs_lyon:
        if r["Type"] == "DEP" and r["Etat"] == "TERMINEE":
            when = day(r["Date interv"])
            if when and start <= when <= today:
                cnt[r["Code client"]] += 1
    return cnt


def send_date(a: Action) -> D.date:
    """Send date of the offer: D−60 before expiry."""
    return a.due_date - D.timedelta(days=SEND_BEFORE_DAYS)


def renewal_actions(d: BrevaneData, today: D.date, within_days: int = 90) -> list[Action]:
    """Active contracts renewing on request that expire within `within_days` days."""
    breakdowns: C.Counter | None = None
    out: list[Action] = []
    for c in d.contracts:
        if c["statut"] != "actif" or c["reconduction"] != "expresse":
            continue
        due_date = next_renewal(c, today)
        if (due_date - today).days > within_days:
            continue
        client = get_client(d, c["client_ref"])
        if client is None:
            continue
        if breakdowns is None:
            breakdowns = _breakdowns_12_months(d, today)
        n = breakdowns[c["client_ref"]]
        upgrade = c["formule"] == "Essentiel" and n >= UPGRADE_MIN_BREAKDOWNS

        send_by = due_date - D.timedelta(days=SEND_BEFORE_DAYS)
        reason = f"send before {send_by:%b %-d, %Y}"
        if send_by < today:
            reason += " (date passed: send today)"
        reason += f" · expires on {due_date:%b %-d, %Y}"
        if upgrade:
            reason += (f" · recommended plan: Confort ({n} breakdown calls in 12 months: "
                       "labour billed under Essentiel, included under Confort)")
        else:
            reason += f" · {c['formule']} plan renewed ({n} breakdown call{'s' if n != 1 else ''} in 12 months)"

        title = f"Renew contract {c['contrat_id']} ({c['formule']}"
        title += " → Confort recommended)" if upgrade else ")"
        out.append(Action(
            id=f"renewal-{c['contrat_id']}",
            queue="renewals",
            client=client,
            title=title,
            amount_eur=float(c["prix_annuel_ht"]),
            due_date=due_date,
            sources={"contract": c["contrat_id"], "plan": c["formule"],
                     **({"recommended_plan": "Confort"} if upgrade else {})},
            reason=reason,
        ))
    out.sort(key=lambda a: (a.due_date, a.sources["contract"]))
    return out
