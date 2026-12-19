"""Boucle de l'agent client : Claude + outils du moteur de règles, garde-fou des montants."""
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

_JOURS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
PROMPT = (Path(__file__).parent / "prompt.md").read_text(encoding="utf-8").replace(
    "{today}", f"{_JOURS[config.TODAY.weekday()]}, {config.TODAY.strftime('%B %-d, %Y')}")
SESSIONS: dict[str, list] = {}
_LOCKS: dict[str, asyncio.Lock] = {}

ESCALADE_MSG = "I'm passing your request on to an advisor, who will get back to you shortly."
GARDE_FOU_MSG = ("I'd rather have an advisor check this before giving you a figure. "
                 "I'm passing your request on, and they will get back to you shortly.")
GARDE_FOU_TEL = ("I'd rather not give you a figure I haven't double-checked, so I've noted it for an advisor. "
                 "Tell me, is there anything else going on that I should know about?")
INDISPONIBLE_MSG = ("Our assistant is briefly unavailable. I'm passing your request on to an advisor, "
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
    if "," in s and "." in s:  # le dernier séparateur est la décimale
        s = s.replace(",", "") if s.rfind(".") > s.rfind(",") else s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(,\d{3})+", s):  # 2,500 : séparateur de milliers anglais
        s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def montants_non_sources(reponse: str, sorties_outils: list[str]) -> list[str]:
    """Montants en euros de la réponse qui n'apparaissent dans aucune sortie d'outil (au centime près)."""
    sources: set[float] = set()
    for out in sorties_outils:
        for m in _NUM_IN_SOURCE.finditer(out):
            v = _parse_amount(m.group(0))
            if v is not None:
                sources.add(v)
    bad = []
    for m in _AMOUNT_IN_REPLY.finditer(reponse):
        raw = m.group(0).strip()
        v = _parse_amount(m.group(1) or m.group(2))
        if v is not None and v not in sources:
            bad.append(raw)
    return bad


def _user_text(req: AgentRequest, first_turn: bool) -> str:
    parts = []
    if first_turn:
        if req.canal == "telephone":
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
            canal = {"web": "web chat (or voice call)", "whatsapp": "WhatsApp", "email": "e-mail"}[req.canal]
            parts.append(f"[Channel: {canal}]")
        ref = get_client(get_data(), req.client_id) if req.client_id else None
        if ref:
            parts.append(f"[Caller already identified: client_id={ref.id}, {ref.nom} ({ref.site})"
                         + (f", phone {ref.telephone}" if ref.telephone else "") + "]")
        elif req.telephone:
            parts.append(f"[Caller's number: {req.telephone}]")
        if req.canal == "email":
            parts.append("[Write an e-mail reply: greeting, short body, signed "
                         "\"Brévane Customer Service\".]")
    parts.append(req.message)
    return "\n".join(parts)


def _client_from(trace: list[tuple[str, str]], req: AgentRequest) -> str | None:
    """Client identifié pendant l'échange (dernier identifier_client sans ambiguïté), sinon celui de la requête."""
    for name, out in reversed(trace):
        if name == "identifier_client":
            try:
                data = json.loads(out)
            except ValueError:
                continue
            if data.get("trouve") and data.get("clients"):
                return data["clients"][0]["id"]
    return req.client_id


def _quote_from(trace: list[tuple[str, str]]) -> Quote | None:
    for name, out in reversed(trace):
        if name == "creer_devis":
            try:
                data = json.loads(out)
                if "devis" in data:
                    return Quote.model_validate(data["devis"])
            except (ValueError, TypeError):
                return None
    return None


async def _escalader(motif: str, req: AgentRequest) -> str:
    """Ouvre le ticket SAV d'une escalade décidée par le code (et non par le modèle) ; renvoie sa référence."""
    out = await agent_tools.ouvrir_ticket("sav", f"{motif} Message du client : {req.message}", req.client_id or "")
    return json.loads(out)["ticket"]


async def repondre(req: AgentRequest) -> AgentReply:
    """Un tour de conversation ; les tours d'une même session passent l'un après l'autre."""
    lock = _LOCKS.setdefault(req.session_id, asyncio.Lock())
    async with lock:
        return await _repondre(req)


async def _repondre(req: AgentRequest) -> AgentReply:
    history = SESSIONS.setdefault(req.session_id, [])
    user_msg = {"role": "user", "content": _user_text(req, first_turn=not history)}
    trace: list[tuple[str, str]] = []
    token = agent_tools.TRACE.set(trace)
    canal_token = agent_tools.CANAL.set(req.canal)
    new_messages: list = []
    last = None
    try:
        if llm_compat.enabled():  # pas de clé Anthropic : fournisseurs gratuits compatibles OpenAI (Groq, Gemini…)
            text, finish, new_messages = await llm_compat.run_tools(
                PROMPT, [*history, user_msg], agent_tools.TOOLS, max_iterations=12)
            last = SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason=finish)
        else:
            last = await _claude_turn(history, user_msg, new_messages)
    except (anthropic.APIError, TypeError, llm_compat.LLMUnavailable) as e:
        # TypeError : le SDK la lève quand aucun identifiant n'est configuré (pas de clé API).
        log.exception("agent: LLM unavailable")
        ticket = await _escalader(f"Agent indisponible ({type(e).__name__}).", req)
        return AgentReply(session_id=req.session_id, reponse=INDISPONIBLE_MSG, outils_appeles=[n for n, _ in trace],
                          escalade=True, ticket=ticket, client_id=_client_from(trace, req))
    finally:
        agent_tools.TRACE.reset(token)
        agent_tools.CANAL.reset(canal_token)
    return await _finir(req, history, user_msg, trace, new_messages, last)


