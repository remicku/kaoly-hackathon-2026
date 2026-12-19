"""Planning de la semaine : visites, état des pièces, absences des techniciens."""


def test_week_has_every_planned_visit(client, data):
    p = client.get("/api/planning").json()
    assert len(p["visites"]) == len(data.planif) == sum(j["nb"] for j in p["jours"])
    assert [j["date"] for j in p["jours"]] == sorted(j["date"] for j in p["jours"])


def test_fratelli_part_received(client):
    v = next(x for x in client.get("/api/planning").json()["visites"] if x["planif_id"] == "PLAN-2026-0008")
    assert v["client"]["id"] == "CLI-10644" and v["piece"]["etat"] == "received" and v["site"] == "Paris"
    assert v["technicien"]["nom"] and v["equipement"]


def test_waiting_parts_get_a_stock_status_and_an_alert(client):
    vs = client.get("/api/planning").json()["visites"]
    waiting = [v for v in vs if v["statut"] == "en_attente_piece" and v["piece"]]
    assert waiting and all(v["piece"]["etat"] in ("in_van", "in_warehouse", "missing") for v in waiting)
    assert all(v["alertes"] for v in waiting if v["piece"]["etat"] in ("missing", "in_warehouse"))


def test_absent_technician_is_flagged(client):
    vs = client.get("/api/planning").json()["visites"]
    absent = [v for v in vs if v["technicien"]["absence"]]
    assert all(any("Technician" in a for a in v["alertes"]) for v in absent)
