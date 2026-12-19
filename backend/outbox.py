"""Outbox : tout envoi part vers le destinataire démo, jamais vers un contact du jeu de données.

E-mail, dans cet ordre : RESEND_API_KEY ou BREVO_API_KEY (API HTTPS ; obligatoire sur Railway, qui bloque le
SMTP sur les plans gratuits), sinon SMTP_URL (smtp://user:motdepasse@hote:587 ou smtps://...:465).
EMAIL_FROM : expéditeur (« Nom <adresse> » ou adresse) ; obligatoire pour Brevo (adresse vérifiée chez Brevo),
facultatif pour Resend (défaut : onboarding@resend.dev, qui n'écrit qu'à l'adresse du compte Resend).
WhatsApp via Twilio.
Un canal non configuré ou un envoi en échec donne livre=False avec l'erreur : jamais de faux succès.
La config est lue au moment de l'appel (les tests la remplacent à la volée).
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


class CanalNonConfigure(Exception):
    pass


def _api_error(provider: str, r: httpx.Response) -> RuntimeError:
    try:
        detail = r.json().get("message") or r.text
    except ValueError:
        detail = r.text
    return RuntimeError(f"{provider} a refusé l'envoi (HTTP {r.status_code}) : {str(detail)[:160]}")


def _send_resend(key: str, to: str, subject: str, body: str) -> None:
    sender = os.environ.get("EMAIL_FROM", "").strip() or "Brévane (démo) <onboarding@resend.dev>"
    r = httpx.post("https://api.resend.com/emails", headers={"Authorization": f"Bearer {key}"}, timeout=20,
                   json={"from": sender, "to": [to], "subject": subject, "text": body})
    if r.status_code >= 400:
        raise _api_error("Resend", r)


def _send_brevo(key: str, to: str, subject: str, body: str) -> None:
    name, address = parseaddr(os.environ.get("EMAIL_FROM", "").strip())
    if not address:
        raise CanalNonConfigure("EMAIL_FROM absent : Brevo exige une adresse d'expéditeur vérifiée")
    r = httpx.post("https://api.brevo.com/v3/smtp/email", headers={"api-key": key}, timeout=20,
                   json={"sender": {"name": name or "Brévane (démo)", "email": address}, "to": [{"email": to}],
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
        raise CanalNonConfigure("canal e-mail non configuré (ni RESEND_API_KEY, ni BREVO_API_KEY, ni SMTP_URL)")
    u = urlparse(url)
    if not u.hostname:
        raise CanalNonConfigure("SMTP_URL invalide : hôte manquant")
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
        raise CanalNonConfigure("canal WhatsApp non configuré (identifiants Twilio absents)")
    from twilio.rest import Client

    def wa(n: str) -> str:
        return n if n.startswith("whatsapp:") else f"whatsapp:{n}"

    Client(sid, token).messages.create(from_=wa(sender), to=wa(to), body=body)


async def send(canal: Literal["email", "whatsapp"], destinataire_prevu: str, objet: str, corps: str,
               action_id: str | None = None, auto: bool = False) -> OutboxMessage:
    demo = (config.DEMO_EMAIL if canal == "email" else config.DEMO_WHATSAPP).strip()
    livre, erreur = False, None
    if not demo:
        erreur = f"destinataire démo non configuré ({'DEMO_EMAIL' if canal == 'email' else 'DEMO_WHATSAPP'})"
    else:
        entete = f"[Mode démo Brévane] Message destiné à {destinataire_prevu}, redirigé vers l'adresse de démonstration.\n\n"
        try:
            if canal == "email":
                await asyncio.to_thread(_send_email, demo, f"[Démo] {objet}", entete + corps)
            else:
                await asyncio.to_thread(_send_whatsapp, demo, f"{entete}*{objet}*\n{corps}")
            livre = True
        except CanalNonConfigure as e:
            erreur = str(e)
        except Exception as e:  # réseau, authentification, refus du serveur : on garde la trace, sans faux succès
            erreur = f"échec de l'envoi : {e or type(e).__name__}"
    msg = OutboxMessage(
        id=f"MSG-{next(_SEQ):04d}", canal=canal, destinataire_prevu=destinataire_prevu, destinataire_demo=demo,
        objet=objet, corps=corps, action_id=action_id, envoye_le=datetime.now(), livre=livre, erreur=erreur, auto=auto,
    )
    OUTBOX.append(msg)
    return msg
