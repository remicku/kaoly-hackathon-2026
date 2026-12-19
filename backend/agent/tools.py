"""Customer agent tools. Each tool is a plain async function (testable directly) that returns JSON;
the rules engine computes everything, the model only reads."""
import contextvars
import itertools
import json
from datetime import date, datetime

from anthropic import beta_async_tool

from backend import config
from backend.engine.data import get_data
from backend.engine.identity import client_city, find_by_phone, get_client, primary_account, search_clients
from backend.engine.followups import PRIORITY_QUOTES, dispute_invoice, pause_invoice, prioritize_quote
from backend.engine.service import (
    account_status,
    coverage,
    create_request,
    equipments,
    find_invoice,
    intervention_status,
    invoice_diagnostic,
    leak_check_status,
)

TICKETS: dict[str, dict] = {}
_TICKET_SEQ = itertools.count(1)

# Channel of the current request (on the phone, the agent prepares without sending anything).
CHANNEL: contextvars.ContextVar[str] = contextvars.ContextVar("agent_channel", default="web")

# Tool calls of the current request: [(name, json_output)].
TRACE: contextvars.ContextVar[list[tuple[str, str]] | None] = contextvars.ContextVar("agent_trace", default=None)


def _today() -> date:
    return config.TODAY


def _json(obj) -> str:
    def default(o):
        if isinstance(o, (date, datetime)):
            return o.isoformat()
        if hasattr(o, "model_dump"):
            return o.model_dump(mode="json")
        raise TypeError(type(o).__name__)

    return json.dumps(obj, ensure_ascii=False, default=default)


def _out(name: str, obj) -> str:
    s = _json(obj)
    trace = TRACE.get()
    if trace is not None:
        trace.append((name, s))
    return s


def _unknown_client(name: str, client_id: str) -> str:
    return _out(name, {"error": f"unknown customer {client_id!r}: call identify_customer first"})


def _summary(d, ref) -> dict:
    return {"id": ref.id, "name": ref.name, "site": ref.site, "city": client_city(d, ref.id),
            "chain": ref.chain, "other_accounts": ref.other_accounts}


async def identify_customer(phone: str = "", query: str = "") -> str:
    """Identifies the calling customer from their phone number and/or a search
    (business name, chain, city, postcode or SIRET). Call it before any other tool.
    If `question` is filled in (no customer or several possible ones), ask the customer that question
    instead of choosing yourself.

    Args:
        phone: The caller's number, in any format (06 12 34 56 78, +33 6...).
        query: Name, chain, city, postcode or SIRET given by the customer.
    """
    d = get_data()
    found = find_by_phone(d, phone) if phone.strip() else []
    if not found and query.strip():
        found = search_clients(d, query, limit=5)
    clients, seen = [], set()
    for ref in found:
        main = primary_account(d, ref.id) or ref
        if main.id not in seen:
            seen.add(main.id)
            clients.append(_summary(d, main))
    if len(clients) == 1:
        question = None
    elif not clients:
        question = "I can't find your account. Could you give me the name of your business and its town?"
    else:
        names = "; ".join(f"{c['name']} ({c['city'] or c['site']})" for c in clients)
        question = f"Several businesses match: {names}. Which one is it about?"
    return _out("identify_customer", {"found": len(clients) == 1, "clients": clients, "question": question})


async def get_visit_status(client_id: str) -> str:
    """The customer's planned visits from today on: date, time slot, status, technician, expected part.
    Answers "when is the technician coming?". If the list is empty, say no visit is planned and offer to
    create one; never invent a time slot.

    Args:
        client_id: Customer id returned by identify_customer.
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("get_visit_status", client_id)
    items = intervention_status(d, client_id, _today())
    msg = (f"{len(items)} planned visit(s)" if items
           else "no visit planned for this customer; offer to create a service request")
    return _out("get_visit_status", {"today": _today(), "visits": items, "message": msg})


async def get_contract_coverage(client_id: str, equipment_id: str = "") -> str:
    """Contract covering a piece of equipment (plan, guaranteed response time, what is included). A contract only
    covers the equipment attached to it in the fleet file: identify the equipment as soon as possible.

    Args:
        client_id: Customer id.
        equipment_id: Equipment id (EQ-...), empty if unknown.
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("get_contract_coverage", client_id)
    return _out("get_contract_coverage", coverage(d, client_id, equipment_id or None, _today()))


