"""Morning brief for management: what the AI handled, what waits for a person, today's risks.

Deterministic text (no LLM): every figure comes from the engine, the cockpit queues, the call-backs and the
outbox. In production, a scheduled job calls POST /api/brief/send every morning at 8 a.m.; in the demo, the
office button does the same. Like every message, the e-mail goes to the demo recipient.
"""
import datetime as D
import time

from fastapi import APIRouter, HTTPException

from backend import config, outbox
from backend.agent import callbacks
from backend.api import cockpit
from backend.engine.data import day, get_data
from backend.engine.reality import reality_check
from backend.models import OutboxMessage

router = APIRouter()

RECIPIENT = "direction@brevane-fc.fr"  # intended recipient; the outbox always replaces it with the demo address
_QUEUE_KIND = {"collection": "payment reminders", "renewal": "renewal offers", "invoice": "invoices", "quote": "quotes",
              "followup": "quote follow-ups"}
_LAST_SEND = [0.0]
MIN_INTERVAL_S = 60  # one brief a minute at most (protects the sending quota)


def _eur(x: float) -> str:
    return f"€{x:,.0f}"


def _n(x: int) -> str:
    return f"{x:,}"


def _activity() -> list[str]:
    """What the AI and the team handled over the last 24 hours (call-backs and real sends)."""
    since = D.datetime.now() - D.timedelta(hours=24)
    recent_calls = [r for r in callbacks.CALLBACKS.values() if r.started_at.replace(tzinfo=None) >= since]
    to_call_back = sum(1 for r in recent_calls if r.status == "to_call_back")
    sent = [m for m in outbox.OUTBOX if m.delivered and m.sent_at.replace(tzinfo=None) >= since
            and not (m.action_id or "").startswith("brief-")]
    lines = [f"Calls taken by the AI while the line was full: {len(recent_calls)}"
             + (f", {to_call_back} to call back." if recent_calls else ".")]
    by_kind: dict[str, int] = {}
    chased_eur = 0.0
    queues = {f: {a.id: a for a in cockpit._queue(f)} for f in cockpit.QUEUE_NAMES}
    for m in sent:
        prefix = (m.action_id or "").split("-", 1)[0]
        kind = _QUEUE_KIND.get(prefix, "replies and quotes sent to customers")
        by_kind[kind] = by_kind.get(kind, 0) + 1
        if prefix == "collection":
            a = queues["collection"].get(m.action_id) if m.action_id else None
            chased_eur += a.amount_eur if a else 0
    if sent:
        detail = ", ".join(f"{n} {k}" for k, n in sorted(by_kind.items(), key=lambda x: -x[1]))
        lines.append(f"Messages sent: {len(sent)} ({detail}).")
        if chased_eur:
            lines.append(f"Invoices chased: {_eur(chased_eur)} incl. VAT.")
    else:
        lines.append("No message sent in the last 24 hours.")
    if cockpit.auto_send_enabled():
        from backend.api import auto_send  # late import: auto_send imports cockpit

        auto = sum(1 for m in sent if getattr(m, "auto", False))
        lines.append(f"Automatic payment reminders, renewal offers, quotes and quote follow-ups: {_n(auto)} sent, "
                     f"{_n(len(auto_send.ready_to_send()))} waiting for the next batches.")
    failures = sum(1 for m in outbox.OUTBOX if not m.delivered and m.sent_at.replace(tzinfo=None) >= since)
    if failures:
        lines.append(f"Messages that failed to send, to check: {failures}.")
    return lines


def _to_decide() -> list[str]:
    collection = [a for a in cockpit._queue("collection") if a.status == "todo" and not cockpit.sends_automatically(a)]
    notices = [a for a in collection if cockpit._step(a) == "formal_notice"]
    quotes_to_approve = [a for a in cockpit._queue("quotes")
           if a.status == "todo" and not cockpit.sends_automatically(a) and cockpit.approval_required(a)]
    to_call_back = sum(1 for r in callbacks.CALLBACKS.values() if r.status == "to_call_back")
    lines = [f"Formal notices ready, to be approved by name: {_n(len(notices))} ({_eur(sum(a.amount_eur for a in notices))} incl. VAT)."
             ] if notices else []
    lines += [f"Quotes to approve before sending: {len(quotes_to_approve)} ({_eur(sum(a.amount_eur for a in quotes_to_approve))} excl. VAT)."]
    if to_call_back:
        lines.append(f"Customers to call back: {to_call_back}.")
    return lines


