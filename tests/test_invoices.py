"""Detailed invoice: its total is exactly the expected amount of every action of the invoices queue."""
from datetime import date

from backend import config
from backend.engine.billing import billing_actions
from backend.engine.invoices import build_invoice

KB = date(2026, 11, 30)


def test_every_invoice_matches_the_queue_amount(data):
    acts = billing_actions(data, KB)
    for a in acts:
        f = build_invoice(data, a.sources["intervention"], KB)
        assert f is not None, a.id
        assert abs(f.total_excl_vat - a.amount_eur) < 0.01, (a.id, f.total_excl_vat, a.amount_eur)
        assert f.client.id == a.client.id


def test_included_lines_are_zero_and_named(data):
    acts = billing_actions(data, KB)
    confort_contract = next(a for a in acts if a.reason.startswith("Confort plan"))
    f = build_invoice(data, confort_contract.sources["intervention"], KB)
    included = [l for l in f.lines if l.total_excl_vat == 0]
    assert included and all("Confort contract" in l.label for l in included)


def test_vat_and_due_date(data):
    a = billing_actions(data, KB)[0]
    f = build_invoice(data, a.sources["intervention"], KB)
    assert f.total_incl_vat == round(f.total_excl_vat * 1.2, 2) and (f.due_date - f.invoice_date).days == 30


def test_unknown_reference(data):
    assert build_invoice(data, "NOPE", KB) is None


def test_invoice_page(client):
    from backend.engine.data import get_data

    a = billing_actions(get_data(), config.TODAY)[0]
    ref = a.sources["intervention"]
    r = client.get(f"/invoice/{ref}")
    assert r.status_code == 200 and "Invoice" in r.text and a.client.name.split()[0] in r.text
    assert client.get("/invoice/NOPE").status_code == 404
