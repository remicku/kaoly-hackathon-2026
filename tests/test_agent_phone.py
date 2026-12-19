import json
from types import SimpleNamespace

from backend import llm
from backend.agent import tools
from backend.agent.agent import _user_text, respond
from backend.agent.tools import create_quote
from backend.models import AgentRequest


async def test_phone_quote_is_never_sent(data, isolated_stores):
    token = tools.CHANNEL.set("phone")
    try:
        out = json.loads(await create_quote(client_id="CLI-10008", type="repair", equipment_id="EQ-100045",
                                           parts="CONDO-UNI-142", hours=1.0))
    finally:
        tools.CHANNEL.reset(token)
    assert out["quote"]["status"] == "pending_approval" and out["sent"] is None and not isolated_stores
    assert "advisor" in out["message"]


def test_phone_first_turn_tells_overflow_rules():
    txt = _user_text(AgentRequest(session_id="s", message="hello", channel="phone", phone="0611223344"), True)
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
            await tools.identify_customer(phone="06 39 98 78 74")  # trace: customer found
            return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="Hello.")],
                                   to_param=lambda: {"role": "assistant", "content": "Hello."})

        async def generate_tool_call_response(self):
            return None

    monkeypatch.setattr(llm, "client", SimpleNamespace(beta=SimpleNamespace(
        messages=SimpleNamespace(tool_runner=lambda **_: Runner()))))
    r = await respond(AgentRequest(session_id="phone-id", message="hello", channel="phone"))
    assert r.client_id == "CLI-10756"
