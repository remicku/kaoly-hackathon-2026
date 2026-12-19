"""Invoice of a visit to issue: the lines that explain the expected amount from billing.py.

Same rules as expected_paris / expected_lyon (2026 rate card, contract conditions): each line says what is
invoiced and what the contract includes. The total always equals the amount of the cockpit "invoices"
action (tested on the whole queue).
"""
import datetime as D

from backend.engine import billing
from backend.engine.data import BrevaneData, day, paris_plan, labor, lyon_plan, minutes
from backend.engine.identity import get_client
from backend.models import ClientRef, QuoteLine
from pydantic import BaseModel

VAT_RATE = 0.20
PAYMENT_TERM_DAYS = 30  # 30-day term, the one on more than 90% of Sage and EBP invoices


class Invoice(BaseModel):
    number: str
    reference: str              # intervention_id (Paris) or job sheet number (Lyon)
    client: ClientRef
    site: str
    nature: str                 # "Breakdown call", "Return visit"…
    visit_date: D.date
    plan: str | None
    lines: list[QuoteLine]
    total_excl_vat: float
    vat: float
    total_incl_vat: float
    invoice_date: D.date
    due_date: D.date


_NATURE = {"depannage": "Breakdown call", "revisite": "Return visit", "controle_etancheite": "Leak check",
           "absent": "Call-out (customer absent)"}


def _line(label: str, qty: float, unit_price: float, source: str, included: bool = False) -> QuoteLine:
    return QuoteLine(label=label, quantity=qty, unit_price_excl_vat=round(unit_price, 2),
                     total_excl_vat=0.0 if included else round(qty * unit_price, 2), source=source)


def _row(d: BrevaneData, ref: str) -> tuple[str, dict] | None:
    for r in d.jobs_paris:
        if r["intervention_id"] == ref:
            return "Paris", r
    for r in d.jobs_lyon:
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


def build_invoice(d: BrevaneData, ref: str, today: D.date) -> Invoice | None:
    """Detailed invoice of a visit (None if the reference is unknown or not billable)."""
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
        plan = paris_plan(d, r, when)
        mins = int(r["duree_sur_site_min"] or 0)
        client = get_client(d, r["client_ref"])
    else:
        plan, _ = lyon_plan(d, r, when)
        mins = minutes(r["Durée"]) or 0
        client = get_client(d, r["Code client"])
    if client is None:
        return None
    rate, travel, ctrl, absent = billing._RATES[site]
    included = f"included in your {plan} contract" if plan else ""
    src = f"rates 2026 {site}"
    lines: list[QuoteLine] = []

    if kind == "controle_etancheite":
        lines.append(_line("Leak check flat fee" + (f" ({included})" if plan else ""), 1, ctrl, src,
                             included=bool(plan)))
    elif kind == "absent":
        lines.append(_line("Call-out, customer absent" + (f" ({included})" if plan else ""), 1, absent, src,
                             included=bool(plan)))
    else:
        if kind == "depannage":
            travel_included = plan is not None
            lines.append(_line("Call-out" + (f" ({included})" if travel_included else ""), 1, travel, src,
                                 included=travel_included))
        labour_cost = labor(mins, rate)
        hours = round(labour_cost / rate, 2) if rate else 0
        labour_included = plan in ("Confort", "Premium") or (plan == "Essentiel" and kind == "revisite")
        lines.append(_line(f"Labour: {mins} min on site, billed per half hour started, 1 h minimum"
                             + (f" ({included})" if labour_included else ""), hours, rate, src, included=labour_included))
        parts_included = plan == "Premium"
        for p in d.parts_by_job.get(ref, []):
            cat = d.cat.get(p["ref_piece"])
            if not cat:
                continue
            q = float(p["quantite"] or 1)
            lines.append(_line(f"{cat['libelle']} (ref. {cat['ref']})" + (f" ({included})" if parts_included else ""),
                                 q, float(cat["prix_vente_ht"]), f"catalogue:{cat['ref']}", included=parts_included))

    total = round(sum(l.total_excl_vat for l in lines), 2)
    vat = round(total * VAT_RATE, 2)
    return Invoice(number=f"F-{ref}", reference=ref, client=client, site=site, nature=_NATURE[kind],
                   visit_date=when, plan=plan, lines=lines, total_excl_vat=total, vat=vat,
                   total_incl_vat=round(total + vat, 2), invoice_date=today,
                   due_date=today + D.timedelta(days=PAYMENT_TERM_DAYS))
