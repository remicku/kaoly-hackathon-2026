"""Morning cockpit: queues, AI draft under the amount guard, approved sending, outbox. No network."""
import pytest

from backend import config, llm, outbox
from backend.api import cockpit
from backend.engine import followups


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    monkeypatch.setenv("AUTO_SEND", "0")  # here: the manual path (automatic messages: test_auto_send.py)
    monkeypatch.setattr(cockpit, "_STATE", {})
    monkeypatch.setattr(outbox, "OUTBOX", [])


@pytest.fixture
def smtp_ok(monkeypatch):
    sent = []
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    monkeypatch.setenv("SMTP_URL", "smtp://demo:pw@smtp.example.org:587")
    monkeypatch.setattr(outbox, "_send_email", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


def _first(client, queue, pred=lambda a: True):
    return next(a for a in client.get(f"/api/actions?queue={queue}&limit=500").json() if pred(a))


def test_actions_have_sources(client):
    acts = client.get("/api/actions?queue=collection&limit=5").json()
    assert len(acts) == 5 and all(a["sources"] for a in acts)


def test_formal_notice_needs_human(client):
    a = next(x for x in client.get("/api/actions?queue=collection&limit=500").json() if "formal notice" in x["reason"])
    assert client.post(f"/api/actions/{a['id']}/send", json={}).status_code == 409


def test_queues_cover_all_queues_with_counts(client):
    q = {x["queue"]: x for x in client.get("/api/queues").json()}
    assert set(q) == {"invoices", "collection", "renewals", "quotes", "followups"}
    assert all(x["count"] > 0 and x["amount_eur"] > 0 for x in q.values())


def test_unknown_queue_is_400(client):
    assert client.get("/api/actions?queue=nope").status_code == 400


def test_draft_keeps_only_sourced_amounts(client, monkeypatch):
    a = _first(client, "renewals")
    amount = f"€{a['amount_eur']:,.2f}"

    async def fake(system, context, max_tokens=2000):
        return f"Subject: Renewing your contract\n\nHello,\nThe annual price is {amount}.\nKind regards"

    monkeypatch.setattr(llm, "draft_text", fake)
    r = client.post(f"/api/actions/{a['id']}/draft")
    assert r.status_code == 200 and r.json()["message"].startswith("Subject: Renewing")


def test_draft_with_invented_amount_is_blocked(client, monkeypatch):
    a = _first(client, "invoices")
    calls = []

    async def fake(system, context, max_tokens=2000):
        calls.append(system)
        return "Subject: Invoice\n\nYou owe us 9 999,99 €."  # French number format: the guard reads it too

    monkeypatch.setattr(llm, "draft_text", fake)
    r = client.post(f"/api/actions/{a['id']}/draft")
    assert r.status_code == 422 and "9 999,99" in r.json()["detail"] and len(calls) == 2


def test_formal_notice_draft_may_cite_the_40_eur_fee(client, monkeypatch):
    a = _first(client, "collection", lambda x: "formal notice" in x["reason"])

    async def fake(system, context, max_tokens=2000):
        assert "€40.00" in context and "L441-10" in system
        return "Subject: Formal notice\n\nA fixed recovery fee of €40 is added."

    monkeypatch.setattr(llm, "draft_text", fake)
    assert client.post(f"/api/actions/{a['id']}/draft").status_code == 200


def test_send_goes_to_demo_inbox_and_leaves_queue(client, smtp_ok):
    a = _first(client, "renewals")
    r = client.post(f"/api/actions/{a['id']}/send", json={"message": "Subject: Your contract\n\nHello."})
    m = r.json()
    assert r.status_code == 200 and m["delivered"] is True and m["demo_recipient"] == "demo@example.org"
    assert smtp_ok[0][0] == "demo@example.org" and smtp_ok[0][1].endswith("Your contract")
    assert a["id"] not in [x["id"] for x in client.get("/api/actions?queue=renewals&limit=500").json()]
    assert client.get("/api/outbox").json()[0]["action_id"] == a["id"]


def test_undelivered_send_is_not_marked_sent(client, monkeypatch):
    monkeypatch.delenv("SMTP_URL", raising=False)
    a = _first(client, "invoices")
    m = client.post(f"/api/actions/{a['id']}/send", json={"message": "Subject: Invoice\n\nHello."}).json()
    assert m["delivered"] is False and m["error"]
    assert a["id"] in [x["id"] for x in client.get("/api/actions?queue=invoices&limit=500").json()]


def test_formal_notice_with_a_name_is_sent(client, smtp_ok):
    a = _first(client, "collection", lambda x: "formal notice" in x["reason"])
    r = client.post(f"/api/actions/{a['id']}/send", json={"message": "Subject: Formal notice\n\nHello.",
                                                          "approved_by": "Ms Martin"})
    assert r.status_code == 200 and r.json()["delivered"] is True


def test_big_quote_needs_a_name(client, smtp_ok):
    a = _first(client, "quotes", lambda x: x["amount_eur"] > config.QUOTE_AUTO_SEND_MAX_HT)
    assert client.post(f"/api/actions/{a['id']}/send", json={"message": "Subject: Quote\n\nHello."}).status_code == 409


def test_send_without_message_is_400(client):
    a = _first(client, "renewals")
    assert client.post(f"/api/actions/{a['id']}/send", json={}).status_code == 400


def test_ignore_then_restore(client):
    a = _first(client, "invoices")
    assert client.post(f"/api/actions/{a['id']}/ignore").json()["status"] == "ignored"
    assert a["id"] not in [x["id"] for x in client.get("/api/actions?queue=invoices&limit=500").json()]
    assert client.post(f"/api/actions/{a['id']}/restore").json()["status"] == "todo"


def test_invoice_disputed_by_the_agent_leaves_collection_queue(client, monkeypatch):
    monkeypatch.setattr(followups, "DISPUTED_INVOICES", set())
    a = _first(client, "collection")
    followups.dispute_invoice(a["sources"]["invoice"])
    assert a["id"] not in [x["id"] for x in client.get("/api/actions?queue=collection&limit=500").json()]


def test_invoice_mail_carries_the_invoice_link(client, smtp_ok, monkeypatch):
    monkeypatch.setattr(config, "PUBLIC_URL", "https://brevane.example")
    a = _first(client, "invoices")
    m = client.post(f"/api/actions/{a['id']}/send", json={"message": "Subject: Your invoice\n\nHello."}).json()
    assert m["delivered"] is True and f"https://brevane.example/invoice/{a['sources']['intervention']}" in smtp_ok[0][2]


def test_invoice_draft_gets_amount_incl_vat_and_due_date(client, monkeypatch):
    a = _first(client, "invoices")
    seen = {}

    async def fake(system, context, max_tokens=2000):
        seen["ctx"], seen["sys"] = context, system
        return "Subject: Invoice\n\nHello."

    monkeypatch.setattr(llm, "draft_text", fake)
    assert client.post(f"/api/actions/{a['id']}/draft").status_code == 200
    assert "incl. VAT" in seen["ctx"] and "payment_due_date" in seen["ctx"] and "attachment" in seen["sys"]
