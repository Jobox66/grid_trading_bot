from __future__ import annotations

import asyncio
import logging
from typing import Any

import uvicorn

from grid_trading_bot.web.app import app
from grid_trading_bot.web.state_bridge import global_state_bridge


class WebServerRunner:
    """Manages the lifecycle of the Uvicorn FastAPI web server."""

    def __init__(self, host: str = "127.0.0.1", port: int = 8000, demo: bool = False):
        self.demo = demo
        self.host = host
        self.port = port
        self.server: uvicorn.Server | None = None
        self.task: asyncio.Task[Any] | None = None
        self.logger = logging.getLogger(self.__class__.__name__)

    async def start(self, bot: Any = None) -> None:
        """Starts the web server in an asyncio background task."""
        global_state_bridge.demo_mode = self.demo
        if bot:
            global_state_bridge.set_bot(bot)

        config = uvicorn.Config(
            app=app,
            host=self.host,
            port=self.port,
            log_level="warning",
            access_log=False,
        )
        self.server = uvicorn.Server(config)
        self.logger.info(f"Starting Web Dashboard at http://{self.host}:{self.port}")
        self.task = asyncio.create_task(self.server.serve())

    async def stop(self) -> None:
        """Gracefully shuts down the web server."""
        if self.server:
            self.logger.info("Stopping Web Dashboard server...")
            self.server.should_exit = True
            if self.task:
                await self.task


def run_standalone():
    """Runs the Web Dashboard standalone for development/testing."""
    import argparse

    parser = argparse.ArgumentParser(description="Grid Trading Bot Web Dashboard")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="Host address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port number (default: 8000)")
    parser.add_argument("--demo", action="store_true", help="Serve synthetic demo data (clearly labelled).")
    args = parser.parse_args()
    global_state_bridge.demo_mode = args.demo

    print(f"Launching Grid Trading Bot Dashboard on http://{args.host}:{args.port}")  # noqa: T201 - standalone CLI output
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    run_standalone()
