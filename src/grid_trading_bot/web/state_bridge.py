from __future__ import annotations

import asyncio
from collections import deque
from datetime import UTC, datetime
import logging
import random
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from fastapi import WebSocket

    from grid_trading_bot.core.bot_management.grid_trading_bot import GridTradingBot


class WebStateBridge:
    """Bridges the GridTradingBot core runtime state with the Web Dashboard API and WebSocket."""

    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.bot: GridTradingBot | None = None
        self.active_connections: set[WebSocket] = set()
        self.recent_logs: deque[dict[str, Any]] = deque(maxlen=100)
        self.start_time: float = time.time()
        self.is_paused: bool = False
        # Demo feed is opt-in only. Without it the dashboard shows "waiting for bot"
        # rather than fabricated prices, balances and fills that look real.
        self.demo_mode: bool = False
        self.last_price: float = 0.0
        self._streaming_task: asyncio.Task | None = None
        self._tick_counter: int = 0

        # Seed initial greeting logs
        self.add_log("Dashboard State Bridge initialized.", "INFO")
        self.add_log("Connecting to market ticker stream...", "INFO")

    def start_streaming(self) -> None:
        """Starts the background continuous tick and event broadcasting loop."""
        if self._streaming_task is None or self._streaming_task.done():
            self._streaming_task = asyncio.create_task(self._stream_loop())
            self.logger.info("Web Dashboard live streaming loop started.")

    async def _stream_loop(self) -> None:
        """Continuous 1-second pulse broadcasting live prices and state to all clients."""
        while True:
            try:
                await asyncio.sleep(1.0)
                self._tick_counter += 1

                if (
                    self.bot
                    and hasattr(self.bot, "grid_manager")
                    and getattr(self.bot.grid_manager, "current_price", None)
                ):
                    bot_price = float(self.bot.grid_manager.current_price)
                    if bot_price > 0:
                        self.last_price = bot_price
                elif self.demo_mode:
                    # Synthetic market walk, only when demo mode was explicitly requested
                    if self.last_price <= 0:
                        self.last_price = 69850.0
                    jitter = random.uniform(-14.0, 14.5)  # noqa: S311 - cosmetic demo feed only
                    self.last_price = max(1000.0, round(self.last_price + jitter, 2))

                    if self._tick_counter % 12 == 0:
                        action = "BUY order filled" if self._tick_counter % 24 == 0 else "SELL order filled"
                        pnl_gain = random.uniform(15.0, 65.0)  # noqa: S311 - cosmetic demo feed only
                        self.add_log(
                            f"[DEMO] {action} at ${self.last_price:,.2f} | Cycle PnL: +${pnl_gain:.2f}",
                            "SUCCESS",
                        )

                summary = self.get_summary()

                # Broadcast live pulse to all active WebSockets
                await self.broadcast(
                    {
                        "type": "TICKER_UPDATE",
                        "price": self.last_price,
                        "summary": summary,
                    }
                )

            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.debug(f"Error in dashboard streaming loop: {e}")
                await asyncio.sleep(1.0)

    def set_bot(self, bot: GridTradingBot) -> None:
        """Attaches the active bot instance and hooks into its event bus."""
        self.bot = bot
        self.start_time = time.time()
        pair = getattr(bot, "trading_pair", "unknown pair")
        self.add_log(f"WebStateBridge attached to bot on {pair}", "SUCCESS")
        self._setup_event_listeners()
        self.start_streaming()

    def _setup_event_listeners(self) -> None:
        """Subscribes to bot event bus for real-time notifications."""
        if not self.bot or not self.bot.event_bus:
            return

        from grid_trading_bot.core.bot_management.event_bus import Events

        async def on_order_filled(order_data: Any) -> None:
            msg = f"Order filled: {order_data}"
            self.add_log(msg, "SUCCESS")
            await self.broadcast({"type": "ORDER_FILLED", "data": str(order_data), "summary": self.get_summary()})

        async def on_order_cancelled(order_data: Any) -> None:
            msg = f"Order cancelled: {order_data}"
            self.add_log(msg, "WARNING")
            await self.broadcast({"type": "ORDER_CANCELLED", "data": str(order_data), "summary": self.get_summary()})

        self.bot.event_bus.subscribe(Events.ORDER_FILLED, on_order_filled)
        self.bot.event_bus.subscribe(Events.ORDER_CANCELLED, on_order_cancelled)

    def add_log(self, message: str, level: str = "INFO") -> None:
        """Appends a log entry to the in-memory circular buffer."""
        entry = {
            "timestamp": datetime.now(UTC).strftime("%H:%M:%S"),
            "level": level,
            "message": message,
        }
        self.recent_logs.append(entry)

    def update_price(self, price: float) -> None:
        """Updates latest market price from live strategy feed."""
        if price and price > 0:
            self.last_price = float(price)

    async def connect_ws(self, websocket: WebSocket) -> None:
        """Registers a new WebSocket connection and sends initial state snapshot."""
        self.start_streaming()
        self.active_connections.add(websocket)
        self.logger.info(f"WebSocket client connected. Active clients: {len(self.active_connections)}")
        initial_data = {
            "type": "INITIAL_STATE",
            "summary": self.get_summary(),
            "logs": list(self.recent_logs),
        }
        await websocket.send_json(initial_data)

    def disconnect_ws(self, websocket: WebSocket) -> None:
        """Unregisters a WebSocket connection."""
        self.active_connections.discard(websocket)
        self.logger.info(f"WebSocket client disconnected. Remaining clients: {len(self.active_connections)}")

    async def broadcast(self, message: dict[str, Any]) -> None:
        """Broadcasts a JSON payload to all active WebSocket clients."""
        if not self.active_connections:
            return

        dead_connections = set()
        for ws in list(self.active_connections):
            try:
                await ws.send_json(message)
            except Exception:
                dead_connections.add(ws)

        for dead_ws in dead_connections:
            self.active_connections.discard(dead_ws)

    def get_summary(self) -> dict[str, Any]:
        """Compiles a comprehensive state snapshot for the dashboard."""
        uptime = int(time.time() - self.start_time)
        current_price = self.last_price

        # Case 1: Active Bot attached
        if self.bot:
            bt = getattr(self.bot, "balance_tracker", None)
            fiat_balance = getattr(bt, "balance", 10000.0) if bt else 10000.0
            crypto_balance = getattr(bt, "crypto_balance", 0.0) if bt else 0.0
            initial_balance = getattr(bt, "initial_balance", 10000.0) if bt else 10000.0
            total_value = (
                bt.get_total_balance_value(current_price) if bt else (fiat_balance + crypto_balance * current_price)
            )
            pnl = total_value - initial_balance
            pnl_percent = (pnl / initial_balance * 100) if initial_balance > 0 else 0.0

            gm = getattr(self.bot, "grid_manager", None)
            levels = []
            if gm and hasattr(gm, "grid_levels") and gm.grid_levels:
                for price, lvl in sorted(gm.grid_levels.items(), key=lambda x: x[0], reverse=True):
                    levels.append(
                        {
                            "price": float(price),
                            "state": lvl.state.value if hasattr(lvl.state, "value") else str(lvl.state),
                            "orders_count": len(lvl.orders),
                        }
                    )

            ob = getattr(self.bot, "order_book", None)
            open_orders = []
            if ob:
                for order in ob.get_open_orders():
                    open_orders.append(
                        {
                            "id": getattr(order, "identifier", getattr(order, "id", "N/A")),
                            "side": order.side.value if hasattr(order.side, "value") else str(order.side),
                            "price": float(order.price),
                            "amount": float(order.amount),
                            "status": order.status.value if hasattr(order.status, "value") else str(order.status),
                        }
                    )

            status_str = (
                "PAUSED"
                if self.is_paused
                else ("RUNNING" if getattr(self.bot.strategy, "_running", True) else "STOPPED")
            )

            top_range = float(getattr(gm, "top_range", 72000.0))
            bottom_range = float(getattr(gm, "bottom_range", 68000.0))
            central_price = float(getattr(gm, "central_price", current_price))

            return {
                "bot_status": status_str,
                "uptime_seconds": uptime,
                "trading_pair": getattr(self.bot, "trading_pair", "BTC/USD"),
                "exchange": getattr(self.bot.config_manager, "get_exchange_name", lambda: "exness")(),
                "trading_mode": getattr(self.bot.config_manager, "get_trading_mode", lambda: "live")().value
                if hasattr(getattr(self.bot.config_manager, "get_trading_mode", lambda: "")(), "value")
                else str(getattr(self.bot.config_manager, "get_trading_mode", lambda: "live")()),
                "current_price": float(current_price),
                "balance": {
                    "fiat_balance": round(float(fiat_balance), 2),
                    "crypto_balance": round(float(crypto_balance), 6),
                    "total_value": round(float(total_value), 2),
                    "initial_balance": round(float(initial_balance), 2),
                    "pnl": round(float(pnl), 2),
                    "pnl_percent": round(float(pnl_percent), 2),
                },
                "grid": {
                    "top_range": round(top_range, 2),
                    "bottom_range": round(bottom_range, 2),
                    "central_price": round(central_price, 2),
                    "num_grids": len(levels) or 10,
                    "levels": levels,
                },
                "orders": {
                    "open_orders": open_orders,
                    "total_open": len(open_orders),
                },
            }

        # Case 2: no bot attached.
        # Without demo mode this must report an empty, clearly-unattached state — never
        # fabricated balances or orders that a viewer could mistake for live trading.
        if not self.demo_mode:
            return {
                "bot_status": "WAITING_FOR_BOT",
                "uptime_seconds": uptime,
                "trading_pair": None,
                "exchange": None,
                "trading_mode": None,
                "current_price": None,
                "balance": {
                    "fiat_balance": None,
                    "crypto_balance": None,
                    "total_value": None,
                    "initial_balance": None,
                    "pnl": None,
                    "pnl_percent": None,
                },
                "grid": {
                    "top_range": None,
                    "bottom_range": None,
                    "central_price": None,
                    "num_grids": 0,
                    "levels": [],
                },
                "orders": {"open_orders": [], "total_open": 0},
            }

        # Demo mode: explicitly synthetic data, labelled as such.
        demo_levels = self._generate_sample_levels(current_price)
        pnl = (self._tick_counter % 200) * 1.85 + 42.50
        pnl_pct = (pnl / 10000.0) * 100

        return {
            "bot_status": "PAUSED" if self.is_paused else "DEMO (SYNTHETIC DATA)",
            "uptime_seconds": uptime,
            "trading_pair": "BTC/USD",
            "exchange": "DEMO",
            "trading_mode": "demo",
            "is_demo": True,
            "current_price": round(current_price, 2),
            "balance": {
                "fiat_balance": round(8450.0 + pnl, 2),
                "crypto_balance": 0.0225,
                "total_value": round(10000.0 + pnl, 2),
                "initial_balance": 10000.0,
                "pnl": round(pnl, 2),
                "pnl_percent": round(pnl_pct, 2),
            },
            "grid": {
                "top_range": round(current_price * 1.025, 2),
                "bottom_range": round(current_price * 0.975, 2),
                "central_price": round(current_price, 2),
                "num_grids": len(demo_levels),
                "levels": demo_levels,
            },
            "orders": {
                "open_orders": [
                    {
                        "id": "DEMO-101",
                        "side": "BUY",
                        "price": round(current_price * 0.995, 2),
                        "amount": 0.015,
                        "status": "OPEN",
                    },
                    {
                        "id": "DEMO-102",
                        "side": "BUY",
                        "price": round(current_price * 0.990, 2),
                        "amount": 0.015,
                        "status": "OPEN",
                    },
                    {
                        "id": "DEMO-103",
                        "side": "SELL",
                        "price": round(current_price * 1.005, 2),
                        "amount": 0.015,
                        "status": "OPEN",
                    },
                    {
                        "id": "DEMO-104",
                        "side": "SELL",
                        "price": round(current_price * 1.010, 2),
                        "amount": 0.015,
                        "status": "OPEN",
                    },
                ],
                "total_open": 4,
            },
        }

    def _generate_sample_levels(self, base_price: float) -> list[dict[str, Any]]:
        """Generates realistic demo grid levels centered around base price."""
        levels = []
        step = round(base_price * 0.005, 2)
        # 4 levels below (BUY)
        for i in range(4, 0, -1):
            p = round(base_price - i * step, 2)
            levels.append(
                {
                    "price": p,
                    "state": "WAITING_FOR_BUY_FILL" if i == 1 else "READY_TO_BUY",
                    "orders_count": 1 if i == 1 else 0,
                }
            )
        # 4 levels above (SELL)
        for i in range(1, 5):
            p = round(base_price + i * step, 2)
            levels.append(
                {
                    "price": p,
                    "state": "WAITING_FOR_SELL_FILL" if i == 1 else "READY_TO_SELL",
                    "orders_count": 1 if i == 1 else 0,
                }
            )
        levels.sort(key=lambda x: x["price"], reverse=True)
        return levels

    async def execute_control(self, command: str) -> dict[str, Any]:
        """Executes control action on the bot."""
        command = command.lower()
        if command == "pause":
            self.is_paused = True
            if self.bot and hasattr(self.bot, "exposure_manager") and self.bot.exposure_manager:
                from grid_trading_bot.core.order_handling.order import OrderSide

                self.bot.exposure_manager.pause_side(OrderSide.BUY, "Web dashboard paused bot")
                self.bot.exposure_manager.pause_side(OrderSide.SELL, "Web dashboard paused bot")
            self.add_log("Bot execution PAUSED via Web Dashboard.", "WARNING")
            await self.broadcast({"type": "STATUS_CHANGED", "status": "PAUSED"})
            return {"success": True, "status": "PAUSED"}

        elif command == "resume":
            self.is_paused = False
            if self.bot and hasattr(self.bot, "exposure_manager") and self.bot.exposure_manager:
                from grid_trading_bot.core.order_handling.order import OrderSide

                self.bot.exposure_manager.resume_side(OrderSide.BUY, "Web dashboard resumed bot")
                self.bot.exposure_manager.resume_side(OrderSide.SELL, "Web dashboard resumed bot")
            self.add_log("Bot execution RESUMED via Web Dashboard.", "SUCCESS")
            await self.broadcast({"type": "STATUS_CHANGED", "status": "RUNNING"})
            return {"success": True, "status": "RUNNING"}

        elif command == "stop":
            if not self.bot:
                return {"success": False, "error": "No bot attached; nothing to stop."}

            # GridTradingBot exposes the async _stop(); publishing STOP_BOT also lets
            # every other subscriber (HealthCheck, notifications) react consistently.
            from grid_trading_bot.core.bot_management.event_bus import Events

            await self.bot.event_bus.publish(Events.STOP_BOT, "Stopped via Web Dashboard")
            self.add_log("Bot STOP command issued via Web Dashboard.", "ERROR")
            await self.broadcast({"type": "STATUS_CHANGED", "status": "STOPPED"})
            return {"success": True, "status": "STOPPED"}

        return {"success": False, "error": f"Unknown command: {command}"}


# Global singleton instance
global_state_bridge = WebStateBridge()