async def list_equipment(client_id: str) -> str:
    """The customer's equipment (fleet): id, type, brand, model, attached contract.

    Args:
        client_id: Customer id.
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("list_equipment", client_id)
    return _out("list_equipment", {"equipment": equipments(d, client_id)})


async def get_account_status(client_id: str) -> str:
    """The customer's unpaid invoices (amount incl. VAT, due date, days late, reminders) and quotes.

    Args:
        client_id: Customer id.
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("get_account_status", client_id)
    return _out("get_account_status", account_status(d, client_id, _today()))


async def create_service_request(client_id: str, equipment_id: str, symptom: str, urgent: bool) -> str:
    """Creates a service request (new breakdown): priority, deadline guaranteed by the contract and price
    quoted to the customer.

    Args:
        client_id: Customer id.
        equipment_id: Broken equipment (EQ-...), empty if the customer doesn't know.
        symptom: Description of the breakdown in the customer's words.
        urgent: True if the breakdown stops the business (no more cold, goods at risk).
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("create_service_request", client_id)
    return _out("create_service_request", create_request(d, client_id, equipment_id, symptom, urgent, _today()))


async def get_leak_check_status(client_id: str) -> str:
    """Regulatory leak checks of the customer's equipment (tonnes of CO2 equivalent, interval, last check,
    status, price of a check without contract). For requests about refrigerant leak check certificates.

    Args:
        client_id: Customer id.
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("get_leak_check_status", client_id)
    return _out("get_leak_check_status", {"equipment": leak_check_status(d, client_id, _today())})


async def open_ticket(service: str, summary: str, sources: str) -> str:
    """Passes the request on to a human advisor (escalation) with a summary already written. Use it for an
    urgent P1 breakdown, a dispute, a request for a payment plan or a goodwill gesture, an unhappy customer,
    or when the tools cannot answer.

    Args:
        service: Team to pass it to: "after_sales", "accounting", "collection", "sales" or "contracts".
        summary: Summary of the request and of what has already been checked.
        sources: Useful ids separated by commas (customer, invoice, contract, equipment).
    """
    ticket = _open_ticket_sync(service, summary, sources)
    return _out("open_ticket", {"ticket": ticket, "service": service,
                                "message": f"request passed on to the {service} team"})


# ---------------------------------------------------------------- quotes and invoices
def _owns(d, client_id: str, other_id: str) -> bool:
    if client_id == other_id:
        return True
    a, b = primary_account(d, client_id), primary_account(d, other_id)
    return bool(a and b and a.id == b.id)


def _open_ticket_sync(service: str, summary: str, sources: str) -> str:
    ticket = f"TCK-{next(_TICKET_SEQ):04d}"
    TICKETS[ticket] = {"ticket": ticket, "service": service, "summary": summary, "sources": sources,
                       "created_at": datetime.now().isoformat(timespec="seconds")}
    return ticket


def _not_available(name: str, what: str) -> str:
    return _out(name, {"error": f"{what} not available yet: pass the request on with open_ticket"})


async def search_parts(query: str, equipment_id: str = "") -> str:
    """Searches the parts catalogue (reference, label, selling price excl. VAT) to prepare a repair quote.
    If the equipment is known, parts of its brand come first.

    Args:
        query: The part in the customer's words (e.g. "compressor", "control board").
        equipment_id: Equipment concerned (EQ-...), empty if unknown.
    """
    from backend.engine.identity import _fold

    d = get_data()
    brand = d.eq.get(equipment_id, {}).get("marque", "")
    tokens = [t for t in _fold(query).split() if len(t) > 2]
    hits = []
    for ref, row in d.cat.items():
        folded_label = _fold(row["libelle"])
        score = sum(t in folded_label for t in tokens)
        if score:
            hits.append((-score, row["marque"] != brand, float(row["prix_vente_ht"]), ref))
    hits.sort()
    parts = [{"ref": ref, "label": d.cat[ref]["libelle"], "brand": d.cat[ref]["marque"],
              "price_excl_vat": float(d.cat[ref]["prix_vente_ht"])} for *_, ref in hits[:8]]
    return _out("search_parts", {"equipment_brand": brand or None, "parts": parts})


