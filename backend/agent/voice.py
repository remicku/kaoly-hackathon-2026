"""Overflow line (Twilio Voice): when every advisor is busy, the AI answers, takes the request and
leaves a "to call back" card for the advisor (see callbacks.py)."""
import asyncio
import logging
import os
import secrets
from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, Response
from twilio.jwt.access_token import AccessToken
from twilio.jwt.access_token.grants import VoiceGrant
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import Gather, VoiceResponse

from backend.agent import callbacks
from backend.agent.agent import ESCALATION_MSG, UNAVAILABLE_MSG, respond
from backend.agent.whatsapp import _signed_url
from backend.api.agent import demo_clients
from backend.engine.data import get_data
from backend.engine.identity import get_client
from backend.models import AgentReply, AgentRequest

log = logging.getLogger(__name__)
router = APIRouter()

REPLY_WAIT_S = 10.0  # Twilio gives up on a webhook after 15 s: we hand back before.
MAX_CALL_S = 360  # past 6 minutes, the AI wraps up: the advisor takes over when calling back.
GREETING = "Hello, Brévane customer service. What can I do for you?"
GOODBYE = "Thank you, an advisor will call you back. Goodbye."
HOLDING = "One moment, I'm checking your account."
ERROR_MSG = "I'm passing your request on to an advisor, who will call you back. Goodbye."
VOICE = os.environ.get("TWILIO_TTS_VOICE") or "Google.en-US-Neural2-F"  # Twilio text-to-speech voice
FATAL_MSGS = {ESCALATION_MSG, UNAVAILABLE_MSG}
_END_STATUSES = {"completed", "busy", "no-answer", "failed", "canceled"}

# CallSid -> (customer sentence, agent task): the answer being written.
_PENDING: dict[str, tuple[str, asyncio.Task]] = {}
_BACKGROUND: set[asyncio.Task] = set()


async def _params(request: Request) -> dict[str, str] | None:
    """Webhook parameters, or None if the Twilio signature is missing or wrong."""
    form = await request.form()
    params = {k: str(v) for k, v in form.items()}
    token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    signature = request.headers.get("X-Twilio-Signature", "")
    if not token or not signature or not RequestValidator(token).validate(_signed_url(request), params, signature):
        return None
    return params


def _xml(resp: VoiceResponse) -> Response:
    return Response(content=str(resp), media_type="application/xml")


def _refused() -> Response:
    return Response(status_code=403, content="invalid signature")


def _say(resp: VoiceResponse | Gather, text: str) -> None:
    resp.say(text, language="en-US", voice=VOICE)


def _listen(resp: VoiceResponse, silence_n: int = 1) -> VoiceResponse:
    resp.append(Gather(input="speech", language="en-US", speech_timeout="auto", action="/api/voice/turn",
                       method="POST"))
    resp.redirect(f"/api/voice/silence?n={silence_n}", method="POST")
    return resp


def _hangup(resp: VoiceResponse, text: str) -> Response:
    _say(resp, text)
    resp.hangup()
    return _xml(resp)


def _record(call_sid: str, reply: AgentReply) -> None:
    """Copies the AI's answer onto the card: utterance, identified customer, prepared quote, ticket."""
    callbacks.add_utterance(call_sid, "ai", reply.answer)
    card = callbacks.CALLBACKS.get(call_sid)
    if card is None:
        return
    if card.client is None and reply.client_id:
        card.client = get_client(get_data(), reply.client_id)
    if reply.quote is not None:
        card.quote = reply.quote
    if reply.ticket:
        card.ticket = reply.ticket


@router.post("/api/voice/incoming")
async def incoming(request: Request) -> Response:
    params = await _params(request)
    if params is None:
        return _refused()
    callbacks.open_card(params.get("CallSid", ""), params.get("From", ""))
    resp = VoiceResponse()
    _say(resp, GREETING)
    return _xml(_listen(resp))


@router.post("/api/voice/turn")
async def turn(request: Request) -> Response:
    params = await _params(request)
    if params is None:
        return _refused()
    sid = params.get("CallSid", "")
    speech = params.get("SpeechResult", "").strip()
    card = callbacks.CALLBACKS.get(sid) or callbacks.open_card(sid, params.get("From", ""))
    resp = VoiceResponse()
    if not speech:
        return _xml(_listen(resp))
    pending = _PENDING.get(sid)
    if pending is None:  # a replayed webhook arrives while the answer is being written: start nothing new
        callbacks.add_utterance(sid, "client", speech)
        req = AgentRequest(session_id=f"voice:{sid}", message=speech, channel="phone",
                           client_id=card.client.id if card.client else None, phone=card.number)
        _PENDING[sid] = (speech, asyncio.create_task(respond(req)))
    elif pending[0] != speech:
        log.warning("voice: %s spoke while the answer was being written, sentence kept in the transcript", sid)
        callbacks.add_utterance(sid, "client", speech)
    resp.redirect("/api/voice/reply", method="POST")
    return _xml(resp)


