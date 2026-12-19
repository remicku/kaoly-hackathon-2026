"""Automatic messages: nobody has to click.

Four queues go out on their own, in batches, from a fixed template filled with the engine's figures (no generated
free text: nothing to reread, no invented amount possible):
- collection: every stage (courteous e-mail, reminder, call, formal notice). Only the formal notice quotes
  the €40 fixed recovery fee and article L441-10. An invoice that is disputed or whose payment was announced
  leaves the queue (followups): it is not chased.
- renewals: renewal offer at D−60 before expiry (plan, annual price, recommended plan).
- followups: a sent quote still unanswered, followed up at D+7; once expired (30 days), an updated quote is offered.
- quotes: a quote written by the sales admin team (devis.csv, to send), sent at once, valid 30 days. A quote priced
  by the AI is not one of them: it waits for a person's approval in the cockpit (cockpit.sends_automatically).

A message whose send date has not come yet is "scheduled": it goes out in a batch on that date.
Sent in batches (AUTO_SEND_BATCH messages every AUTO_SEND_INTERVAL_MIN minutes), taking turns between the
queues, each in the engine's order, and only while someone has the app open in a browser (an /api request made
by the app's own page in the last 15 minutes): nobody on the app, nothing goes out.
Robots, webhooks and the health check don't count. The outbox's EMAIL_DAILY_CAP bounds the rest.
A failed send stops the batch: the action stays to do and the next batch tries again. The error is shown.
AUTO_SEND=0 turns everything off: the messages go back to the cockpit.
"""
import asyncio
import logging
import os
from datetime import date, datetime, timedelta
from itertools import chain, zip_longest

from fastapi import APIRouter

from backend import config, outbox
from backend.api import cockpit
from backend.engine import renewals
from backend.models import Action

log = logging.getLogger(__name__)
router = APIRouter()

SIGNATURE = "Kind regards,\nSales administration, Brévane"

_LOOP_STATE: dict = {"last_batch": None, "last_error": None}
_ACTIVITY: dict = {"last": None}
IN_USE_WINDOW = timedelta(minutes=15)  # the app counts as open for 15 min after the page's last request


def record_activity() -> None:
    """Called on every /api request made by the app's page (see backend/app.py)."""
    _ACTIVITY["last"] = datetime.now()


def app_in_use(now: datetime | None = None) -> bool:
    d = _ACTIVITY["last"]
    return d is not None and (now or datetime.now()) - d <= IN_USE_WINDOW


def next_batch_at(now: datetime | None = None) -> datetime | None:
    """Time of the next batch: none if sending is off or if nobody has the app open."""
    now = now or datetime.now()
    if not cockpit.auto_send_enabled() or not app_in_use(now):
        return None
    d = _LOOP_STATE["last_batch"]
    return now if d is None else max(now, d + _interval())


def _batch_size() -> int:
    return max(1, int(os.environ.get("AUTO_SEND_BATCH") or 10))


def _interval() -> timedelta:
    return timedelta(minutes=max(1, float(os.environ.get("AUTO_SEND_INTERVAL_MIN") or 30)))


def sends_on(a: Action):
    """Date from which the message can go out."""
    if a.queue == "renewals":
        return renewals.send_date(a)
    if a.queue == "followups":
        return a.due_date
    return config.TODAY


def _upcoming(queue: str) -> list[Action]:
    return [a for a in cockpit._queue(queue) if a.status == "todo" and cockpit.sends_automatically(a)]


def ready_to_send(queue: str | None = None) -> list[Action]:
    """Messages ready to go out (send date reached), taking turns between the automatic queues."""
    queues = [queue] if queue else cockpit.AUTO_QUEUES
    ready = [[a for a in _upcoming(q) if sends_on(a) <= config.TODAY] for q in queues]
    return [a for a in chain.from_iterable(zip_longest(*ready)) if a is not None]


def scheduled(queue: str) -> list[Action]:
    """Messages whose send date has not come yet."""
    return [a for a in _upcoming(queue) if sends_on(a) > config.TODAY]


# Quote subjects of commerce/devis.csv (French values of the dataset) -> words used in the English e-mails.
QUOTE_SUBJECTS = {
    "Remplacement équipement": "equipment replacement",
    "Contrat de maintenance": "maintenance contract",
    "Extension / ajout matériel": "equipment extension",
    "Réparation lourde": "major repair",
    "Installation chambre froide / cuisine complète": "cold room / full kitchen installation",
    "Remplacement vitrine réfrigérée": "refrigerated display case replacement",
    "Remplacement groupe de condensation": "condensing unit replacement",
    "Remplacement chambre froide négative": "freezer room replacement",
    "Remplacement armoire réfrigérée": "refrigerated cabinet replacement",
}


