"""Free OpenAI-compatible providers (Gemini, NVIDIA NIM, Groq, OpenRouter) for when no Anthropic key is set.

Each provider is active when its API key is in the environment; they are tried in the order of
LLM_PROVIDERS (default "gemini,nvidia,groq,openrouter"); *_MODEL may list several models, comma-separated, each
with its own quota. A model that answers 429 (quota), 5xx or times out is set aside for a while and the
next one takes over, mid-conversation if needed: the messages are in the standard chat format, so any of
them can continue. Same tools, same prompt, same amount guard as Claude.

Measured on free accounts (Dec 2026): Groq allows 8 000 tokens/min and 100 requests/day per model, about
one agent call per minute, so it is the fallback; Gemini flash-lite answers tool calls in about 1 s.

Env per provider (key required, the rest optional):
  GROQ_API_KEY,       GROQ_MODEL,       GROQ_BASE_URL
  GEMINI_API_KEY,     GEMINI_MODEL,     GEMINI_BASE_URL
  NVIDIA_API_KEY,     NVIDIA_MODEL,     NVIDIA_BASE_URL     (build.nvidia.com, about 40 requests/min free;
                                                             super-vl: ~7 s per agent turn with tools, measured)
  OPENROUTER_API_KEY, OPENROUTER_MODEL, OPENROUTER_BASE_URL   (model required: no free default)
"""
import json
import logging
import os
import time
from dataclasses import dataclass

import httpx

log = logging.getLogger(__name__)

DEFAULTS = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "gemini-flash-lite-latest,gemini-3.5-flash-lite"),
    "nvidia": ("https://integrate.api.nvidia.com/v1", "nvidia/nemotron-3.5-super-vl-120b-a12b,nvidia/nemotron-3.5-lightning-30b-a3b"),
    "groq": ("https://api.groq.com/openai/v1", "openai/gpt-oss-120b,openai/gpt-oss-20b"),
    "openrouter": ("https://openrouter.ai/api/v1", ""),
}
COOLDOWN_S = 60.0
TIMEOUT_S = 30.0
# Gemini (thinking models) wants the thought_signature of its own tool calls back; for tool calls made by
# another provider, its docs give this placeholder to skip the check.
FOREIGN_SIGNATURE = "skip_thought_signature_validator"
_COOLING: dict[str, float] = {}  # "provider:model" -> monotonic time until which it is skipped
_TRANSPORT: httpx.AsyncBaseTransport | None = None  # tests inject an httpx.MockTransport here


class LLMUnavailable(Exception):
    """Every configured provider failed (quota, outage, timeout) or none is configured."""


@dataclass
class Provider:
    name: str
    base_url: str
    model: str
    api_key: str

    @property
    def id(self) -> str:
        return f"{self.name}:{self.model}"


def providers() -> list[Provider]:
    """Configured providers, in order (read at call time, so tests and Railway variables just work)."""
    out = []
    for name in (os.environ.get("LLM_PROVIDERS") or "gemini,nvidia,groq,openrouter").split(","):
        name = name.strip().lower()
        if name not in DEFAULTS:
            continue
        key = os.environ.get(f"{name.upper()}_API_KEY", "").strip()
        base, models = DEFAULTS[name]
        models = os.environ.get(f"{name.upper()}_MODEL", "").strip() or models
        base = os.environ.get(f"{name.upper()}_BASE_URL", "").strip() or base
        if key:
            out += [Provider(name, base, m.strip(), key) for m in models.split(",") if m.strip()]
    return out


def _messages_for(p: Provider, messages: list[dict]) -> list[dict]:
    """Gemini: every tool call carries a thought_signature (its own, or the placeholder for another provider's).
    Others: no Gemini-specific field."""
    out = []
    for m in messages:
        if m.get("role") == "assistant" and m.get("tool_calls"):
            calls = []
            for tc in m["tool_calls"]:
                tc = {k: v for k, v in tc.items() if k != "extra_content"}
                sig = ((m.get("_signatures") or {}).get(tc["id"]))
                if p.name == "gemini":
                    tc["extra_content"] = {"google": {"thought_signature": sig or FOREIGN_SIGNATURE}}
                calls.append(tc)
            m = {**{k: v for k, v in m.items() if k != "_signatures"}, "tool_calls": calls}
        out.append(m)
    return out


def enabled() -> bool:
    """Use these providers only when there is no Anthropic key and at least one of them is configured."""
    return not os.environ.get("ANTHROPIC_API_KEY") and bool(providers())


