from datetime import date

from backend.engine.renewals import renewal_actions

KB = date(2026, 11, 30)


def test_kb_renewals_90_days(data):
    acts = renewal_actions(data, KB, 90)
    assert len(acts) == 65 and round(sum(a.amount_eur for a in acts)) == 85_220


def test_tacit_contracts_excluded(data):
    ids = {a.sources["contract"] for a in renewal_actions(data, KB, 365)}
    assert all(data.contracts_by_id[i]["reconduction"] == "expresse" for i in ids)
