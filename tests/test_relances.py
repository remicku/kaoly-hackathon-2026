"""Relances de paiement automatiques : modèles, lots, file humaine réduite aux mises en demeure. Sans réseau."""
import asyncio

import pytest

from backend import config, outbox
from backend.api import cockpit, relances


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    monkeypatch.setattr(cockpit, "_STATE", {})
    monkeypatch.setattr(outbox, "OUTBOX", [])
    monkeypatch.setattr(relances, "_ETAT", {"dernier_lot": None, "prochain_lot": None, "derniere_erreur": None})
    monkeypatch.delenv("RELANCE_AUTO", raising=False)


@pytest.fixture
def smtp_ok(monkeypatch):
    sent = []
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    monkeypatch.setenv("SMTP_URL", "smtp://demo:pw@smtp.example.org:587")
    monkeypatch.setattr(outbox, "_send_email", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


def _par_palier(palier):
    return next(a for a in relances.en_attente() if cockpit._palier(a) == palier)


@pytest.mark.parametrize("palier", ["courtois", "rappel", "appel"])
def test_message_uses_engine_figures_only(palier):
    a = _par_palier(palier)
    objet, corps = relances.message(a)
    assert a.sources["facture"] in objet and a.sources["facture"] in corps
    assert cockpit._eur(a.montant_eur) in corps and cockpit._date(a.echeance) in corps
    assert "L441-10" not in corps and "indemnité" not in corps  # mentions réservées à la mise en demeure
    assert corps.startswith("Bonjour,") and corps.endswith("Brévane")


def test_formal_notice_is_automatic_with_legal_mentions():
    a = _par_palier("mise_en_demeure")
    objet, corps = relances.message(a)
    assert objet.startswith("Mise en demeure") and "8 jours" in corps
    assert "40,00 €" in corps and "L441-10" in corps and cockpit._eur(a.montant_eur) in corps


def test_human_queue_is_empty_when_automatic(client):
    assert client.get("/api/actions?file=recouvrement&limit=500").json() == []
    q = next(x for x in client.get("/api/queues").json() if x["file"] == "recouvrement")
    assert q["nb"] == 0 and q["auto"] > 0


def test_switch_off_brings_reminders_back_to_the_queue(client, monkeypatch):
    monkeypatch.setenv("RELANCE_AUTO", "0")
    acts = client.get("/api/actions?file=recouvrement&limit=500").json()
    assert any("mise en demeure" not in a["raison"] for a in acts)
    assert next(x for x in client.get("/api/queues").json() if x["file"] == "recouvrement")["auto"] == 0


def test_batch_sends_and_marks_actions(smtp_ok):
    avant = len(relances.en_attente())
    envoyes = asyncio.run(relances.lancer_lot(3))
    assert len(envoyes) == 3 and all(m.livre and m.auto for m in envoyes) and len(smtp_ok) == 3
    assert len(relances.en_attente()) == avant - 3
    assert all(cockpit._STATE[m.action_id]["statut"] == "envoye" for m in envoyes)


def test_failed_send_stops_batch_and_keeps_action(monkeypatch):
    monkeypatch.setattr(config, "DEMO_EMAIL", "")
    premier = relances.en_attente()[0]
    envoyes = asyncio.run(relances.lancer_lot(5))
    assert len(envoyes) == 1 and not envoyes[0].livre
    assert relances._ETAT["derniere_erreur"] and premier.id not in cockpit._STATE
    assert relances.en_attente()[0].id == premier.id


def test_status_endpoint(client, smtp_ok):
    asyncio.run(relances.lancer_lot(2))
    e = client.get("/api/relances/auto").json()
    assert e["actif"] is True and e["envoyees"] == 2 and e["en_attente"] > 0 and e["derniere_erreur"] is None