async def create_quote(client_id: str, type: str, equipment_id: str = "", parts: str = "", hours: float = 1.0,
                       plan: str = "Confort") -> str:
    """Creates a quote priced by the rules engine. It is never sent directly: the sales admin team checks it,
    approves it and sends it by e-mail (tell the customer). Give the customer the total returned.

    Args:
        client_id: Customer id.
        type: "repair", "contract" (maintenance contract) or "replacement" (new equipment).
        equipment_id: Equipment concerned (EQ-...), empty for a contract.
        parts: Catalogue references separated by commas (found with search_parts), repair only.
        hours: Estimated labour in hours (repair).
        plan: For a contract: "Essentiel", "Confort" or "Premium".
    """
    d = get_data()
    ref = get_client(d, client_id)
    if not ref:
        return _unknown_client("create_quote", client_id)
    if type not in ("repair", "contract", "replacement"):
        return _out("create_quote", {"error": "expected type: repair, contract or replacement"})
    try:
        from backend.engine.quotes import price_quote, save_quote
    except ImportError:
        return _not_available("create_quote", "quote pricing")
    refs = [p.strip().upper() for p in parts.split(",") if p.strip()]
    unknown = [p for p in refs if p not in d.cat]
    if unknown:
        return _out("create_quote", {"error": f"unknown references: {', '.join(unknown)} (use search_parts)"})
    try:
        q = price_quote(d, client_id, type, _today(), equipment_id, refs, hours, plan)
    except ValueError as e:  # unknown plan, replacement without a comparable quote…: the model must say so
        return _out("create_quote", {"error": str(e)})
    # A quote from the AI never goes out on its own: it waits for a person to approve it in the cockpit, who sends it.
    q.status = "pending_approval"
    save_quote(q)
    message = ("quote prepared for the advisor, who will approve and send it after calling back"
               if CHANNEL.get() == "phone" else
               "quote prepared: the sales admin team checks it and sends it by e-mail today")
    return _out("create_quote", {"quote": q, "link": f"/quote/{q.id}", "sent": None, "message": message})


async def get_quote_status(client_id: str, quote_id: str = "") -> str:
    """Where the customer's quotes stand (status, request date, send date, amount excl. VAT).
    Statuses from the quotes file: a_envoyer (not sent yet), envoye / sans_reponse (sent), accepte, refuse;
    quotes prepared by the AI: pending_approval, sent, accepted.

    Args:
        client_id: Customer id.
        quote_id: The quote number if the customer gives it, otherwise empty.
    """
    d = get_data()
    if not get_client(d, client_id):
        return _unknown_client("get_quote_status", client_id)
    quote_list = account_status(d, client_id, _today())["quotes"]
    try:
        from backend.engine.quotes import QUOTES

        quote_list = [{"quote_id": q.id, "subject": q.type, "amount_excl_vat": q.total_excl_vat, "status": q.status,
                       "requested_on": q.created_at.date().isoformat(), "sent_on": None}
                      for q in QUOTES.values() if q.client.id == client_id] + quote_list
    except ImportError:
        pass
    if quote_id:
        quote_list = [x for x in quote_list if x["quote_id"].upper() == quote_id.strip().upper()]
    for x in quote_list:
        if x["quote_id"] in PRIORITY_QUOTES:
            x["expedite_before"] = PRIORITY_QUOTES[x["quote_id"]]
    return _out("get_quote_status", {"quotes": quote_list[:10]})


async def expedite_quote(quote_id: str, deadline: str) -> str:
    """Moves a quote not sent yet to the top of the sales admin queue, with the customer's deadline.

    Args:
        quote_id: Quote number.
        deadline: Deadline given by the customer, as YYYY-MM-DD (computed from today's date).
    """
    d = get_data()
    wanted = quote_id.strip().upper()
    try:
        deadline_date = date.fromisoformat(deadline.strip())
    except ValueError:
        return _out("expedite_quote", {"error": "deadline expected as YYYY-MM-DD"})
    try:
        from backend.engine.quotes import QUOTES
    except ImportError:
        QUOTES = {}
    # Quote priced by the agent (DQ-…), which get_quote_status also lists: in the sales admin queue while pending.
    agent_quote = next((q for q in QUOTES.values() if q.id.upper() == wanted), None)
    if agent_quote is not None and agent_quote.status != "pending_approval":
        return _out("expedite_quote", {"quote_id": agent_quote.id, "status": agent_quote.status,
                                       "message": "quote already sent to the customer: nothing to expedite"})
    row = next((r for r in d.quote_rows if r["devis_id"].upper() == wanted), None)
    found = agent_quote.id if agent_quote is not None else (row["devis_id"] if row else None)
    if found is None:
        return _out("expedite_quote", {"error": f"quote {quote_id} not found"})
    prioritize_quote(found, deadline_date)
    return _out("expedite_quote", {"quote_id": found, "deadline": deadline_date,
                                   "message": "quote moved to the top of the sales admin queue"})


