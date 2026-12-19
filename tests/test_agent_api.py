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
    for needle in ("attente de pièce", "premium", "facture", "devis"):
        assert needle in situations


def test_agent_rejects_empty_message():
    assert _client().post("/api/agent", json={"session_id": "x", "message": " "}).status_code == 422
