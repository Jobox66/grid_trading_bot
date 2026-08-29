from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import logging
from pathlib import Path
from typing import Any

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from grid_trading_bot.web.state_bridge import global_state_bridge

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Starts the live broadcasting loop for the lifetime of the app."""
    global_state_bridge.start_streaming()
    yield


app = FastAPI(title="Grid Trading Bot Dashboard", version="1.0.0", lifespan=lifespan)

# Enable CORS for all origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

static_dir = Path(__file__).parent / "static"
static_dir.mkdir(exist_ok=True)
(static_dir / "css").mkdir(exist_ok=True)
(static_dir / "js").mkdir(exist_ok=True)

# Mount static assets
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


@app.get("/")
async def serve_index() -> FileResponse:
    """Serves the main single-page application dashboard."""
    index_path = static_dir / "index.html"
    return FileResponse(str(index_path))


@app.get("/api/status")
async def get_status() -> dict[str, Any]:
    """Returns the current snapshot of bot status, balances, and active grid levels."""
    return global_state_bridge.get_summary()


@app.get("/api/logs")
async def get_logs() -> list[dict[str, Any]]:
    """Returns the circular buffer of recent runtime activity logs."""
    return list(global_state_bridge.recent_logs)


@app.post("/api/control/{command}")
async def control_bot(command: str) -> dict[str, Any]:
    """Handles operational commands (pause, resume, stop)."""
    res = await global_state_bridge.execute_control(command)
    return res


@app.get("/api/candles")
async def get_candles() -> list[dict[str, Any]]:
    """Fetches recent OHLCV candlestick data for TradingView Lightweight Charts."""
    bridge = global_state_bridge
    if bridge.bot and hasattr(bridge.bot, "exchange_service"):
        try:
            pair = getattr(bridge.bot, "trading_pair", "BTC/USD")
            tf = "1h"
            ohlcv = await asyncio.to_thread(bridge.bot.exchange_service.fetch_ohlcv, pair, tf, "", "")
            if ohlcv is not None and not ohlcv.empty:
                candles = []
                for _, row in ohlcv.tail(100).iterrows():
                    ts = (
                        int(row["timestamp"].timestamp())
                        if hasattr(row["timestamp"], "timestamp")
                        else int(row["timestamp"] / 1000)
                    )
                    candles.append(
                        {
                            "time": ts,
                            "open": float(row["open"]),
                            "high": float(row["high"]),
                            "low": float(row["low"]),
                            "close": float(row["close"]),
                        }
                    )
                return candles
        except Exception as e:
            logger.debug(f"Could not fetch live candles: {e}")

    # No bot attached (or fetch failed): return nothing rather than synthetic candles,
    # so the chart cannot display invented price history as if it were real.
    if not bridge.demo_mode:
        return []

    import math
    import time

    now = int(time.time())
    base_price = bridge.last_price or 70000.0
    candles = []
    for i in range(60, 0, -1):
        t = now - i * 3600
        noise = math.sin(i / 5.0) * 400 + (i % 3 - 1) * 150
        c_open = base_price + noise
        c_close = c_open + (i % 2 * 2 - 1) * 80
        candles.append(
            {
                "time": t,
                "open": round(c_open, 2),
                "high": round(max(c_open, c_close) + 50, 2),
                "low": round(min(c_open, c_close) - 50, 2),
                "close": round(c_close, 2),
            }
        )
    return candles


@app.websocket("/ws/live")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """Real-time streaming channel for live prices, fills, grid shifts, and status updates."""
    await websocket.accept()
    await global_state_bridge.connect_ws(websocket)
    try:
        while True:
            # Keep connection alive & handle incoming pings
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        global_state_bridge.disconnect_ws(websocket)
    except Exception:
        global_state_bridge.disconnect_ws(websocket)
