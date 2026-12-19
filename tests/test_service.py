from datetime import date

from backend.engine.service import coverage, create_request, intervention_status, leak_check_status


def test_planned_visit_paris(data):
    s = intervention_status(data, "CLI-10644", date(2026, 12, 1))
    assert s[0]["planif_id"] == "PLAN-2026-0008" and s[0]["creneau"] == "08:00-10:00"
    assert s[0]["piece_attendue"] == "COMP-KAL-114"


def test_planned_visit_lyon_awaiting_part(data):
    s = intervention_status(data, "411LY0136", date(2026, 12, 1))
    assert any(x["planif_id"] == "PLAN-2026-0080" and x["statut"] == "en_attente_piece" for x in s)


def test_no_planned_visit_returns_empty(data):
    assert intervention_status(data, "CLI-10008", date(2026, 12, 1)) == []


def test_coverage_premium_4h(data):
    c = coverage(data, "CLI-10000", "EQ-100002", date(2026, 12, 1))
    assert c.formule == "Premium" and c.delai_garanti_h == 4


def test_coverage_uses_fleet_not_client(data):
    assert coverage(data, "CLI-10008", "EQ-100040", date(2026, 12, 1)).formule is None


def test_leak_check_teq(data):
    eq = next(x for x in leak_check_status(data, "CLI-10000", date(2026, 12, 1)) if x["equipement_id"] == "EQ-100002")
    assert round(eq["teq_co2"], 1) == round(12.34 * 3922 / 1000, 1)


def test_request_price_without_contract(data):
    r = create_request(data, "CLI-10008", "EQ-100040", "plus de froid", True, date(2026, 12, 1))
    assert "79" in r["prix_annonce"] and "92" in r["prix_annonce"]
