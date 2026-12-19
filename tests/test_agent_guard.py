from backend.agent.agent import montants_non_sources


def test_guard_blocks_invented_amount():
    assert montants_non_sources("Cela vous coûtera 250 €.", ['{"total_ht": 171.0}']) == ["250 €"]


def test_guard_accepts_sourced_amount():
    assert montants_non_sources("Le total est de 1 176,38 €.", ['{"total_ht": 1176.38}']) == []


def test_guard_accepts_french_formatted_source():
    assert montants_non_sources("Il reste 1 368,00 € à régler.", ['{"ttc": "1 368,00"}']) == []


def test_guard_reads_hourly_rate():
    assert montants_non_sources("Comptez 79 € plus 92 €/h.", ['{"prix_annonce": "79 € de déplacement + 92 €/h"}']) == []


async def test_agent_without_credentials_escalates_instead_of_crashing(monkeypatch, data):
    from types import SimpleNamespace

    from backend import llm
    from backend.agent.agent import repondre
    from backend.models import AgentRequest

    def no_credentials(**_):
        raise TypeError('"Could not resolve authentication method. Expected one of api_key, auth_token"')

    fake = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(tool_runner=no_credentials)))
    monkeypatch.setattr(llm, "client", fake)
    r = await repondre(AgentRequest(session_id="nocreds", message="il arrive quand ?"))
    assert r.escalade is True and r.ticket and "advisor" in r.reponse


def test_guard_blocks_invented_amount_written_with_euros_or_eur():
    assert montants_non_sources("Cela fait 250 euros, ou 300 EUR.", ['{"total_ht": 171.0}']) == ["250 euros", "300 EUR"]


def test_guard_accepts_sourced_amount_written_with_euros():
    assert montants_non_sources("Le total est de 1 176,38 euros.", ['{"total_ht": 1176.38}']) == []


# --- tours sans réponse exploitable : escalade réelle (ticket), jamais une promesse dans le vide ---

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
    ("refusal", ""),               # refus du modèle
    ("max_tokens", "Je regarde"),  # réponse coupée
    ("tool_use", "Je vérifie"),    # plafond d'itérations atteint au milieu des outils
    ("end_turn", ""),              # fin de tour sans texte
])
async def test_unusable_turn_escalates_with_a_real_ticket(monkeypatch, data, stop_reason, text):
    from types import SimpleNamespace

    from backend import llm
    from backend.agent.agent import ESCALADE_MSG, repondre
    from backend.agent.tools import TICKETS
    from backend.models import AgentRequest

    runner = SimpleNamespace(tool_runner=lambda **_: _FakeRunner([_message(stop_reason, text)]))
    monkeypatch.setattr(llm, "client", SimpleNamespace(beta=SimpleNamespace(messages=runner)))
    r = await repondre(AgentRequest(session_id=f"unusable-{stop_reason}", message="il arrive quand ?"))
    assert r.escalade is True and r.reponse == ESCALADE_MSG
    assert r.ticket in TICKETS and TICKETS[r.ticket]["service"] == "sav"


def test_english_amounts_are_checked():
    from backend.agent.agent import montants_non_sources
    sources = ['{"total_ttc": 1234.56, "total_ht": 1028.8}']
    assert montants_non_sources("The total is €1,234.56 including VAT.", sources) == []
    assert montants_non_sources("That's 1,028.80 € before tax.", sources) == []
    assert montants_non_sources("It will cost €999.", sources) == ["€999"]
    assert montants_non_sources("Roughly 2,500 euros.", sources) == ["2,500 euros"]


def test_english_formatted_sources_are_read():
    from backend.agent.agent import montants_non_sources
    sources = ['{"montant": "€1,176.38 incl. VAT", "indemnite": "€40.00"}']
    assert montants_non_sources("Please pay €1,176.38 plus the €40.00 fixed fee.", sources) == []
    assert montants_non_sources("Please pay €1,176.00.", sources) == ["€1,176.00"]
