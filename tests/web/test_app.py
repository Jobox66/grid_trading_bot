from fastapi.testclient import TestClient
import pytest

from grid_trading_bot.web.app import app
from grid_trading_bot.web.state_bridge import global_state_bridge


@pytest.fixture
def client():
    return TestClient(app)


def test_index_route(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Grid Trading Bot" in response.text


def test_api_status(client):
    response = client.get("/api/status")
    assert response.status_code == 200
    data = response.json()
    assert "bot_status" in data
    assert "balance" in data
    assert "grid" in data


def test_api_logs(client):
    response = client.get("/api/logs")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_api_control(client):
    res_pause = client.post("/api/control/pause")
    assert res_pause.status_code == 200
    assert res_pause.json()["success"] is True
    assert res_pause.json()["status"] == "PAUSED"

    res_resume = client.post("/api/control/resume")
    assert res_resume.status_code == 200
    assert res_resume.json()["success"] is True
    assert res_resume.json()["status"] == "RUNNING"


def test_api_candles_empty_without_demo(client):
    """No bot and no demo mode: return nothing rather than invented price history."""
    global_state_bridge.demo_mode = False
    response = client.get("/api/candles")
    assert response.status_code == 200
    assert response.json() == []


def test_api_candles_demo(client):
    global_state_bridge.demo_mode = True
    try:
        response = client.get("/api/candles")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) > 0
        assert "open" in data[0]
        assert "close" in data[0]
    finally:
        global_state_bridge.demo_mode = False
