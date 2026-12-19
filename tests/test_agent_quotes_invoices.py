import json
from datetime import date

from backend.agent.tools import TICKETS, signaler_contestation, signaler_paiement, statut_devis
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
    out = json.loads(await statut_devis(client_id="CLI-21838"))
    assert any(x["devis_id"] == "DV26-01600" and x["statut"] == "a_envoyer" for x in out["devis"])


async def test_payment_announcement_pauses_reminder(data):
    out = json.loads(await signaler_paiement(client_id="411LY0106", numero=_open_invoice(data, "411LY0106")))
    assert out["relance_suspendue_jusqu_au"] and is_reminder_blocked(out["numero"], date(2026, 12, 2))


async def test_payment_on_someone_elses_invoice_is_refused(data):
    out = json.loads(await signaler_paiement(client_id="CLI-10008", numero=_open_invoice(data, "411LY0106")))
    assert "erreur" in out


async def test_dispute_lyon_contract_overbilled_opens_ticket_without_credit(data):
    out = json.loads(await signaler_contestation(client_id="411LY0376", numero="LY-F2025-00764",
                                                 motif="je suis sous contrat"))
    assert out["diagnostic"]["formule"] == "Confort"
    assert out["diagnostic"]["montant_attendu_ht"] == 0 and out["diagnostic"]["montant_facture_ht"] == 241.0
    assert out["ticket"] in TICKETS and TICKETS[out["ticket"]]["service"] == "comptabilite"
    assert is_reminder_blocked("LY-F2025-00764", date(2026, 12, 1))
    assert "avoir" not in json.dumps(out, ensure_ascii=False).lower().replace("aucun avoir", "")


def _open_invoice(data, client_id):
    from backend.engine.service import account_status

    return account_status(data, client_id, date(2026, 12, 1))["factures_ouvertes"][0]["numero"]


# --- creer_devis branché sur le vrai moteur de devis (B4) et la vraie outbox (B1) ---

import pytest

from backend import config, outbox
from backend.agent.tools import creer_devis
from backend.engine import quotes


@pytest.fixture
def isolated_stores(monkeypatch):
    """Devis et messages créés par le test ne fuient pas dans la file ADV ni l'historique des autres tests."""
    monkeypatch.setattr(quotes, "QUOTES", {})
    monkeypatch.setattr(outbox, "OUTBOX", [])
    sent = []
    monkeypatch.setattr(outbox, "_send_email", lambda to, subject, body: sent.append((to, subject, body)))
    return sent


async def test_small_quote_is_emailed_with_acceptance_link(data, isolated_stores, monkeypatch):
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    out = json.loads(await creer_devis(client_id="CLI-10008", type="reparation", equipement_id="EQ-100045",
                                       pieces="CONDO-UNI-142", heures=1.0))
    expected = quotes.price_quote(data, "CLI-10008", "reparation", date(2026, 12, 1), "EQ-100045",
                                  ["CONDO-UNI-142"], 1.0)
    qid = out["devis"]["id"]
    assert out["devis"]["total_ht"] == expected.total_ht <= config.QUOTE_AUTO_SEND_MAX_HT
    assert out["devis"]["statut"] == "envoye" and quotes.get_quote(qid).statut == "envoye"
    assert out["envoi"]["livre"] is True and out["lien"] == f"/devis/{qid}"
    (to, _subject, body), = isolated_stores
    assert to == "demo@example.org" and f"/devis/{qid}" in body


async def test_small_quote_not_delivered_goes_to_adv_instead_of_claiming_sent(data, isolated_stores, monkeypatch):
    monkeypatch.setattr(config, "DEMO_EMAIL", "")  # canal e-mail non configuré
    out = json.loads(await creer_devis(client_id="CLI-10008", type="reparation", equipement_id="EQ-100045",
                                       pieces="CONDO-UNI-142", heures=1.0))
    qid = out["devis"]["id"]
    assert out["envoi"]["livre"] is False and out["envoi"]["erreur"]
    assert out["devis"]["statut"] == "a_valider" and quotes.get_quote(qid).statut == "a_valider"
    action, = [a for a in quotes.quote_actions(data, date(2026, 12, 1)) if a.sources.get("devis") == qid]
    assert "au-dessus" not in action.raison and "n'a pas pu partir" in action.raison


async def test_large_quote_waits_for_adv_and_sends_nothing(data, isolated_stores, monkeypatch):
    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    out = json.loads(await creer_devis(client_id="CLI-10008", type="reparation", equipement_id="EQ-100045",
                                       pieces="COMP-KAL-142", heures=3.0))
    assert out["devis"]["total_ht"] > config.QUOTE_AUTO_SEND_MAX_HT
    assert out["devis"]["statut"] == "a_valider" and out["envoi"] is None and not isolated_stores


async def test_quote_engine_refusal_is_reported_not_raised(data, isolated_stores):
    out = json.loads(await creer_devis(client_id="CLI-10008", type="contrat", formule="Gold"))
    assert "Gold" in out["erreur"] and not quotes.QUOTES


async def test_duplicate_invoice_requires_the_callers_account(data, isolated_stores, monkeypatch):
    from backend.agent.tools import envoyer_facture

    monkeypatch.setattr(config, "DEMO_EMAIL", "demo@example.org")
    numero = _open_invoice(data, "411LY0106")
    out = json.loads(await envoyer_facture(numero=numero, client_id=""))
    assert "erreur" in out and "ttc" not in out and not isolated_stores


async def test_agent_quote_waiting_for_adv_can_be_expedited(data, isolated_stores):
    from backend.agent.tools import relancer_devis_interne

    q = quotes.save_quote(quotes.price_quote(data, "CLI-10008", "reparation", date(2026, 12, 1), "EQ-100045",
                                             ["COMP-KAL-142"], 3.0).model_copy(update={"statut": "a_valider"}))
    try:
        out = json.loads(await relancer_devis_interne(devis_id=q.id, date_limite="2026-12-04"))
        assert "erreur" not in out and PRIORITY_QUOTES[q.id] == date(2026, 12, 4)
        action, = [a for a in quotes.quote_actions(data, date(2026, 12, 1)) if a.sources.get("devis") == q.id]
        assert action.echeance == date(2026, 12, 4)
    finally:
        PRIORITY_QUOTES.pop(q.id, None)
