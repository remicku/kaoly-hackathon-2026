from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.agent import router


def _client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_demo_clients_three_per_site(data):
    clients = _client().get("/api/demo/clients").json()
    assert len(clients) == 6
    assert sorted(c["site"] for c in clients) == ["Lyon"] * 3 + ["Paris"] * 3
    assert all(c["situation"] for c in clients) and len({c["id"] for c in clients}) == 6


def test_demo_clients_cover_required_situations(data):
    situations = " ".join(c["situation"] for c in _client().get("/api/demo/clients").json()).lower()
    for needle in ("waiting for a part", "premium", "invoice", "quote"):
        assert needle in situations


def test_agent_rejects_empty_message():
    assert _client().post("/api/agent", json={"session_id": "x", "message": " "}).status_code == 422


def test_demo_emails_are_real_chase_threads(data):
    emails = _client().get("/api/demo/emails").json()
    assert len(emails) == 5
    assert {e["mailbox"] for e in emails} == {"sav@brevane-fc.fr", "sav-lyon@brevane-fc.fr"}
    ids = {e["id"] for e in data.emails}
    assert all(e["id"] in ids and e["client_id"] for e in emails)


def test_email_reply_unknown_message_is_404():
    r = _client().post("/api/demo/emails/NOPE/reply", json={"body": "Hello"})
    assert r.status_code == 404 and r.json()["detail"] == "unknown message"
