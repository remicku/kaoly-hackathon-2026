import json

from backend.agent.tools import identify_customer, get_visit_status


async def test_tool_identify_unknown_asks_question(data):
    out = json.loads(await identify_customer(phone="0700000000"))
    assert out["found"] is False and out["question"]


async def test_tool_identify_shared_phone_asks_which_site(data):
    out = json.loads(await identify_customer(phone="06 39 98 24 95"))
    assert len(out["clients"]) == 2 and out["question"]


async def test_tool_identify_single_match(data):
    out = json.loads(await identify_customer(query="pizzeria fratelli paris 15"))
    assert out["found"] is True and out["clients"][0]["id"] == "CLI-10644" and out["question"] is None


async def test_tool_status_no_visit_says_so(data):
    out = json.loads(await get_visit_status(client_id="CLI-10008"))
    assert out["visits"] == [] and "no visit" in out["message"]
