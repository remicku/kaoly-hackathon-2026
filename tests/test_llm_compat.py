"""OpenAI-compatible providers (Groq, Gemini…): tool loop, fallback on quota, guard and escalation. No network."""
import json

import httpx
import pytest

from backend import llm_compat
from backend.agent.agent import repondre
from backend.models import AgentRequest


def _reply(content="", tool_calls=None, finish="stop"):
    msg = {"role": "assistant", "content": content}
    if tool_calls:
        msg["tool_calls"] = tool_calls
        finish = "tool_calls"
    return {"choices": [{"message": msg, "finish_reason": finish}]}


def _call(name, args, id="call_1"):
    return [{"id": id, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]


@pytest.fixture
def providers(monkeypatch):
    """Groq then Gemini configured, no Anthropic key; script[i] answers the i-th request (status, json)."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("GROQ_API_KEY", "gk")
    monkeypatch.setenv("GEMINI_API_KEY", "gm")
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("LLM_PROVIDERS", raising=False)
    monkeypatch.setattr(llm_compat, "_COOLING", {})
    seen: list[tuple[str, dict]] = []
    script: list[tuple[int, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append((request.url.host, body))
        status, payload = script.pop(0)
        return httpx.Response(status, json=payload)

    monkeypatch.setattr(llm_compat, "_TRANSPORT", httpx.MockTransport(handler))
    return seen, script


def test_enabled_only_without_anthropic_key(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gk")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk")
    assert llm_compat.enabled() is False
    monkeypatch.delenv("ANTHROPIC_API_KEY")
    assert llm_compat.enabled() is True
    monkeypatch.delenv("GROQ_API_KEY")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    assert llm_compat.enabled() is False


async def test_agent_tool_loop_on_groq(providers, data):
    seen, script = providers
    script += [(200, _reply(tool_calls=_call("identifier_client", {"telephone": "0639981245"}))),
               (200, _reply("Bonjour, je vous ai bien identifié."))]
    r = await repondre(AgentRequest(session_id="compat-1", message="Bonjour, c'est pour un suivi"))
    assert r.reponse == "Bonjour, je vous ai bien identifié." and r.escalade is False
    assert r.outils_appeles == ["identifier_client"]
    assert all(host == "api.groq.com" for host, _ in seen)
    tools = {t["function"]["name"] for t in seen[0][1]["tools"]}
    assert {"identifier_client", "statut_intervention", "creer_devis"} <= tools
    tool_msg = seen[1][1]["messages"][-1]
    assert tool_msg["role"] == "tool" and tool_msg["tool_call_id"] == "call_1" and "CLI-10000" in tool_msg["content"]


async def test_quota_on_groq_falls_back_to_gemini(providers, data):
    seen, script = providers
    script += [(429, {"error": "rate limit"}), (200, _reply("Je regarde cela pour vous."))]
    r = await repondre(AgentRequest(session_id="compat-2", message="Bonjour"))
    assert r.reponse == "Je regarde cela pour vous."
    assert [h for h, _ in seen] == ["api.groq.com", "generativelanguage.googleapis.com"]


async def test_invented_amount_is_still_blocked(providers, data):
    _, script = providers
    script += [(200, _reply("Cela vous coûtera 250 €."))]
    r = await repondre(AgentRequest(session_id="compat-3", message="Combien ?"))
    assert r.escalade is True and "250" not in r.reponse and "garde_fou" in r.outils_appeles


async def test_all_providers_down_escalates(providers, data):
    _, script = providers
    script += [(503, {}), (429, {})]
    r = await repondre(AgentRequest(session_id="compat-4", message="il arrive quand ?"))
    assert r.escalade is True and r.ticket and "conseiller" in r.reponse


async def test_bad_tool_arguments_are_reported_to_the_model(providers, data):
    seen, script = providers
    script += [(200, _reply(tool_calls=_call("statut_intervention", {"mauvais": 1}))), (200, _reply("Pouvez-vous préciser ?"))]
    r = await repondre(AgentRequest(session_id="compat-5", message="il arrive quand ?"))
    assert r.reponse == "Pouvez-vous préciser ?"
    assert "erreur" in seen[1][1]["messages"][-1]["content"]


async def test_cockpit_draft_uses_compat(providers):
    from backend import llm

    _, script = providers
    script += [(200, _reply("Bonjour, petit rappel concernant votre facture."))]
    assert await llm.rediger("Rédige une relance.", "facture FA-1") == "Bonjour, petit rappel concernant votre facture."
