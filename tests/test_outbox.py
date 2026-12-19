from backend import config
from backend.outbox import OUTBOX, send


async def test_outbox_redirects_to_demo(monkeypatch):
    monkeypatch.delenv("SMTP_URL", raising=False)  # aucun envoi réel pendant les tests
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    m = await send("email", "vrai.client@restaurant.fr", "Objet", "Corps")
    assert m.destinataire_demo == "demo@example.org" and m.destinataire_prevu == "vrai.client@restaurant.fr"
    assert m in OUTBOX


async def test_outbox_unconfigured_channel_is_not_success(monkeypatch):
    monkeypatch.delenv("SMTP_URL", raising=False)
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    m = await send("email", "x@y.fr", "o", "c")
    assert m.livre is False and m.erreur


async def test_outbox_without_demo_recipient_never_uses_real_one(monkeypatch):
    monkeypatch.setattr(config, "DEMO_WHATSAPP", "")
    m = await send("whatsapp", "+33639982495", "o", "c")
    assert m.livre is False and m.destinataire_demo == "" and "DEMO_WHATSAPP" in m.erreur


async def test_outbox_keeps_history(monkeypatch):
    monkeypatch.delenv("SMTP_URL", raising=False)
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    m = await send("email", "a@b.fr", "o", "c", action_id="rec-TEST")
    assert OUTBOX[-1].id == m.id and m.action_id == "rec-TEST"
