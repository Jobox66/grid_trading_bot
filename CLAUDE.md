# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A grid trading bot supporting backtesting, paper trading, and live trading. Trades cryptocurrency
via CCXT and Forex/CFDs/crypto-with-leverage via MetaTrader 5 (Exness). Event-driven architecture
with the strategy pattern for extensibility. Python 3.12 (3.14 is NOT supported — see below),
managed with `uv`.

## Common Commands

```bash
# Install dependencies (web extra is required for the dashboard)
uv sync --all-extras --dev

# Run a backtest
uv run grid_trading_bot run --config config/config_backtest.json --no-plot

# Run against the main config (currently Exness live — check before running)
uv run grid_trading_bot run --config config/config.json

# Run with the web dashboard
uv run grid_trading_bot run --config config/config.json --web --port 8000

# Run all tests (unit + integration; sandbox excluded by default)
uv run python -m pytest -q

# With coverage
uv run python -m pytest --cov=grid_trading_bot --cov-report=term

# A single test file / single test
uv run python -m pytest tests/order_handling/test_order_manager.py
uv run python -m pytest tests/order_handling/test_order_manager.py::TestClassName::test_method_name

# Integration tests (backtest E2E, no network needed)
uv run python -m pytest tests/integration/test_backtest_e2e.py -v

# Sandbox smoke tests (requires network)
uv run python -m pytest -m sandbox -v

# Update snapshots after intentional behavior changes
uv run python -m pytest tests/integration/test_backtest_e2e.py --update-snapshots

# Lint and format
uv run ruff check --fix .
uv run ruff format .
uv run pre-commit run --all-files

# Monitoring stack (Grafana/Loki/Promtail)
docker-compose up -d
```

**Python version:** pinned to `>=3.12,<3.14` via `.python-version`. The pinned `pandas==2.2.3` /
`numpy==2.1.3` have no 3.14 wheels and segfault there. Do not widen `requires-python` without
also bumping those pins.

## Architecture

### Layout

The package uses a `src` layout and is installed as `grid_trading_bot`. The console entrypoint
is `grid_trading_bot` (a Click group; the only subcommand is `run`), defined in
`src/grid_trading_bot/cli.py`. `python -m grid_trading_bot` works too.

```
src/grid_trading_bot/
├── cli.py                  # Click entrypoint: run_bot(), cleanup_tasks()
├── config/                 # ConfigManager (accessors), ConfigValidator (schema), TradingMode
├── core/
│   ├── bot_management/     # GridTradingBot (orchestrator), EventBus, BotController, HealthCheck,
│   │                       #   NotificationHandler (Apprise)
│   ├── domain/             # SpacingType, StrategyType enums
│   ├── grid_management/    # GridManager, GridStrategy (Simple/Hedged), GridLevel, PositionSizer
│   ├── indicators/         # IndicatorCalculator: ATR, RSI, SMA, EMA
│   ├── monitoring/         # MonitoringService (Rich console dashboard + scheduled reports)
│   ├── order_handling/     # OrderManager, OrderBook, BalanceTracker, OrderSimulator,
│   │                       #   OrderStatusTracker, execution_strategy/
│   ├── risk_management/    # TrailingStopManager, ExposureManager
│   ├── services/           # ExchangeInterface ABC, BacktestExchangeService, LiveExchangeService
│   └── validation/         # OrderValidator
├── strategies/             # GridTradingStrategy, TradingPerformanceAnalyzer, Plotter
├── utils/                  # logging, config naming, results I/O, constants
└── web/                    # FastAPI dashboard: app.py, server.py, state_bridge.py, static/
```

### Core flow

`cli.run_bot()` builds a `ConfigManager`, an `EventBus`, and a `GridTradingBot`, then either runs
the backtest directly or (live/paper) runs the bot alongside `BotController` and `HealthCheck` via
`asyncio.gather`. `GridTradingBot.__init__` wires every component by dependency injection and
exposes them as attributes (`grid_manager`, `order_manager`, `order_book`, `balance_tracker`,
`exposure_manager`, `trailing_stop_manager`, `strategy`) — the web dashboard reads these, so keep
them assigned.

In live/paper mode `run()` first syncs open orders and open positions from the exchange, then
starts `OrderStatusTracker`, initializes the grid, optionally starts the Rich dashboard, and
enters the strategy loop.

### Live tick pipeline

`GridTradingStrategy._run_live_or_paper_trading` runs each tick through gates that can return
early — order matters:

1. Record account value; update `TrailingStopManager`
2. **Entry gate** — `entry_settings.mode`: `immediate`, `relative_limit`, `price_below`, `rsi_oversold`
3. **Grid init** (once) — if price is out of range at startup and dynamic grid is on, auto-reset
   around the current price (prevents a startup deadlock)
