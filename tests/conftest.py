import pytest


@pytest.fixture(scope="session")
def data():
    # Lazy import: this file exists before backend/engine/data.py does.
    from backend.engine.data import load_data

    return load_data()


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from backend.app import app

    return TestClient(app)


@pytest.fixture
def isolated_stores(monkeypatch):
    """Quotes and messages created by a test don't leak into the sales admin queue or the other tests' history."""
    from backend import outbox
    from backend.engine import quotes

    monkeypatch.setattr(quotes, "QUOTES", {})
    monkeypatch.setattr(outbox, "OUTBOX", [])
    sent = []
    monkeypatch.setattr(outbox, "_send_email", lambda to, subject, body: sent.append((to, subject, body)))
    return sent
