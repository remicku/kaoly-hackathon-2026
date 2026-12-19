"""État gardé entre deux déploiements : écrit sur le disque, relu au démarrage, compteurs recalés."""
import itertools
from datetime import date, datetime

import pytest

from backend import outbox, state
from backend.agent import callbacks, tools
from backend.api import cockpit
from backend.engine import followups, quotes, service
from backend.models import OutboxMessage, Rappel


@pytest.fixture
def stores(monkeypatch, tmp_path):
    monkeypatch.setenv("STATE_DIR", str(tmp_path))
    for mod, name, empty in [(callbacks, "RAPPELS", {}), (outbox, "OUTBOX", []), (quotes, "QUOTES", {}),
                             (tools, "TICKETS", {}), (service, "REQUESTS", {}), (cockpit, "_STATE", {}),
                             (followups, "PAUSED_INVOICES", {}), (followups, "DISPUTED_INVOICES", set()),
                             (followups, "PRIORITY_QUOTES", {})]:
        monkeypatch.setattr(mod, name, empty)
    for mod, name in [(callbacks, "_SEQ"), (outbox, "_SEQ"), (tools, "_TICKET_SEQ"), (service, "_REQ_SEQ")]:
        monkeypatch.setattr(mod, name, itertools.count(1))
    monkeypatch.setattr(state, "_LAST", [""])
    return tmp_path


def _clear():
    callbacks.RAPPELS.clear(); outbox.OUTBOX.clear(); quotes.QUOTES.clear(); tools.TICKETS.clear()
    service.REQUESTS.clear(); cockpit._STATE.clear(); followups.PAUSED_INVOICES.clear()
    followups.DISPUTED_INVOICES.clear(); followups.PRIORITY_QUOTES.clear()


def test_round_trip_and_counters(stores):
    callbacks.RAPPELS["CA1"] = Rappel(id="RAP-0007", call_sid="CA1", debut=datetime(2026, 12, 1, 9), origine="telephone",
                                      statut="a_rappeler", recap="Reason: test")
    outbox.OUTBOX.append(OutboxMessage(id="MSG-0012", canal="email", destinataire_prevu="a@b.fr", destinataire_demo="d@x",
                                       objet="o", corps="c", action_id="rec-X", envoye_le=datetime(2026, 12, 1, 9), livre=True))
    tools.TICKETS["TCK-0003"] = {"service": "sav", "resume": "r"}
    cockpit._STATE["rec-X"] = {"statut": "envoye"}
    followups.PAUSED_INVOICES["FA-1"] = date(2026, 12, 1)
    followups.DISPUTED_INVOICES.add("FA-2")
    assert state.save() is True and state.save() is False  # rien de neuf : pas de réécriture
    _clear()
    state.load()
    assert callbacks.RAPPELS["CA1"].recap == "Reason: test" and outbox.OUTBOX[0].id == "MSG-0012"
    assert cockpit._STATE["rec-X"]["statut"] == "envoye" and followups.PAUSED_INVOICES["FA-1"] == date(2026, 12, 1)
    assert "FA-2" in followups.DISPUTED_INVOICES and "TCK-0003" in tools.TICKETS
    assert next(callbacks._SEQ) == 8 and next(outbox._SEQ) == 13 and next(tools._TICKET_SEQ) == 4


def test_saved_history_loses_the_demo_address(stores, monkeypatch):
    outbox.OUTBOX.append(OutboxMessage(id="MSG-0001", canal="email", destinataire_prevu="a@b.fr",
                                       destinataire_demo="moi@perso.fr", objet="o", corps="c", action_id=None,
                                       envoye_le=datetime(2026, 12, 1, 9), livre=False,
                                       erreur="Resend refused: only to moi@perso.fr"))
    state.save(force=True)  # historique écrit avant le masquage
    _clear()
    monkeypatch.setenv("DEMO_EMAIL_AFFICHEE", "the demo inbox")
    state.load()
    assert outbox.OUTBOX[0].destinataire_demo == "the demo inbox" and "moi@perso.fr" not in outbox.OUTBOX[0].erreur
    assert state.save() is True and state.save() is False  # réécrit une fois, sans l'adresse
    assert "moi@perso.fr" not in (stores / state.FILENAME).read_text(encoding="utf-8")


def test_disabled_without_state_dir(monkeypatch, tmp_path):
    monkeypatch.delenv("STATE_DIR", raising=False)
    assert state.save(force=True) is False
    state.load()  # ne fait rien


def test_corrupt_file_starts_empty(stores):
    (stores / state.FILENAME).write_text("{not json", encoding="utf-8")
    state.load()
    assert callbacks.RAPPELS == {}