4. **Trend filter** — EMA fast/slow; strong downtrend pauses BUY via `ExposureManager`
5. **Out-of-range** — `dynamic_grid.mode`: `trailing_up` (shift, keep filled levels) or `reset`
   (cancel all, rebuild)
6. **Exposure** — rapid-fill detection can trigger an early reset
7. **TP/SL** — publishes `STOP_BOT`

### Key design patterns

- **Factory**: `ExchangeServiceFactory`, `OrderExecutionStrategyFactory` select by `TradingMode`
- **Event Bus**: `ORDER_FILLED`, `ORDER_CANCELLED`, `START_BOT`, `STOP_BOT` — components subscribe
  rather than calling each other
- **State machine**: `GridLevel` moves through `GridCycleState`
  (`READY_TO_BUY` → `WAITING_FOR_BUY_FILL` → `READY_TO_SELL` → …; hedged grids add
  `READY_TO_BUY_OR_SELL`)
- **Strategy**: `GridStrategy` ABC with `SimpleGridStrategy` / `HedgedGridStrategy`;
  `OrderExecutionStrategyInterface` with backtest / live implementations

### Trading modes

Set via `exchange.trading_mode`:

- **`backtest`** — historical OHLCV from CSV (`trading_settings.historical_data_file`) or fetched
  via CCXT. Fills simulated by `OrderSimulator` when a candle crosses a grid level
- **`paper_trading`** — exchange sandbox APIs with real market data
- **`live`** — real funds. Exness/MT5 enables short selling and margin on `BalanceTracker` and
  `OrderValidator`

### Exchange integration

`LiveExchangeService` handles both CCXT Pro (WebSocket ticker) and MetaTrader 5. The MT5 library is
synchronous, so every call is wrapped in `asyncio.to_thread`. Symbols are normalized
(`BTC/USD` → `BTCUSD`) and volumes floored to the 0.01 lot step.

## Configuration

`config/config.json` is the live/main config; `config/config_backtest.json` is a
network-fetching backtest config. Both are validated by `ConfigValidator` at load.

Two config shapes are accepted in a few places, and the accessors read both — keep it that way:

- `entry_settings` and `trend_filter`: at config root **or** nested under `grid_strategy`
- trailing SL/TP: flat (`type: "trailing"`, `trail_distance`, `trail_percent`) **or** nested
  (`trailing: {enabled, type, distance, percent}`)

When adding a config key, add an accessor in `ConfigManager` **and** a rule in `ConfigValidator`.
Several past bugs were config keys the code never read, silently disabling a feature the user
believed was on — validation is what makes that fail loudly at startup instead.

## Testing

Tests mirror the source tree. Async tests use `pytest-asyncio` with `asyncio_mode = "auto"`.
`tests/conftest.py` provides a `valid_config` fixture. Coverage omits `*/interface*.py`.

Use `uv run python -m pytest` (not `uv run pytest`) to guarantee the right virtualenv.

- **Unit tests** — `tests/` excluding `tests/integration/`. Heavy mocking. Do not let unit tests
  reach the network: stub `ExchangeServiceFactory.create_exchange_service` when constructing a
  `GridTradingBot`.
- **Integration tests** — `tests/integration/`, zero mocks, full stack against
  `tests/fixtures/SOL_USDT_1m_2024-08.csv` (committed, ~168KB). 16 parametrized tests covering
  simple/hedged × arithmetic/geometric: no crash, balance coherence, grid cycle integrity, and
  snapshot comparison against `tests/integration/snapshots/`.
- **Sandbox tests** — `tests/integration/test_sandbox_smoke.py`, real network, marked
  `@pytest.mark.sandbox`, excluded by default via `addopts`.

Markers: `integration`, `sandbox`. Do not point integration tests at `data/` — it is gitignored,
which previously caused all 16 to skip silently.

## Linting

Ruff, 120-char lines, target py312, configured in `pyproject.toml`. Per-file ignores let
`scripts/` print freely and relax a few test-only rules. Pre-commit runs Ruff lint+format plus
whitespace/YAML/JSON/TOML/merge-conflict/debug-statement checks. CI runs `ruff check`,
`ruff format --check`, and the test suite — all blocking.

## Docs

`docs/CODEBASE_AUDIT.md` records a verified audit of known bugs and their fix status; check it
before assuming a subsystem works. `docs/plan.md` is the phase roadmap, `docs/BRIEF.md` the
original Safe Entry / Trailing Grid concept, `docs/PROJECT_DOCUMENTATION.md` the architecture
narrative.
