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
