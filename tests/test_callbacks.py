import pytest
from fastapi.testclient import TestClient

from backend.agent import callbacks
from backend.agent.callbacks import cloturer, ouvrir


@pytest.fixture(autouse=True)
def empty_queue(monkeypatch):
    monkeypatch.setattr(callbacks, "RAPPELS", {})


def test_open_is_idempotent_and_identifies_known_caller(data):
    r1 = ouvrir("CA1", "+33 6 39 98 78 74")
    r2 = ouvrir("CA1", "+33 6 39 98 78 74")
    assert r1.id == r2.id and len(callbacks.RAPPELS) == 1
    assert r1.client.id == "CLI-10756" and r1.origine == "telephone" and r1.numero == "0639987874"
    assert r1.statut == "en_cours" and r1.transcription == []


def test_browser_call_has_no_number(data):
    r = ouvrir("CA2", "client:demo-1")
    assert r.origine == "navigateur" and r.numero is None and r.client is None


def test_close_moves_to_callback_queue(data):
    ouvrir("CA3", "+33600000000")
    r = cloturer("CA3", 42)
    assert r.statut == "a_rappeler" and r.duree_s == 42


def test_routes_list_and_mark_done(data):
    from backend.app import app

    http = TestClient(app)
    r = ouvrir("CA4", "+33600000001")
    callbacks.ajouter("CA4", "client", "allo")
    listed = http.get("/api/rappels").json()
    assert [x["id"] for x in listed] == [r.id] and listed[0]["transcription"][0]["texte"] == "allo"
    assert http.post(f"/api/rappels/{r.id}/traite").json()["statut"] == "traite"
    assert cloturer("CA4", 10).statut == "traite"  # un rappel traité ne revient pas dans la file
    missing = http.post("/api/rappels/RAP-inconnu/traite")
    assert missing.status_code == 404 and missing.json()["detail"] == "rappel inconnu"
