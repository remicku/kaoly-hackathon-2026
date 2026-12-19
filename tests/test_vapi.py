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
    monkeypatch.setattr(callbacks, "RAPPELS", {})
    seen, state = [], {"delay": 0.0}

    async def fake_repondre(req):
        seen.append(req)
        await asyncio.sleep(state["delay"])
        return AgentReply(session_id=req.session_id, reponse="Le technicien passe mercredi.", outils_appeles=[],
                          escalade=False, client_id="CLI-10756")

    async def fake_rediger(system, contexte, max_tokens=2000):
        return "Motif : passage technicien\nRécap : le client veut connaître la date, rappeler pour confirmer."

    monkeypatch.setattr(vapi, "repondre", fake_repondre)
    monkeypatch.setattr(callbacks.llm, "rediger", fake_rediger)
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
    r = _turn(client, "Quand passe le technicien ?")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    assert _text(r) == "Le technicien passe mercredi." and r.text.rstrip().endswith("data: [DONE]")
    assert seen[0].canal == "telephone" and seen[0].session_id == "vapi:vapi-call-1"
    card = callbacks.RAPPELS["vapi-call-1"]
    assert card.client.id == "CLI-10756" and [x.auteur for x in card.transcription] == ["client", "ia"]


def test_slow_agent_says_filler_first(vp, monkeypatch):
    client, _, state = vp
    monkeypatch.setattr(vapi, "FILLER_AFTER_S", 0.01)
    state["delay"] = 0.2
    assert _text(_turn(client, "Ma facture ?")) == vapi.FILLER + "Le technicien passe mercredi."


def test_browser_call_has_no_number(vp):
    client, _, _ = vp
    _turn(client, "Bonjour", call={"id": "web-1"})
    card = callbacks.RAPPELS["web-1"]
    assert card.origine == "navigateur" and card.numero is None


def test_end_of_call_report_closes_card_with_recap(vp):
    client, _, _ = vp
    _turn(client, "Quand passe le technicien ?")
    r = client.post("/api/vapi/events", json={"message": {"type": "end-of-call-report", "call": CALL,
                                                           "durationSeconds": 48.6}})
    assert r.status_code == 200
    card = callbacks.RAPPELS["vapi-call-1"]
    for _ in range(100):
        if card.recap:
            break
        time.sleep(0.02)
    assert card.statut == "a_rappeler" and card.duree_s == 48 and card.motif == "passage technicien"


def test_secret_is_enforced_when_set(vp, monkeypatch):
    client, seen, _ = vp
    monkeypatch.setenv("VAPI_SECRET", "s3cret-de-test")
    assert _turn(client, "Bonjour").status_code == 401 and seen == []
    assert _turn(client, "Bonjour", headers={"Authorization": "Bearer s3cret-de-test"}).status_code == 200
    r = client.post("/api/vapi/events", json={"message": {"type": "end-of-call-report", "call": CALL}})
    assert r.status_code == 401


def test_lengthened_phrase_replaces_the_client_line(vp):
    # Vapi renvoie le même tour rallongé quand le client reprend la parole avant la réponse.
    client, _, _ = vp
    _turn(client, "Hi. I want to, uh. Repair. My fridge.")
    card = callbacks.RAPPELS["vapi-call-1"]
    card.transcription = card.transcription[:1]  # la réponse au morceau de phrase a été abandonnée
    card.transcription[0].texte = "Hi. I want to, uh."
    _turn(client, "Hi. I want to, uh. Repair. My fridge.")
    assert [(x.auteur, x.texte) for x in card.transcription] == [
        ("client", "Hi. I want to, uh. Repair. My fridge."), ("ia", "Le technicien passe mercredi.")]


def test_next_turn_after_an_answer_is_a_new_line(vp):
    client, _, _ = vp
    _turn(client, "Yes.")
    _turn(client, "Yes. Boulangerie Picard.")
    card = callbacks.RAPPELS["vapi-call-1"]
    assert [x.auteur for x in card.transcription] == ["client", "ia", "client", "ia"]


def test_abandoned_request_cancels_the_agent_turn(monkeypatch, data):
    # Vapi coupe la requête : l'agent ne doit pas finir (et garder en mémoire) sa réponse au morceau de phrase.
    monkeypatch.delenv("VAPI_SECRET", raising=False)
    monkeypatch.setattr(callbacks, "RAPPELS", {})
    monkeypatch.setattr(vapi, "FILLER_AFTER_S", 0.01)
    state = {"cancelled": False}

    async def slow_repondre(req):
        try:
            await asyncio.sleep(5)
        except asyncio.CancelledError:
            state["cancelled"] = True
            raise

    monkeypatch.setattr(vapi, "repondre", slow_repondre)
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
        return first, state["cancelled"]  # lu avant la fin de la boucle, qui annule de toute façon ce qui reste

    first, cancelled = asyncio.run(run())
    assert vapi.FILLER in first and cancelled
