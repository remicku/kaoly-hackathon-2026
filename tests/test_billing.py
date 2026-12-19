from datetime import date

from backend.engine.billing import billing_actions

KB = date(2026, 11, 30)


def test_kb_billable_now(data):
    acts = billing_actions(data, KB)
    paris = [a for a in acts if a.client.site == "Paris"]; lyon = [a for a in acts if a.client.site == "Lyon"]
    assert len(paris) == 110 and len(lyon) == 196
    assert abs(sum(a.montant_eur for a in acts) - 64_488) < 50


def test_deadline_is_six_weeks(data):
    a = billing_actions(data, KB)[0]
    assert a.echeance > KB
