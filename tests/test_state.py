"""State kept between deployments: written to disk, read again at startup, counters realigned."""
import itertools
from datetime import date, datetime

import pytest

from backend import outbox, state
from backend.agent import callbacks, tools
from backend.api import cockpit
from backend.engine import followups, quotes, service
from backend.models import OutboxMessage, Callback


@pytest.fixture
def stores(monkeypatch, tmp_path):
    monkeypatch.setenv("STATE_DIR", str(tmp_path))
    for mod, name, empty in [(callbacks, "CALLBACKS", {}), (outbox, "OUTBOX", []), (quotes, "QUOTES", {}),
                             (tools, "TICKETS", {}), (service, "REQUESTS", {}), (cockpit, "_STATE", {}),
                             (followups, "PAUSED_INVOICES", {}), (followups, "DISPUTED_INVOICES", set()),
                             (followups, "PRIORITY_QUOTES", {})]:
        monkeypatch.setattr(mod, name, empty)
    for mod, name in [(callbacks, "_SEQ"), (outbox, "_SEQ"), (tools, "_TICKET_SEQ"), (service, "_REQ_SEQ")]:
        monkeypatch.setattr(mod, name, itertools.count(1))
    monkeypatch.setattr(state, "_LAST", [""])
    return tmp_path


def _clear():
    callbacks.CALLBACKS.clear(); outbox.OUTBOX.clear(); quotes.QUOTES.clear(); tools.TICKETS.clear()
    service.REQUESTS.clear(); cockpit._STATE.clear(); followups.PAUSED_INVOICES.clear()
    followups.DISPUTED_INVOICES.clear(); followups.PRIORITY_QUOTES.clear()


def test_round_trip_and_counters(stores):
    callbacks.CALLBACKS["CA1"] = Callback(id="RAP-0007", call_sid="CA1", started_at=datetime(2026, 12, 1, 9), origin="phone",
                                          status="to_call_back", recap="Reason: test")
    outbox.OUTBOX.append(OutboxMessage(id="MSG-0012", channel="email", intended_recipient="a@b.fr", demo_recipient="d@x",
                                       subject="o", body="c", action_id="collection-X", sent_at=datetime(2026, 12, 1, 9), delivered=True))
    tools.TICKETS["TCK-0003"] = {"service": "after_sales", "summary": "r"}
    cockpit._STATE["collection-X"] = {"status": "sent"}
    followups.PAUSED_INVOICES["FA-1"] = date(2026, 12, 1)
    followups.DISPUTED_INVOICES.add("FA-2")
    assert state.save() is True and state.save() is False  # nothing new: no rewrite
    _clear()
    state.load()
    assert callbacks.CALLBACKS["CA1"].recap == "Reason: test" and outbox.OUTBOX[0].id == "MSG-0012"
    assert cockpit._STATE["collection-X"]["status"] == "sent" and followups.PAUSED_INVOICES["FA-1"] == date(2026, 12, 1)
    assert "FA-2" in followups.DISPUTED_INVOICES and "TCK-0003" in tools.TICKETS
    assert next(callbacks._SEQ) == 8 and next(outbox._SEQ) == 13 and next(tools._TICKET_SEQ) == 4


def test_saved_history_loses_the_demo_address(stores, monkeypatch):
    outbox.OUTBOX.append(OutboxMessage(id="MSG-0001", channel="email", intended_recipient="a@b.fr",
                                       demo_recipient="me@personal.fr", subject="o", body="c", action_id=None,
                                       sent_at=datetime(2026, 12, 1, 9), delivered=False,
                                       error="Resend refused: only to me@personal.fr"))
    state.save(force=True)  # history written before masking
    _clear()
    monkeypatch.setenv("DEMO_EMAIL_DISPLAYED", "the demo inbox")
    state.load()
    assert outbox.OUTBOX[0].demo_recipient == "the demo inbox" and "me@personal.fr" not in outbox.OUTBOX[0].error
    assert state.save() is True and state.save() is False  # written again once, without the address
    assert "me@personal.fr" not in (stores / state.FILENAME).read_text(encoding="utf-8")


def test_disabled_without_state_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("STATE_DIR", raising=False)
    assert state.save(force=True) is False
    state.load()  # does nothing


def test_corrupt_file_starts_empty(stores):
    (stores / state.FILENAME).write_text("{not json", encoding="utf-8")
    state.load()
    assert callbacks.CALLBACKS == {}
