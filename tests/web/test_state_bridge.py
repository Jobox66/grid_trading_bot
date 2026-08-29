import pytest
from unittest.mock import Mock

from grid_trading_bot.web.state_bridge import WebStateBridge


def test_state_bridge_default_summary():
    bridge = WebStateBridge()
    summary = bridge.get_summary()
    assert "RUNNING" in summary["bot_status"] or "OFFLINE" in summary["bot_status"]
    assert "balance" in summary
    assert "grid" in summary
    assert "orders" in summary
    assert summary["trading_pair"] == "BTC/USD"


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
    
    # Test stop
    res_stop = await bridge.execute_control("stop")
    assert res_stop["success"] is True
    assert res_stop["status"] == "STOPPED"
    
    # Test invalid command
    res_invalid = await bridge.execute_control("invalid_cmd")
    assert res_invalid["success"] is False
