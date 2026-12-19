import pytest


@pytest.fixture(scope="session")
def data():
    # Lazy import: this file exists before backend/engine/data.py does.
    from backend.engine.data import load_data

    return load_data()
