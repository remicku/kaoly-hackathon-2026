from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.quotes import router
from backend.engine.quotes import QUOTES, accept_quote, get_quote, price_quote, quote_actions, save_quote

KB = date(2026, 11, 30)


# ---------------------------------------------------------------- plan (B4)
def test_repair_without_contract_paris(data):
    q = price_quote(data, "CLI-10008", "repair", KB, "EQ-100040", ["COMP-POL-100"], 1.0)
    assert q.total_excl_vat == round(79 + 92 + 1005.38, 2)


def test_repair_confort_parts_only(data):
    q = price_quote(data, "CLI-10079", "repair", KB, "EQ-100650", ["COMP-POL-100"], 1.0)
    assert q.total_excl_vat == 1005.38


def test_contract_quote_uses_fleet_count(data):
    q = price_quote(data, "CLI-10008", "contract", KB, plan="Confort")
    assert q.total_excl_vat == 890 + 110 * 5


def test_replacement_is_flagged_estimate(data):
    q = price_quote(data, "CLI-10008", "replacement", KB, "EQ-100040")
    assert q.estimation and "similar accepted quotes" in q.note


def test_vat(data):
    q = price_quote(data, "CLI-10008", "repair", KB, "EQ-100040", [], 1.0)
    assert q.total_incl_vat == round(q.total_excl_vat * 1.2, 2)


# ---------------------------------------------------------------- more checks
def test_repair_lines_have_sources_and_included_label(data):
    q = price_quote(data, "CLI-10079", "repair", KB, "EQ-100650", ["COMP-POL-100"], 1.0)
    assert all(line.source for line in q.lines)
    included = [line for line in q.lines if line.total_excl_vat == 0]
    assert included and all("included in your Confort contract" in line.label for line in included)
    assert any(line.source == "catalogue:COMP-POL-100" for line in q.lines)
    assert q.client.id == "CLI-10079" and q.client.site == "Paris"


def test_replacement_uses_equipment_type_subject(data):
    q = price_quote(data, "CLI-10008", "replacement", KB, "EQ-100040")
    assert "89 similar accepted quotes" in q.note
    assert q.total_excl_vat == 7758.16
    assert q.status == "pending_approval"


def test_contract_note_shows_spend_outside_contract(data):
    q = price_quote(data, "CLI-10008", "contract", KB, plan="Confort")
    assert "spent without contract over 12 months: €171.00" in q.note


def test_every_ai_quote_waits_for_a_human(data):
    small = price_quote(data, "CLI-10008", "repair", KB, "EQ-100040", [], 1.0)
    large = price_quote(data, "CLI-10008", "repair", KB, "EQ-100040", ["COMP-POL-100"] * 2, 1.0)
    assert small.status == large.status == "pending_approval"


def test_unknown_client_raises(data):
    with pytest.raises(ValueError):
        price_quote(data, "CLI-00000", "repair", KB)


def test_save_get_accept_round_trip(data):
    q = save_quote(price_quote(data, "CLI-10008", "repair", KB, "EQ-100040", [], 1.0))
    assert get_quote(q.id) == q
    accepted = accept_quote(q.id)
    assert accepted.status == "accepted" and get_quote(q.id).status == "accepted"
    assert get_quote("DQ-UNKNOWN") is None
    with pytest.raises(KeyError):
        accept_quote("DQ-UNKNOWN")


def test_quote_actions(data):
    held = save_quote(price_quote(data, "CLI-10008", "replacement", KB, "EQ-100040"))
    actions = quote_actions(data, KB)
    assert actions and all(a.queue == "quotes" and a.sources for a in actions)
    ids = {a.id for a in actions}
    assert "quote-DV26-01600" in ids and f"quote-{held.id}" in ids
    csv_action = next(a for a in actions if a.id == "quote-DV26-01600")
    assert csv_action.client.id == "CLI-21838" and csv_action.amount_eur == 1261.0
    QUOTES.pop(held.id)


# ---------------------------------------------------------------- page and acceptance
@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_quote_page_and_accept(data, client):
    q = save_quote(price_quote(data, "CLI-10008", "repair", KB, "EQ-100040", ["COMP-POL-100"], 1.0))
    page = client.get(f"/quote/{q.id}")
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    assert "€1,411.66" in page.text
    assert "I accept the quote" in page.text and "valid for 30 days" in page.text
    assert "fetch('/api/quotes/'" in page.text and "pending_approval" not in page.text

    r = client.post(f"/api/quotes/{q.id}/accept")
    assert r.status_code == 200 and r.json()["status"] == "accepted"
    assert "I accept the quote" not in client.get(f"/quote/{q.id}").text


def test_unknown_quote_404(client):
    assert client.get("/quote/DQ-UNKNOWN").status_code == 404
    assert client.post("/api/quotes/DQ-INCONNU/accept").status_code == 404
