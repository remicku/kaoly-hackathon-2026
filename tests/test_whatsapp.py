import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from backend.agent import whatsapp
from backend.models import AgentReply

URL = "http://testserver/api/whatsapp"
TOKEN = "test-token"


@pytest.fixture
def wa(monkeypatch):
    """Client HTTP sur le seul routeur WhatsApp, agent remplacé par un double qui enregistre la requête reçue."""
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", TOKEN)
    monkeypatch.delenv("PUBLIC_URL", raising=False)
    monkeypatch.setenv("DEMO_PHONE_MAP", "06 11 22 33 44=411LY0136")
    seen = []

    async def fake_repondre(req):
        seen.append(req)
        return AgentReply(session_id=req.session_id, reponse="Le technicien passe mercredi.", outils_appeles=[],
                          escalade=False)

    monkeypatch.setattr(whatsapp, "repondre", fake_repondre)
    app = FastAPI()
    app.include_router(whatsapp.router)
    return TestClient(app), seen


def _post(client, params, signature=None):
    sig = RequestValidator(TOKEN).compute_signature(URL, params) if signature is None else signature
    return client.post("/api/whatsapp", data=params, headers={"X-Twilio-Signature": sig})


def test_missing_signature_is_403(wa):
    client, seen = wa
    r = client.post("/api/whatsapp", data={"From": "whatsapp:+33611223344", "Body": "toujours personne ??"})
    assert r.status_code == 403 and seen == []


def test_invalid_signature_is_403(wa):
    client, seen = wa
    r = _post(client, {"From": "whatsapp:+33611223344", "Body": "toujours personne ??"}, signature="faux")
    assert r.status_code == 403 and seen == []


def test_valid_message_answers_in_twiml_with_demo_client(wa):
    client, seen = wa
    r = _post(client, {"From": "whatsapp:+33611223344", "Body": "toujours personne ??"})
    assert r.status_code == 200 and "xml" in r.headers["content-type"]
    assert "<Message>Le technicien passe mercredi.</Message>" in r.text
    req = seen[0]
    assert req.canal == "whatsapp" and req.session_id == "whatsapp:+33611223344"
    assert req.client_id == "411LY0136" and req.message == "toujours personne ??"


def test_dataset_phone_resolves_client(wa):
    client, seen = wa
    _post(client, {"From": "whatsapp:+33639981245", "Body": "bonjour"})
    assert seen[0].client_id == "CLI-10000"


def test_shared_phone_leaves_identification_to_agent(wa):
    client, seen = wa
    _post(client, {"From": "whatsapp:+33639982495", "Body": "bonjour"})
    assert seen[0].client_id is None and seen[0].telephone == "0639982495"


def test_slow_agent_gets_holding_reply(wa, monkeypatch):
    client, _ = wa

    async def slow(req):
        await asyncio.sleep(0.5)
        return AgentReply(session_id=req.session_id, reponse="tard", outils_appeles=[], escalade=False)

    monkeypatch.setattr(whatsapp, "repondre", slow)
    monkeypatch.setattr(whatsapp, "WAIT_S", 0.05)
    r = _post(client, {"From": "whatsapp:+33611223344", "Body": "il arrive quand ?"})
    assert r.status_code == 200 and "un instant" in r.text and "tard" not in r.text


def test_demo_table_masks_numbers(wa):
    client, _ = wa
    table = client.get("/api/demo/whatsapp").json()
    assert table["correspondances"][0]["client_id"] == "411LY0136"
    assert "22 33" not in table["correspondances"][0]["numero"] and table["correspondances"][0]["numero"].endswith("44")


def test_demo_table_empty_when_not_configured(wa, monkeypatch):
    client, _ = wa
    monkeypatch.delenv("DEMO_PHONE_MAP")
    monkeypatch.delenv("TWILIO_WHATSAPP_FROM", raising=False)
    assert client.get("/api/demo/whatsapp").json() == {"numero_whatsapp": None, "correspondances": []}
