import pytest
from fastapi.testclient import TestClient

from backend import config
from backend.app import DIST, app

client = TestClient(app)


def test_health():
    r = TestClient(app).get("/api/health").json()
    assert r["ok"] is True and r["today"] == config.TODAY.isoformat()


def test_outbox_route():
    assert isinstance(client.get("/api/outbox").json(), list)


def test_unknown_api_route_is_json_404():
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")


@pytest.mark.skipif(not (DIST / "index.html").is_file(), reason="frontend non construit")
def test_front_routes_serve_index():
    for path in ("/", "/client", "/bureau"):
        r = client.get(path, headers={"accept": "text/html"})
        assert r.status_code == 200 and '<div id="root">' in r.text


def test_route_404_is_not_masked_by_front():
    from fastapi import APIRouter, HTTPException

    r = APIRouter()

    @r.get("/devis-test/{id}")
    def _missing(id: str):
        raise HTTPException(404)

    app.include_router(r)
    assert client.get("/devis-test/x", headers={"accept": "text/html"}).status_code == 404
