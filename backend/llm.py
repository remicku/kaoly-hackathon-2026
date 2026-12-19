"""Shared Claude client (model and key read from the environment)."""
from anthropic import AsyncAnthropic

from backend import config, llm_compat

client = AsyncAnthropic()


async def draft_text(system: str, context: str, max_tokens: int = 2000) -> str:
    """One plain call to write a text (cockpit e-mail drafts, call summaries). Returns the text only."""
    if llm_compat.enabled():  # no Anthropic key: Groq / Gemini / OpenRouter
        return await llm_compat.complete(system, context, max_tokens)
    response = await client.beta.messages.create(
        model=config.MODEL,
        max_tokens=max_tokens,
        system=system,
        messages=[{"role": "user", "content": context}],
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        return ""
    return "".join(b.text for b in response.content if b.type == "text").strip()