def _risks(today: D.date) -> list[str]:
    d = get_data()
    lines: list[str] = []
    waiting = [r for r in d.planned_jobs if day(r["date_prevue"]) == today and r["statut"] == "en_attente_piece"]
    for r in waiting[:5]:
        part = d.cat.get(r["piece_attendue"], {}).get("libelle") or r["piece_attendue"] or "part"
        lines.append(f"Visit today with the part not received: {r['client_nom']} ({r['agence']}, "
                     f"{r['creneau_prevu']}), {part}.")
    if len(waiting) > 5:
        lines.append(f"… and {len(waiting) - 5} other visits today waiting for a part.")
    soon = [a for a in cockpit._queue("renewals")
            if a.status == "todo" and a.due_date and a.due_date <= today + D.timedelta(days=7)]
    for a in soon[:3]:
        lines.append(f"Contract expiring on {a.due_date:%b %-d} with no renewal offer sent: {a.client.name} "
                     f"({_eur(a.amount_eur)} a year).")
    if len(soon) > 3:
        lines.append(f"… and {len(soon) - 3} other contracts expiring this week.")
    collection = sorted((a for a in cockpit._queue("collection") if a.status == "todo"),
                 key=lambda a: -a.amount_eur)[:3]
    for a in collection:
        days_late = (today - a.due_date).days if a.due_date else 0
        chain = " (chain: go through head office)" if "chain " in a.reason else ""
        lines.append(f"Large overdue invoice: {a.client.name}, {_eur(a.amount_eur)} incl. VAT, "
                     f"{days_late} days overdue{chain}.")
    invoices_due = [a for a in cockpit._queue("invoices")
           if a.status == "todo" and a.due_date and a.due_date <= today + D.timedelta(days=7)]
    if invoices_due:
        lines.append(f"Invoices to issue within 7 days before the 6-week limit: {len(invoices_due)} "
                     f"({_eur(sum(a.amount_eur for a in invoices_due))} excl. VAT).")
    return lines or ["No particular risk detected this morning."]


def _queues() -> list[str]:
    out = []
    labels = {"invoices": ("Invoices to issue", "excl. VAT"), "collection": ("Collection", "incl. VAT"),
              "renewals": ("Renewals within 90 days", "a year"), "quotes": ("Quotes to send", "excl. VAT"),
              "followups": ("Quote follow-ups", "excl. VAT")}
    for q in cockpit.queues():
        label, unit = labels[q["queue"]]
        line = f"{label}: {_n(q['count'])} for a human ({_eur(q['amount_eur'])} {unit})"
        if q.get("auto"):
            line += f", {_n(q['auto'])} handled automatically"
        out.append(line + ".")
    return out


