import json
from types import SimpleNamespace

from backend import llm
from backend.agent import tools
from backend.agent.agent import _user_text, repondre
from backend.agent.tools import creer_devis
from backend.models import AgentRequest


async def test_phone_quote_is_never_sent(data, isolated_stores):
    token = tools.CANAL.set("telephone")
    try:
        out = json.loads(await creer_devis(client_id="CLI-10008", type="reparation", equipement_id="EQ-100045",
                                           pieces="CONDO-UNI-142", heures=1.0))
    finally:
        tools.CANAL.reset(token)
    assert out["devis"]["statut"] == "a_valider" and out["envoi"] is None and not isolated_stores
    assert "conseiller" in out["message"]


def test_phone_first_turn_tells_overflow_rules():
    txt = _user_text(AgentRequest(session_id="s", message="allo", canal="telephone", telephone="0611223344"), True)
    assert "only when the caller has" in txt.lower() and "two sentences" in txt and "0611223344" in txt


async def test_reply_reports_identified_client(monkeypatch, data):
    class Runner:
        done = False

        def __aiter__(self):
            return self

        async def __anext__(self):
            if self.done:
                raise StopAsyncIteration
            self.done = True
            await tools.identifier_client(telephone="06 39 98 78 74")  # trace : client trouvé
            return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="Bonjour.")],
                                   to_param=lambda: {"role": "assistant", "content": "Bonjour."})

        async def generate_tool_call_response(self):
            return None

    monkeypatch.setattr(llm, "client", SimpleNamespace(beta=SimpleNamespace(
        messages=SimpleNamespace(tool_runner=lambda **_: Runner()))))
    r = await repondre(AgentRequest(session_id="phone-id", message="allo", canal="telephone"))
    assert r.client_id == "CLI-10756"
