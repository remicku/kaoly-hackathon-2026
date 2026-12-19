"""Ligne de débordement (Twilio Voice) : quand tous les conseillers sont occupés, l'IA décroche,
prend la demande, et laisse une carte « à rappeler » au conseiller (voir callbacks.py)."""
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
from backend.agent.agent import repondre
from backend.agent.whatsapp import _signed_url
from backend.api.agent import demo_clients
from backend.engine.data import get_data
from backend.engine.identity import get_client
from backend.models import AgentReply, AgentRequest

log = logging.getLogger(__name__)
router = APIRouter()

REPLY_WAIT_S = 10.0  # Twilio abandonne un webhook au bout de 15 s : on rend la main avant.
MAX_CALL_S = 360  # au-delà de 6 minutes, l'IA conclut : le conseiller reprend au rappel.
GREETING = ("Hello, this is Brévane. All our advisors are busy right now: I'll take your request, "
            "and an advisor will call you back. How can I help you?")
GOODBYE = "Thank you, an advisor will call you back. Goodbye."
HOLDING = "One moment, I'm checking your account."
ERROR_MSG = "I'm passing your request on to an advisor, who will call you back. Goodbye."
VOICE = os.environ.get("TWILIO_TTS_VOICE") or "Google.en-US-Neural2-F"  # voix française de Twilio
_END_STATUSES = {"completed", "busy", "no-answer", "failed", "canceled"}

# CallSid -> (phrase du client, tâche de l'agent) : la réponse en cours de rédaction.
_PENDING: dict[str, tuple[str, asyncio.Task]] = {}
_BACKGROUND: set[asyncio.Task] = set()


async def _params(request: Request) -> dict[str, str] | None:
    """Paramètres du webhook, ou None si la signature Twilio est absente ou fausse."""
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
    return Response(status_code=403, content="signature invalide")


def _say(resp: VoiceResponse | Gather, texte: str) -> None:
    resp.say(texte, language="en-US", voice=VOICE)


def _listen(resp: VoiceResponse, silence_n: int = 1) -> VoiceResponse:
    resp.append(Gather(input="speech", language="en-US", speech_timeout="auto", action="/api/voice/turn",
                       method="POST"))
    resp.redirect(f"/api/voice/silence?n={silence_n}", method="POST")
    return resp


def _hangup(resp: VoiceResponse, texte: str) -> Response:
    _say(resp, texte)
    resp.hangup()
    return _xml(resp)


def _record(call_sid: str, reply: AgentReply) -> None:
    """Reporte la réponse de l'IA sur la carte : réplique, client identifié, devis préparé, ticket."""
    callbacks.ajouter(call_sid, "ia", reply.reponse)
    card = callbacks.RAPPELS.get(call_sid)
    if card is None:
        return
    if card.client is None and reply.client_id:
        card.client = get_client(get_data(), reply.client_id)
    if reply.devis is not None:
        card.devis = reply.devis
    if reply.ticket:
        card.ticket = reply.ticket


@router.post("/api/voice/incoming")
async def incoming(request: Request) -> Response:
    params = await _params(request)
    if params is None:
        return _refused()
    callbacks.ouvrir(params.get("CallSid", ""), params.get("From", ""))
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
    card = callbacks.RAPPELS.get(sid) or callbacks.ouvrir(sid, params.get("From", ""))
    resp = VoiceResponse()
    if not speech:
        return _xml(_listen(resp))
    pending = _PENDING.get(sid)
    if pending is None:  # un webhook rejoué arrive pendant que la réponse se rédige : on ne relance rien
        callbacks.ajouter(sid, "client", speech)
        req = AgentRequest(session_id=f"voice:{sid}", message=speech, canal="telephone",
                           client_id=card.client.id if card.client else None, telephone=card.numero)
        _PENDING[sid] = (speech, asyncio.create_task(repondre(req)))
    elif pending[0] != speech:
        log.warning("voice: %s a parlé pendant la rédaction, phrase gardée dans la transcription", sid)
        callbacks.ajouter(sid, "client", speech)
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
    if pending is None:  # rien en cours (webhook rejoué) : on réécoute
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
        callbacks.ajouter(sid, "ia", ERROR_MSG)
        return _hangup(resp, ERROR_MSG)
    answer = task.result()
    _record(sid, answer)
    if answer.escalade:  # Claude indisponible, montant non vérifié, urgence : le conseiller rappelle
        return _hangup(resp, answer.reponse)
    card = callbacks.RAPPELS.get(sid)
    if card is not None and (datetime.now() - card.debut).total_seconds() > MAX_CALL_S:
        _say(resp, answer.reponse)
        return _hangup(resp, GOODBYE)
    _say(resp, answer.reponse)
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


async def _close(sid: str, duree_s: int | None) -> None:
    """Fin d'appel : attend la réponse en cours (raccroché pendant la rédaction), puis rédige le récap."""
    pending = _PENDING.pop(sid, None)
    if pending is not None:
        try:
            _record(sid, await asyncio.wait_for(pending[1], timeout=90))
        except Exception:
            log.exception("voice: réponse perdue après raccroché (%s)", sid)
    await callbacks.finaliser(sid, duree_s)


@router.post("/api/voice/status")
async def status(request: Request) -> Response:
    params = await _params(request)
    if params is None:
        return _refused()
    sid = params.get("CallSid", "")
    if params.get("CallStatus") in _END_STATUSES and sid in callbacks.RAPPELS:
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
    """Bandeau de démo : numéro de la ligne, appel navigateur possible, clients à incarner."""
    vapi_key, vapi_assistant = os.environ.get("VAPI_PUBLIC_KEY"), os.environ.get("VAPI_ASSISTANT_ID")
    vapi = {"public_key": vapi_key, "assistant_id": vapi_assistant} if vapi_key and vapi_assistant else None
    return {
        "numero": os.environ.get("TWILIO_VOICE_NUMBER") or os.environ.get("VAPI_PHONE_NUMBER") or None,
        "navigateur": _browser_ready() or vapi is not None,
        "vapi": vapi,  # appel navigateur par Vapi (clé publique, faite pour le navigateur)
        "clients_exemples": [{"nom": c["nom"], "site": c["site"]} for c in demo_clients()[:3]],
    }


@router.get("/api/voice/token")
async def voice_token() -> dict:
    """Jeton d'une heure pour appeler la ligne depuis le navigateur (sortant seulement)."""
    if not _browser_ready():
        raise HTTPException(status_code=503, detail="browser calling is not configured")
    env = {k: os.environ[k] for k in _BROWSER_VARS}
    token = AccessToken(env["TWILIO_ACCOUNT_SID"], env["TWILIO_API_KEY_SID"], env["TWILIO_API_KEY_SECRET"],
                        identity=f"demo-{secrets.token_hex(4)}", ttl=3600)
    token.add_grant(VoiceGrant(outgoing_application_sid=env["TWILIO_TWIML_APP_SID"], incoming_allow=False))
    jwt = token.to_jwt()
    return {"token": jwt.decode() if isinstance(jwt, bytes) else jwt}
