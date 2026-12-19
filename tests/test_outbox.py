from backend import config
from backend.outbox import OUTBOX, send


async def test_outbox_redirects_to_demo(monkeypatch):
    monkeypatch.delenv("SMTP_URL", raising=False)  # no real sending during the tests
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    m = await send("email", "real.customer@restaurant.fr", "Subject", "Body")
    assert m.demo_recipient == "demo@example.org" and m.intended_recipient == "real.customer@restaurant.fr"
    assert m in OUTBOX


async def test_outbox_unconfigured_channel_is_not_success(monkeypatch):
    monkeypatch.delenv("SMTP_URL", raising=False)
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    m = await send("email", "x@y.fr", "o", "c")
    assert m.delivered is False and m.error


async def test_outbox_without_demo_recipient_never_uses_real_one(monkeypatch):
    monkeypatch.setattr(config, "DEMO_WHATSAPP", "")
    m = await send("whatsapp", "+33639982495", "o", "c")
    assert m.delivered is False and m.demo_recipient == "" and "DEMO_WHATSAPP" in m.error


async def test_outbox_keeps_history(monkeypatch):
    monkeypatch.delenv("SMTP_URL", raising=False)
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    m = await send("email", "a@b.fr", "o", "c", action_id="rec-TEST")
    assert OUTBOX[-1].id == m.id and m.action_id == "rec-TEST"


class _Resp:
    def __init__(self, status, payload):
        self.status_code, self._payload, self.text = status, payload, str(payload)

    def json(self):
        return self._payload


async def test_email_via_resend_api(monkeypatch):
    from backend import outbox

    calls = []
    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.delenv("BREVO_API_KEY", raising=False)
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    monkeypatch.setattr(outbox.httpx, "post", lambda url, **kw: calls.append((url, kw)) or _Resp(200, {"id": "x"}))
    m = await send("email", "real.customer@restaurant.fr", "Reminder", "Hello")
    assert m.delivered is True and calls[0][0] == "https://api.resend.com/emails"
    assert calls[0][1]["json"]["to"] == ["demo@example.org"] and "real.customer" not in str(calls[0][1]["json"]["to"])


async def test_email_api_refusal_is_reported(monkeypatch):
    from backend import outbox

    monkeypatch.setenv("RESEND_API_KEY", "re_test")
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    monkeypatch.setattr(outbox.httpx, "post", lambda url, **kw: _Resp(403, {"message": "domain not verified"}))
    m = await send("email", "x@y.fr", "o", "c")
    assert m.delivered is False and "Resend" in m.error and "403" in m.error


async def test_brevo_needs_a_sender(monkeypatch):
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setenv("BREVO_API_KEY", "xkeysib")
    monkeypatch.delenv("EMAIL_FROM", raising=False)
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    m = await send("email", "x@y.fr", "o", "c")
    assert m.delivered is False and "EMAIL_FROM" in m.error


async def test_daily_email_cap_refuses_without_calling_the_api(monkeypatch):
    from backend import outbox

    sent = []
    monkeypatch.setattr(outbox, "OUTBOX", [])
    monkeypatch.setenv("EMAIL_DAILY_CAP", "1")
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    monkeypatch.setattr(outbox, "_send_email", lambda to, subject, body: sent.append(to))
    assert (await outbox.send("email", "a@x.fr", "1", "corps")).delivered
    m = await outbox.send("email", "b@x.fr", "2", "corps")
    assert not m.delivered and "EMAIL_DAILY_CAP" in m.error and len(sent) == 1


async def test_public_deployment_hides_the_demo_address(monkeypatch):
    from backend import outbox

    monkeypatch.setattr(outbox, "OUTBOX", [])
    monkeypatch.setenv("DEMO_EMAIL_DISPLAYED", "the demo inbox")
    monkeypatch.setattr(config, "DEMO_EMAIL", "me@personal.fr")
    monkeypatch.setattr(outbox, "_send_email", lambda to, subject, body: (_ for _ in ()).throw(
        RuntimeError(f"Resend refused the e-mail (HTTP 403): you can only send to {to}")))
    m = await outbox.send("email", "client@resto.fr", "Subject", "Body")
    assert not m.delivered and "the demo inbox" in m.error and "me@personal.fr" not in m.model_dump_json()
