import pytest
from fastapi.testclient import TestClient

from app import auth
from app.main import create_app


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(auth, "ITERATIONS", 1000)
    monkeypatch.setattr(auth, "DUMMY_HASH", auth.hash_password("x"))
    auth._attempts.clear()
    return create_app()


@pytest.fixture
def make_client(app):
    clients = []

    def make(email="owner@example.com"):
        client = TestClient(app)
        client.__enter__()
        clients.append(client)
        if email:
            r = client.post("/api/auth/register", json={"email": email, "password": "password123", "name": "Owner"})
            assert r.status_code == 201, r.text
        return client

    yield make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(make_client):
    return make_client()
