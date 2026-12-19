"""Morning cockpit: action queues computed by the engine, draft written by the AI, sending approved by a person.

- Invoices, collection, renewals and follow-ups are computed once (on the first call or at startup);
  the quotes queue is read again on every call (the agent keeps creating quotes to approve).
- An invoice whose payment was announced or that is disputed (followups, through the agent) leaves the queue.
- A draft only contains the action's amounts: the agent's amount guard checks it.
- Quote priced by the AI: never sent without the name of the person approving it (409 otherwise); approving
  sends it, with a fixed template and the acceptance link. Formal notices and large quotes in manual mode: same.
- An action is "sent" only if the sending really succeeded (outbox delivered).
- Payment reminders (formal notice included), renewal offers, quote follow-ups and quotes written by the sales
  admin team (devis.csv, to send): sent on their own (backend/api/auto_send.py), absent from the "to do" queue
  while AUTO_SEND is on. The approver's name is required for a manual send only.
"""
import json
import logging
import os
import threading

import anthropic
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend import config, llm, llm_compat, outbox
from backend.agent.agent import unsourced_amounts
from backend.engine import billing, invoices, quotes, receivables, renewals
from backend.engine.data import get_data
from backend.engine.followups import is_reminder_blocked
from backend.models import Action, OutboxMessage

log = logging.getLogger(__name__)
router = APIRouter()

QUEUE_NAMES = ("invoices", "collection", "renewals", "quotes", "followups")
PREFIX = {"invoice": "invoices", "collection": "collection", "renewal": "renewals", "quote": "quotes",
          "followup": "followups"}
AUTO_QUEUES = ("quotes", "collection", "renewals", "followups")  # queues whose messages go out on their own
FIXED_RECOVERY_FEE_EUR = 40  # art. D441-5 of the French Commercial Code, quoted at the formal notice stage only

_LOCK = threading.Lock()
_STATIC: dict[str, list[Action]] | None = None
_STATE: dict[str, dict] = {}  # action id -> updated fields (status, message)


def warm() -> None:
    """Computes the fixed queues (called at app startup)."""
    _static()


def _static() -> dict[str, list[Action]]:
    global _STATIC
    with _LOCK:
        if _STATIC is None:
            d, today = get_data(), config.TODAY
            _STATIC = {"invoices": billing.billing_actions(d, today),
                       "collection": receivables.collection_actions(d, today),
                       "renewals": renewals.renewal_actions(d, today),
                       "followups": quotes.followup_actions(d, today)}
    return _STATIC


def _queue(queue: str) -> list[Action]:
    acts = quotes.quote_actions(get_data(), config.TODAY) if queue == "quotes" else _static()[queue]
    if queue == "collection":
        acts = [a for a in acts if not is_reminder_blocked(a.sources["invoice"], config.TODAY)]
    return [a.model_copy(update=_STATE[a.id]) if a.id in _STATE else a for a in acts]


def _find(action_id: str) -> Action:
    queue = PREFIX.get(action_id.split("-", 1)[0])
    a = next((x for x in _queue(queue) if x.id == action_id), None) if queue else None
    if a is None:
        raise HTTPException(404, "Action not found (already handled or removed from the queue).")
    return a


def _days_late(a: Action) -> int:
    return (config.TODAY - a.due_date).days if a.due_date else 0


def _step(a: Action) -> str | None:
    if a.queue != "collection" or _days_late(a) < 1:
        return None
    return receivables.reminder_step(_days_late(a))


def approval_required(a: Action) -> str | None:
    """Why this action does not go out without an approver's name (None if it can go)."""
    if _step(a) == "formal_notice":
        return "formal notice"
    if a.queue == "quotes":
        if _ai_quote(a):
            return "quote prepared by the AI"
        if a.amount_eur > config.QUOTE_AUTO_SEND_MAX_HT:
            return f"quote above €{config.QUOTE_AUTO_SEND_MAX_HT:,.0f} excl. VAT"
    return None


