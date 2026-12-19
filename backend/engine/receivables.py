"""Receivables: open invoices (Sage Paris + EBP Lyon), DSO and the collection queue.

Logic taken from `receivables()` in research/audit_brevane.py. The 2026-12-01 export is the
reference snapshot: an invoice is open if it has no payment date in the export.
"""
import datetime as D
from typing import Literal

from backend.engine.data import BrevaneData, add_years, day, num
from backend.engine.identity import get_client
from backend.models import Action

try:
    from backend.engine.followups import is_reminder_blocked
except ImportError:  # followups not merged yet: no reminder blocked
    def is_reminder_blocked(*_) -> bool:
        return False


Step = Literal["courteous", "reminder", "call", "formal_notice"]

STEP_LABELS: dict[str, str] = {
    "courteous": "courteous e-mail",
    "reminder": "reminder",
    "call": "phone call",
    "formal_notice": "formal notice",
}


def reminder_step(days_late: int) -> Step:
    """Reminder stage: D+1 courteous e-mail, D+15 reminder, D+30 phone call, D+45 formal notice."""
    if days_late < 1:
        raise ValueError(f"invoice not overdue ({days_late} days late)")
    if days_late < 15:
        return "courteous"
    if days_late < 30:
        return "reminder"
    if days_late < 45:
        return "call"
    return "formal_notice"


# ---------------------------------------------------------------- invoices
def _paris_client_resolver(d: BrevaneData):
    """Sage: ~3% of invoices have no `client_ref`, only `client_libelle`.
    The customer is found through the contract, then the visit, then the company name."""
    by_intervention = {r["intervention_id"]: r["client_ref"] for r in d.jobs_paris}
    by_name: dict[str, list[str]] = {}
    for r in d.clients_paris:
        by_name.setdefault(r["raison_sociale"], []).append(r["id_client"])

    def resolve(r: dict) -> str:
        if r["client_ref"]:
            return r["client_ref"]
        c = d.contracts_by_id.get(r["contrat_id"]) if r["contrat_id"] else None
        if c:
            return c["client_ref"]
        if r["intervention_id"] in by_intervention:
            return by_intervention[r["intervention_id"]]
        return sorted(by_name.get(r["client_libelle"], [""]))[0]

    return resolve


def _all_invoices(d: BrevaneData) -> list[dict]:
    """Every invoice (paid or not), normalised; computed once per dataset."""
    cached = d.__dict__.get("_all_invoices")
    if cached is not None:
        return cached
    resolve = _paris_client_resolver(d)
    rows: list[dict] = []
    for r in d.invoices_paris:
        rows.append({
            "number": r["numero"], "site": "Paris", "client_id": resolve(r),
            "date": day(r["date_facture"]), "due_date": day(r["date_echeance"]),
            "incl_vat": float(r["montant_ttc"]), "reminders": int(r["nb_relances"] or 0),
            "nature": r["nature"], "paid_on": day(r["date_reglement"])})
    for r in d.invoices_lyon:
        rows.append({
            "number": r["N° pièce"], "site": "Lyon", "client_id": r["Code client"],
            "date": day(r["Date"]), "due_date": day(r["Echéance"]),
            "incl_vat": num(r["Total TTC"]) or 0.0, "reminders": int(r["Relances"] or 0),
            "nature": r["Nature"].lower(), "paid_on": day(r["Réglée le"])})
    for x in rows:
        ref = get_client(d, x["client_id"])
        x["chain"] = ref.chain if ref else None   # enseigne_groupe (Sellsy); none in Lyon
    d.__dict__["_all_invoices"] = rows
    return rows


def open_invoices(d: BrevaneData) -> list[dict]:
    """Unpaid invoices, Paris and Lyon: number, site, client_id, date, due_date, incl_vat,
    reminders, nature, chain (the group's chain or None)."""
    return [{k: v for k, v in x.items() if k != "paid_on"} for x in _all_invoices(d) if x["paid_on"] is None]


def dso(d: BrevaneData, today: D.date) -> float:
    """Days sales outstanding: receivables incl. VAT ÷ last 12 months of revenue incl. VAT × 365."""
    start = add_years(today, -1) + D.timedelta(days=1)
    outstanding = sum(x["incl_vat"] for x in open_invoices(d))
    revenue_12m = sum(x["incl_vat"] for x in _all_invoices(d) if x["date"] and x["date"] >= start)
    return outstanding / revenue_12m * 365 if revenue_12m else 0.0


# ---------------------------------------------------------------- collection queue
def _reason(inv: dict, days_late: int, step: str) -> str:
    parts = ["never reminded" if inv["reminders"] == 0 else
             f"already reminded {inv['reminders']} time{'s' if inv['reminders'] > 1 else ''}"]
    parts.append(f"{days_late} days overdue")
    parts.append(f"stage: {STEP_LABELS[step]}")
    if inv["chain"]:
        parts.append(f"chain {inv['chain']}: go through head office, no threats")
    return " · ".join(parts)


def collection_actions(d: BrevaneData, today: D.date) -> list[Action]:
    """Overdue invoices to chase: never reminded first, then by decreasing amount."""
    out: list[tuple[tuple, Action]] = []
    for inv in open_invoices(d):
        days_late = (today - inv["due_date"]).days
        if days_late < 1 or is_reminder_blocked(inv["number"], today):
            continue
        client = get_client(d, inv["client_id"])
        if client is None:
            continue
        step = reminder_step(days_late)
        action = Action(
            id=f"collection-{inv['number']}",
            queue="collection",
            client=client,
            title=f"Chase invoice {inv['number']} ({STEP_LABELS[step]})",
            amount_eur=round(inv["incl_vat"], 2),
            due_date=inv["due_date"],
            sources={"invoice": inv["number"]},
            reason=_reason(inv, days_late, step),
        )
        out.append(((inv["reminders"] != 0, -inv["incl_vat"], inv["number"]), action))
    out.sort(key=lambda t: t[0])
    return [a for _, a in out]
