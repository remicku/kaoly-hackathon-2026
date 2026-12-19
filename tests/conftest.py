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
