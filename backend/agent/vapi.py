"""Overflow line through Vapi: Vapi answers, transcribes and speaks; our agent replies.

- POST /api/vapi/chat/completions: the Vapi assistant's "Custom LLM" (OpenAI format, SSE streamed answer).
- POST /api/vapi/events: the assistant's "Server URL"; the end-of-call report closes the card and starts the summary.
If VAPI_SECRET is set, every request must carry it (Authorization: Bearer … or X-Vapi-Secret).
"""
import asyncio
import hmac
import json
import logging
import os
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

from backend.agent import callbacks
from backend.agent.agent import respond
from backend.agent.voice import ERROR_MSG, _record
from backend.models import AgentRequest

log = logging.getLogger(__name__)
router = APIRouter()

FILLER_AFTER_S = 2.5  # past this, Vapi reads a holding sentence while the agent looks things up
FILLER = "One moment, I'm checking your account. "
_BACKGROUND: set[asyncio.Task] = set()


def _check_secret(request: Request) -> None:
    secret = os.environ.get("VAPI_SECRET") or ""
    if not secret:
        return
    auth = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    given = auth or request.headers.get("x-vapi-secret", "")
    if not hmac.compare_digest(given.encode(), secret.encode()):
        raise HTTPException(status_code=401, detail="invalid Vapi secret")


def _caller(call: dict) -> str:
    """The caller's number, or "client:web" for a call made from the browser."""
    number = ((call.get("customer") or {}).get("number")) or ""
    return number or "client:web"


def _last_user_text(messages: list[dict]) -> str:
    for m in reversed(messages):
        if m.get("role") == "user":
            content = m.get("content")
            if isinstance(content, list):
                content = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
            return (content or "").strip()
    return ""


def _note_speech(card, speech: str) -> None:
    """Adds the customer's sentence to the transcript. When the customer speaks again before the answer,
    Vapi sends the same turn lengthened ("Hello." then "Hello. My fridge…"): the line is replaced."""
    last = card.transcription[-1] if card.transcription else None
    if last is not None and last.speaker == "client" and speech.startswith(last.text):
        last.text = speech
    else:
        callbacks.add_utterance(card.call_sid, "client", speech)


def _chunk(cid: str, model: str, text: str | None, finish: str | None = None) -> str:
    delta = {"role": "assistant", "content": text} if text is not None else {}
    body = {"id": cid, "object": "chat.completion.chunk", "created": int(time.time()), "model": model,
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
    return f"data: {json.dumps(body, ensure_ascii=False)}\n\n"


@router.post("/api/vapi/chat/completions")
async def chat_completions(request: Request) -> StreamingResponse:
    _check_secret(request)
    body = await request.json()
    call = body.get("call") or {}
    sid = call.get("id") or "vapi-no-id"
    model = str(body.get("model") or "brevane-agent")
    card = callbacks.CALLBACKS.get(sid) or callbacks.open_card(sid, _caller(call))
    speech = _last_user_text(body.get("messages") or [])

    async def stream():
        cid = f"chatcmpl-{sid}-{len(card.transcription)}"
        if not speech:
            yield _chunk(cid, model, "I'm listening.")
            yield _chunk(cid, model, None, "stop")
            yield "data: [DONE]\n\n"
            return
        _note_speech(card, speech)
        req = AgentRequest(session_id=f"vapi:{sid}", message=speech, channel="phone",
                           client_id=card.client.id if card.client else None, phone=card.number)
        task = asyncio.create_task(respond(req))
        try:
            done, _ = await asyncio.wait({task}, timeout=FILLER_AFTER_S)
            if task not in done:
                yield _chunk(cid, model, FILLER)
            try:
                reply = await task
                _record(sid, reply)
                text = reply.answer
            except Exception:
                log.exception("vapi: agent error")
                callbacks.add_utterance(sid, "ai", ERROR_MSG)
                text = ERROR_MSG
        finally:
            # Vapi drops the request when the customer speaks again: the answer to the unfinished
            # sentence must neither end up in the agent's history nor delay the next turn.
            if not task.done():
                task.cancel()
        yield _chunk(cid, model, text)
        yield _chunk(cid, model, None, "stop")
        yield "data: [DONE]\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream")


def _duration(message: dict) -> int | None:
    for key in ("durationSeconds", "duration"):
        v = message.get(key)
        if isinstance(v, (int, float)):
            return int(v)
    return None


@router.post("/api/vapi/events")
async def events(request: Request) -> dict:
    _check_secret(request)
    body = await request.json()
    message = body.get("message") or {}
    call = message.get("call") or {}
    sid = call.get("id")
    if message.get("type") == "end-of-call-report" and sid:
        if sid not in callbacks.CALLBACKS:  # call hung up before the first sentence
            callbacks.open_card(sid, _caller(call))
        task = asyncio.create_task(callbacks.finalize(sid, _duration(message)))
        _BACKGROUND.add(task)
        task.add_done_callback(_BACKGROUND.discard)
    return {"ok": True}