@router.post("/api/voice/reply")
async def reply(request: Request) -> Response:
    params = await _params(request)
    if params is None:
        return _refused()
    sid = params.get("CallSid", "")
    resp = VoiceResponse()
    pending = _PENDING.get(sid)
    if pending is None:  # nothing in progress (replayed webhook): listen again
        return _xml(_listen(resp))
    task = pending[1]
    done, _ = await asyncio.wait({task}, timeout=REPLY_WAIT_S)
    if task not in done:
        if request.query_params.get("w") != "1":
            _say(resp, HOLDING)
        resp.pause(length=1)
        resp.redirect("/api/voice/reply?w=1", method="POST")
        return _xml(resp)
    _PENDING.pop(sid, None)
    if task.exception() is not None:
        log.error("voice: agent error", exc_info=task.exception())
        callbacks.add_utterance(sid, "ai", ERROR_MSG)
        return _hangup(resp, ERROR_MSG)
    answer = task.result()
    _record(sid, answer)
    if answer.answer in FATAL_MSGS:  # agent out of service: wrap up; a business ticket does not end the call
        return _hangup(resp, answer.answer)
    card = callbacks.CALLBACKS.get(sid)
    if card is not None and (datetime.now() - card.started_at).total_seconds() > MAX_CALL_S:
        _say(resp, answer.answer)
        return _hangup(resp, GOODBYE)
    _say(resp, answer.answer)
    return _xml(_listen(resp))


@router.post("/api/voice/silence")
async def silence(request: Request) -> Response:
    params = await _params(request)
    if params is None:
        return _refused()
    resp = VoiceResponse()
    try:
        n = int(request.query_params.get("n", "1"))
    except ValueError:
        n = 2
    if n >= 2:
        return _hangup(resp, GOODBYE)
    _say(resp, "I'm listening.")
    return _xml(_listen(resp, silence_n=n + 1))


async def _close(sid: str, duration_s: int | None) -> None:
    """End of call: waits for the answer in progress (hung up while it was being written), then writes the summary."""
    pending = _PENDING.pop(sid, None)
    if pending is not None:
        try:
            _record(sid, await asyncio.wait_for(pending[1], timeout=90))
        except Exception:
            log.exception("voice: answer lost after hang-up (%s)", sid)
    await callbacks.finalize(sid, duration_s)


@router.post("/api/voice/status")
async def status(request: Request) -> Response:
    params = await _params(request)
    if params is None:
        return _refused()
    sid = params.get("CallSid", "")
    if params.get("CallStatus") in _END_STATUSES and sid in callbacks.CALLBACKS:
        raw = params.get("CallDuration", "")
        task = asyncio.create_task(_close(sid, int(raw) if raw.isdigit() else None))
        _BACKGROUND.add(task)
        task.add_done_callback(_BACKGROUND.discard)
    return Response(status_code=200)


_BROWSER_VARS = ("TWILIO_ACCOUNT_SID", "TWILIO_API_KEY_SID", "TWILIO_API_KEY_SECRET", "TWILIO_TWIML_APP_SID")


def _browser_ready() -> bool:
    return all(os.environ.get(k) for k in _BROWSER_VARS)


@router.get("/api/voice/config")
async def voice_config() -> dict:
    """Demo banner: the line's number, whether a browser call is possible, customers to play."""
    vapi_key, vapi_assistant = os.environ.get("VAPI_PUBLIC_KEY"), os.environ.get("VAPI_ASSISTANT_ID")
    vapi = {"public_key": vapi_key, "assistant_id": vapi_assistant} if vapi_key and vapi_assistant else None
    return {
        "number": os.environ.get("TWILIO_VOICE_NUMBER") or os.environ.get("VAPI_PHONE_NUMBER") or None,
        "browser": _browser_ready() or vapi is not None,
        "vapi": vapi,  # browser call through Vapi (public key, made for the browser)
        "sample_clients": [{"name": c["name"], "site": c["site"]} for c in demo_clients()[:3]],
    }


@router.get("/api/voice/token")
async def voice_token() -> dict:
    """One-hour token to call the line from the browser (outgoing only)."""
    if not _browser_ready():
        raise HTTPException(status_code=503, detail="browser calling is not configured")
    env = {k: os.environ[k] for k in _BROWSER_VARS}
    token = AccessToken(env["TWILIO_ACCOUNT_SID"], env["TWILIO_API_KEY_SID"], env["TWILIO_API_KEY_SECRET"],
                        identity=f"demo-{secrets.token_hex(4)}", ttl=3600)
    token.add_grant(VoiceGrant(outgoing_application_sid=env["TWILIO_TWIML_APP_SID"], incoming_allow=False))
    jwt = token.to_jwt()
    return {"token": jwt.decode() if isinstance(jwt, bytes) else jwt}
