"""Leak checks to do and warranty claims."""


def test_leak_checks_due(client):
    c = client.get("/api/leak-checks").json()
    r = c["summary"]
    assert r["count"] == r["never"] + r["overdue"] > 0 and c["items"]
    assert all(x["status"] in ("never", "overdue") and x["teq_co2"] > 5 for x in c["items"])
    assert all(x["check_price_excl_vat"] == 0 for x in c["items"] if x["under_contract"])
    assert r["billable_eur"] == sum(x["check_price_excl_vat"] for x in c["items"] if not x["under_contract"]) or r["count"] > 300


def test_warranty_claims(client):
    g = client.get("/api/warranties").json()
    assert g["summary"]["count"] == 84 and g["summary"]["pending"] == 22
    assert g["items"][0]["status"] == "pending"
    assert {x["status"] for x in g["items"]} == {"pending", "accepted", "refused", "refused_late"}
