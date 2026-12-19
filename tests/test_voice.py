import asyncio
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from twilio.request_validator import RequestValidator

from backend.agent.agent import UNAVAILABLE_MSG
from backend.agent import callbacks, voice
from backend.models import AgentReply

BASE = "http://testserver"
TOKEN = "test-token"
SID = "CA-voice-1"


@pytest.fixture
def tw(monkeypatch, data):
    """Voice router alone, empty call-back queue, agent replaced by a double that counts its calls."""
    monkeypatch.setenv("TWILIO_AUTH_TOKEN", TOKEN)
    monkeypatch.delenv("PUBLIC_URL", raising=False)
    monkeypatch.setattr(callbacks, "CALLBACKS", {})
    monkeypatch.setattr(voice, "_PENDING", {})
    seen = []
    state = {"reply": AgentReply(session_id="x", answer="The technician comes on Wednesday.", tools_called=[],
                                 escalated=False), "delay": 0.0}

    async def fake_respond(req):
        seen.append(req)
        await asyncio.sleep(state["delay"])
        return state["reply"].model_copy(update={"session_id": req.session_id})

    async def fake_draft_text(system, context, max_tokens=2000):
        return "Reason: breakdown\nSummary: no more cooling, call the customer back."

    monkeypatch.setattr(voice, "respond", fake_respond)
    monkeypatch.setattr(callbacks.llm, "draft_text", fake_draft_text)
    app = FastAPI()
    app.include_router(voice.router)
    with TestClient(app) as client:
        yield client, seen, state


def _post(client, path, params, signature=None):
    sig = RequestValidator(TOKEN).compute_signature(BASE + path, params) if signature is None else signature
    return client.post(path, data=params, headers={"X-Twilio-Signature": sig})


def _incoming(client):
    return _post(client, "/api/voice/incoming", {"CallSid": SID, "From": "+33639987874"})


def test_unsigned_voice_webhook_is_refused(tw):
    client, seen, _ = tw
    r = client.post("/api/voice/incoming", data={"CallSid": SID, "From": "+33639987874"})
    assert r.status_code == 403 and callbacks.CALLBACKS == {}


def test_incoming_greets_and_listens(tw):
    client, _, _ = tw
    r = _incoming(client)
    assert r.status_code == 200 and "Gather" in r.text and "en-US" in r.text
    assert voice.GREETING in r.text and "/api/voice/silence?n=1" in r.text
    card = callbacks.CALLBACKS[SID]
    assert card.status == "in_progress" and card.client.id == "CLI-10756"


def test_turn_then_reply_speaks_agent_answer(tw):
    client, seen, _ = tw
    _incoming(client)
    r = _post(client, "/api/voice/turn", {"CallSid": SID, "SpeechResult": "When is the technician coming?"})
    assert "/api/voice/reply" in r.text
    r = _post(client, "/api/voice/reply", {"CallSid": SID})
    assert "The technician comes on Wednesday." in r.text and "Gather" in r.text
    assert seen[0].channel == "phone" and seen[0].session_id == f"voice:{SID}" and seen[0].client_id == "CLI-10756"
    assert [x.speaker for x in callbacks.CALLBACKS[SID].transcription] == ["client", "ai"]


def test_slow_agent_gets_pause_and_redirect(tw, monkeypatch):
    client, _, state = tw
    monkeypatch.setattr(voice, "REPLY_WAIT_S", 0.01)
    state["delay"] = 0.5
    _incoming(client)
    _post(client, "/api/voice/turn", {"CallSid": SID, "SpeechResult": "My invoice?"})
    r = _post(client, "/api/voice/reply", {"CallSid": SID})
    assert "Pause" in r.text and "/api/voice/reply" in r.text and "Hangup" not in r.text
    assert len(callbacks.CALLBACKS[SID].transcription) == 1


def test_second_silence_hangs_up(tw):
    client, _, _ = tw
    _incoming(client)
    r = _post(client, "/api/voice/silence?n=1", {"CallSid": SID})
    assert "I'm listening." in r.text and "Gather" in r.text and "n=2" in r.text
    r = _post(client, "/api/voice/silence?n=2", {"CallSid": SID})
    assert voice.GOODBYE in r.text and "Hangup" in r.text


def test_ticket_keeps_the_call_going(tw):
    """A ticket opened during the call does not end it: the AI keeps listening, the call-back is announced at the end."""
    client, _, state = tw
    state["reply"] = AgentReply(session_id="x", answer="That must be stressful. Since when is it warm?",
                                tools_called=["open_ticket"], escalated=True, ticket="TCK-9")
    _incoming(client)
    _post(client, "/api/voice/turn", {"CallSid": SID, "SpeechResult": "No more cooling, it's urgent"})
    r = _post(client, "/api/voice/reply", {"CallSid": SID})
    assert "Gather" in r.text and "Hangup" not in r.text
    assert callbacks.CALLBACKS[SID].ticket == "TCK-9"


