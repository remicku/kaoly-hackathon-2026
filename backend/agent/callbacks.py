"""Call-back queue: a call the AI took (line full) becomes a card for an advisor."""
import itertools
import logging
import re
from datetime import datetime

from fastapi import APIRouter, HTTPException

from backend import llm
from backend.agent.agent import unsourced_amounts
from backend.engine.data import get_data
from backend.engine.identity import find_by_phone, normalize_phone
from backend.models import Callback, Utterance

log = logging.getLogger(__name__)
router = APIRouter()
SUMMARY_UNAVAILABLE = "Summary unavailable: see the transcript."
RECAP_SYSTEM = (
    "You summarise, for a Brévane advisor (commercial refrigeration), a call the AI assistant took "
    "while all advisors were busy. Answer in English, exactly two lines:\n"
    "Reason: <a few words>\n"
    "Summary: <three sentences at most, the last one says what the advisor must do when calling back>\n"
    "Invent nothing: no amount, deadline or commitment that is not in the transcript or the quote. "
    "Write amounts in digits with the euro sign (e.g. €1,234.56)."
)
CALLBACKS: dict[str, Callback] = {}  # key: Twilio CallSid (Twilio may replay a webhook)
_SEQ = itertools.count(1)


def open_card(call_sid: str, caller: str) -> Callback:
    """Creates the card of an incoming call, once per CallSid."""
    if call_sid in CALLBACKS:
        return CALLBACKS[call_sid]
    if caller.startswith("client:"):  # call made from the browser (Twilio Voice SDK)
        origin, number, client = "browser", None, None
    else:
        number = normalize_phone(caller) or None
        found = find_by_phone(get_data(), number) if number else []
        origin, client = "phone", (found[0] if len(found) == 1 else None)
    r = Callback(id=f"RAP-{next(_SEQ):04d}", call_sid=call_sid, started_at=datetime.now(), origin=origin,
               number=number, client=client)
    CALLBACKS[call_sid] = r
    return r


def add_utterance(call_sid: str, speaker: str, text: str) -> None:
    r = CALLBACKS.get(call_sid)
    if r is not None and text.strip():
        r.transcription.append(Utterance(speaker=speaker, text=text.strip()))


def close_card(call_sid: str, duration_s: int | None) -> Callback | None:
    """End of call: the card moves to "to call back" (unless an advisor has already handled it)."""
    r = CALLBACKS.get(call_sid)
    if r is None:
        return None
    if duration_s is not None:
        r.duration_s = duration_s
    if r.status == "in_progress":
        r.status = "to_call_back"
    return r


async def finalize(call_sid: str, duration_s: int | None) -> Callback | None:
    """End of call: closes the card, then has the reason and summary written (amounts checked)."""
    r = close_card(call_sid, duration_s)
    if r is None:
        return None
    lines = [f"{'Customer' if x.speaker == 'client' else 'Assistant'}: {x.text}" for x in r.transcription]
    context = "Transcript:\n" + ("\n".join(lines) or "(empty)")
    sources = [x.text for x in r.transcription if x.speaker == "ai"]
    if r.quote is not None:
        quote_json = r.quote.model_dump_json()
        context += "\n\nQuote prepared during the call (JSON):\n" + quote_json
        sources.append(quote_json)
    if r.ticket:
        context += f"\n\nRequest passed on to the team: {r.ticket}"
    try:
        text = await llm.draft_text(RECAP_SYSTEM, context, max_tokens=2000)
    except Exception:  # API unavailable, quota…: the transcript stays readable
        log.exception("summary of call %s failed", call_sid)
        text = ""
    reason = re.search(r"^\s*Reason\s*:\s*(.+)$", text, re.M)
    recap = re.search(r"^\s*Summary\s*:\s*(.+)", text, re.M | re.S)
    if not text or recap is None or unsourced_amounts(text, sources):
        r.reason, r.recap = None, SUMMARY_UNAVAILABLE
    else:
        r.reason = reason.group(1).strip() if reason else None
        r.recap = recap.group(1).strip()
    return r


@router.get("/api/callbacks", response_model=list[Callback])
async def list_callbacks() -> list[Callback]:
    return sorted(CALLBACKS.values(), key=lambda r: r.started_at, reverse=True)


@router.post("/api/callbacks/{callback_id}/done", response_model=Callback)
async def mark_done(callback_id: str) -> Callback:
    r = next((x for x in CALLBACKS.values() if x.id == callback_id), None)
    if r is None:
        raise HTTPException(status_code=404, detail="unknown call-back")
    r.status = "done"
    return r
