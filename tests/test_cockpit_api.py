"""Cockpit du matin : files, brouillon IA sous garde-fou, envoi validé, outbox. Sans réseau."""
import pytest

from backend import config, llm, outbox
from backend.api import cockpit
from backend.engine import followups


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    monkeypatch.setenv("RELANCE_AUTO", "0")  # ici : le parcours manuel (relances automatiques : test_relances.py)
    monkeypatch.setattr(cockpit, "_STATE", {})
    monkeypatch.setattr(outbox, "OUTBOX", [])


@pytest.fixture
def smtp_ok(monkeypatch):
    sent = []
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    monkeypatch.setenv("SMTP_URL", "smtp://demo:pw@smtp.example.org:587")
    monkeypatch.setattr(outbox, "_send_email", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


def _first(client, file, pred=lambda a: True):
    return next(a for a in client.get(f"/api/actions?file={file}&limit=500").json() if pred(a))


def test_actions_have_sources(client):
    acts = client.get("/api/actions?file=recouvrement&limit=5").json()
    assert len(acts) == 5 and all(a["sources"] for a in acts)


def test_formal_notice_needs_human(client):
    a = next(x for x in client.get("/api/actions?file=recouvrement&limit=500").json() if "mise en demeure" in x["raison"])
    assert client.post(f"/api/actions/{a['id']}/send", json={}).status_code == 409


def test_queues_cover_four_files_with_counts(client):
    q = {x["file"]: x for x in client.get("/api/queues").json()}
    assert set(q) == {"factures", "recouvrement", "renouvellements", "devis"}
    assert all(x["nb"] > 0 and x["montant_eur"] > 0 for x in q.values())


def test_unknown_file_is_400(client):
    assert client.get("/api/actions?file=nope").status_code == 400


def test_draft_keeps_only_sourced_amounts(client, monkeypatch):
    a = _first(client, "renouvellements")
    montant = f"{a['montant_eur']:,.2f}".replace(",", " ").replace(".", ",")

    async def fake(system, contexte, max_tokens=2000):
        return f"Objet : Renouvellement de votre contrat\n\nBonjour,\nLe prix annuel est de {montant} €.\nCordialement"

    monkeypatch.setattr(llm, "rediger", fake)
    r = client.post(f"/api/actions/{a['id']}/draft")
    assert r.status_code == 200 and r.json()["message"].startswith("Objet : Renouvellement")


def test_draft_with_invented_amount_is_blocked(client, monkeypatch):
    a = _first(client, "factures")
    calls = []

    async def fake(system, contexte, max_tokens=2000):
        calls.append(system)
        return "Objet : Facture\n\nVous nous devez 9 999,99 €."

    monkeypatch.setattr(llm, "rediger", fake)
    r = client.post(f"/api/actions/{a['id']}/draft")
    assert r.status_code == 422 and "9 999,99" in r.json()["detail"] and len(calls) == 2


def test_formal_notice_draft_may_cite_the_40_eur_indemnity(client, monkeypatch):
    a = _first(client, "recouvrement", lambda x: "mise en demeure" in x["raison"])

    async def fake(system, contexte, max_tokens=2000):
        assert "40,00 €" in contexte and "L441-10" in system
        return "Objet : Mise en demeure\n\nUne indemnité forfaitaire de 40 € s'ajoute."

    monkeypatch.setattr(llm, "rediger", fake)
    assert client.post(f"/api/actions/{a['id']}/draft").status_code == 200


def test_send_goes_to_demo_inbox_and_leaves_queue(client, smtp_ok):
    a = _first(client, "renouvellements")
    r = client.post(f"/api/actions/{a['id']}/send", json={"message": "Objet : Votre contrat\n\nBonjour."})
    m = r.json()
    assert r.status_code == 200 and m["livre"] is True and m["destinataire_demo"] == "demo@example.org"
    assert smtp_ok[0][0] == "demo@example.org" and smtp_ok[0][1].endswith("Votre contrat")
    assert a["id"] not in [x["id"] for x in client.get("/api/actions?file=renouvellements&limit=500").json()]
    assert client.get("/api/outbox").json()[0]["action_id"] == a["id"]


def test_undelivered_send_is_not_marked_sent(client, monkeypatch):
    monkeypatch.delenv("SMTP_URL", raising=False)
    a = _first(client, "factures")
    m = client.post(f"/api/actions/{a['id']}/send", json={"message": "Objet : Facture\n\nBonjour."}).json()
    assert m["livre"] is False and m["erreur"]
    assert a["id"] in [x["id"] for x in client.get("/api/actions?file=factures&limit=500").json()]


def test_formal_notice_with_a_name_is_sent(client, smtp_ok):
    a = _first(client, "recouvrement", lambda x: "mise en demeure" in x["raison"])
    r = client.post(f"/api/actions/{a['id']}/send", json={"message": "Objet : Mise en demeure\n\nBonjour.",
                                                          "valide_par": "Mme Martin"})
    assert r.status_code == 200 and r.json()["livre"] is True


def test_big_quote_needs_a_name(client, smtp_ok):
    a = _first(client, "devis", lambda x: x["montant_eur"] > config.QUOTE_AUTO_SEND_MAX_HT)
    assert client.post(f"/api/actions/{a['id']}/send", json={"message": "Objet : Devis\n\nBonjour."}).status_code == 409


def test_send_without_message_is_400(client):
    a = _first(client, "renouvellements")
    assert client.post(f"/api/actions/{a['id']}/send", json={}).status_code == 400


def test_ignore_then_restore(client):
    a = _first(client, "factures")
    assert client.post(f"/api/actions/{a['id']}/ignore").json()["statut"] == "ignore"
    assert a["id"] not in [x["id"] for x in client.get("/api/actions?file=factures&limit=500").json()]
    assert client.post(f"/api/actions/{a['id']}/restore").json()["statut"] == "a_faire"


def test_invoice_disputed_by_the_agent_leaves_collection_queue(client, monkeypatch):
    monkeypatch.setattr(followups, "DISPUTED_INVOICES", set())
    a = _first(client, "recouvrement")
    followups.dispute_invoice(a["sources"]["facture"])
    assert a["id"] not in [x["id"] for x in client.get("/api/actions?file=recouvrement&limit=500").json()]


def test_invoice_mail_carries_the_invoice_link(client, smtp_ok, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_URL", "https://brevane.example")
    a = _first(client, "factures")
    m = client.post(f"/api/actions/{a['id']}/send", json={"message": "Objet : Votre facture\n\nBonjour."}).json()
    assert m["livre"] is True and f"https://brevane.example/facture/{a['sources']['intervention']}" in smtp_ok[0][2]


def test_invoice_draft_gets_ttc_and_due_date(client, monkeypatch):
    a = _first(client, "factures")
    seen = {}

    async def fake(system, contexte, max_tokens=2000):
        seen["ctx"], seen["sys"] = contexte, system
        return "Objet : Facture\n\nBonjour."

    monkeypatch.setattr(llm, "rediger", fake)
    assert client.post(f"/api/actions/{a['id']}/draft").status_code == 200
    assert "TTC" in seen["ctx"] and "echeance_paiement" in seen["ctx"] and "pièce jointe" in seen["sys"]
