"""WhatsApp channel (Twilio sandbox): the same agent as the web chat, behind a signed webhook."""
import asyncio
import logging
import os

from fastapi import APIRouter, Request, Response
from twilio.request_validator import RequestValidator
from twilio.twiml.messaging_response import MessagingResponse

from backend.agent.agent import respond
from backend.engine.data import get_data
from backend.engine.identity import find_by_phone, get_client, normalize_phone
from backend.models import AgentReply, AgentRequest

log = logging.getLogger(__name__)
router = APIRouter()

WAIT_S = 12.0  # Twilio gives up on a webhook after 15 s: past this, the answer comes in two steps.
HOLDING_MSG = "I'm looking at your account, I'll get back to you in a moment."
ERROR_MSG = "I'm passing your request on to an advisor, who will get back to you shortly."
_PENDING: set[asyncio.Task] = set()


def demo_phone_map() -> dict[str, str]:
    """DEMO_PHONE_MAP="number=client_id,number=client_id": the team's phones -> real customers of the dataset."""
    out: dict[str, str] = {}
    for pair in (os.environ.get("DEMO_PHONE_MAP") or "").split(","):
        if "=" in pair:
            number, client_id = pair.split("=", 1)
            phone = normalize_phone(number)
            if phone and client_id.strip():
                out[phone] = client_id.strip()
    return out


def _signed_url(request: Request) -> str:
    """The URL Twilio signed: the public URL (behind the proxy), not the container's internal URL."""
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
    return found[0].id if len(found) == 1 else None  # shared or unknown number: the agent asks


def _reply_text(reply: AgentReply) -> str:
    base = (os.environ.get("PUBLIC_URL") or "").rstrip("/")
    if reply.quote and base:
        return f"{reply.answer}\nYour quote: {base}/quote/{reply.quote.id}"
    return reply.answer


def _twiml(text: str) -> Response:
    resp = MessagingResponse()
    resp.message(text)
    return Response(content=str(resp), media_type="application/xml")


async def _send_later(task: asyncio.Task, sender: str) -> None:
    """Late answer: sent through the outbox (demo recipient), never directly."""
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
    await send("whatsapp", sender, "Reply from Brévane customer service", _reply_text(reply))


@router.post("/api/whatsapp")
async def whatsapp_webhook(request: Request) -> Response:
    form = await request.form()
    params = {k: str(v) for k, v in form.items()}
    token = os.environ.get("TWILIO_AUTH_TOKEN", "")
    signature = request.headers.get("X-Twilio-Signature", "")
    if not token or not signature or not RequestValidator(token).validate(_signed_url(request), params, signature):
        return Response(status_code=403, content="invalid signature")

    sender = params.get("From", "")
    body = params.get("Body", "").strip()
    if not sender or not body:
        return _twiml("Hello, tell us what you need in a few words.")
    phone = normalize_phone(sender.removeprefix("whatsapp:"))
    req = AgentRequest(session_id=sender, message=body, client_id=_client_for(phone), channel="whatsapp",
                       phone=phone or None)

    task = asyncio.create_task(respond(req))
    done, _ = await asyncio.wait({task}, timeout=WAIT_S)
    if task in done:
        if task.exception() is not None:
            log.error("whatsapp: agent error", exc_info=task.exception())
            return _twiml(ERROR_MSG)
        return _twiml(_reply_text(task.result()))
    follow = asyncio.create_task(_send_later(task, sender))
    _PENDING.add(follow)
    follow.add_done_callback(_PENDING.discard)
    return _twiml(HOLDING_MSG)


def _mask(phone: str) -> str:
    return f"{phone[:2]} •• •• •• {phone[-2:]}" if len(phone) == 10 else "••"


@router.get("/api/demo/whatsapp")
async def demo_whatsapp() -> dict:
    """Demo table shown in the UI: which team phone plays which real customer (numbers masked)."""
    d = get_data()
    rows = []
    for phone, client_id in demo_phone_map().items():
        ref = get_client(d, client_id)
        if ref:
            rows.append({"number": _mask(phone), "client_id": ref.id, "client_name": ref.name, "site": ref.site})
    number = (os.environ.get("TWILIO_WHATSAPP_FROM") or "").removeprefix("whatsapp:") or None
    return {"whatsapp_number": number, "mappings": rows}
