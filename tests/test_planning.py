"""The week's planning: visits, state of the parts, technicians' absences."""


def test_week_has_every_planned_visit(client, data):
    p = client.get("/api/planning").json()
    assert len(p["visits"]) == len(data.planned_jobs) == sum(j["count"] for j in p["days"])
    assert [j["date"] for j in p["days"]] == sorted(j["date"] for j in p["days"])


def test_fratelli_part_received(client):
    v = next(x for x in client.get("/api/planning").json()["visits"] if x["visit_id"] == "PLAN-2026-0008")
    assert v["client"]["id"] == "CLI-10644" and v["part"]["state"] == "received" and v["site"] == "Paris"
    assert v["technician"]["name"] and v["equipment"]


def test_waiting_parts_get_a_stock_status_and_an_alert(client):
    vs = client.get("/api/planning").json()["visits"]
    waiting = [v for v in vs if v["status"] == "en_attente_piece" and v["part"]]
    assert waiting and all(v["part"]["state"] in ("in_van", "in_warehouse", "missing") for v in waiting)
    assert all(v["alerts"] for v in waiting if v["part"]["state"] in ("missing", "in_warehouse"))


def test_absent_technician_is_flagged(client):
    vs = client.get("/api/planning").json()["visits"]
    absent = [v for v in vs if v["technician"]["absence"]]
    assert all(any("Technician" in a for a in v["alerts"]) for v in absent)
