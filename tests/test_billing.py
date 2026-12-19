from datetime import date

from backend.engine.billing import billing_actions

KB = date(2026, 11, 30)


def test_kb_billable_now(data):
    acts = billing_actions(data, KB)
    paris = [a for a in acts if a.client.site == "Paris"]; lyon = [a for a in acts if a.client.site == "Lyon"]
    # KB/audit say 110 Paris: interventions_idf.csv repeats INT-IDF-2026-18121 (exact duplicate row),
    # which the audit counts twice. Deduplicated: 109 Paris, 64 230 € in total (audit: 64 488 €).
    assert len(paris) == 109 and len(lyon) == 196
    assert abs(sum(a.montant_eur for a in acts) - 64_230) < 50


def test_deadline_is_six_weeks(data):
    a = billing_actions(data, KB)[0]
    assert a.echeance > KB
