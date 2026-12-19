from backend.engine.identity import find_by_phone, primary_account, search_clients


def test_phone_lyon_formats(data):
    assert [c.id for c in find_by_phone(data, "06.39.98.20.38")] == ["411LY0106"]
    assert [c.id for c in find_by_phone(data, "+33 6 39 98 19 05")] == ["411LY0102"]


def test_phone_paris(data):
    assert [c.id for c in find_by_phone(data, "0639981245")] == ["CLI-10000"]


def test_shared_phone_returns_all(data):
    assert {c.id for c in find_by_phone(data, "06 39 98 24 95")} == {"411LY0100", "CLI-10097"}


def test_unknown_phone_returns_empty(data):
    assert find_by_phone(data, "0700000000") == []


def test_duplicate_siret_lists_other_account(data):
    p = primary_account(data, "CLI-30052")
    assert {p.id, *p.autres_comptes} == {"CLI-11742", "CLI-30052"}


def test_search_by_name(data):
    assert "411LY0100" in [c.id for c in search_clients(data, "pausa cafe lyon")]