def _ai_quote(a: Action):
    """The AI-priced quote behind an action of the quotes queue (None for a quote written by the sales admin team)."""
    return quotes.get_quote(a.sources.get("quote", "")) if a.queue == "quotes" else None


def auto_send_enabled() -> bool:
    return os.environ.get("AUTO_SEND", "1").strip().lower() not in ("0", "no", "false", "off")


def is_auto_queue(queue: str) -> bool:
    return auto_send_enabled() and queue in AUTO_QUEUES


def sends_automatically(a: Action) -> bool:
    """Message sent without a person: payment reminder (every stage), renewal, quote follow-up, quote written by
    the sales admin team. A quote priced by the AI always waits for a person."""
    return is_auto_queue(a.queue) and _ai_quote(a) is None


# ------------------------------------------------------------------ reading

@router.get("/api/actions", response_model=list[Action])
def list_actions(queue: str, limit: int = 50, status: str = "todo") -> list[Action]:
    """One queue, in the engine's order. status=todo (default), sent, ignored, or all.
    status=all on an automatic queue: messages that went out first, then upcoming ones, then excluded ones."""
    if queue not in QUEUE_NAMES:
        raise HTTPException(400, f"Unknown queue: {queue}. Queues: {', '.join(QUEUE_NAMES)}.")
    acts = _queue(queue)
    if status != "all":
        acts = [a for a in acts if a.status == status]
    elif is_auto_queue(queue):  # to approve by a person, then sent, then going out on their own, then excluded
        rank = {"sent": 1, "ignored": 3}
        acts = sorted(acts, key=lambda a: rank.get(a.status, 2 if sends_automatically(a) else 0))
    if status == "todo":
        acts = [a for a in acts if not sends_automatically(a)]
    return [a.model_copy(update={"auto": sends_automatically(a)}) for a in acts[:max(1, min(limit, 500))]]


@router.get("/api/queues")
def queues() -> list[dict]:
    """Count and sum of each queue (actions to do by a person), and automatic messages waiting to go out."""
    out = []
    for q in QUEUE_NAMES:
        all_todo = [a for a in _queue(q) if a.status == "todo"]
        acts = [a for a in all_todo if not sends_automatically(a)]
        out.append({"queue": q, "count": len(acts), "amount_eur": round(sum(a.amount_eur for a in acts), 2),
                    "approval": sum(1 for a in acts if approval_required(a)), "auto": len(all_todo) - len(acts),
                    "automatic": is_auto_queue(q), "total": len(_queue(q))})
    return out


@router.get("/api/actions/{action_id}/rules")
def action_rules(action_id: str) -> dict:
    """What the interface must know before sending: reminder stage, human approval required."""
    from backend.api import auto_send  # late import: auto_send imports this module

    a = _find(action_id)
    return {"step": _step(a), "days_late": _days_late(a) if a.queue == "collection" else None,
            "approval_required": None if sends_automatically(a) else approval_required(a),
            "intended_recipient": a.client.email, "automatic": sends_automatically(a), "auto": auto_send.preview(a),
            "template": ai_quote_template(a)}


def ai_quote_template(a: Action) -> str | None:
    """Fixed e-mail of an AI-priced quote, ready to approve (the acceptance link is added when sending)."""
    q = _ai_quote(a)
    if q is None or a.status != "todo":
        return None
    return (f"Subject: Your Brévane quote {q.id}\n\nHello,\n\nAs discussed, here is your quote {q.id}: "
            f"{_eur(q.total_excl_vat)} excl. VAT, {_eur(q.total_incl_vat)} incl. VAT."
            + (" Equipment replacement prices are an estimate, confirmed after a site visit." if q.estimation else "")
            + "\n\nYou can review and accept it in one click with the link below. For any question, just reply "
            "to this e-mail.\n\nKind regards,\nSales administration, Brévane")


