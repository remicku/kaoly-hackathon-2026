"""Outbox : tout envoi part vers le destinataire démo, jamais vers un contact du jeu de données.

E-mail via SMTP_URL (smtp://user:motdepasse@hote:587 ou smtps://...:465), WhatsApp via Twilio.
Un canal non configuré ou un envoi en échec donne livre=False avec l'erreur : jamais de faux succès.
La config est lue au moment de l'appel (les tests la remplacent à la volée).
"""
import asyncio
import itertools
import os
import smtplib
from datetime import datetime
from email.message import EmailMessage
from typing import Literal
from urllib.parse import unquote, urlparse

from backend import config
from backend.models import OutboxMessage

OUTBOX: list[OutboxMessage] = []
_SEQ = itertools.count(1)


class CanalNonConfigure(Exception):
    pass


def _send_email(to: str, subject: str, body: str) -> None:
    url = os.environ.get("SMTP_URL", "").strip()
    if not url:
        raise CanalNonConfigure("canal e-mail non configuré (SMTP_URL absent)")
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
               action_id: str | None = None) -> OutboxMessage:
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
        objet=objet, corps=corps, action_id=action_id, envoye_le=datetime.now(), livre=livre, erreur=erreur,
    )
    OUTBOX.append(msg)
    return msg