async def _claude_turn(history: list, user_msg: dict, new_messages: list):
    """Boucle d'outils Claude ; ajoute les messages du tour à new_messages et renvoie le dernier message."""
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


async def _finir(req: AgentRequest, history: list, user_msg: dict, trace: list, new_messages: list, last) -> AgentReply:
    called = [n for n, _ in trace]
    outputs = [o for _, o in trace]
    ticket = next((json.loads(o)["ticket"] for n, o in trace if n == "ouvrir_ticket"), None)
    reponse = "".join(b.text for b in last.content if b.type == "text").strip() if last else ""
    # Refus, réponse coupée, plafond d'itérations atteint au milieu des outils, ou tour sans texte :
    # le message promet un conseiller, donc un ticket existe toujours.
    if last is None or last.stop_reason not in ("end_turn", "stop_sequence") or not reponse:
        if ticket is None:
            ticket = await _escalader(
                f"Réponse de l'agent inexploitable ({last.stop_reason if last else 'aucun message'}).", req)
        history.extend([user_msg, {"role": "assistant", "content": ESCALADE_MSG}])
        return AgentReply(session_id=req.session_id, reponse=ESCALADE_MSG, outils_appeles=called,
                          escalade=True, ticket=ticket, client_id=_client_from(trace, req))

    bad = montants_non_sources(reponse, outputs)
    if bad:
        log.warning("agent: unsourced amounts blocked: %s", bad)
        ticket = await _escalader(f"Réponse bloquée par le garde-fou (montants non sourcés : {', '.join(bad)}).", req)
        # Ce tour est remplacé par l'escalade (ajout en fin d'historique seulement).
        msg = GARDE_FOU_TEL if req.canal == "telephone" else GARDE_FOU_MSG
        history.extend([user_msg, {"role": "assistant", "content": msg}])
        return AgentReply(session_id=req.session_id, reponse=msg, outils_appeles=called + ["garde_fou"],
                          escalade=True, ticket=ticket, client_id=_client_from(trace, req))

    history.extend([user_msg, *new_messages])
    return AgentReply(session_id=req.session_id, reponse=reponse, outils_appeles=called,
                      escalade=ticket is not None, ticket=ticket, devis=_quote_from(trace),
                      client_id=_client_from(trace, req))