def _renewal_message(a: Action) -> tuple[str, str]:
    contract, plan = a.sources["contract"], a.sources["plan"]
    subject = f"Renewal of your {plan} maintenance contract {contract}"
    body = (f"Your {plan} maintenance contract {contract} expires on {cockpit._date(a.due_date)}. Thank you "
            f"for your trust this past year.\n\nWe would be glad to renew it at the same annual price of "
            f"{cockpit._eur(a.amount_eur)} excl. VAT. Your contract does not renew automatically: simply reply "
            "to this e-mail to confirm the renewal.")
    if recommended := a.sources.get("recommended_plan"):
        body += (f"\n\nGiven the call-outs on your equipment this year, the {recommended} plan, which includes labour "
                 f"on breakdowns, may cost you less overall. Reply if you would like a {recommended} quote.")
    return subject, body


def _quote_message(a: Action) -> tuple[str, str]:
    number = a.sources["quote"]
    what = QUOTE_SUBJECTS.get(a.sources.get("subject", ""), "the work you requested")
    subject = f"Your {what} quote {number}"
    body = (f"Following your request, here is our quote {number} for {what}: {cockpit._eur(a.amount_eur)} excl. "
            f"VAT. It is valid for 30 days, until {cockpit._date(config.TODAY + timedelta(days=30))}.\n\n"
            "To accept it, simply reply to this e-mail: we will then schedule the work with you.")
    return subject, body


def _quote_followup_message(a: Action) -> tuple[str, str]:
    number = a.sources["quote"]
    what = QUOTE_SUBJECTS.get(a.sources.get("subject", ""), "work")
    sent_on = cockpit._date(date.fromisoformat(a.sources["sent_on"]))
    expires = date.fromisoformat(a.sources["valid_until"])
    excl_vat = cockpit._eur(a.amount_eur) + " excl. VAT"
    if expires < config.TODAY:
        subject = f"Your {what} quote {number}: still on your list?"
        body = (f"On {sent_on} we sent you quote {number} for {what}, for {excl_vat}. It expired on "
                f"{cockpit._date(expires)}.\n\nIf the project is still on, reply to this e-mail: we will send you an "
                "updated quote. If it is no longer relevant, a short reply also helps us close the file.")
    else:
        subject = f"Your {what} quote {number}"
        body = (f"On {sent_on} we sent you quote {number} for {what}, for {excl_vat}. It is valid until "
                f"{cockpit._date(expires)}.\n\nDo you have any questions, or would you like us to adjust it? "
                "Reply to this e-mail to accept it or tell us what to change, and we will schedule the work.")
    return subject, body


def message(a: Action) -> tuple[str, str]:
    """(subject, body) of the action's automatic message. Engine figures only."""
    templates = {"renewals": _renewal_message, "followups": _quote_followup_message, "quotes": _quote_message}
    if a.queue in templates:
        subject, body = templates[a.queue](a)
        body += "\n\nFor any question, just reply to this e-mail."
        return subject, f"Hello,\n\n{body}\n\n{SIGNATURE}"
    return _collection_message(a)


