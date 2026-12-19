"""Morning brief: sections computed by the engine, real sending through the outbox, protection against bursts."""
import re

import pytest

from backend import config, outbox
from backend.api import brief, cockpit


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    monkeypatch.setenv("AUTO_SEND", "0")  # manual path; the automatic mode is tested separately
    monkeypatch.setattr(outbox, "OUTBOX", [])
    monkeypatch.setattr(cockpit, "_STATE", {})
    monkeypatch.setattr(brief, "_LAST_SEND", [0.0])


def test_preview_has_four_sections_with_engine_numbers(client):
    b = client.get("/api/brief").json()
    assert list(b["sections"]) == ["What was handled", "Waiting for a human decision", "Today's risks",
                                   "This morning's queues"]
    assert "Morning brief" in b["subject"] and "Tuesday, December 1, 2026" in b["subject"]
    assert any("Formal notices" in x for x in b["sections"]["Waiting for a human decision"])
    assert any(re.match(r"Collection: \d,\d{3} for a human \(", x) for x in b["sections"]["This morning's queues"])


def test_sent_reminders_show_up_in_activity(client, monkeypatch):
    sent = []
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    monkeypatch.setenv("SMTP_URL", "smtp://u:p@h:587")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setattr(outbox, "_send_email", lambda to, s, b: sent.append(s))
    a = client.get("/api/actions?queue=collection&limit=1").json()[0]
    client.post(f"/api/actions/{a['id']}/send", json={"message": "Subject: Reminder\n\nHello."})
    act = client.get("/api/brief").json()["sections"]["What was handled"]
    assert any("1 payment reminders" in x for x in act) and any("Invoices chased" in x for x in act)


def test_send_goes_to_demo_and_is_rate_limited(client, monkeypatch):
    sent = []
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    monkeypatch.setenv("SMTP_URL", "smtp://u:p@h:587")
    monkeypatch.delenv("RESEND_API_KEY", raising=False)
    monkeypatch.setattr(outbox, "_send_email", lambda to, s, b: sent.append((to, s, b)))
    m = client.post("/api/brief/send").json()
    assert m["delivered"] is True and sent[0][0] == "demo@example.org" and "Morning brief" in sent[0][1]
    assert "Today's risks" in sent[0][2]
    assert client.post("/api/brief/send").status_code == 429


def test_automatic_reminders_are_counted_not_listed_as_decisions(client, monkeypatch):
    monkeypatch.setenv("AUTO_SEND", "1")
    b = client.get("/api/brief").json()["sections"]
    assert any("Automatic payment reminders" in x for x in b["What was handled"])
    assert not any("Formal notices" in x for x in b["Waiting for a human decision"])
