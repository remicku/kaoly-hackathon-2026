"""Invoices to issue: billable visits without an invoice, before the 6-week limit.

Algorithm taken as is from `billing()` in research/audit_brevane.py:
- Paris (Sage): a visit is invoiced if its `intervention_id` appears on an invoice.
  Only difference with the audit: rows duplicated identically in the export count once.
- Lyon (EBP): a job sheet is invoiced if it is quoted in "Réf. bon", or if it can be matched
  to a service invoice without a job sheet reference (same customer, invoice 0 to 90 days after the
  visit, exact amount first, then the shortest delay).
"""
import collections as C
import datetime as D

from backend.engine.data import (BrevaneData, day, expected_paris, expected_lyon, paris_plan,
                                 labor, lyon_plan, minutes, num, parts_value)
from backend.engine.identity import get_client
from backend.models import Action, ClientRef

BILLING_DEADLINE = D.timedelta(days=42)   # the 6-week limit

_KIND = {"DEP": "depannage", "RETOUR": "revisite", "CTRL": "controle_etancheite", "ABSENT": "absent"}
_TITLE = {"depannage": "breakdown call", "revisite": "return visit",
          "controle_etancheite": "leak check", "absent": "call-out (customer absent)"}

# (hourly rate, call-out, leak check flat fee, customer-absent flat fee) per site
_RATES = {"Paris": (92, 79, 145, 79), "Lyon": (86, 69, 135, 69)}


def _eur(x: float) -> str:
    return f"€{x:,.2f}"


def _reason(site: str, kind: str, plan: str | None, mins: int, parts: float, amount: float) -> str:
    """Explains the expected amount by the plan applied (same rules as expected_paris/lyon)."""
    rate, travel, ctrl, absent = _RATES[site]
    k = _KIND.get(kind, kind)
    main = f"labour {_eur(labor(mins, rate))} ({mins} min on site, per half hour started, 1 h minimum)"
    parts_note = f" + parts {_eur(parts)}" if parts else ""
    if k == "controle_etancheite":
        detail = f"leak check flat fee {_eur(ctrl)}"
    elif k == "absent":
        detail = f"call-out fee, customer absent {_eur(absent)}"
    elif plan is None:
        detail = (f"call-out {_eur(travel)} + " if k == "depannage" else "") + main + parts_note
    elif plan == "Essentiel" and k == "depannage":
        detail = f"call-out included, {main}{parts_note}"
    else:
        detail = f"parts only ({_eur(parts)})"
    prefix = f"{plan} plan" if plan else "No contract (no valid contract on the visit date)"
    return f"{prefix}: {detail}. Expected amount {_eur(amount)} excl. VAT."


def billing_actions(d: BrevaneData, today: D.date) -> list[Action]:
    """Billable visits without an invoice and less than 42 days old, most urgent first."""
    cut = today - BILLING_DEADLINE
    out: list[Action] = []

    # --- Paris (Sage, by intervention_id). The export has rows duplicated identically:
    # a visit gives one invoice, so a single action.
    seen: set[str] = set()
    for r in d.jobs_paris:
        kind = r["type"] if r["statut"] == "terminee" else (
            "absent" if r["statut"] == "client_absent" and r["type"] == "depannage" else None)
        if kind not in ("depannage", "revisite", "controle_etancheite", "absent"):
            continue
        when = day(r["debut_intervention"])
        iid = r["intervention_id"]
        if when is None or iid in seen or iid in d.paris_invoice_by_job or not (cut < when <= today):
            continue
        seen.add(iid)
        f = paris_plan(d, r, when)
        mins = int(r["duree_sur_site_min"] or 0)
        parts = parts_value(d, iid)
        exp = expected_paris(kind, f, mins, parts)
        if exp <= 0.5:
            continue
        client = get_client(d, r["client_ref"])
        if client is None:
            continue
        out.append(_action(iid, "Paris", client, kind, when, f, mins, parts, exp))

    # --- Lyon (EBP, by job sheet number, after matching invoices without a job sheet reference)
    need = []
    for r in d.jobs_lyon:
        when = day(r["Date interv"])
        b = r["N° bon"]
        m = minutes(r["Durée"]) or 0
        kind = None
        if r["Etat"] == "TERMINEE" and r["Type"] in ("DEP", "RETOUR"):
            kind = r["Type"]
        elif r["Etat"] == "TERMINEE" and r["Type"] == "CTRL FLUIDE":
            kind = "CTRL"
        elif r["Etat"] == "CLIENT ABSENT" and r["Type"] == "DEP":
            kind = "ABSENT"
        if not kind or when is None:
            continue
        f, _src = lyon_plan(d, r, when)
        parts = parts_value(d, b)
        exp = expected_lyon(kind, f, m, parts)
        if exp > 0.5:
            need.append((b, r["Code client"], when, exp, kind, f, m, parts))
    missing = [x for x in need if x[0] not in d.lyon_invoice_by_job_sheet]
    unlinked = C.defaultdict(list)
    for i in d.invoices_lyon:
        if i["Nature"] == "INTERVENTION" and not i["Réf. bon"]:
            unlinked[i["Code client"]].append((day(i["Date"]), num(i["Total HT"])))
    by_client = C.defaultdict(list)
    for x in missing:
        by_client[x[1]].append(x)
    matched: set[str] = set()
    for client_id, invs in unlinked.items():
        for inv_d, inv_amt in sorted(invs):
            best = None
            for x in by_client.get(client_id, []):
                if x[0] in matched:
                    continue
                lag = (inv_d - x[2]).days
                if 0 <= lag <= 90:
                    score = (0 if abs(x[3] - inv_amt) < 1 else 1, lag)
                    if best is None or score < best[0]:
                        best = (score, x)
            if best:
                matched.add(best[1][0])
    for b, cid, when, exp, kind, f, m, parts in missing:
        if b in matched or not (cut < when <= today):
            continue
        client = get_client(d, cid)
        if client is None:
            continue
        out.append(_action(b, "Lyon", client, kind, when, f, m, parts, exp))

    out.sort(key=lambda a: (a.due_date, a.id))
    return out


def _action(ref: str, site: str, client: ClientRef, kind: str, when: D.date, plan: str | None,
            mins: int, parts: float, amount: float) -> Action:
    evidence = ("No Sage invoice for this visit." if site == "Paris" else
              "No EBP invoice linked to this job sheet, nor matchable by customer and date.")
    return Action(
        id=f"invoice-{ref}",
        queue="invoices",
        client=client,
        title=f"Invoice the {_TITLE[_KIND.get(kind, kind)]} of {when:%b %-d, %Y} ({ref})",
        amount_eur=round(amount, 2),
        due_date=when + BILLING_DEADLINE,
        sources={"intervention": ref},
        reason=f"{_reason(site, kind, plan, mins, parts, amount)} {evidence}",
    )
