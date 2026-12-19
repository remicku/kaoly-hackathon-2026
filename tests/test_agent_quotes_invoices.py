import json
from datetime import date

from backend.agent.tools import TICKETS, report_dispute, report_payment, get_quote_status
from backend.engine.followups import (
    PRIORITY_QUOTES,
    dispute_invoice,
    is_reminder_blocked,
    pause_invoice,
    prioritize_quote,
)


def test_paid_announcement_blocks_reminder(data):
    pause_invoice("FA-TEST", date(2026, 12, 1))
    assert is_reminder_blocked("FA-TEST", date(2026, 12, 3))
    assert not is_reminder_blocked("FA-TEST", date(2026, 12, 9))


def test_dispute_blocks_reminder():
    dispute_invoice("LY-F-TEST")
    assert is_reminder_blocked("LY-F-TEST", date(2026, 12, 1))


def test_prioritized_quote_is_recorded():
    prioritize_quote("DV-TEST", date(2026, 12, 4))
    assert PRIORITY_QUOTES["DV-TEST"] == date(2026, 12, 4)


async def test_quote_status_pending(data):
    out = json.loads(await get_quote_status(client_id="CLI-21838"))
    assert any(x["quote_id"] == "DV26-01600" and x["status"] == "a_envoyer" for x in out["quotes"])  # status of devis.csv


async def test_payment_announcement_pauses_reminder(data):
    out = json.loads(await report_payment(client_id="411LY0106", number=_open_invoice(data, "411LY0106")))
    assert out["reminders_paused_until"] and is_reminder_blocked(out["number"], date(2026, 12, 2))


async def test_payment_on_someone_elses_invoice_is_refused(data):
    out = json.loads(await report_payment(client_id="CLI-10008", number=_open_invoice(data, "411LY0106")))
    assert "error" in out


async def test_dispute_lyon_contract_overbilled_opens_ticket_without_credit(data):
    out = json.loads(await report_dispute(client_id="411LY0376", number="LY-F2025-00764",
                                                 reason="I'm under contract"))
    assert out["diagnosis"]["plan"] == "Confort"
    assert out["diagnosis"]["expected_excl_vat"] == 0 and out["diagnosis"]["invoiced_excl_vat"] == 241.0
    assert out["ticket"] in TICKETS and TICKETS[out["ticket"]]["service"] == "accounting"
    assert is_reminder_blocked("LY-F2025-00764", date(2026, 12, 1))
    assert "credit note" not in json.dumps(out, ensure_ascii=False).lower().replace("issues no credit note", "")


def _open_invoice(data, client_id):
    from backend.engine.service import account_status

    return account_status(data, client_id, date(2026, 12, 1))["open_invoices"][0]["number"]


# --- create_quote wired to the real quote engine and the real outbox ---

import pytest

from backend import config, outbox
from backend.agent.tools import create_quote
from backend.engine import quotes


async def test_small_ai_quote_is_never_sent_directly(data, isolated_stores, monkeypatch):
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    out = json.loads(await create_quote(client_id="CLI-10008", type="repair", equipment_id="EQ-100045",
                                       parts="CONDO-UNI-142", hours=1.0))
    expected = quotes.price_quote(data, "CLI-10008", "repair", date(2026, 12, 1), "EQ-100045",
                                  ["CONDO-UNI-142"], 1.0)
    qid = out["quote"]["id"]
    assert out["quote"]["total_excl_vat"] == expected.total_excl_vat <= config.QUOTE_AUTO_SEND_MAX_HT
    assert out["quote"]["status"] == "pending_approval" and quotes.get_quote(qid).status == "pending_approval"
    assert out["sent"] is None and out["link"] == f"/quote/{qid}" and not isolated_stores
    action, = [a for a in quotes.quote_actions(data, date(2026, 12, 1)) if a.sources.get("quote") == qid]
    assert "approved" in action.reason


async def test_large_quote_waits_for_adv_and_sends_nothing(data, isolated_stores, monkeypatch):
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    out = json.loads(await create_quote(client_id="CLI-10008", type="repair", equipment_id="EQ-100045",
                                       parts="COMP-KAL-142", hours=3.0))
    assert out["quote"]["total_excl_vat"] > config.QUOTE_AUTO_SEND_MAX_HT
    assert out["quote"]["status"] == "pending_approval" and out["sent"] is None and not isolated_stores


async def test_quote_engine_refusal_is_reported_not_raised(data, isolated_stores):
    out = json.loads(await create_quote(client_id="CLI-10008", type="contract", plan="Gold"))
    assert "Gold" in out["error"] and not quotes.QUOTES


async def test_duplicate_invoice_requires_the_callers_account(data, isolated_stores, monkeypatch):
    from backend.agent.tools import send_invoice_copy

    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    number = _open_invoice(data, "411LY0106")
    out = json.loads(await send_invoice_copy(number=number, client_id=""))
    assert "error" in out and "incl_vat" not in out and not isolated_stores


async def test_agent_quote_waiting_for_adv_can_be_expedited(data, isolated_stores):
    from backend.agent.tools import expedite_quote

    q = quotes.save_quote(quotes.price_quote(data, "CLI-10008", "repair", date(2026, 12, 1), "EQ-100045",
                                             ["COMP-KAL-142"], 3.0).model_copy(update={"status": "pending_approval"}))
    try:
        out = json.loads(await expedite_quote(quote_id=q.id, deadline="2026-12-04"))
        assert "error" not in out and PRIORITY_QUOTES[q.id] == date(2026, 12, 4)
        action, = [a for a in quotes.quote_actions(data, date(2026, 12, 1)) if a.sources.get("quote") == q.id]
        assert action.due_date == date(2026, 12, 4)
    finally:
        PRIORITY_QUOTES.pop(q.id, None)
