def test_loads_both_sites(data):
    assert len(data.idf) == 41277 and len(data.ly) == 12942
    assert len(data.fl) == 9661 and len(data.planif) == 190


def test_lyon_amounts_parsed(data):
    from backend.engine.data import num

    assert num("1 140,00") == 1140.0
