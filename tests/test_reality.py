"""Interviews against data: every figure is recomputed from the raw files (knowledge base §5)."""


def test_reality_check_recomputes_the_knowledge_base_figures(client):
    rows = client.get("/api/brief/reality").json()
    by = {r["quote"]: r for r in rows}
    assert len(rows) == 6
    assert by["Our DSO is around 50 days."]["verdict"] == "wrong"
    assert by["Our DSO is around 50 days."]["measured"] == "73 days"
    assert by["The chains aren't financing us, we are financing them."]["measured"] == "102 days vs 35"
    assert by["On Mondays between 8 a.m. and 10 a.m., we lose one call out of three."]["measured"] == "32% lost"
    assert by["Half of the calls are to find out when the technician is coming."]["verdict"] == "overstated"
    assert by["Our quotes go out in 48 hours."]["measured"] == "6 days"
    assert "Lyon 37.6%, Paris 5.9%" in by["In Lyon, a third of the charges are not filled in."]["detail"]


def test_every_quote_is_verbatim_from_its_interview(client):
    from backend.engine.data import DATA_DIR
    for r in client.get("/api/brief/reality").json():
        path = DATA_DIR.parent / r["source"]
        assert r["quote"] in path.read_text(encoding="utf-8"), r["source"]
