import json

from backend.agent.tools import identifier_client, statut_intervention


async def test_tool_identifier_unknown_asks_question(data):
    out = json.loads(await identifier_client(telephone="0700000000"))
    assert out["trouve"] is False and out["question"]


async def test_tool_identifier_shared_phone_asks_which_site(data):
    out = json.loads(await identifier_client(telephone="06 39 98 24 95"))
    assert len(out["clients"]) == 2 and out["question"]


async def test_tool_identifier_single_match(data):
    out = json.loads(await identifier_client(recherche="pizzeria fratelli paris 15"))
    assert out["trouve"] is True and out["clients"][0]["id"] == "CLI-10644" and out["question"] is None


async def test_tool_status_no_visit_says_so(data):
    out = json.loads(await statut_intervention(client_id="CLI-10008"))
    assert out["interventions"] == [] and "aucune" in out["message"]
