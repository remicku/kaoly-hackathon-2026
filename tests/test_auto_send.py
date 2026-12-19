"""Automatic messages: templates, batches, human queue reduced to what needs a name. No network."""
import asyncio
from datetime import datetime, timedelta

import pytest

from backend import config, outbox
from backend.api import auto_send, cockpit


@pytest.fixture(autouse=True)
def fresh_state(monkeypatch):
    monkeypatch.setattr(cockpit, "_STATE", {})
    monkeypatch.setattr(outbox, "OUTBOX", [])
    monkeypatch.setattr(auto_send, "_LOOP_STATE", {"last_batch": None, "last_error": None})
    monkeypatch.setattr(auto_send, "_ACTIVITY", {"last": None})
    monkeypatch.delenv("EMAIL_DAILY_CAP", raising=False)
    monkeypatch.delenv("AUTO_SEND", raising=False)


@pytest.fixture
def smtp_ok(monkeypatch):
    sent = []
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    monkeypatch.setenv("SMTP_URL", "smtp://demo:pw@smtp.example.org:587")
    monkeypatch.setattr(outbox, "_send_email", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


def _with_step(step):
    return next(a for a in auto_send.ready_to_send() if cockpit._step(a) == step)


@pytest.mark.parametrize("step", ["courteous", "reminder", "call"])
def test_message_uses_engine_figures_only(step):
    a = _with_step(step)
    subject, body = auto_send.message(a)
    assert a.sources["invoice"] in subject and a.sources["invoice"] in body
    assert cockpit._eur(a.amount_eur) in body and cockpit._date(a.due_date) in body
    assert "L441-10" not in body and "recovery fee" not in body  # kept for the formal notice
    assert body.startswith("Hello,") and body.endswith("Brévane")


def test_formal_notice_is_automatic_with_legal_mentions():
    a = _with_step("formal_notice")
    subject, body = auto_send.message(a)
    assert subject.startswith("Formal notice") and "8 days" in body
    assert "€40.00" in body and "L441-10" in body and cockpit._eur(a.amount_eur) in body


def test_human_queue_is_empty_when_automatic(client):
    assert client.get("/api/actions?queue=collection&limit=500").json() == []
    q = next(x for x in client.get("/api/queues").json() if x["queue"] == "collection")
    assert q["count"] == 0 and q["auto"] > 0


def test_switch_off_brings_reminders_back_to_the_queue(client, monkeypatch):
    monkeypatch.setenv("AUTO_SEND", "0")
    acts = client.get("/api/actions?queue=collection&limit=500").json()
    assert any("formal notice" not in a["reason"] for a in acts)
    assert next(x for x in client.get("/api/queues").json() if x["queue"] == "collection")["auto"] == 0


def test_batch_sends_and_marks_actions(smtp_ok):
    before = len(auto_send.ready_to_send())
    sent_messages = asyncio.run(auto_send.send_batch(3))
    assert len(sent_messages) == 3 and all(m.delivered and m.auto for m in sent_messages) and len(smtp_ok) == 3
    assert len(auto_send.ready_to_send()) == before - 3
    assert all(cockpit._STATE[m.action_id]["status"] == "sent" for m in sent_messages)


def test_failed_send_stops_batch_and_keeps_action(monkeypatch):
    monkeypatch.setattr(config, "DEMO_EMAIL", "")
    first = auto_send.ready_to_send()[0]
    sent_messages = asyncio.run(auto_send.send_batch(5))
    assert len(sent_messages) == 1 and not sent_messages[0].delivered
    assert auto_send._LOOP_STATE["last_error"] and first.id not in cockpit._STATE
    assert auto_send.ready_to_send()[0].id == first.id


def test_status_endpoint(client, smtp_ok):
    asyncio.run(auto_send.send_batch(2))
    e = client.get("/api/auto-send").json()
    assert e["enabled"] is True and e["sent"] == 2 and e["ready"] > 0 and e["last_error"] is None


def test_no_batch_while_nobody_uses_the_app():
    assert auto_send.next_batch_at() is None
    auto_send.record_activity()
    assert auto_send.next_batch_at() is not None
    auto_send._ACTIVITY["last"] -= auto_send.IN_USE_WINDOW + timedelta(minutes=1)
    assert auto_send.next_batch_at() is None


def test_next_batch_waits_for_the_interval_after_the_last_one():
    auto_send.record_activity()
    auto_send._LOOP_STATE["last_batch"] = datetime.now()
    assert auto_send.next_batch_at() - auto_send._LOOP_STATE["last_batch"] == auto_send._interval()


def test_only_the_app_page_counts_as_activity(client):
    client.get("/api/auto-send")  # robot, webhook, health check, link opened by hand
    assert auto_send._ACTIVITY["last"] is None
    client.get("/api/auto-send", headers={"Sec-Fetch-Site": "same-origin"})  # fetch made by the app's page
    assert auto_send._ACTIVITY["last"] is not None


def _spin(loop_s: float = 0.05):
    async def run():
        t = asyncio.create_task(auto_send.loop(first_batch_s=0, tick_s=0.01))
        await asyncio.sleep(loop_s)
        t.cancel()
    asyncio.run(run())


def test_loop_sends_nothing_when_the_app_is_closed(smtp_ok):
    _spin()
    assert smtp_ok == [] and auto_send._LOOP_STATE["last_batch"] is None


def test_loop_sends_one_batch_while_the_app_is_open(smtp_ok, monkeypatch):
    monkeypatch.setenv("AUTO_SEND_BATCH", "3")
    auto_send.record_activity()
    _spin()
    assert len(smtp_ok) == 3  # a single batch: the next one waits for the interval


def test_daily_cap_stops_the_batch_without_calling_the_api(smtp_ok, monkeypatch):
    monkeypatch.setenv("EMAIL_DAILY_CAP", "2")
    assert len(asyncio.run(auto_send.send_batch(5))) == 2 and len(smtp_ok) == 2
    assert asyncio.run(auto_send.send_batch(5)) == [] and len(smtp_ok) == 2
    assert "cap" in auto_send._LOOP_STATE["last_error"]


# ------------------------------------------------------------------ renewals and quote follow-ups

def test_renewal_message_uses_contract_figures():
    a = auto_send.ready_to_send("renewals")[0]
    subject, body = auto_send.message(a)
    assert a.sources["contract"] in subject and a.sources["plan"] in subject
    assert cockpit._eur(a.amount_eur) + " excl. VAT" in body and cockpit._date(a.due_date) in body
    assert "L441-10" not in body and body.endswith("Brévane")


def test_renewal_recommends_confort_without_inventing_a_price():
    a = next(x for x in auto_send.ready_to_send("renewals") if x.sources.get("recommended_plan"))
    _, body = auto_send.message(a)
    assert "Confort plan" in body
    assert body.count("€") == 1  # a single amount: the current contract's price


def test_renewals_wait_for_their_send_date():
    for a in auto_send.ready_to_send("renewals"):
        assert auto_send.sends_on(a) <= config.TODAY
    plan = auto_send.scheduled("renewals")
    assert plan and all(auto_send.sends_on(a) > config.TODAY for a in plan)


def test_quote_followups_come_from_pending_quotes():
    acts = auto_send.ready_to_send("followups")
    assert acts and all(a.id.startswith("followup-") for a in acts)
    a = next(x for x in acts if x.sources["valid_until"] >= config.TODAY.isoformat())
    subject, body = auto_send.message(a)
    assert a.sources["quote"] in subject and "valid until" in body and cockpit._eur(a.amount_eur) in body
    expired = next(x for x in acts if x.sources["valid_until"] < config.TODAY.isoformat())
    assert "updated quote" in auto_send.message(expired)[1]
    assert auto_send.scheduled("followups")  # sent less than 7 days ago: followed up later


def test_batch_takes_turns_between_queues(smtp_ok):
    sent_messages = asyncio.run(auto_send.send_batch(4))
    assert {m.action_id.split("-")[0] for m in sent_messages} == {"quote", "collection", "renewal", "followup"}


def test_auto_queues_hidden_from_human_queue_but_listed_with_status(client, smtp_ok):
    for q in ("renewals", "followups"):
        assert client.get(f"/api/actions?queue={q}&limit=500").json() == []
    sent = next(m for m in asyncio.run(auto_send.send_batch(4)) if m.action_id.startswith("renewal-"))
    everything = client.get("/api/actions?queue=renewals&status=all&limit=500").json()
    assert everything[0]["id"] == sent.action_id and everything[0]["status"] == "sent"
    q = next(x for x in client.get("/api/queues").json() if x["queue"] == "renewals")
    assert q["automatic"] and q["count"] == 0 and q["total"] == len(everything)


def test_rules_preview_the_exact_message(client):
    a = auto_send.ready_to_send("followups")[0]
    r = client.get(f"/api/actions/{a.id}/rules").json()
    subject, body = auto_send.message(a)
    assert r["automatic"] and r["auto"]["subject"] == subject and r["auto"]["body"] == body
    assert r["approval_required"] is None


def test_status_endpoint_by_queue(client, smtp_ok):
    asyncio.run(auto_send.send_batch(4))
    queues = client.get("/api/auto-send").json()["queues"]
    assert all(queues[x]["sent"] == 1 for x in ("quotes", "collection", "renewals", "followups"))
    assert queues["renewals"]["scheduled"] > 0 and queues["renewals"]["next_date"]


# ------------------------------------------------------------------ quotes: sales admin ones automatic, AI ones after approval

def _ai_quote(data):
    from backend.engine import quotes
    q = quotes.price_quote(data, "CLI-10008", "repair", config.TODAY, "EQ-100045", ["CONDO-UNI-142"], 1.0)
    return quotes.save_quote(q)


@pytest.fixture
def quotes_store(monkeypatch):
    from backend.engine import quotes
    monkeypatch.setattr(quotes, "QUOTES", {})
    monkeypatch.setattr(config, "PUBLIC_URL", "https://brevane.example")


def test_adv_quotes_go_out_on_their_own(smtp_ok):
    a = auto_send.ready_to_send("quotes")[0]
    subject, body = auto_send.message(a)
    assert a.sources["quote"] in subject and cockpit._eur(a.amount_eur) + " excl. VAT" in body
    assert "valid for 30 days" in body


def test_ai_quote_is_not_automatic_and_needs_a_name(client, smtp_ok, data, quotes_store):
    q = _ai_quote(data)
    aid = f"quote-{q.id}"
    assert aid not in [a.id for a in auto_send.ready_to_send("quotes")]
    human = client.get("/api/actions?queue=quotes&limit=500").json()
    assert [a["id"] for a in human] == [aid] and human[0]["auto"] is False
    r = client.get(f"/api/actions/{aid}/rules").json()
    assert r["approval_required"] == "quote prepared by the AI" and q.id in r["template"]
    assert cockpit._eur(q.total_excl_vat) in r["template"]
    assert client.post(f"/api/actions/{aid}/send", json={}).status_code == 409
    assert not smtp_ok


def test_validating_an_ai_quote_sends_it_with_the_acceptance_link(client, smtp_ok, data, quotes_store):
    from backend.engine import quotes
    q = _ai_quote(data)
    m = client.post(f"/api/actions/quote-{q.id}/send", json={"approved_by": "Ms Martin"}).json()
    assert m["delivered"] is True and f"https://brevane.example/quote/{q.id}" in m["body"]
    assert cockpit._eur(q.total_excl_vat) in m["body"] and quotes.get_quote(q.id).status == "sent"