async def _chat(messages: list[dict], tools: list[dict] | None = None, max_tokens: int = 2000) -> dict:
    """One chat completion, with fallback across providers. Returns the first choice's message + finish_reason."""
    errors = []
    now = time.monotonic()
    candidates = [p for p in providers() if _COOLING.get(p.id, 0) <= now] or providers()
    for p in candidates:
        body: dict = {"model": p.model, "messages": _messages_for(p, messages), "max_tokens": max_tokens,
                      "temperature": 0.2}
        if p.name == "gemini" or "gpt-oss" in p.model:
            body["reasoning_effort"] = os.environ.get("LLM_REASONING_EFFORT", "low")
        if tools:
            body["tools"] = tools
            body["tool_choice"] = "auto"
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT_S, transport=_TRANSPORT) as http:
                r = await http.post(f"{p.base_url}/chat/completions", json=body,
                                    headers={"Authorization": f"Bearer {p.api_key}"})
        except httpx.HTTPError as e:
            _COOLING[p.id] = time.monotonic() + COOLDOWN_S
            errors.append(f"{p.id}: {type(e).__name__}")
            continue
        if r.status_code == 429 or r.status_code >= 500:
            retry = r.headers.get("retry-after", "")
            _COOLING[p.id] = time.monotonic() + (float(retry) if retry.replace(".", "", 1).isdigit() else COOLDOWN_S)
            errors.append(f"{p.id}: HTTP {r.status_code}")
            continue
        if r.status_code >= 400:  # bad request / auth: this provider can't serve it, try the next one
            errors.append(f"{p.id}: HTTP {r.status_code} {r.text[:200]}")
            continue
        choice = r.json()["choices"][0]
        msg = choice.get("message") or {}
        return {"content": msg.get("content") or "", "tool_calls": msg.get("tool_calls") or [],
                "finish_reason": choice.get("finish_reason") or "stop", "provider": p.id}
    log.warning("llm_compat: all providers failed: %s", errors)
    raise LLMUnavailable("; ".join(errors) or "aucun fournisseur configuré")


def tool_schemas(tools: list) -> list[dict]:
    """Anthropic SDK tool objects (beta_async_tool) -> OpenAI 'function' tools, same names/descriptions/schemas."""
    out = []
    for t in tools:
        d = t.to_dict()
        out.append({"type": "function",
                    "function": {"name": d["name"], "description": d.get("description", ""),
                                 "parameters": d["input_schema"]}})
    return out


async def run_tools(system: str, messages: list[dict], tools: list, max_iterations: int = 12
                    ) -> tuple[str, str, list[dict]]:
    """Tool loop. Returns (final text, finish reason, new messages to append to the history).

    finish reason: "end_turn" (final answer), "max_tokens", or "max_iterations"."""
    by_name = {t.name: t for t in tools}
    schemas = tool_schemas(tools)
    new: list[dict] = []
    for _ in range(max_iterations):
        res = await _chat([{"role": "system", "content": system}, *messages, *new], schemas)
        assistant: dict = {"role": "assistant", "content": res["content"]}
        sigs = {tc["id"]: tc["extra_content"]["google"]["thought_signature"] for tc in res["tool_calls"]
                if (tc.get("extra_content") or {}).get("google", {}).get("thought_signature")}
        if sigs:
            assistant["_signatures"] = sigs
        if res["tool_calls"]:
            assistant["tool_calls"] = [{"id": tc["id"], "type": "function",
                                        "function": {"name": tc["function"]["name"],
                                                     "arguments": tc["function"].get("arguments") or "{}"}}
                                       for tc in res["tool_calls"]]
        new.append(assistant)
        if not res["tool_calls"]:
            finish = "max_tokens" if res["finish_reason"] == "length" else "end_turn"
            return res["content"].strip(), finish, new
        for tc in assistant["tool_calls"]:
            name = tc["function"]["name"]
            try:
                args = json.loads(tc["function"]["arguments"] or "{}")
                tool = by_name[name]
                out = await tool.call(args if isinstance(args, dict) else {})
            except KeyError:
                out = json.dumps({"erreur": f"outil inconnu : {name}"}, ensure_ascii=False)
            except Exception as e:  # bad arguments from the model: tell it, let it correct itself
                out = json.dumps({"erreur": f"appel invalide ({type(e).__name__}) : {e}"[:300]}, ensure_ascii=False)
            new.append({"role": "tool", "tool_call_id": tc["id"], "content": out if isinstance(out, str) else str(out)})
    return "", "max_iterations", new


async def complete(system: str, text: str, max_tokens: int = 2000) -> str:
    """One plain completion (cockpit drafts)."""
    res = await _chat([{"role": "system", "content": system}, {"role": "user", "content": text}],
                      max_tokens=max_tokens)
    return res["content"].strip()
