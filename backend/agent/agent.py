"""Customer agent loop: Claude + the rules engine tools, with the amount guard."""
import asyncio
import json
import logging
import re
from pathlib import Path

import anthropic

from types import SimpleNamespace

from backend import config, llm, llm_compat
from backend.agent import tools as agent_tools
from backend.engine.data import get_data
from backend.engine.identity import get_client
from backend.models import AgentReply, AgentRequest, Quote

log = logging.getLogger(__name__)

_WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
PROMPT = (Path(__file__).parent / "prompt.md").read_text(encoding="utf-8").replace(
    "{today}", f"{_WEEKDAYS[config.TODAY.weekday()]}, {config.TODAY.strftime('%B %-d, %Y')}")
SESSIONS: dict[str, list] = {}
_LOCKS: dict[str, asyncio.Lock] = {}

ESCALATION_MSG = "I'm passing your request on to an advisor, who will get back to you shortly."
GUARD_MSG = ("I'd rather have an advisor check this before giving you a figure. "
                 "I'm passing your request on, and they will get back to you shortly.")
GUARD_PHONE_MSG = ("I'd rather not give you a figure I haven't double-checked, so I've noted it for an advisor. "
                 "Tell me, is there anything else going on that I should know about?")
UNAVAILABLE_MSG = ("Our assistant is briefly unavailable. I'm passing your request on to an advisor, "
                    "who will get back to you shortly.")

_AMOUNT_IN_REPLY = re.compile(
    r"€\s?(\d[\d,.]*\d|\d)|(\d[\d \u00a0\u202f.,]*?)\s?(?:€|(?i:euros?|eur)\b)")
_NUM_IN_SOURCE = re.compile(
    r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?")


def _parse_amount(raw: str) -> float | None:
    """'1 176,38' / '1176.38' / '1.176,38' / '1,176.38' / '2,500' / '250' -> float."""
    s = re.sub(r"[ \u00a0\u202f€]", "", raw).strip(".,")
    if not s:
        return None
    if "," in s and "." in s:  # the last separator is the decimal one
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(,\d{3})+", s):  # 2,500: English thousands separator
        s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def unsourced_amounts(answer: str, tool_outputs: list[str]) -> list[str]:
    """Euro amounts of the answer that appear in no tool output (to the cent)."""
    sources: set[float] = set()
    for out in tool_outputs:
        for m in _NUM_IN_SOURCE.finditer(out):
            v = _parse_amount(m.group(0))
            if v is not None:
                sources.add(v)
    bad = []
    for m in _AMOUNT_IN_REPLY.finditer(answer):
        raw = m.group(0).strip()
        v = _parse_amount(m.group(1) or m.group(2))
        if v is not None and v not in sources:
            bad.append(raw)
    return bad


def _user_text(req: AgentRequest, first_turn: bool) -> str:
    parts = []
    if first_turn:
        if req.channel == "phone":
            parts.append("[Channel: phone. Talk like an attentive person on the line who really listens (if asked, "
                         "never deny being Brévane's assistant). Answer in two "
                         "sentences at most, easy to read aloud. React to what the caller just said (acknowledge "
                         "the problem, show you understand its impact on their business), then move it forward: "
                         "a precise follow-up question or the information a tool gives you. Do NOT mention an "
                         "advisor, a ticket or a call-back while the conversation is going on, even after "
                         "opening a ticket: keep listening and collecting details. Only when the caller has "
                         "nothing more to add, wrap up: summarise their request in one sentence and say an "
                         "advisor will call them back. Never promise a call-back at a set time.]")
        else:
            channel = {"web": "web chat (or voice call)", "whatsapp": "WhatsApp", "email": "e-mail"}[req.channel]
            parts.append(f"[Channel: {channel}]")
        ref = get_client(get_data(), req.client_id) if req.client_id else None
        if ref:
            parts.append(f"[Caller already identified: client_id={ref.id}, {ref.name} ({ref.site})"
                         + (f", phone {ref.phone}" if ref.phone else "") + "]")
        elif req.phone:
            parts.append(f"[Caller's number: {req.phone}]")
        if req.channel == "email":
            parts.append("[Write an e-mail reply: greeting, short body, signed "
                         "\"Brévane Customer Service\".]")
    parts.append(req.message)
    return "\n".join(parts)


def _client_from(trace: list[tuple[str, str]], req: AgentRequest) -> str | None:
    """Customer identified during the exchange (last unambiguous identify_customer), otherwise the request's."""
    for name, out in reversed(trace):
        if name == "identify_customer":
            try:
                data = json.loads(out)
            except ValueError:
                continue
            if data.get("found") and data.get("clients"):
                return data["clients"][0]["id"]
    return req.client_id


def _quote_from(trace: list[tuple[str, str]]) -> Quote | None:
    for name, out in reversed(trace):
        if name == "create_quote":
            try:
                data = json.loads(out)
                if "quote" in data:
                    return Quote.model_validate(data["quote"])
            except (ValueError, TypeError):
                return None
    return None


async def _escalate(reason: str, req: AgentRequest) -> str:
    """Opens the after-sales ticket of an escalation decided by the code (not by the model); returns its reference."""
    out = await agent_tools.open_ticket("after_sales", f"{reason} Customer message: {req.message}", req.client_id or "")
    return json.loads(out)["ticket"]


async def respond(req: AgentRequest) -> AgentReply:
    """One conversation turn; the turns of one session run one after the other."""
    lock = _LOCKS.setdefault(req.session_id, asyncio.Lock())
    async with lock:
        return await _respond(req)


async def _respond(req: AgentRequest) -> AgentReply:
    history = SESSIONS.setdefault(req.session_id, [])
    user_msg = {"role": "user", "content": _user_text(req, first_turn=not history)}
    trace: list[tuple[str, str]] = []
    token = agent_tools.TRACE.set(trace)
    channel_token = agent_tools.CHANNEL.set(req.channel)
    new_messages: list = []
    last = None
    try:
        if llm_compat.enabled():  # no Anthropic key: free OpenAI-compatible providers (Groq, Gemini…)
            text, finish, new_messages = await llm_compat.run_tools(
                PROMPT, [*history, user_msg], agent_tools.TOOLS, max_iterations=12)
            last = SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason=finish)
        else:
            last = await _claude_turn(history, user_msg, new_messages)
    except (anthropic.APIError, TypeError, llm_compat.LLMUnavailable) as e:
        # TypeError: the SDK raises it when no credentials are configured (no API key).
        log.exception("agent: LLM unavailable")
        ticket = await _escalate(f"Agent unavailable ({type(e).__name__}).", req)
        return AgentReply(session_id=req.session_id, answer=UNAVAILABLE_MSG, tools_called=[n for n, _ in trace],
                          escalated=True, ticket=ticket, client_id=_client_from(trace, req))
    finally:
        agent_tools.TRACE.reset(token)
        agent_tools.CHANNEL.reset(channel_token)
    return await _finish(req, history, user_msg, trace, new_messages, last)


