from datetime import date

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.api.quotes import router
from backend.engine.quotes import QUOTES, accept_quote, get_quote, price_quote, quote_actions, save_quote

KB = date(2026, 11, 30)


# ---------------------------------------------------------------- plan (B4)
def test_repair_without_contract_paris(data):
    q = price_quote(data, "CLI-10008", "reparation", KB, "EQ-100040", ["COMP-POL-100"], 1.0)
    assert q.total_ht == round(79 + 92 + 1005.38, 2)


def test_repair_confort_parts_only(data):
    q = price_quote(data, "CLI-10079", "reparation", KB, "EQ-100650", ["COMP-POL-100"], 1.0)
    assert q.total_ht == 1005.38


def test_contract_quote_uses_fleet_count(data):
    q = price_quote(data, "CLI-10008", "contrat", KB, formule="Confort")
    assert q.total_ht == 890 + 110 * 5


def test_replacement_is_flagged_estimate(data):
    q = price_quote(data, "CLI-10008", "remplacement", KB, "EQ-100040")
    assert q.estimation and "similar accepted quotes" in q.note


def test_vat(data):
    q = price_quote(data, "CLI-10008", "reparation", KB, "EQ-100040", [], 1.0)
    assert q.total_ttc == round(q.total_ht * 1.2, 2)


# ---------------------------------------------------------------- compléments
def test_repair_lines_have_sources_and_included_label(data):
    q = price_quote(data, "CLI-10079", "reparation", KB, "EQ-100650", ["COMP-POL-100"], 1.0)
    assert all(line.source for line in q.lignes)
    included = [line for line in q.lignes if line.total_ht == 0]
    assert included and all("included in your Confort contract" in line.libelle for line in included)
    assert any(line.source == "catalogue:COMP-POL-100" for line in q.lignes)
    assert q.client.id == "CLI-10079" and q.client.site == "Paris"


def test_replacement_uses_equipment_type_objet(data):
    q = price_quote(data, "CLI-10008", "remplacement", KB, "EQ-100040")
    assert "89 similar accepted quotes" in q.note
    assert q.total_ht == 7758.16
    assert q.statut == "a_valider"


def test_contract_note_shows_spend_outside_contract(data):
    q = price_quote(data, "CLI-10008", "contrat", KB, formule="Confort")
    assert "spent without contract over 12 months: €171.00" in q.note


def test_small_quote_is_sent_large_is_held(data):
    small = price_quote(data, "CLI-10008", "reparation", KB, "EQ-100040", [], 1.0)
    large = price_quote(data, "CLI-10008", "reparation", KB, "EQ-100040", ["COMP-POL-100"] * 2, 1.0)
    assert small.statut == "envoye" and large.statut == "a_valider"


def test_unknown_client_raises(data):
    with pytest.raises(ValueError):
        price_quote(data, "CLI-00000", "reparation", KB)


def test_save_get_accept_round_trip(data):
    q = save_quote(price_quote(data, "CLI-10008", "reparation", KB, "EQ-100040", [], 1.0))
    assert get_quote(q.id) == q
    accepted = accept_quote(q.id)
    assert accepted.statut == "accepte" and get_quote(q.id).statut == "accepte"
    assert get_quote("DQ-INCONNU") is None
    with pytest.raises(KeyError):
        accept_quote("DQ-INCONNU")


def test_quote_actions(data):
    held = save_quote(price_quote(data, "CLI-10008", "remplacement", KB, "EQ-100040"))
    actions = quote_actions(data, KB)
    assert actions and all(a.file == "devis" and a.sources for a in actions)
    ids = {a.id for a in actions}
    assert "dev-DV26-01600" in ids and f"dev-{held.id}" in ids
    csv_action = next(a for a in actions if a.id == "dev-DV26-01600")
    assert csv_action.client.id == "CLI-21838" and csv_action.montant_eur == 1261.0
    QUOTES.pop(held.id)


# ---------------------------------------------------------------- page et acceptation
@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_quote_page_and_accept(data, client):
    q = save_quote(price_quote(data, "CLI-10008", "reparation", KB, "EQ-100040", ["COMP-POL-100"], 1.0))
    page = client.get(f"/devis/{q.id}")
    assert page.status_code == 200 and page.headers["content-type"].startswith("text/html")
    assert "1 411,66" in page.text.replace("\u202f", " ").replace("\u00a0", " ")
    assert "J'accepte le devis" in page.text and "valable 30 jours" in page.text
    assert "fetch('/api/quotes/'" in page.text and "a_valider" not in page.text

    r = client.post(f"/api/quotes/{q.id}/accept")
    assert r.status_code == 200 and r.json()["statut"] == "accepte"
    assert "J'accepte le devis" not in client.get(f"/devis/{q.id}").text


def test_unknown_quote_404(client):
    assert client.get("/devis/DQ-INCONNU").status_code == 404
    assert client.post("/api/quotes/DQ-INCONNU/accept").status_code == 404
