"""Outbox: every message goes to the demo recipient, never to a contact from the dataset.

E-mail, in this order: RESEND_API_KEY or BREVO_API_KEY (HTTPS API; required on Railway, which blocks
SMTP on free plans), otherwise SMTP_URL (smtp://user:password@host:587 or smtps://...:465).
EMAIL_FROM: sender ("Name <address>" or an address); required for Brevo (an address verified in Brevo),
optional for Resend (default: onboarding@resend.dev, which only delivers to the Resend account's address).
WhatsApp through Twilio.
A channel that is not configured or a failed send gives delivered=False with the error: never a fake success.
DEMO_EMAIL_DISPLAYED (optional, for a public deployment): what the interface shows instead of DEMO_EMAIL,
including in an error message that would quote it; the real address then never leaves the server. Empty (run
locally): the interface shows the real address, the tester's own.
EMAIL_DAILY_CAP (default 50) caps the e-mails actually sent per day, under Resend's free quota
(100 a day): past it, the send is refused here, without calling the API.
The configuration is read at call time (tests replace it on the fly).
"""
import asyncio
import itertools
import os
import smtplib
from email.utils import parseaddr
from datetime import datetime
from email.message import EmailMessage
from typing import Literal
from urllib.parse import unquote, urlparse

import httpx

from backend import config
from backend.models import OutboxMessage

OUTBOX: list[OutboxMessage] = []
_SEQ = itertools.count(1)


def mask(m: OutboxMessage) -> OutboxMessage:
    """Replaces the real demo address with DEMO_EMAIL_DISPLAYED when it is set, in the error too (history already
    saved included)."""
    label = os.environ.get("DEMO_EMAIL_DISPLAYED", "").strip() if m.channel == "email" else ""
    real = m.demo_recipient
    if label and real and real != label:
        m.demo_recipient = label
        m.error = m.error.replace(real, label) if m.error else m.error
    return m


class ChannelNotConfigured(Exception):
    pass


def _daily_cap() -> int:
    return max(0, int(os.environ.get("EMAIL_DAILY_CAP") or 50))


def emails_left_today() -> int:
    """E-mails that can still go out today (the server's real date, not the demo date)."""
    today = datetime.now().date()
    sent = sum(1 for m in OUTBOX if m.channel == "email" and m.delivered and m.sent_at.date() == today)
    return max(0, _daily_cap() - sent)


def daily_cap_reached() -> str:
    return f"daily e-mail cap reached ({_daily_cap()} a day, EMAIL_DAILY_CAP): sending resumes tomorrow"


def _api_error(provider: str, r: httpx.Response) -> RuntimeError:
    try:
        detail = r.json().get("message") or r.text
    except ValueError:
        detail = r.text
    return RuntimeError(f"{provider} refused the e-mail (HTTP {r.status_code}): {str(detail)[:160]}")


def _send_resend(key: str, to: str, subject: str, body: str) -> None:
    sender = os.environ.get("EMAIL_FROM", "").strip() or "Brévane (demo) <onboarding@resend.dev>"
    r = httpx.post("https://api.resend.com/emails", headers={"Authorization": f"Bearer {key}"}, timeout=20,
                   json={"from": sender, "to": [to], "subject": subject, "text": body})
    if r.status_code >= 400:
        raise _api_error("Resend", r)


def _send_brevo(key: str, to: str, subject: str, body: str) -> None:
    name, address = parseaddr(os.environ.get("EMAIL_FROM", "").strip())
    if not address:
        raise ChannelNotConfigured("EMAIL_FROM missing: Brevo requires a verified sender address")
    r = httpx.post("https://api.brevo.com/v3/smtp/email", headers={"api-key": key}, timeout=20,
                   json={"sender": {"name": name or "Brévane (demo)", "email": address}, "to": [{"email": to}],
                         "subject": subject, "textContent": body})
    if r.status_code >= 400:
        raise _api_error("Brevo", r)


def _send_email(to: str, subject: str, body: str) -> None:
    if key := os.environ.get("RESEND_API_KEY", "").strip():
        return _send_resend(key, to, subject, body)
    if key := os.environ.get("BREVO_API_KEY", "").strip():
        return _send_brevo(key, to, subject, body)
    url = os.environ.get("SMTP_URL", "").strip()
    if not url:
        raise ChannelNotConfigured("e-mail channel not configured (no RESEND_API_KEY, BREVO_API_KEY or SMTP_URL)")
    u = urlparse(url)
    if not u.hostname:
        raise ChannelNotConfigured("invalid SMTP_URL: missing host")
    user, password = unquote(u.username or ""), unquote(u.password or "")
    msg = EmailMessage()
    msg["From"] = os.environ.get("SMTP_FROM") or (user if "@" in user else to)
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    if u.scheme == "smtps":
        with smtplib.SMTP_SSL(u.hostname, u.port or 465, timeout=20) as s:
            if user:
                s.login(user, password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(u.hostname, u.port or 587, timeout=20) as s:
            s.ehlo()
            if s.has_extn("starttls"):
                s.starttls()
                s.ehlo()
            if user:
                s.login(user, password)
            s.send_message(msg)


def _send_whatsapp(to: str, body: str) -> None:
    sid = os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
    token = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
    sender = os.environ.get("TWILIO_WHATSAPP_FROM", "").strip()
    if not (sid and token and sender):
        raise ChannelNotConfigured("WhatsApp channel not configured (no Twilio credentials)")
    from twilio.rest import Client

    def wa(n: str) -> str:
        return n if n.startswith("whatsapp:") else f"whatsapp:{n}"

    Client(sid, token).messages.create(from_=wa(sender), to=wa(to), body=body)


async def send(channel: Literal["email", "whatsapp"], intended_recipient: str, subject: str, body: str,
               action_id: str | None = None, auto: bool = False) -> OutboxMessage:
    demo_address = (config.DEMO_EMAIL if channel == "email" else config.DEMO_WHATSAPP).strip()
    delivered, error = False, None
    if not demo_address:
        error = f"demo recipient not configured ({'DEMO_EMAIL' if channel == 'email' else 'DEMO_WHATSAPP'})"
    elif channel == "email" and emails_left_today() == 0:
        error = daily_cap_reached()
    else:
        header = f"[Brévane demo mode] Message meant for {intended_recipient}, redirected to the demo address.\n\n"
        try:
            if channel == "email":
                await asyncio.to_thread(_send_email, demo_address, f"[Demo] {subject}", header + body)
            else:
                await asyncio.to_thread(_send_whatsapp, demo_address, f"{header}*{subject}*\n{body}")
            delivered = True
        except ChannelNotConfigured as e:
            error = str(e)
        except Exception as e:  # network, authentication, refused by the server: keep the trace, no fake success
            error = f"sending failed: {e or type(e).__name__}"
    msg = mask(OutboxMessage(
        id=f"MSG-{next(_SEQ):04d}", channel=channel, intended_recipient=intended_recipient, demo_recipient=demo_address,
        subject=subject, body=body, action_id=action_id, sent_at=datetime.now(), delivered=delivered, error=error, auto=auto,
    ))
    OUTBOX.append(msg)
    return msg
