"""Full customer file: a customer's whole record on one page, Paris (Sellsy, Sage) and Lyon (EBP) together.

For the advisor calling a customer back (call-back card) or answering themselves: contracts, equipment and
coverage, upcoming and recent visits, open invoices, quotes, leak checks, actions in progress in the cockpit and
calls taken by the AI. Everything comes from the engine; nothing is typed by hand.
"""
import re

from fastapi import APIRouter, HTTPException

from backend import config
from backend.agent import callbacks
from backend.api import cockpit
from backend.engine.data import contract_end, day, get_data, num
from backend.engine.identity import client_city, find_by_phone, get_client, primary_account, search_clients
from backend.engine.service import account_status, equipments, intervention_status, leak_check_status

router = APIRouter()


def _summary(d, c) -> dict:
    return {**c.model_dump(), "city": client_city(d, c.id)}


@router.get("/api/clients/search")
def search(q: str, limit: int = 8) -> list[dict]:
    """Search by phone (any format), name, chain, city, postcode or SIRET."""
    d = get_data()
    q = (q or "").strip()
    if len(q) < 2:
        return []
    limit = max(1, min(limit, 20))
    found = []
    if len(re.sub(r"\D", "", q)) >= 9:
        found += find_by_phone(d, q)
    found += search_clients(d, q, limit=limit)
    seen, out = set(), []
    for c in found:
        if c.id not in seen:
            seen.add(c.id)
            out.append(_summary(d, c))
    return out[:limit]


def _contracts(d, client_id: str) -> list[dict]:
    out = []
    for c in d.contracts_by_client.get(client_id, []):
        end = contract_end(c)
        out.append({"contract_id": c["contrat_id"], "plan": c["formule"], "status": c["statut"],
                    "renewal": c["reconduction"], "start_date": day(c["date_debut"]),
                    "end_date": end, "annual_price_excl_vat": num(c["prix_annuel_ht"]),
                    "equipment_count": int(c["nb_equipements"] or 0)})
    return sorted(out, key=lambda x: x["end_date"] or config.TODAY, reverse=True)


def _history(d, client_id: str, limit: int = 6) -> list[dict]:
    """Latest completed visits (Sage for Paris, EBP for Lyon)."""
    rows = []
    for r in d.jobs_paris:
        if r["client_ref"] == client_id:
            when = day(r["debut_intervention"]) or day(r["date_demande"])
            rows.append({"reference": r["intervention_id"], "date": when, "type": r["type"],
                         "status": r["statut"], "equipment_id": r["equipement_id"] or None,
                         "result": r["resultat"] or None, "report": r["compte_rendu"] or None})
    for r in d.jobs_lyon:
        if r["Code client"] == client_id:
            when = day(r["Date interv"]) or day(r["Date demande"])
            rows.append({"reference": r["N° bon"], "date": when, "type": r["Type"], "status": r["Etat"],
                         "equipment_id": r["Matériel"] or None, "result": r["Résultat"] or None,
                         "report": r["Observations"] or None})
    rows = [x for x in rows if x["date"] and x["date"] <= config.TODAY]
    return sorted(rows, key=lambda x: x["date"], reverse=True)[:limit]


@router.get("/api/clients/{client_id}")
def sheet(client_id: str) -> dict:
    d = get_data()
    c = primary_account(d, client_id) if get_client(d, client_id) else None
    if c is None:
        raise HTTPException(404, "Customer not found.")
    if c.id != client_id:  # show the requested file, pointing to the main account
        c = get_client(d, client_id).model_copy(update={"other_accounts": [c.id, *[x for x in c.other_accounts
                                                                                   if x != client_id]]})
    today = config.TODAY
    actions = [{"id": a.id, "queue": a.queue, "title": a.title, "amount_eur": a.amount_eur,
                "due_date": a.due_date, "reason": a.reason}
               for q in cockpit.QUEUE_NAMES for a in cockpit._queue(q)
               if a.client.id == client_id and a.status == "todo"]
    calls = [r for r in callbacks.CALLBACKS.values() if r.client and r.client.id == client_id]
    return {
        "client": _summary(d, c),
        "contracts": _contracts(d, client_id),
        "equipment": equipments(d, client_id),
        "upcoming_visits": intervention_status(d, client_id, today),
        "recent_visits": _history(d, client_id),
        "account": account_status(d, client_id, today),
        "leak_checks": leak_check_status(d, client_id, today),
        "open_actions": actions,
        "callbacks": sorted(calls, key=lambda r: r.started_at, reverse=True),
    }
