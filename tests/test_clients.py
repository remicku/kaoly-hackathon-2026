"""Fiche client : recherche (téléphone, nom, SIRET) et dossier complet, Paris et Lyon."""


def test_search_by_name_accents_and_case(client):
    ids = [c["id"] for c in client.get("/api/clients/search?q=pausa cafe lyon").json()]
    assert "411LY0100" in ids


def test_search_by_shared_phone_returns_every_site(client):
    ids = {c["id"] for c in client.get("/api/clients/search", params={"q": "06 39 98 24 95"}).json()}
    assert {"411LY0100", "CLI-10097"} <= ids


def test_short_query_returns_nothing(client):
    assert client.get("/api/clients/search?q=a").json() == []


def test_paris_sheet(client):
    s = client.get("/api/clients/CLI-10000").json()
    assert s["client"]["id"] == "CLI-10000" and s["client"]["site"] == "Paris"
    assert any(e["equipement_id"] == "EQ-100002" for e in s["equipements"])
    assert s["contrats"] and {"factures_ouvertes", "total_du", "devis"} <= set(s["compte"])
    assert s["interventions_recentes"] and s["controles_fluides"]


def test_lyon_sheet_shows_planned_visit(client):
    s = client.get("/api/clients/411LY0136").json()
    assert any(x["planif_id"] == "PLAN-2026-0080" for x in s["interventions_a_venir"])


def test_sheet_lists_pending_cockpit_actions(client, monkeypatch):
    monkeypatch.setenv("RELANCE_AUTO", "0")
    a = client.get("/api/actions?file=recouvrement&limit=1").json()[0]
    s = client.get(f"/api/clients/{a['client']['id']}").json()
    assert a["id"] in [x["id"] for x in s["actions_en_cours"]]


def test_unknown_client_is_404(client):
    assert client.get("/api/clients/NOPE").status_code == 404
