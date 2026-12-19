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
    assert r.escalade is True and r.ticket and "conseiller" in r.reponse