async def send_invoice_copy(number: str, client_id: str) -> str:
    """Sends the customer a copy of an invoice by e-mail.

    Args:
        number: Invoice number (FA… for Paris, LY-F… for Lyon).
        client_id: Id of the customer asking (returned by identify_customer).
    """
    d = get_data()
    inv = find_invoice(d, number)
    if inv is None or not _owns(d, client_id, inv["client_id"]):
        return _out("send_invoice_copy", {"error": f"invoice {number} not found for this customer"})
    try:
        from backend.outbox import send
    except ImportError:
        return _not_available("send_invoice_copy", "sending invoice copies")
    ref = get_client(d, inv["client_id"])
    body = (f"Hello,\n\nHere is a copy of your invoice {inv['number']} of {inv['date']}: "
            f"€{inv['excl_vat']:,.2f} excl. VAT, €{inv['incl_vat']:,.2f} incl. VAT, due on {inv['due_date']}.\n\n"
            "Brévane Customer Service")
    msg = await send("email", (ref.email if ref else "") or "", f"Copy of invoice {inv['number']}", body)
    return _out("send_invoice_copy", {"number": inv["number"], "incl_vat": inv["incl_vat"], "delivered": msg.delivered,
                                      "demo_recipient": msg.demo_recipient, "error": msg.error})


async def report_payment(client_id: str, number: str) -> str:
    """The customer says they have paid an invoice: reminders are paused for 7 days and collection is told.

    Args:
        client_id: Customer id.
        number: Number of the invoice concerned.
    """
    d = get_data()
    inv = find_invoice(d, number)
    if inv is None or not _owns(d, client_id, inv["client_id"]):
        return _out("report_payment", {"error": f"invoice {number} not found for this customer"})
    if inv["paid_on"]:
        return _out("report_payment", {"number": inv["number"], "message": f"invoice already paid on {inv['paid_on']}"})
    resumes_on = pause_invoice(inv["number"], _today())
    ticket = _open_ticket_sync("collection", f"Payment announced by the customer for {inv['number']} "
                                             f"(€{inv['incl_vat']:,.2f} incl. VAT); reminders paused until {resumes_on}.",
                               f"{client_id},{inv['number']}")
    return _out("report_payment", {"number": inv["number"], "incl_vat": inv["incl_vat"],
                                   "reminders_paused_until": resumes_on, "ticket": ticket,
                                   "message": "reminders paused, collection told"})


async def report_dispute(client_id: str, number: str, reason: str) -> str:
    """The customer disputes an invoice (e.g. "I'm under contract"): checks in the fleet file whether the equipment
    was covered and what the plan includes, freezes reminders and passes a ticket with the diagnosis to
    accounting. Never issues a credit note: tell the customer accounting is checking and will get back to them.

    Args:
        client_id: Customer id.
        number: Number of the disputed invoice.
        reason: Reason for the dispute, in the customer's words.
    """
    d = get_data()
    inv = find_invoice(d, number)
    if inv is None or not _owns(d, client_id, inv["client_id"]):
        return _out("report_dispute", {"error": f"invoice {number} not found for this customer"})
    diag = invoice_diagnostic(d, inv)
    dispute_invoice(inv["number"])
    ticket = _open_ticket_sync("accounting", f"Dispute of {inv['number']}: \"{reason}\". Diagnosis: "
                                             f"{diag['conclusion']} (invoiced €{diag['invoiced_excl_vat']} excl. VAT, "
                                             f"expected €{diag['expected_excl_vat']} excl. VAT).",
                               ",".join(x for x in (client_id, inv["number"], diag["contract_id"], diag["equipment_id"],
                                                    diag["intervention"]) if x))
    return _out("report_dispute", {"number": inv["number"], "diagnosis": diag, "ticket": ticket,
                                   "reminders": "frozen during the check",
                                   "message": "the agent issues no credit note: accounting checks and gets back to "
                                              "the customer"})


TOOL_FUNCS = [identify_customer, get_visit_status, get_contract_coverage, list_equipment, get_account_status,
              create_service_request, get_leak_check_status, open_ticket, search_parts, create_quote, get_quote_status,
              expedite_quote, send_invoice_copy, report_payment, report_dispute]
TOOLS = [beta_async_tool(f) for f in TOOL_FUNCS]
