"""Canal WhatsApp (sandbox Twilio) : le même agent que le chat web, branché sur un webhook signé."""
import asyncio
import logging
import os

from fastapi import APIRouter, Request, Response
from twilio.request_validator import RequestValidator
from twilio.twiml.messaging_response import MessagingResponse

from backend.agent.agent import repondre
from backend.engine.data import get_data
from backend.engine.identity import find_by_phone, get_client, normalize_phone
from backend.models import AgentReply, AgentRequest

log = logging.getLogger(__name__)
router = APIRouter()

WAIT_S = 12.0  # Twilio abandonne un webhook au bout de 15 s : au-delà, on répond en deux temps.
HOLDING_MSG = "Je regarde votre dossier, je vous réponds dans un instant."
ERROR_MSG = "Je transmets votre demande à un conseiller, qui revient vers vous rapidement."
_PENDING: set[asyncio.Task] = set()


def demo_phone_map() -> dict[str, str]:
    """DEMO_PHONE_MAP="numero=client_id,numero=client_id" : téléphones de l'équipe -> vrais clients du jeu de données."""
    out: dict[str, str] = {}
    for pair in (os.environ.get("DEMO_PHONE_MAP") or "").split(","):
        if "=" in pair:
            numero, client_id = pair.split("=", 1)
            phone = normalize_phone(numero)
            if phone and client_id.strip():
                out[phone] = client_id.strip()
    return out


def _signed_url(request: Request) -> str:
    """L'URL que Twilio a signée : l'URL publique (derrière le proxy du Space), pas l'URL interne du conteneur."""
    base = (os.environ.get("PUBLIC_URL") or "").rstrip("/")
    if not base:
        proto = request.headers.get("x-forwarded-proto", request.url.scheme)
        host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
        base = f"{proto}://{host}"
    query = f"?{request.url.query}" if request.url.query else ""
    return f"{base}{request.url.path}{query}"


def _client_for(phone: str) -> str | None:
    d = get_data()
    client_id = demo_phone_map().get(phone)
    if client_id and get_client(d, client_id):
        return client_id
    found = find_by_phone(d, phone)
    return found[0].id if len(found) == 1 else None  # numéro partagé ou inconnu : l'agent pose la question


def _texte(reply: AgentReply) -> str:
    base = (os.environ.get("PUBLIC_URL") or "").rstrip("/")
    if reply.devis and base:
        return f"{reply.reponse}\nVotre devis : {base}/devis/{reply.devis.id}"
    return reply.reponse


def _twiml(texte: str) -> Response:
    resp = MessagingResponse()
    resp.message(texte)
    return Response(content=str(resp), media_type="application/xml")


async def _send_later(task: asyncio.Task, sender: str) -> None:
    """Réponse tardive : envoyée par l'outbox (destinataire démo), jamais directement."""
    try:
        reply = await task
    except Exception:
        log.exception("whatsapp: agent failed after holding reply")
        return
    try:
        from backend.outbox import send
    except ImportError:
        log.warning("whatsapp: late reply not sent, outbox not available yet")
        return
    await send("whatsapp", sender, "Réponse du service client Brévane", _texte(reply))


@router.post("/api/whatsapp")
async def whatsapp_webhook(request: Request) -> Response:
    form = await request.form()
    params = {k: str(v) for k, v in form.items()}
    token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    signature = request.headers.get("X-Twilio-Signature", "")
    if not token or not signature or not RequestValidator(token).validate(_signed_url(request), params, signature):
        return Response(status_code=403, content="signature invalide")

    sender = params.get("From", "")
    body = params.get("Body", "").strip()
    if not sender or not body:
        return _twiml("Bonjour, écrivez-nous votre demande en quelques mots.")
    phone = normalize_phone(sender.removeprefix("whatsapp:"))
    req = AgentRequest(session_id=sender, message=body, client_id=_client_for(phone), canal="whatsapp",
                       telephone=phone or None)

    task = asyncio.create_task(repondre(req))
    done, _ = await asyncio.wait({task}, timeout=WAIT_S)
    if task in done:
        if task.exception() is not None:
            log.error("whatsapp: agent error", exc_info=task.exception())
            return _twiml(ERROR_MSG)
        return _twiml(_texte(task.result()))
    follow = asyncio.create_task(_send_later(task, sender))
    _PENDING.add(follow)
    follow.add_done_callback(_PENDING.discard)
    return _twiml(HOLDING_MSG)


def _mask(phone: str) -> str:
    return f"{phone[:2]} •• •• •• {phone[-2:]}" if len(phone) == 10 else "••"


@router.get("/api/demo/whatsapp")
async def demo_whatsapp() -> dict:
    """Table de démo affichée dans l'UI : quel téléphone de l'équipe joue quel vrai client (numéros masqués)."""
    d = get_data()
    rows = []
    for phone, client_id in demo_phone_map().items():
        ref = get_client(d, client_id)
        if ref:
            rows.append({"numero": _mask(phone), "client_id": ref.id, "client_nom": ref.nom, "site": ref.site})
    numero = (os.environ.get("TWILIO_WHATSAPP_FROM") or "").removeprefix("whatsapp:") or None
    return {"numero_whatsapp": numero, "correspondances": rows}
