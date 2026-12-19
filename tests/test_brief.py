"""Brief du matin : sections calculées par le moteur, envoi réel via l'outbox, protection contre la rafale."""
import re

import pytest

from backend import config, outbox
from backend.api import brief, cockpit


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setenv("RELANCE_AUTO", "0")  # parcours manuel ; le mode automatique est testé à part
    monkeypatch.setattr(outbox, "OUTBOX", [])
    monkeypatch.setattr(cockpit, "_STATE", {})
    monkeypatch.setattr(brief, "_LAST_SEND", [0.0])


def test_preview_has_four_sections_with_engine_numbers(client):
    b = client.get("/api/brief").json()
    assert list(b["sections"]) == ["Ce qui a été traité", "À décider par un humain", "Les risques du jour",
                                   "Les files du matin"]
    assert "Brief du matin" in b["objet"] and "mardi 01/12/2026" in b["objet"]
    assert any("Mises en demeure" in x for x in b["sections"]["À décider par un humain"])
    assert any(re.match(r"Recouvrement : \d \d{3} \(", x) for x in b["sections"]["Les files du matin"])


def test_sent_reminders_show_up_in_activity(client, monkeypatch):
    sent = []
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    monkeypatch.setenv("SMTP_URL", "smtp://u:p@h:587")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setattr(outbox, "_send_email", lambda to, s, b: sent.append(s))
    a = client.get("/api/actions?file=recouvrement&limit=1").json()[0]
    client.post(f"/api/actions/{a['id']}/send", json={"message": "Objet : Relance\n\nBonjour."})
    act = client.get("/api/brief").json()["sections"]["Ce qui a été traité"]
    assert any("1 relances de paiement" in x for x in act) and any("Montant des factures relancées" in x for x in act)


def test_send_goes_to_demo_and_is_rate_limited(client, monkeypatch):
    sent = []
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    monkeypatch.setenv("SMTP_URL", "smtp://u:p@h:587")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setattr(outbox, "_send_email", lambda to, s, b: sent.append((to, s, b)))
    m = client.post("/api/brief/send").json()
    assert m["livre"] is True and sent[0][0] == "demo@example.org" and "Brief du matin" in sent[0][1]
    assert "Les risques du jour" in sent[0][2]
    assert client.post("/api/brief/send").status_code == 429


def test_automatic_reminders_are_counted_not_listed_as_decisions(client, monkeypatch):
    monkeypatch.setenv("RELANCE_AUTO", "1")
    b = client.get("/api/brief").json()["sections"]
    assert any("Relances automatiques" in x for x in b["Ce qui a été traité"])
    assert not any("Mises en demeure" in x for x in b["À décider par un humain"])