# ------------------------------------------------------------------ draft

_TONE = {
    "collection": (
        "Payment reminder. Tone by stage: \"courteous\" = simple friendly reminder; \"reminder\" = firm and "
        "polite; \"call\" = offer a phone conversation to settle the matter; \"formal notice\" = formal, "
        "asks for payment within 8 days and recalls the fixed recovery fee of €40 and the late-payment penalties "
        "under article L441-10 of the French Commercial Code. Mention the fee and article L441-10 ONLY AT THE "
        "formal notice stage. If the customer belongs to a chain, stay cordial, no threats, and offer to go "
        "through head office."),
    "renewals": (
        "Maintenance contract renewal offer before it expires: thank the customer, recall the plan and the annual "
        "price, the expiry date, and the recommended plan if it differs."),
    "followups": (
        "Friendly follow-up on a quote sent and still unanswered: recall what it covers, the amount excl. VAT, the "
        "date it was sent and how long it stays valid; if it has expired, offer an updated quote."),
    "invoices": (
        "Sending a service invoice: recall the date and nature of the visit, the total excl. VAT, the total "
        "incl. VAT and the payment due date from the context, and say the detailed invoice can be viewed through "
        "the link placed below the signature (do not write the link yourself, do not mention any attachment)."),
    "quotes": (
        "Sending a quote: what the quote covers, amount excl. VAT, valid 30 days, and an invitation to accept it "
        "soon so the work can be scheduled."),
}

SYSTEM_PROMPT = (
    "You write a professional e-mail in English for Brévane (refrigeration and professional kitchen maintenance, "
    "Paris and Lyon), on behalf of the sales administration team. Polite, short sentences, no jargon. Use ONLY "
    "the amounts, dates and references from the context, written exactly as given with the euro sign; never "
    "invent an amount, rate, discount or payment term. Never mention a technical identifier or a context field "
    "name. Exact format: a first line \"Subject: …\", a blank line, then the body, signed \"Sales "
    "administration, Brévane\". The \"internal_explanation\" field is there to understand the "
    "situation: do not copy it and never quote an internal statistic (acceptance rate, number of breakdowns, "
    "days waited)."
)


def _eur(x: float) -> str:
    """1176.38 -> '€1,176.38' (English format, copied as is by the model)."""
    return f"€{x:,.2f}"


def _date(d) -> str | None:
    return d.strftime("%B %-d, %Y") if d else None


def _context(a: Action) -> dict:
    ctx = {"today": _date(config.TODAY),
           "client": {"name": a.client.name, "chain": a.client.chain, "site": a.client.site},
           "action": a.title,
           "amount": _eur(a.amount_eur) + (" incl. VAT" if a.queue == "collection" else " excl. VAT"),
           "due_date": _date(a.due_date),
           "references": {k: v for k, v in a.sources.items() if k != "file"},
           "internal_explanation": a.reason}
    if a.queue == "invoices":
        f = invoices.build_invoice(get_data(), a.sources["intervention"], config.TODAY)
        if f:
            ctx.update(invoice={"number": f.number, "total_excl_vat": _eur(f.total_excl_vat) + " excl. VAT",
                                "total_incl_vat": _eur(f.total_incl_vat) + " incl. VAT",
                                "payment_due_date": _date(f.due_date)})
    step = _step(a)
    if step:
        ctx.update(step=receivables.STEP_LABELS.get(step, step), days_late=_days_late(a))
        if step == "formal_notice":
            ctx["fixed_recovery_fee"] = _eur(FIXED_RECOVERY_FEE_EUR)
    return ctx


class Draft(BaseModel):
    subject: str
    body: str


def _split(text: str, a: Action) -> Draft:
    lines = text.strip().splitlines()
    if lines and lines[0].lower().lstrip("*# ").startswith("subject"):
        subject = lines[0].split(":", 1)[-1].strip(" *")
        body = "\n".join(lines[1:]).strip()
    else:
        subject, body = a.title, text.strip()
    return Draft(subject=subject or a.title, body=body)


