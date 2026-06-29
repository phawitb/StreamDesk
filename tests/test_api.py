import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


def test_health(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_status(client):
    res = client.get("/status")
    assert res.status_code == 200
    data = res.json()
    assert "playing" in data
    assert "volume" in data


def test_history(client):
    res = client.get("/history")
    assert res.status_code == 200
    assert isinstance(res.json(), list)


def test_index_page(client):
    res = client.get("/")
    assert res.status_code == 200
    assert "StreamDesk" in res.text


def test_chat_empty_message(client):
    res = client.post("/chat", json={"message": ""})
    assert res.status_code == 200
    assert res.json()["status"] == "error"


def test_chat_missing_body(client):
    res = client.post("/chat", json={})
    assert res.status_code == 422
