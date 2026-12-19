"""Facture détaillée : son total est exactement le montant attendu de chaque action de la file factures."""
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
        assert abs(f.total_ht - a.montant_eur) < 0.01, (a.id, f.total_ht, a.montant_eur)
        assert f.client.id == a.client.id


def test_included_lines_are_zero_and_named(data):
    acts = billing_actions(data, KB)
    confort = next(a for a in acts if a.raison.startswith("Confort plan"))
    f = build_invoice(data, confort.sources["intervention"], KB)
    inclus = [l for l in f.lignes if l.total_ht == 0]
    assert inclus and all("Confort contract" in l.libelle for l in inclus)


def test_vat_and_due_date(data):
    a = billing_actions(data, KB)[0]
    f = build_invoice(data, a.sources["intervention"], KB)
    assert f.total_ttc == round(f.total_ht * 1.2, 2) and (f.echeance - f.date_facture).days == 30


def test_unknown_reference(data):
    assert build_invoice(data, "NOPE", KB) is None


def test_invoice_page(client):
    from backend.engine.data import get_data

    a = billing_actions(get_data(), config.TODAY)[0]
    ref = a.sources["intervention"]
    r = client.get(f"/facture/{ref}")
    assert r.status_code == 200 and "Invoice" in r.text and a.client.nom.split()[0] in r.text
    assert client.get("/facture/NOPE").status_code == 404