@router.post("/api/actions/{action_id}/draft", response_model=Action)
async def draft(action_id: str) -> Action:
    a = _find(action_id)
    ctx = _context(a)
    sources = [json.dumps(ctx, ensure_ascii=False)]
    instructions = f"{SYSTEM_PROMPT}\n\n{_TONE[a.queue]}"
    bad: list[str] = []
    for attempt in range(2):
        try:
            text = await llm.draft_text(instructions + ("\n\nWARNING: your previous draft quoted amounts "
                                                  f"missing from the context ({', '.join(bad)}). Start again without them."
                                                  if attempt else ""),
                                      json.dumps(ctx, ensure_ascii=False, indent=1), max_tokens=1200)
        except (anthropic.APIError, TypeError, llm_compat.LLMUnavailable) as e:
            log.warning("cockpit draft: LLM unavailable (%s)", type(e).__name__)
            raise HTTPException(503, "The drafting assistant is briefly unavailable. "
                                     "Try again in a minute, or write the message yourself.")
        if not text.strip():
            continue
        bad = unsourced_amounts(text, sources)
        if not bad:
            b = _split(text, a)
            message = f"Subject: {b.subject}\n\n{b.body}"
            _STATE.setdefault(a.id, {})["message"] = message
            return a.model_copy(update={"message": message})
    raise HTTPException(422, "The proposed draft quoted an amount the engine could not verify"
                             + (f" ({', '.join(bad)})" if bad else "") + ": it was blocked. Prepare it again.")


# ------------------------------------------------------------------ send / ignore

class SendRequest(BaseModel):
    message: str | None = None
    approved_by: str | None = None


@router.post("/api/actions/{action_id}/send", response_model=OutboxMessage)
async def send(action_id: str, request_body: SendRequest | None = None) -> OutboxMessage:
    request_body = request_body or SendRequest()
    a = _find(action_id)
    if a.status == "sent":
        raise HTTPException(409, "This action has already been sent.")
    reason = approval_required(a)
    if reason and not (request_body.approved_by or "").strip():
        raise HTTPException(409, f"Human approval required ({reason}): enter your name to send.")
    text = (request_body.message or a.message or ai_quote_template(a) or "").strip()
    if not text:
        raise HTTPException(400, "Prepare or type the message before sending.")
    b = _split(text, a)
    body = b.body
    q = quotes.get_quote(a.sources.get("quote", "")) if a.queue == "quotes" else None
    if q and config.PUBLIC_URL:
        body += f"\n\nView and accept the quote: {config.PUBLIC_URL}/quote/{q.id}"
    if a.queue == "invoices" and config.PUBLIC_URL:
        body += f"\n\nYour detailed invoice: {config.PUBLIC_URL}/invoice/{a.sources['intervention']}"
    m = await outbox.send("email", a.client.email or "unknown customer address", b.subject, body, action_id=a.id)
    state = _STATE.setdefault(a.id, {})
    state["message"] = text
    if m.delivered:
        state["status"] = "sent"
        if q and q.status != "accepted":
            quotes.save_quote(q.model_copy(update={"status": "sent"}))
    if reason:
        log.info("cockpit: %s %s approved by %s", a.id, reason, request_body.approved_by.strip())
    return m


@router.post("/api/actions/{action_id}/ignore", response_model=Action)
def ignore(action_id: str) -> Action:
    a = _find(action_id)
    _STATE.setdefault(a.id, {})["status"] = "ignored"
    return a.model_copy(update={"status": "ignored"})


@router.post("/api/actions/{action_id}/restore", response_model=Action)
def restore(action_id: str) -> Action:
    a = _find(action_id)
    _STATE.setdefault(a.id, {})["status"] = "todo"
    return a.model_copy(update={"status": "todo"})
