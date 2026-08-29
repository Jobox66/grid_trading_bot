# Grid Trading Bot

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![on_push_or_merge_pr_master](https://github.com/jordantete/grid_trading_bot/actions/workflows/run-tests-on-push-or-merge-pr-master.yml/badge.svg)](https://github.com/jordantete/grid_trading_bot/actions/workflows/run-tests-on-push-or-merge-pr-master.yml)
[![codecov](https://codecov.io/github/jordantete/grid_trading_bot/graph/badge.svg?token=DOZRQAXAK7)](https://codecov.io/github/jordantete/grid_trading_bot)
[![PyPI version](https://img.shields.io/pypi/v/grid-trading-bot)](https://pypi.org/project/grid-trading-bot/)

Open-source Grid Trading Bot implemented in Python, allowing you to backtest and execute grid trading strategies on cryptocurrency markets. The bot is highly customizable and works with various exchanges via the CCXT library, as well as Exness (MetaTrader 5).

---

## 📚 Table of Contents

- [Project Overview](#-project-overview)
- [Architecture](#-architecture)
- [Features](#-features)
- [What is Grid Trading?](#-what-is-grid-trading)
  - [Arithmetic Grid Trading](#-arithmetic-grid-trading)
  - [Geometric Grid Trading](#-geometric-grid-trading)
  - [When to Use Each Type?](#-when-to-use-each-type)
  - [Simple Grid vs. Hedged Grid Strategies](#-simple-grid-vs-hedged-grid-strategies)
- [Installation](#️-installation)
- [Configuration](#-configuration)
  - [Example Configuration File](#example-configuration-file)
  - [Parameters](#parameters)
  - [Environment Variables (.env)](#environment-variables-env)
- [Running the Bot](#-running-the-bot)
- [Docker Compose for Logs Management](#-docker-compose-for-logs-management)
- [Contributing](#-contributing)
- [Donations](#-donations)
- [License](#-license)
- [Disclaimer](#-disclaimer)

---

## 🌐 Project Overview

This Grid Trading Bot is a **production-ready, event-driven** cryptocurrency trading system designed for both backtesting historical strategies and executing live/paper trades. It automates the grid trading strategy — placing buy and sell orders at predefined intervals around a central price to profit from market volatility.

### Key Highlights

| Aspect | Details |
|--------|---------|
| **Language** | Python 3.12 / 3.13 |
| **Package Manager** | `uv` (recommended) or `pip` |
| **Supported Exchanges** | Any CCXT-compatible exchange (Binance, Bybit, etc.) + **Exness via MetaTrader 5** |
| **Trading Modes** | Backtesting · Paper Trading · Live Trading |
| **Grid Strategies** | Simple Grid · Hedged Grid |
| **Grid Spacing** | Arithmetic (equal intervals) · Geometric (proportional intervals) |
| **Risk Management** | Trailing SL/TP · Exposure Control · Per-Order Stop Loss · Dynamic Position Sizing |
| **Monitoring** | HealthCheck · Grafana dashboards · Apprise notifications · Console dashboard |
| **Testing** | 406 tests (390 unit + 16 end-to-end) with `pytest` |

---

## 🏗️ Architecture

```
grid_trading_bot/
├── config/                          # Configuration files
│   └── config.json                  # Main bot configuration
├── src/grid_trading_bot/
│   ├── cli.py                       # CLI entry point & BotController
│   ├── config/                      # Config loading & validation
│   ├── core/
│   │   ├── bot_management/          # GridTradingBot orchestrator, EventBus
│   │   ├── domain/                  # Enums: TradingMode, SpacingType, StrategyType
│   │   ├── grid_management/         # GridManager, GridStrategy, PositionSizer
│   │   ├── indicators/              # Technical indicators (ATR, volatility)
│   │   ├── monitoring/              # MonitoringService, HealthCheck
│   │   ├── order_handling/          # OrderManager, BalanceTracker, OrderBook
│   │   ├── risk_management/         # TrailingStopManager, ExposureManager
│   │   ├── services/                # Exchange services (Live/Backtest)
│   │   └── validation/              # Runtime validators
│   ├── strategies/                  # GridTradingStrategy, Plotter, Performance
│   └── utils/                       # Notification, logging helpers
├── tests/                           # 360+ pytest unit tests
├── scripts/                         # Diagnostic & utility scripts
├── monitoring/                      # Grafana/Loki/Promtail configs
├── docs/                            # Additional documentation
└── docker-compose.yml               # Logging stack
```

### Core Flow

```
CLI (click) → GridTradingBot → GridTradingStrategy
                                   ├── ExchangeService (Live/Backtest)
                                   ├── GridManager (grid levels & pricing)
                                   │    └── PositionSizer (order sizing)
                                   ├── OrderManager (order lifecycle)
                                   │    └── ExposureManager (risk control)
                                   ├── TrailingStopManager (SL/TP)
                                   └── MonitoringService (health & notifications)
```

---

## ✨ Features

### Trading Modes
- **Backtesting** — Simulate strategies using historical OHLCV data (CSV).
- **Paper Trading** — Test strategies on live market data without risking real capital.
- **Live Trading** — Execute real trades on supported exchanges with full risk management.

### Grid Strategies
- **Simple Grid** — Independent buy/sell levels: buys below center, sells above.
- **Hedged Grid** — Dynamically paired buy/sell orders for balanced risk exposure.
- **Dynamic Grid** — Auto-reset grid range when price escapes the current zone, continuously tracking the market.

### Smart Position Sizing
Three configurable strategies for allocating capital per grid level:
| Strategy | Behavior | Use Case |
|----------|----------|----------|
| **Equal** | Same size for all levels | Default, balanced risk |
| **Martingale** | Increase size farther from center | Aggressive DCA, mean-reversion |
| **Anti-Martingale** | Decrease size farther from center | Conservative, reduced exposure at extremes |
| **Dynamic Volatility** | Adjust size based on ATR/volatility metrics | Adapts to current market conditions |

### Risk Management
- **Trailing Stop-Loss** — Dynamically follows price to lock in gains while limiting downside (fixed distance or percentage-based).
- **Trailing Take-Profit** — Captures additional upside by trailing the take-profit threshold.
- **Per-Order Stop-Loss** — Fixed price distance SL per individual grid order.
- **Exposure Control (Breakout Protection)** — Monitors buy/sell exposure ratio and pauses the over-exposed side when limits are breached. Includes rapid-fill detection to handle sudden market moves.

### Exchange Support
- **CCXT Exchanges** — Binance, Bybit, and any exchange supported by the CCXT library.
- **Exness (MetaTrader 5)** — Native MT5 integration with automatic symbol normalization (`BTC/USD` → `BTCUSD`) and bid/ask price fallback for instruments where `Last` price is unavailable.

### Monitoring & Observability
- **HealthCheck** — Continuous monitoring of bot health and system resources (CPU, memory, disk).
- **Grafana Dashboards** — Centralized log visualization via Loki + Promtail.
- **Apprise Notifications** — Push alerts to Telegram, Discord, Slack, email, and 60+ services.
- **Console Dashboard** — Real-time CLI dashboard with key metrics.
- **CLI BotController** — Interactive commands (`orders`, `balance`, `stop`, `restart`, `pause`).

### Performance Analysis
- Comprehensive metrics: ROI, max drawdown, run-up, Sharpe ratio, win rate.
- Visual plots of P&L and grid activity using Plotly.
- Exportable results to JSON.

---

## 🤔 What is Grid Trading?

Grid trading is a trading strategy that places buy and sell orders at predefined intervals above and below a set price. The goal is to capitalize on market volatility by buying low and selling high at different price points.

### 🔢 **Arithmetic Grid Trading**

Grid levels are spaced **equally** with a constant price distance.

**Example** — Base price: $3000, Grid spacing: $50

| Level | Price | Action |
|-------|-------|--------|
| +2 | $3100 | Sell |
| +1 | $3050 | Sell |
| Center | $3000 | — |
| -1 | $2950 | Buy |
| -2 | $2900 | Buy |

### 📐 **Geometric Grid Trading**

Grid levels are spaced **proportionally** by a percentage, making intervals grow/shrink exponentially.

**Example** — Base price: $3000, Grid spacing: 5%

| Level | Price | Action |
|-------|-------|--------|
| +2 | $3280 | Sell |
| +1 | $3125 | Sell |
| Center | ~$2975 | — |
| -1 | $2835 | Buy |
| -2 | $2700 | Buy |

### 📅 **When to Use Each Type?**

- **Arithmetic grids** — Ideal for assets with stable, linear price movements.
- **Geometric grids** — Better for volatile assets with exponential price swings.

### 🆚 Simple Grid vs. Hedged Grid Strategies

- **Simple Grid** — Independent buy and sell grids. Each level acts as a standalone trade.
- **Hedged Grid** — Pairs buy and sell levels dynamically, balancing risk and reward for higher volatility markets.

---

## 🖥️ Installation

### Prerequisites

- Python **3.12 or 3.13** (3.14 is not supported)
- [uv](https://github.com/astral-sh/uv) (recommended) or pip
- **MetaTrader 5 terminal** (only if trading on Exness)

### Setting Up the Environment

> **Python version:** this project requires Python **3.12 or 3.13**. The pinned `pandas`/`numpy`
> versions have no Python 3.14 wheels and crash there; `.python-version` pins 3.12 for you.

#### Using `uv` (Recommended)

```sh
# 1. Install uv (if not already installed)
pip install uv

# 2. Clone the repository
git clone https://github.com/jordantete/grid_trading_bot.git
cd grid_trading_bot

# 3. Install dependencies and set up virtual environment
uv sync --all-extras --dev
```

#### Using `venv` and `pip` (Alternative)

```sh
# 1. Clone the repository
git clone https://github.com/jordantete/grid_trading_bot.git
cd grid_trading_bot

# 2. Set up a virtual environment
python3 -m venv .venv
source .venv/bin/activate  # On Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install -e ".[dev]"
```

---

## 📋 Configuration

The bot is configured via `config/config.json` and a `.env` file for secrets.

### **Example Configuration File**

```json
{
  "exchange": {
    "name": "exness",
    "trading_fee": 0,
    "trading_mode": "live"
  },
  "pair": {
    "base_currency": "BTC",
    "quote_currency": "USD"
  },
  "trading_settings": {
    "timeframe": "1m",
    "period": {
      "start_date": "2024-08-01T00:00:00Z",
      "end_date": "2024-10-20T00:00:00Z"
    },
    "initial_balance": 10000,
    "historical_data_file": "data/BTC_USD/2024/1m.csv"
  },
  "grid_strategy": {
    "type": "simple_grid",
    "spacing": "geometric",
    "num_grids": 5,
    "range": {
      "top": 72000,
      "bottom": 69000
    },
    "entry_settings": {
      "enabled": true,
      "mode": "relative_limit",
      "price_offset_percent": 1.0
    },
    "dynamic_grid": {
      "enabled": true,
      "mode": "trailing_up",
      "reset_trigger_threshold": 0.0,
      "range_width_percent": 0.15
    },
    "position_sizing": {
      "type": "equal",
      "multiplier": 1.5
    }
  },
  "risk_management": {
    "stop_loss_per_order": {
      "enabled": false,
      "type": "fixed_price_distance",
      "value": 2000
    },
    "take_profit": {
      "enabled": false,
      "type": "limit",
      "threshold": 75000,
      "trailing": {
        "enabled": false,
        "type": "percent",
        "distance": 1000,
        "percent": 0.05
      }
    },
    "stop_loss": {
      "enabled": false,
      "type": "market",
      "threshold": 55000,
      "trailing": {
        "enabled": true,
        "type": "percent",
        "distance": 0,
        "percent": 0.02
      }
    },
    "exposure_control": {
      "enabled": true,
      "max_exposure_ratio": 2.0,
      "rapid_fill_threshold": 5,
      "rapid_fill_window_seconds": 60,
      "action": "pause_side"
    }
  },
  "logging": {
    "log_level": "INFO",
    "log_to_file": true
  },
  "monitoring": {
    "console_dashboard": {
      "enabled": false,
      "refresh_interval": 5
    },
    "notifications": {
      "enabled": true,
      "health_report_interval_minutes": 60
    }
  }
}
```

### **Parameters**

#### Exchange

| Parameter | Type | Description |
|-----------|------|-------------|
| `exchange.name` | `string` | Exchange name (`binance`, `bybit`, `exness`, etc.) |
| `exchange.trading_fee` | `float` | Trading fee in decimal (e.g., `0.001` = 0.1%) |
| `exchange.trading_mode` | `string` | `backtest`, `paper_trading`, or `live` |

#### Pair

| Parameter | Type | Description |
|-----------|------|-------------|
| `pair.base_currency` | `string` | Base currency (e.g., `BTC`, `ETH`) |
| `pair.quote_currency` | `string` | Quote currency (e.g., `USD`, `USDT`) |

#### Trading Settings

| Parameter | Type | Description |
|-----------|------|-------------|
| `trading_settings.timeframe` | `string` | Candle timeframe (`1m`, `5m`, `1h`, etc.) |
| `trading_settings.period.start_date` | `string` | Backtest start date (ISO 8601) |
| `trading_settings.period.end_date` | `string` | Backtest end date (ISO 8601) |
| `trading_settings.initial_balance` | `float` | Starting balance in quote currency |
| `trading_settings.historical_data_file` | `string` | Path to CSV data file (backtest only) |

#### Grid Strategy

| Parameter | Type | Description |
|-----------|------|-------------|
| `grid_strategy.type` | `string` | `simple_grid` or `hedged_grid` |
| `grid_strategy.spacing` | `string` | `arithmetic` or `geometric` |
| `grid_strategy.num_grids` | `int` | Number of grid levels |
| `grid_strategy.range.top` | `float` | Upper price limit |
| `grid_strategy.range.bottom` | `float` | Lower price limit |
| `grid_strategy.dynamic_grid.enabled` | `bool` | Enable auto-resetting grid range |
| `grid_strategy.dynamic_grid.mode` | `string` | Dynamic grid mode (`trailing_up`, etc.) |
| `grid_strategy.dynamic_grid.reset_trigger_threshold` | `float` | Threshold to trigger reset (0.0 = strict) |
| `grid_strategy.dynamic_grid.range_width_percent` | `float` | Width of new range as % of current price |
| `grid_strategy.position_sizing.type` | `string` | `equal`, `martingale`, `anti_martingale`, or `dynamic_volatility` |
| `grid_strategy.position_sizing.multiplier` | `float` | Scaling factor for position sizing (≥1.0) |

#### Risk Management

| Parameter | Type | Description |
|-----------|------|-------------|
| `risk_management.take_profit.enabled` | `bool` | Enable take profit |
| `risk_management.take_profit.threshold` | `float` | Take profit price level |
| `risk_management.take_profit.trailing.enabled` | `bool` | Enable trailing TP |
| `risk_management.take_profit.trailing.type` | `string` | `percent` or `fixed` |
| `risk_management.take_profit.trailing.percent` | `float` | Trailing TP distance as percentage |
| `risk_management.stop_loss.enabled` | `bool` | Enable stop loss |
| `risk_management.stop_loss.threshold` | `float` | Stop loss price level |
| `risk_management.stop_loss.trailing.enabled` | `bool` | Enable trailing SL |
| `risk_management.stop_loss.trailing.type` | `string` | `percent` or `fixed` |
| `risk_management.stop_loss.trailing.percent` | `float` | Trailing SL distance as percentage |
| `risk_management.exposure_control.enabled` | `bool` | Enable exposure control |
| `risk_management.exposure_control.max_exposure_ratio` | `float` | Max buy/sell exposure ratio before pausing |
| `risk_management.exposure_control.rapid_fill_threshold` | `int` | Number of fills to trigger rapid-fill detection |
| `risk_management.exposure_control.rapid_fill_window_seconds` | `int` | Time window for rapid-fill detection |
| `risk_management.exposure_control.action` | `string` | Action on over-exposure: `pause_side` |

### **Environment Variables (.env)**

```dotenv
# Exchange API credentials (CCXT)
EXCHANGE_API_KEY=YourExchangeAPIKeyHere
EXCHANGE_SECRET_KEY=YourExchangeSecretKeyHere

# MetaTrader 5 credentials (Exness)
MT5_LOGIN=12345678
MT5_PASSWORD=YourMT5Password
MT5_SERVER=Exness-MT5Real

# Notification URLs for Apprise
APPRISE_NOTIFICATION_URLS=

# Grafana Admin Access
GRAFANA_ADMIN_USER=admin
GRAFANA_ADMIN_PASSWORD=YourGrafanaPasswordHere
```

---

## 🏃 Running the Bot

> **Note:** If using `uv`, prefix commands with `uv run`.

### Basic Usage
```sh
uv run grid_trading_bot run --config config/config.json
```

### Multiple Configurations
```sh
uv run grid_trading_bot run --config config/config1.json --config config/config2.json
```

### Saving Performance Results
```sh
uv run grid_trading_bot run --config config/config.json --save_performance_results results.json
```

### Disabling Plots
```sh
uv run grid_trading_bot run --config config/config.json --no-plot
```

### Combining Options
```sh
uv run grid_trading_bot run --config config/config1.json --config config/config2.json --save_performance_results results.json --no-plot
```

### Web Dashboard
```sh
uv run grid_trading_bot run --config config/config.json --web --port 8000
```
Then open <http://127.0.0.1:8000>. Requires the `web` extra (`uv sync --all-extras`). With no bot
attached the dashboard reports `WAITING_FOR_BOT` rather than placeholder numbers; pass `--demo` if
you want synthetic sample data, which is labelled as such.

### Backtesting
```sh
uv run grid_trading_bot run --config config/config_backtest.json --no-plot
```
Omit `trading_settings.historical_data_file` to fetch candles from the exchange instead of a local
CSV. If the exchange returns fewer candles than the configured period needs, a warning is logged
and the reported period reflects the shorter span actually covered.

### Available Command-Line Arguments

| Argument | Type | Required | Description |
|----------|------|----------|-------------|
| `--config` | `str` | ✅ Yes | Path(s) to configuration file(s). Repeat the flag for multiple configs |
| `--save_performance_results` | `str` | ❌ No | Path to save simulation results |
| `--no-plot` | `flag` | ❌ No | Disable end-of-simulation plots |
| `--profile` | `flag` | ❌ No | Enable profiling for performance analysis |
| `--web` | `flag` | ❌ No | Launch the real-time Web Dashboard (requires the `web` extra) |
| `--port` | `int` | ❌ No | Port for the Web Dashboard (default: `8000`) |
| `--demo` | `flag` | ❌ No | Serve clearly-labelled synthetic data on the dashboard when no bot is attached |

### Interactive CLI Commands (during live/paper trading)

| Command | Description |
|---------|-------------|
| `orders` | Show current open orders |
| `balance` | Display current balance |
| `stop` | Stop the bot gracefully |
| `restart` | Restart the bot with current config |
| `pause` | Pause/resume order placement |
| `quit` | Exit the bot |

---

## 📊 Docker Compose for Logs Management

A `docker-compose.yml` is included to set up centralized logging using Grafana, Loki, and Promtail.

### Steps to Set Up

1. **Ensure Docker and Docker Compose are installed.**

2. **Start the services:**
   ```sh
   docker-compose up -d
   ```

3. **Access Grafana:**
   Navigate to http://localhost:3000
   - Username: `admin`
   - Password: as defined in `.env`

4. **Import Dashboards:**
   Go to Dashboards → Import → use the provided JSON file at `grafana/dashboards/grid_trading_bot_dashboard.json`.

---

## 🤝 Contributing

Contributions are welcome! Feel free to fork the repository and submit a pull request.

### Reporting Issues

If you encounter issues or have feature requests, please create a new issue on the [GitHub Issues](https://github.com/jordantete/grid_trading_bot/issues) page.

---

## 💸 Donations

If you find this project helpful, consider buying me a coffee! Your support motivates continued improvement.

[![Buy Me A Coffee](https://www.buymeacoffee.com/assets/img/custom_images/orange_img.png)](https://www.buymeacoffee.com/pownedj)

---

## 📜 License

This project is licensed under the MIT License. See the [LICENSE](./LICENSE.txt) file for more details.

---

## 🚨 Disclaimer

This project is intended for educational purposes only. The authors and contributors are not responsible for any financial losses incurred while using this bot. Trading cryptocurrencies involves significant risk and can result in the loss of all invested capital. Please do your own research and consult with a licensed financial advisor before making any trading decisions. Use this software at your own risk.
