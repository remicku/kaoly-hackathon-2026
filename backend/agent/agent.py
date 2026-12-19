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

_JOURS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
PROMPT = (Path(__file__).parent / "prompt.md").read_text(encoding="utf-8").replace(
    "{today}", f"{_JOURS[config.TODAY.weekday()]} {config.TODAY.strftime('%d/%m/%Y')}")
SESSIONS: dict[str, list] = {}
_LOCKS: dict[str, asyncio.Lock] = {}

ESCALADE_MSG = "Je transmets votre demande à un conseiller, qui revient vers vous rapidement."
GARDE_FOU_MSG = ("Je préfère faire vérifier ce point par un conseiller avant de vous donner un chiffre. "
                 "Je lui transmets votre demande, il revient vers vous rapidement.")
INDISPONIBLE_MSG = ("Notre assistant est momentanément indisponible. Je transmets votre demande à un conseiller, "
                    "qui revient vers vous rapidement.")

_AMOUNT_IN_REPLY = re.compile(r"(\d[\d \u00a0\u202f.,]*?)\s?(?:€|(?i:euros?|eur)\b)")
_NUM_IN_SOURCE = re.compile(r"\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?")


def _parse_amount(raw: str) -> float | None:
    """'1 176,38' / '1176.38' / '1.176,38' / '250' -> float."""
    s = re.sub(r"[ \u00a0\u202f€]", "", raw).strip(".,")
    if not s:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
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
        v = _parse_amount(m.group(1))
        if v is not None and v not in sources:
            bad.append(raw)
    return bad


def _user_text(req: AgentRequest, first_turn: bool) -> str:
    parts = []
    if first_turn:
        if req.canal == "telephone":
            parts.append("[Canal : téléphone — appel pris en débordement, tous les conseillers sont occupés. "
                         "Réponses de deux phrases au plus, lisibles à voix haute. Ne promettez aucun rappel à "
                         "heure fixe ; au-delà d'une information simple, dites qu'un conseiller rappelle.]")
        else:
            canal = {"web": "chat web (ou appel vocal)", "whatsapp": "WhatsApp", "email": "e-mail"}[req.canal]
            parts.append(f"[Canal : {canal}]")
        ref = get_client(get_data(), req.client_id) if req.client_id else None
        if ref:
            parts.append(f"[Appelant déjà identifié : client_id={ref.id}, {ref.nom} ({ref.site})"
                         + (f", téléphone {ref.telephone}" if ref.telephone else "") + "]")
        elif req.telephone:
            parts.append(f"[Numéro de l'appelant : {req.telephone}]")
        if req.canal == "email":
            parts.append("[Rédigez une réponse par e-mail : formule d'appel, corps court, signature "
                         "« Le service client Brévane ».]")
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
        history.extend([user_msg, {"role": "assistant", "content": GARDE_FOU_MSG}])
        return AgentReply(session_id=req.session_id, reponse=GARDE_FOU_MSG, outils_appeles=called + ["garde_fou"],
                          escalade=True, ticket=ticket, client_id=_client_from(trace, req))

    history.extend([user_msg, *new_messages])
    return AgentReply(session_id=req.session_id, reponse=reponse, outils_appeles=called,
                      escalade=ticket is not None, ticket=ticket, devis=_quote_from(trace),
                      client_id=_client_from(trace, req))