def _collection_message(a: Action) -> tuple[str, str]:
    """(subject, body) of the payment reminder, by stage."""
    number = a.sources["invoice"]
    incl_vat = cockpit._eur(a.amount_eur) + " incl. VAT"
    due_date = cockpit._date(a.due_date)
    days = cockpit._days_late(a)
    step = cockpit._step(a)
    if step == "courteous":
        subject = f"Invoice {number} awaiting payment"
        body = (f"Unless we are mistaken, invoice {number} for {incl_vat}, due on {due_date}, has not been paid yet."
                "\n\nIt may simply have been overlooked. Could you arrange payment as soon as possible? If the "
                "payment has already been sent, please disregard this message.")
    elif step == "reminder":
        subject = f"Reminder: invoice {number} overdue by {days} days"
        body = (f"We are following up on invoice {number} for {incl_vat}, due on {due_date}.\n\nWe would be grateful "
                "if you could settle it as soon as possible. If anything on the invoice raises a question, reply "
                "to this e-mail: we will look into it.")
    elif step == "call":
        subject = f"Invoice {number}: let's talk"
        body = (f"Invoice {number} for {incl_vat}, due on {due_date}, is still unpaid.\n\n"
                "We would like to find a solution with you. Reply to this e-mail with a time slot and a phone "
                "number: our team will call you to discuss it.")
    elif step == "formal_notice":
        subject = f"Formal notice to pay invoice {number}"
        body = (f"Invoice {number} for {incl_vat}, due on {due_date}, is still unpaid, {days} days after its due date."
                "\n\nBy this message, we formally request that you pay this sum within 8 days of receipt."
                "\n\nUnder article L441-10 of the French Commercial Code, any late payment automatically incurs "
                "late-payment penalties and a fixed recovery fee of "
                f"{cockpit._eur(cockpit.FIXED_RECOVERY_FEE_EUR)}.\n\nIf you have already paid, please "
                "disregard this message. If you disagree with the invoice, reply to this e-mail: our team will "
                "review your file.")
    else:
        raise ValueError(f"{a.id}: invoice not overdue, no reminder")
    if a.client.chain:
        body += ("\n\nIf payments for your sites are handled centrally, you can forward this message to your "
                 "head office or tell us who to contact.")
    if step != "formal_notice":
        body += "\n\nFor any question, just reply to this e-mail."
    return subject, f"Hello,\n\n{body}\n\n{SIGNATURE}"


async def send_batch(n: int | None = None) -> list:
    """Sends up to n ready messages, without going over the daily cap. Stops at the first failure (channel down,
    refused by the server)."""
    sent_messages = []
    remaining = outbox.emails_left_today()
    if remaining == 0:
        _LOOP_STATE["last_error"] = outbox.daily_cap_reached()
    for a in ready_to_send()[: min(n or _batch_size(), remaining)]:
        subject, body = message(a)
        m = await outbox.send("email", a.client.email or "unknown customer address", subject, body,
                              action_id=a.id, auto=True)
        sent_messages.append(m)
        if not m.delivered:
            _LOOP_STATE["last_error"] = m.error
            log.warning("automatic message %s not sent: %s", a.id, m.error)
            break
        cockpit._STATE.setdefault(a.id, {}).update(status="sent", message=f"Subject: {subject}\n\n{body}")
        _LOOP_STATE["last_error"] = None
    _LOOP_STATE["last_batch"] = datetime.now()
    return sent_messages


async def loop(first_batch_s: float = 60, tick_s: float = 60) -> None:
    """Background task started with the app: every minute, a batch goes out if someone has the app open and the
    interval since the previous batch has passed. Nobody on the app: nothing goes out, no call to the e-mail API.
    The first pass waits a minute: restarts in a row don't set off a burst of e-mails."""
    await asyncio.sleep(first_batch_s)
    while True:
        next_at = next_batch_at()
        if next_at is not None and next_at <= datetime.now():
            try:
                await send_batch()
            except Exception:  # an unexpected error must not stop the next batches
                log.exception("automatic messages: batch failed")
                _LOOP_STATE["last_batch"] = datetime.now()
        await asyncio.sleep(tick_s)


def preview(a: Action) -> dict | None:
    """What will go out for an automatic action still to come: date, next batch, exact message."""
    if not cockpit.sends_automatically(a) or a.status != "todo":
        return None
    subject, body = message(a)
    return {"sends_on": sends_on(a).isoformat(), "ready": sends_on(a) <= config.TODAY,
            "next_batch": next_batch_at(), "subject": subject, "body": body}


@router.get("/api/auto-send")
def state() -> dict:
    """Where the automatic messages stand, in total and per queue (for each queue's header)."""
    sent = [m for m in outbox.OUTBOX if m.auto and m.delivered]
    queues = {}
    for q in cockpit.AUTO_QUEUES:
        plan = scheduled(q)
        queues[q] = {"sent": sum(1 for m in sent if cockpit.PREFIX.get((m.action_id or "").split("-", 1)[0]) == q),
                     "ready": len(ready_to_send(q)), "scheduled": len(plan),
                     "next_date": min((sends_on(a) for a in plan), default=None)}
    return {"enabled": cockpit.auto_send_enabled(), "batch_size": _batch_size(),
            "interval_min": int(_interval().total_seconds() // 60), "sent": len(sent),
            "ready": len(ready_to_send()), "queues": queues, **_LOOP_STATE, "next_batch": next_batch_at()}