def test_agent_down_hangs_up(tw):
    client, _, state = tw
    state["reply"] = AgentReply(session_id="x", answer=UNAVAILABLE_MSG, tools_called=[],
                                escalated=True, ticket="TCK-9")
    _incoming(client)
    _post(client, "/api/voice/turn", {"CallSid": SID, "SpeechResult": "No more cooling"})
    r = _post(client, "/api/voice/reply", {"CallSid": SID})
    assert "Hangup" in r.text and "Gather" not in r.text


def test_status_completed_closes_card(tw):
    client, _, _ = tw
    _incoming(client)
    r = _post(client, "/api/voice/status", {"CallSid": SID, "CallStatus": "completed", "CallDuration": "64"})
    assert r.status_code == 200
    card = callbacks.CALLBACKS[SID]
    for _ in range(100):
        if card.recap:
            break
        time.sleep(0.02)
    assert card.status == "to_call_back" and card.duration_s == 64 and card.reason == "breakdown"


def test_hangup_mid_reply_still_records_answer(tw):
    client, _, state = tw
    state["delay"] = 0.2
    _incoming(client)
    _post(client, "/api/voice/turn", {"CallSid": SID, "SpeechResult": "My invoice?"})
    _post(client, "/api/voice/status", {"CallSid": SID, "CallStatus": "completed", "CallDuration": "12"})
    card = callbacks.CALLBACKS[SID]
    for _ in range(100):
        if card.recap:
            break
        time.sleep(0.02)
    assert [x.speaker for x in card.transcription] == ["client", "ai"] and card.status == "to_call_back"


def test_replayed_turn_runs_agent_once(tw):
    client, seen, state = tw
    state["delay"] = 0.2
    _incoming(client)
    params = {"CallSid": SID, "SpeechResult": "When is the technician coming?"}
    _post(client, "/api/voice/turn", params)
    _post(client, "/api/voice/turn", params)
    assert len(seen) == 1 and len(callbacks.CALLBACKS[SID].transcription) == 1


def _api_client():
    app = FastAPI()
    app.include_router(voice.router)
    return TestClient(app)


VOICE_ENV = {"TWILIO_ACCOUNT_SID": "AC" + "0" * 32, "TWILIO_API_KEY_SID": "SK" + "1" * 32,
             "TWILIO_API_KEY_SECRET": "test-secret-" + "x" * 32, "TWILIO_TWIML_APP_SID": "AP" + "2" * 32}


def test_token_needs_config(monkeypatch):
    for k in VOICE_ENV:
        monkeypatch.delenv(k, raising=False)
    r = _api_client().get("/api/voice/token")
    assert r.status_code == 503 and r.json()["detail"] == "browser calling is not configured"


def test_token_is_a_jwt_for_the_twiml_app(monkeypatch):
    import base64
    import json
    for k, v in VOICE_ENV.items():
        monkeypatch.setenv(k, v)
    token = _api_client().get("/api/voice/token").json()["token"]
    payload = token.split(".")[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    assert claims["grants"]["voice"]["outgoing"]["application_sid"] == VOICE_ENV["TWILIO_TWIML_APP_SID"]
    assert claims["grants"]["identity"].startswith("demo-") and claims["exp"] - claims["nbf"] <= 3600 + 60


def test_config_hides_browser_call_when_unconfigured(monkeypatch, data):
    for k in [*VOICE_ENV, "TWILIO_VOICE_NUMBER", "VAPI_PHONE_NUMBER", "VAPI_PUBLIC_KEY", "VAPI_ASSISTANT_ID"]:
        monkeypatch.delenv(k, raising=False)
    body = _api_client().get("/api/voice/config").json()
    assert body["number"] is None and body["browser"] is False and body["vapi"] is None
    assert len(body["sample_clients"]) == 3 and set(body["sample_clients"][0]) == {"name", "site"}


def test_config_offers_vapi_browser_call(monkeypatch, data):
    for k in VOICE_ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.delenv("TWILIO_VOICE_NUMBER", raising=False)
    monkeypatch.setenv("VAPI_PHONE_NUMBER", "+14155550100")
    monkeypatch.setenv("VAPI_PUBLIC_KEY", "pub-test")
    monkeypatch.setenv("VAPI_ASSISTANT_ID", "asst-test")
    body = _api_client().get("/api/voice/config").json()
    assert body["number"] == "+14155550100" and body["browser"] is True
    assert body["vapi"] == {"public_key": "pub-test", "assistant_id": "asst-test"}
