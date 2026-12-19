"""Ligne de débordement via Vapi : Vapi décroche, transcrit et parle ; notre agent répond.

- POST /api/vapi/chat/completions : « Custom LLM » de l'assistant Vapi (format OpenAI, réponse en flux SSE).
- POST /api/vapi/events : « Server URL » de l'assistant ; le rapport de fin d'appel ferme la carte et lance le récap.
Si VAPI_SECRET est défini, chaque requête doit le porter (Authorization: Bearer … ou X-Vapi-Secret).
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
from backend.agent.agent import repondre
from backend.agent.voice import ERROR_MSG, _record
from backend.models import AgentRequest

log = logging.getLogger(__name__)
router = APIRouter()

FILLER_AFTER_S = 2.5  # au-delà, Vapi lit une phrase d'attente pendant que l'agent cherche
FILLER = "One moment, I'm checking your account. "
_BACKGROUND: set[asyncio.Task] = set()


def _check_secret(request: Request) -> None:
    secret = os.environ.get("VAPI_SECRET") or ""
    if not secret:
        return
    auth = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
    given = auth or request.headers.get("x-vapi-secret", "")
    if not hmac.compare_digest(given.encode(), secret.encode()):
        raise HTTPException(status_code=401, detail="secret Vapi invalide")


def _caller(call: dict) -> str:
    """Numéro de l'appelant, ou « client:web » pour un appel passé depuis le navigateur."""
    numero = ((call.get("customer") or {}).get("number")) or ""
    return numero or "client:web"


def _last_user_text(messages: list[dict]) -> str:
    for m in reversed(messages):
        if m.get("role") == "user":
            content = m.get("content")
            if isinstance(content, list):
                content = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
            return (content or "").strip()
    return ""


def _note_speech(card, speech: str) -> None:
    """Ajoute la phrase du client à la transcription. Quand le client reprend la parole avant la réponse,
    Vapi renvoie le même tour rallongé (« Bonjour. » puis « Bonjour. Mon frigo… ») : on remplace la ligne."""
    last = card.transcription[-1] if card.transcription else None
    if last is not None and last.auteur == "client" and speech.startswith(last.texte):
        last.texte = speech
    else:
        callbacks.ajouter(card.call_sid, "client", speech)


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
    sid = call.get("id") or "vapi-sans-id"
    model = str(body.get("model") or "brevane-agent")
    card = callbacks.RAPPELS.get(sid) or callbacks.ouvrir(sid, _caller(call))
    speech = _last_user_text(body.get("messages") or [])

    async def stream():
        cid = f"chatcmpl-{sid}-{len(card.transcription)}"
        if not speech:
            yield _chunk(cid, model, "I'm listening.")
            yield _chunk(cid, model, None, "stop")
            yield "data: [DONE]\n\n"
            return
        _note_speech(card, speech)
        req = AgentRequest(session_id=f"vapi:{sid}", message=speech, canal="telephone",
                           client_id=card.client.id if card.client else None, telephone=card.numero)
        task = asyncio.create_task(repondre(req))
        try:
            done, _ = await asyncio.wait({task}, timeout=FILLER_AFTER_S)
            if task not in done:
                yield _chunk(cid, model, FILLER)
            try:
                reply = await task
                _record(sid, reply)
                text = reply.reponse
            except Exception:
                log.exception("vapi: agent error")
                callbacks.ajouter(sid, "ia", ERROR_MSG)
                text = ERROR_MSG
        finally:
            # Vapi abandonne la requête quand le client reprend la parole : la réponse à la phrase
            # incomplète ne doit ni finir dans l'historique de l'agent ni retarder le tour suivant.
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
        if sid not in callbacks.RAPPELS:  # appel raccroché avant la première phrase
            callbacks.ouvrir(sid, _caller(call))
        task = asyncio.create_task(callbacks.finaliser(sid, _duration(message)))
        _BACKGROUND.add(task)
        task.add_done_callback(_BACKGROUND.discard)
    return {"ok": True}
