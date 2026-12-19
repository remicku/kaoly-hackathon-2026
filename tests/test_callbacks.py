import pytest
from fastapi.testclient import TestClient

from backend.agent import callbacks
from backend.agent.callbacks import close_card, open_card


@pytest.fixture(autouse=True)
def empty_queue(monkeypatch):
    monkeypatch.setattr(callbacks, "CALLBACKS", {})


def test_open_is_idempotent_and_identifies_known_caller(data):
    r1 = open_card("CA1", "+33 6 39 98 78 74")
    r2 = open_card("CA1", "+33 6 39 98 78 74")
    assert r1.id == r2.id and len(callbacks.CALLBACKS) == 1
    assert r1.client.id == "CLI-10756" and r1.origin == "phone" and r1.number == "0639987874"
    assert r1.status == "in_progress" and r1.transcription == []


def test_browser_call_has_no_number(data):
    r = open_card("CA2", "client:demo-1")
    assert r.origin == "browser" and r.number is None and r.client is None


def test_close_moves_to_callback_queue(data):
    open_card("CA3", "+33600000000")
    r = close_card("CA3", 42)
    assert r.status == "to_call_back" and r.duration_s == 42


def test_routes_list_and_mark_done(data):
    from backend.app import app

    http = TestClient(app)
    r = open_card("CA4", "+33600000001")
    callbacks.add_utterance("CA4", "client", "hello")
    listed = http.get("/api/callbacks").json()
    assert [x["id"] for x in listed] == [r.id] and listed[0]["transcription"][0]["text"] == "hello"
    assert http.post(f"/api/callbacks/{r.id}/done").json()["status"] == "done"
    assert close_card("CA4", 10).status == "done"  # a handled call-back does not come back to the queue
    missing = http.post("/api/callbacks/RAP-unknown/done")
    assert missing.status_code == 404 and missing.json()["detail"] == "unknown call-back"


FALLBACK = "Summary unavailable: see the transcript."


def _call_with_transcript():
    open_card("CA9", "+33600000000")
    callbacks.add_utterance("CA9", "client", "My fridge has stopped cooling.")
    callbacks.add_utterance("CA9", "ai", "I'm noting the breakdown, an advisor will call you back.")


async def test_recap_fills_reason_and_recap(data, monkeypatch):
    async def fake(system, context, max_tokens=2000):
        assert "fridge" in context
        return "Reason: breakdown\nSummary: no more cooling."
    monkeypatch.setattr(callbacks.llm, "draft_text", fake)
    _call_with_transcript()
    r = await callbacks.finalize("CA9", 75)
    assert r.reason == "breakdown" and r.recap == "no more cooling."
    assert r.status == "to_call_back" and r.duration_s == 75


async def test_recap_with_invented_amount_falls_back(data, monkeypatch):
    async def fake(system, context, max_tokens=2000):
        return "Reason: breakdown\nSummary: it will cost €999."
    monkeypatch.setattr(callbacks.llm, "draft_text", fake)
    _call_with_transcript()
    r = await callbacks.finalize("CA9", 30)
    assert r.recap == FALLBACK and r.reason is None


async def test_recap_failure_keeps_transcript(data, monkeypatch):
    import anthropic
    import httpx

    async def boom(system, context, max_tokens=2000):
        raise anthropic.APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"))
    monkeypatch.setattr(callbacks.llm, "draft_text", boom)
    _call_with_transcript()
    r = await callbacks.finalize("CA9", 30)
    assert r.recap == FALLBACK and r.reason is None
    assert len(r.transcription) == 2 and r.status == "to_call_back"


async def test_finalize_unknown_call_returns_none():
    assert await callbacks.finalize("CA-unknown", 10) is None


async def test_recap_leaves_room_for_thinking_models(data, monkeypatch):
    seen = {}

    async def fake(system, context, max_tokens=2000):
        seen["max_tokens"] = max_tokens
        return "Reason: breakdown\nSummary: no cooling, call back."
    monkeypatch.setattr(callbacks.llm, "draft_text", fake)
    _call_with_transcript()
    await callbacks.finalize("CA9", 10)
    assert seen["max_tokens"] >= 2000
