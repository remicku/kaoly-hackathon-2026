"""Client Claude partagé (modèle et clé lus dans l'environnement)."""
from anthropic import AsyncAnthropic

from backend import config, llm_compat

client = AsyncAnthropic()


async def rediger(system: str, contexte: str, max_tokens: int = 2000) -> str:
    """Un appel simple pour rédiger un texte (brouillons de mails du cockpit). Renvoie le texte seul."""
    if llm_compat.enabled():  # pas de clé Anthropic : Groq / Gemini / OpenRouter
        return await llm_compat.complete(system, contexte, max_tokens)
    response = await client.beta.messages.create(
        model=config.MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": contexte}],
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        return ""
    return "".join(b.text for b in response.content if b.type == "text").strip()