async def _claude_turn(history: list, user_msg: dict, new_messages: list):
    """Claude tool loop; appends the turn's messages to new_messages and returns the last message."""
    last = None
    runner = llm.client.beta.messages.tool_runner(
        model=config.MODEL,
        max_tokens=16000,
        system=PROMPT,
        tools=agent_tools.TOOLS,
        messages=[*history, user_msg],
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        max_iterations=12,
    )
    async for message in runner:
        last = message
        new_messages.append(message.to_param())
        tool_results = await runner.generate_tool_call_response()
        if tool_results:
            new_messages.append(tool_results)
    return last


async def _finish(req: AgentRequest, history: list, user_msg: dict, trace: list, new_messages: list, last) -> AgentReply:
    called = [n for n, _ in trace]
    outputs = [o for _, o in trace]
    ticket = next((json.loads(o)["ticket"] for n, o in trace if n == "open_ticket"), None)
    answer = "".join(b.text for b in last.content if b.type == "text").strip() if last else ""
    # Refusal, truncated answer, iteration cap reached in the middle of the tools, or a turn without text:
    # the message promises an advisor, so a ticket always exists.
    if last is None or last.stop_reason not in ("end_turn", "stop_sequence") or not answer:
        if ticket is None:
            ticket = await _escalate(
                f"Unusable agent answer ({last.stop_reason if last else 'no message'}).", req)
        history.extend([user_msg, {"role": "assistant", "content": ESCALATION_MSG}])
        return AgentReply(session_id=req.session_id, answer=ESCALATION_MSG, tools_called=called,
                          escalated=True, ticket=ticket, client_id=_client_from(trace, req))

    bad = unsourced_amounts(answer, outputs)
    if bad:
        log.warning("agent: unsourced amounts blocked: %s", bad)
        ticket = await _escalate(f"Answer blocked by the amount guard (unsourced amounts: {', '.join(bad)}).", req)
        # This turn is replaced by the escalation (appended to the end of the history only).
        msg = GUARD_PHONE_MSG if req.channel == "phone" else GUARD_MSG
        history.extend([user_msg, {"role": "assistant", "content": msg}])
        return AgentReply(session_id=req.session_id, answer=msg, tools_called=called + ["amount_guard"],
                          escalated=True, ticket=ticket, client_id=_client_from(trace, req))

    history.extend([user_msg, *new_messages])
    return AgentReply(session_id=req.session_id, answer=answer, tools_called=called,
                      escalated=ticket is not None, ticket=ticket, quote=_quote_from(trace),
                      client_id=_client_from(trace, req))
