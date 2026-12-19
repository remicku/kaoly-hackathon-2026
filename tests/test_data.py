def test_loads_both_sites(data):
    assert len(data.jobs_paris) == 41277 and len(data.jobs_lyon) == 12942
    assert len(data.invoices_lyon) == 9661 and len(data.planned_jobs) == 190


def test_lyon_amounts_parsed(data):
    from backend.engine.data import num

    assert num("1 140,00") == 1140.0
