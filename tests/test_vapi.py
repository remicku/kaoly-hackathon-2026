import asyncio
import json
import time

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.agent import callbacks, vapi
from backend.models import AgentReply

CALL = {"id": "vapi-call-1", "customer": {"number": "+33639987874"}}


@pytest.fixture
def vp(monkeypatch, data):
    monkeypatch.delenv("VAPI_SECRET", raising=False)
    monkeypatch.setattr(callbacks, "CALLBACKS", {})
    seen, state = [], {"delay": 0.0}

    async def fake_respond(req):
        seen.append(req)
        await asyncio.sleep(state["delay"])
        return AgentReply(session_id=req.session_id, answer="The technician comes on Wednesday.", tools_called=[],
                          escalated=False, client_id="CLI-10756")

    async def fake_draft_text(system, context, max_tokens=2000):
        return "Reason: technician visit\nSummary: the customer wants the date, call back to confirm."

    monkeypatch.setattr(vapi, "respond", fake_respond)
    monkeypatch.setattr(callbacks.llm, "draft_text", fake_draft_text)
    app = FastAPI()
    app.include_router(vapi.router)
    with TestClient(app) as client:
        yield client, seen, state


def _text(resp) -> str:
    out = ""
    for line in resp.text.splitlines():
        if line.startswith("data: ") and line != "data: [DONE]":
            out += json.loads(line[6:])["choices"][0]["delta"].get("content") or ""
    return out


def _turn(client, text, call=CALL, headers=None):
    body = {"model": "brevane", "stream": True, "call": call,
            "messages": [{"role": "system", "content": "x"}, {"role": "user", "content": text}]}
    return client.post("/api/vapi/chat/completions", json=body, headers=headers or {})


def test_turn_streams_agent_answer_and_fills_card(vp):
    client, seen, _ = vp
    r = _turn(client, "When is the technician coming?")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    assert _text(r) == "The technician comes on Wednesday." and r.text.rstrip().endswith("data: [DONE]")
    assert seen[0].channel == "phone" and seen[0].session_id == "vapi:vapi-call-1"
    card = callbacks.CALLBACKS["vapi-call-1"]
    assert card.client.id == "CLI-10756" and [x.speaker for x in card.transcription] == ["client", "ai"]


def test_slow_agent_says_filler_first(vp, monkeypatch):
    client, _, state = vp
    monkeypatch.setattr(vapi, "FILLER_AFTER_S", 0.01)
    state["delay"] = 0.2
    assert _text(_turn(client, "My invoice?")) == vapi.FILLER + "The technician comes on Wednesday."


def test_browser_call_has_no_number(vp):
    client, _, _ = vp
    _turn(client, "Hello", call={"id": "web-1"})
    card = callbacks.CALLBACKS["web-1"]
    assert card.origin == "browser" and card.number is None


def test_end_of_call_report_closes_card_with_recap(vp):
    client, _, _ = vp
    _turn(client, "When is the technician coming?")
    r = client.post("/api/vapi/events", json={"message": {"type": "end-of-call-report", "call": CALL,
                                                           "durationSeconds": 48.6}})
    assert r.status_code == 200
    card = callbacks.CALLBACKS["vapi-call-1"]
    for _ in range(100):
        if card.recap:
            break
        time.sleep(0.02)
    assert card.status == "to_call_back" and card.duration_s == 48 and card.reason == "technician visit"


def test_secret_is_enforced_when_set(vp, monkeypatch):
    client, seen, _ = vp
    monkeypatch.setenv("VAPI_SECRET", "test-s3cret")
    assert _turn(client, "Hello").status_code == 401 and seen == []
    assert _turn(client, "Hello", headers={"Authorization": "Bearer test-s3cret"}).status_code == 200
    r = client.post("/api/vapi/events", json={"message": {"type": "end-of-call-report", "call": CALL}})
    assert r.status_code == 401


def test_lengthened_phrase_replaces_the_client_line(vp):
    # Vapi sends the same turn lengthened when the customer speaks again before the answer.
    client, _, _ = vp
    _turn(client, "Hi. I want to, uh. Repair. My fridge.")
    card = callbacks.CALLBACKS["vapi-call-1"]
    card.transcription = card.transcription[:1]  # the answer to the half sentence was dropped
    card.transcription[0].text = "Hi. I want to, uh."
    _turn(client, "Hi. I want to, uh. Repair. My fridge.")
    assert [(x.speaker, x.text) for x in card.transcription] == [
        ("client", "Hi. I want to, uh. Repair. My fridge."), ("ai", "The technician comes on Wednesday.")]


def test_next_turn_after_an_answer_is_a_new_line(vp):
    client, _, _ = vp
    _turn(client, "Yes.")
    _turn(client, "Yes. Boulangerie Picard.")
    card = callbacks.CALLBACKS["vapi-call-1"]
    assert [x.speaker for x in card.transcription] == ["client", "ai", "client", "ai"]


def test_abandoned_request_cancels_the_agent_turn(monkeypatch, data):
    # Vapi cuts the request: the agent must neither finish (nor remember) its answer to the half sentence.
    monkeypatch.delenv("VAPI_SECRET", raising=False)
    monkeypatch.setattr(callbacks, "CALLBACKS", {})
    monkeypatch.setattr(vapi, "FILLER_AFTER_S", 0.01)
    state = {"cancelled": False}

    async def slow_respond(req):
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            state["cancelled"] = True
            raise

    monkeypatch.setattr(vapi, "respond", slow_respond)
    body = {"model": "brevane", "call": CALL, "messages": [{"role": "user", "content": "Hi. I want to"}]}

    class FakeRequest:
        headers: dict = {}

        async def json(self):
            return body

    async def run():
        resp = await vapi.chat_completions(FakeRequest())
        it = resp.body_iterator
        first = await it.__anext__()
        await it.aclose()
        await asyncio.sleep(0.05)
        return first, state["cancelled"]  # read before the loop ends, which cancels whatever is left anyway

    first, cancelled = asyncio.run(run())
    assert vapi.FILLER in first and cancelled
