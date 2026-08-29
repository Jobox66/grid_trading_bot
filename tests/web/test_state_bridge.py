from unittest.mock import AsyncMock, Mock

import pytest

from grid_trading_bot.web.state_bridge import WebStateBridge


def test_state_bridge_default_summary_is_empty_not_fabricated():
    """With no bot attached and demo mode off, the dashboard must not invent data."""
    bridge = WebStateBridge()
    summary = bridge.get_summary()

    assert summary["bot_status"] == "WAITING_FOR_BOT"
    assert summary["trading_pair"] is None
    assert summary["current_price"] is None
    assert summary["balance"]["total_value"] is None
    assert summary["grid"]["levels"] == []
    assert summary["orders"]["open_orders"] == []
    assert summary["orders"]["total_open"] == 0


def test_state_bridge_demo_summary_is_labelled():
    """Demo data is allowed, but only when explicitly enabled and clearly marked."""
    bridge = WebStateBridge()
    bridge.demo_mode = True
    summary = bridge.get_summary()

    assert summary["is_demo"] is True
    assert "DEMO" in summary["bot_status"]
    assert "balance" in summary
    assert "grid" in summary
    assert "orders" in summary
    assert all(order["id"].startswith("DEMO-") for order in summary["orders"]["open_orders"])


def test_state_bridge_add_log():
    bridge = WebStateBridge()
    bridge.add_log("Test log message", "INFO")
    logs = list(bridge.recent_logs)
    assert len(logs) >= 1
    assert logs[-1]["message"] == "Test log message"
    assert logs[-1]["level"] == "INFO"


@pytest.mark.asyncio
async def test_state_bridge_control():
    bridge = WebStateBridge()

    # Test pause
    res_pause = await bridge.execute_control("pause")
    assert res_pause["success"] is True
    assert res_pause["status"] == "PAUSED"
    assert bridge.is_paused is True

    # Test resume
    res_resume = await bridge.execute_control("resume")
    assert res_resume["success"] is True
    assert res_resume["status"] == "RUNNING"
    assert bridge.is_paused is False

    # Stop without an attached bot must report failure rather than pretending to stop
    res_stop = await bridge.execute_control("stop")
    assert res_stop["success"] is False

    # With a bot attached, stop publishes STOP_BOT on its event bus
    event_bus = Mock()
    event_bus.publish = AsyncMock()
    event_bus.subscribe = Mock()
    bridge.bot = Mock(event_bus=event_bus)

    res_stop = await bridge.execute_control("stop")
    assert res_stop["success"] is True
    assert res_stop["status"] == "STOPPED"
    event_bus.publish.assert_awaited_once()

    # Test invalid command
    res_invalid = await bridge.execute_control("invalid_cmd")
    assert res_invalid["success"] is False