def _figures(today: D.date) -> dict:
    """The same figures as the text, structured for the brief page (tiles, risks, queues)."""
    d = get_data()
    since = D.datetime.now() - D.timedelta(hours=24)
    recent_calls = [r for r in callbacks.CALLBACKS.values() if r.started_at.replace(tzinfo=None) >= since]
    sent = [m for m in outbox.OUTBOX if m.delivered and m.sent_at.replace(tzinfo=None) >= since
            and not (m.action_id or "").startswith("brief-")]
    collection_all = [a for a in cockpit._queue("collection") if a.status == "todo"]
    collection_manual = [a for a in collection_all if not cockpit.sends_automatically(a)]
    notices = [a for a in collection_manual if cockpit._step(a) == "formal_notice"]
    quotes_to_approve = [a for a in cockpit._queue("quotes")
           if a.status == "todo" and not cockpit.sends_automatically(a) and cockpit.approval_required(a)]
    decisions = []
    if notices:
        decisions.append({"title": "Formal notices to approve by name", "count": len(notices),
                          "amount_eur": round(sum(a.amount_eur for a in notices), 2), "unit": "incl. VAT",
                          "link": "/work/collection"})
    if quotes_to_approve:
        decisions.append({"title": "Quotes to approve before sending", "count": len(quotes_to_approve),
                          "amount_eur": round(sum(a.amount_eur for a in quotes_to_approve), 2), "unit": "excl. VAT",
                          "link": "/work/quotes"})
    to_call_back = sum(1 for r in callbacks.CALLBACKS.values() if r.status == "to_call_back")
    if to_call_back:
        decisions.append({"title": "Customers to call back", "count": to_call_back, "amount_eur": None, "unit": None,
                          "link": "/callbacks"})
    risks = []
    for r in d.planned_jobs:
        if day(r["date_prevue"]) == today and r["statut"] == "en_attente_piece":
            part = d.cat.get(r["piece_attendue"], {}).get("libelle") or r["piece_attendue"] or "part"
            risks.append({"type": "Part missing", "title": r["client_nom"],
                            "detail": f"visit today {r['creneau_prevu']}, waiting for {part}", "amount_eur": None,
                            "link": f"/clients/{r['client_ref']}"})
    for a in [a for a in cockpit._queue("renewals") if a.status == "todo" and a.due_date
              and a.due_date <= today + D.timedelta(days=7)]:
        risks.append({"type": "Contract expiring", "title": a.client.name,
                        "detail": f"expires on {a.due_date:%b %-d}, no renewal offer sent", "amount_eur": a.amount_eur,
                        "unit": "a year", "link": "/work/renewals"})
    for a in sorted(collection_all, key=lambda a: -a.amount_eur)[:3]:
        days_late = (today - a.due_date).days if a.due_date else 0
        risks.append({"type": "Overdue invoice", "title": a.client.name,
                        "detail": f"{a.sources['invoice']}, {days_late} days overdue"
                                  + (" · chain: go through head office" if "chain " in a.reason else ""),
                        "amount_eur": a.amount_eur, "unit": "incl. VAT", "link": f"/clients/{a.client.id}"})
    invoices_due = [a for a in cockpit._queue("invoices") if a.status == "todo" and a.due_date
           and a.due_date <= today + D.timedelta(days=7)]
    if invoices_due:
        risks.append({"type": "Invoice deadline", "title": f"{len(invoices_due)} invoices to issue this week",
                        "detail": "before the 6-week limit", "amount_eur": round(sum(a.amount_eur for a in invoices_due), 2),
                        "unit": "excl. VAT", "link": "/work/invoices"})
    return {
        "kpis": {"ai_calls": len(recent_calls), "to_call_back": to_call_back, "messages_sent": len(sent),
                 "auto_messages": sum(1 for m in sent if getattr(m, "auto", False)),
                 "decisions": sum(x["count"] for x in decisions),
                 "to_collect_eur": round(sum(a.amount_eur for a in collection_all), 2),
                 "overdue_invoices": len(collection_all)},
        "decisions": decisions,
        "risks": risks,
        "queues": [{**q, "link": f"/work/{q['queue']}"} for q in cockpit.queues()],
        "auto_send": cockpit.auto_send_enabled(),
    }


def compose(today: D.date | None = None) -> dict:
    today = today or config.TODAY
    sections = {"What was handled": _activity(), "Waiting for a human decision": _to_decide(),
                "Today's risks": _risks(today), "This morning's queues": _queues()}
    subject = f"Morning brief · {today:%A, %B %-d, %Y}"
    parts = ["Good morning,", "", "Here is this morning's update, computed from the Paris and Lyon data.", ""]
    for i, (title, lines) in enumerate(sections.items(), 1):
        parts.append(f"{i}. {title}")
        parts += [f"- {x}" for x in lines]
        parts.append("")
    if config.PUBLIC_URL:
        parts += [f"Handle everything from the office app: {config.PUBLIC_URL}", ""]
    parts.append("Brévane 2.0")
    return {"subject": subject, "body": "\n".join(parts), "sections": sections, "figures": _figures(today)}


@router.get("/api/brief")
def brief_preview() -> dict:
    """Preview of the morning brief (subject, text, sections)."""
    return compose()


@router.get("/api/brief/reality")
def brief_reality() -> list[dict]:
    """What the interviews say against what the data shows (figures recomputed by the engine)."""
    return reality_check(get_data(), config.TODAY)


@router.post("/api/brief/send", response_model=OutboxMessage)
async def brief_send() -> OutboxMessage:
    """Sends the morning brief to management (in the demo: to the demo address). Once a minute at most."""
    now = time.monotonic()
    if now - _LAST_SEND[0] < MIN_INTERVAL_S:
        raise HTTPException(429, "The brief was just sent. Try again in a minute.")
    b = compose()
    m = await outbox.send("email", RECIPIENT, b["subject"], b["body"], action_id=f"brief-{config.TODAY.isoformat()}")
    if m.delivered:
        _LAST_SEND[0] = now
    return m
