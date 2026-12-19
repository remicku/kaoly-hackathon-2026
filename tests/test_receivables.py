from datetime import date

from backend.engine.receivables import collection_actions, dso, reminder_step

KB = date(2026, 11, 30)


def test_kb_never_reminded(data):
    acts = [a for a in collection_actions(data, KB) if a.raison.startswith("jamais relancée")]
    assert len(acts) == 966
    assert abs(sum(a.montant_eur for a in acts) - 800_434) / 800_434 < 0.01


def test_kb_dso(data):
    assert round(dso(data, KB)) == 72


def test_lyon_invoices_included(data):
    assert any(a.sources["facture"].startswith("LY-F") for a in collection_actions(data, KB))


def test_steps():
    assert [reminder_step(n) for n in (1, 15, 30, 45)] == ["courtois", "rappel", "appel", "mise_en_demeure"]
