from backend.agent.agent import unsourced_amounts


def test_guard_blocks_invented_amount():
    assert unsourced_amounts("It will cost you 250 €.", ['{"total_excl_vat": 171.0}']) == ["250 €"]


def test_guard_accepts_sourced_amount():
    assert unsourced_amounts("The total is 1 176,38 €.", ['{"total_excl_vat": 1176.38}']) == []


def test_guard_accepts_french_formatted_source():
    assert unsourced_amounts("1 368,00 € is left to pay.", ['{"incl_vat": "1 368,00"}']) == []


def test_guard_reads_hourly_rate():
    assert unsourced_amounts("Count 79 € plus 92 €/h.", ['{"quoted_price": "79 € call-out + 92 €/h"}']) == []


async def test_agent_without_credentials_escalates_instead_of_crashing(monkeypatch, data):
    from types import SimpleNamespace

    from backend import llm
    from backend.agent.agent import respond
    from backend.models import AgentRequest

    def no_credentials(**_):
        raise TypeError('"Could not resolve authentication method. Expected one of api_key, auth_token"')

    fake = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(tool_runner=no_credentials)))
    monkeypatch.setattr(llm, "client", fake)
    r = await respond(AgentRequest(session_id="nocreds", message="when is he coming?"))
    assert r.escalated is True and r.ticket and "advisor" in r.answer


def test_guard_blocks_invented_amount_written_with_euros_or_eur():
    assert unsourced_amounts("That makes 250 euros, or 300 EUR.", ['{"total_excl_vat": 171.0}']) == ["250 euros", "300 EUR"]


def test_guard_accepts_sourced_amount_written_with_euros():
    assert unsourced_amounts("The total is 1 176,38 euros.", ['{"total_excl_vat": 1176.38}']) == []


# --- turns without a usable answer: a real escalation (ticket), never an empty promise ---

import pytest


class _FakeRunner:
    def __init__(self, messages):
        self._it = iter(messages)

    def __aiter__(self):
        return self

    async def __anext__(self):
        try:
            return next(self._it)
        except StopIteration:
            raise StopAsyncIteration

    async def generate_tool_call_response(self):
        return None


def _message(stop_reason, text):
    from types import SimpleNamespace

    content = [SimpleNamespace(type="text", text=text)] if text else []
    return SimpleNamespace(stop_reason=stop_reason, content=content,
                           to_param=lambda: {"role": "assistant", "content": text or "…"})


@pytest.mark.parametrize("stop_reason,text", [
    ("refusal", ""),               # the model refuses
    ("max_tokens", "Let me look"), # truncated answer
    ("tool_use", "Checking"),      # iteration cap reached in the middle of the tools
    ("end_turn", ""),              # end of turn without text
])
async def test_unusable_turn_escalates_with_a_real_ticket(monkeypatch, data, stop_reason, text):
    from types import SimpleNamespace

    from backend import llm
    from backend.agent.agent import ESCALATION_MSG, respond
    from backend.agent.tools import TICKETS
    from backend.models import AgentRequest

    runner = SimpleNamespace(tool_runner=lambda **_: _FakeRunner([_message(stop_reason, text)]))
    monkeypatch.setattr(llm, "client", SimpleNamespace(beta=SimpleNamespace(messages=runner)))
    r = await respond(AgentRequest(session_id=f"unusable-{stop_reason}", message="when is he coming?"))
    assert r.escalated is True and r.answer == ESCALATION_MSG
    assert r.ticket in TICKETS and TICKETS[r.ticket]["service"] == "after_sales"


def test_english_amounts_are_checked():
    from backend.agent.agent import unsourced_amounts
    sources = ['{"total_ttc": 1234.56, "total_ht": 1028.8}']
    assert unsourced_amounts("The total is €1,234.56 including VAT.", sources) == []
    assert unsourced_amounts("That's 1,028.80 € before tax.", sources) == []
    assert unsourced_amounts("It will cost €999.", sources) == ["€999"]
    assert unsourced_amounts("Roughly 2,500 euros.", sources) == ["2,500 euros"]


def test_english_formatted_sources_are_read():
    from backend.agent.agent import unsourced_amounts
    sources = ['{"amount": "€1,176.38 incl. VAT", "fixed_recovery_fee": "€40.00"}']
    assert unsourced_amounts("Please pay €1,176.38 plus the €40.00 fixed fee.", sources) == []
    assert unsourced_amounts("Please pay €1,176.00.", sources) == ["€1,176.00"]
