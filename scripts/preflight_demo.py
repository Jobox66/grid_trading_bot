"""
Read-only preflight check before running the bot against an MT5 (Exness) account.

Verifies everything the bot needs at startup — credentials, connection, account type,
symbol availability, volume constraints, and the sizing the current config would produce —
WITHOUT placing, modifying, or cancelling a single order.

Usage:
    uv run python scripts/preflight_demo.py --config config/config_exness_demo.json
"""

import argparse
from pathlib import Path
import sys

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

try:
    import MetaTrader5 as mt5
except ImportError:
    print("FAIL  MetaTrader5 package not installed. Run: uv sync --all-extras --dev")
    sys.exit(1)

from grid_trading_bot.config.config_manager import ConfigManager
from grid_trading_bot.config.config_validator import ConfigValidator

OK = "OK   "
WARN = "WARN "
FAIL = "FAIL "

failures = 0
warnings = 0


def report(status: str, message: str) -> None:
    global failures, warnings
    if status == FAIL:
        failures += 1
    elif status == WARN:
        warnings += 1
    print(f"{status} {message}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="config/config_exness_demo.json")
    args = parser.parse_args()

    load_dotenv()
    print(f"\n=== Preflight: {args.config} ===\n")

    # 1. Config loads and validates
    try:
        import logging

        logging.disable(logging.INFO)
        cm = ConfigManager(args.config, ConfigValidator())
        report(OK, "Config loads and passes validation")
    except Exception as e:
        report(FAIL, f"Config invalid: {e}")
        return 1

    if cm.get_exchange_name() != "exness":
        report(FAIL, f"exchange.name is '{cm.get_exchange_name()}', expected 'exness'")
        return 1

    # 2. Credentials present
    creds = cm.get_exness_credentials()
    if not creds["login"] or not creds["password"] or not creds["server"]:
        report(FAIL, "EXNESS_LOGIN / EXNESS_PASSWORD / EXNESS_SERVER missing. Copy .env.example to .env")
        return 1
    report(OK, f"Credentials present (login={creds['login']}, server={creds['server']})")

    # 3. Terminal connection
    if not mt5.initialize(login=creds["login"], password=creds["password"], server=creds["server"]):
        report(FAIL, f"MT5 initialize failed: {mt5.last_error()}. Is the MT5 terminal installed and running?")
        return 1
    report(OK, "Connected to MT5 terminal")

    try:
        # 4. Account — the critical demo check
        acc = mt5.account_info()
        if acc is None:
            report(FAIL, f"Could not read account info: {mt5.last_error()}")
            return 1

        is_demo = acc.trade_mode == mt5.ACCOUNT_TRADE_MODE_DEMO
        mode_name = {
            mt5.ACCOUNT_TRADE_MODE_DEMO: "DEMO",
            mt5.ACCOUNT_TRADE_MODE_CONTEST: "CONTEST",
            mt5.ACCOUNT_TRADE_MODE_REAL: "REAL",
        }.get(acc.trade_mode, f"UNKNOWN({acc.trade_mode})")

        if is_demo:
            report(OK, f"Account type: {mode_name}  <-- no real money at risk")
        else:
            report(FAIL, f"Account type: {mode_name}  <-- THIS IS A REAL-MONEY ACCOUNT. Stop and switch to demo.")

        report(
            OK,
            f"Balance {acc.balance:.2f} {acc.currency} | Equity {acc.equity:.2f} | Free margin {acc.margin_free:.2f}",
        )
        report(OK, f"Leverage 1:{acc.leverage} | Trading allowed: {acc.trade_allowed}")
        if not acc.trade_allowed:
            report(FAIL, "Trading is disabled on this account/terminal (check 'Algo Trading' is enabled in MT5)")

        # 5. Symbol
        symbol = cm.get_trading_pair().replace("/", "")
        info = mt5.symbol_info(symbol)
        if info is None:
            report(FAIL, f"Symbol '{symbol}' not found. Exness often suffixes symbols (BTCUSDm, XAUUSDm).")
            candidates = [s.name for s in (mt5.symbols_get() or []) if symbol[:3] in s.name][:15]
            if candidates:
                print(f"       Similar symbols available: {', '.join(candidates)}")
            return 1

        if not info.visible:
            report(WARN, f"Symbol '{symbol}' is not in Market Watch. Add it there, or ticks may be unavailable.")
        else:
            report(OK, f"Symbol '{symbol}' available and visible")

        tick = mt5.symbol_info_tick(symbol)
        if tick is None or (tick.bid == 0 and tick.ask == 0):
            report(FAIL, f"No live tick for '{symbol}'. Market may be closed.")
            price = 0.0
        else:
            price = tick.last or (tick.bid + tick.ask) / 2
            report(
                OK,
                f"Live price {price:.2f} (bid {tick.bid:.2f} / ask {tick.ask:.2f}, spread {tick.ask - tick.bid:.2f})",
            )

        report(
            OK,
            f"Volume constraints: min={info.volume_min} max={info.volume_max} "
            f"step={info.volume_step} contract_size={info.trade_contract_size}",
        )

        # 6. Would the configured sizing actually produce a valid order?
        if price > 0:
            num_grids = cm.get_num_grids()
            balance = acc.balance
            raw_size = balance / num_grids / price
            steps = int(raw_size / info.volume_step)
            snapped = round(steps * info.volume_step, 8)

            print(
                f"\n       Sizing preview: balance {balance:.2f} / {num_grids} grids / price {price:.2f}"
                f" = {raw_size:.6f} -> snapped {snapped}"
            )
            if snapped < info.volume_min:
                report(
                    FAIL,
                    f"Order size {snapped} is below the broker minimum {info.volume_min}. "
                    f"Reduce num_grids, or use an account with a larger balance.",
                )
            else:
                notional = snapped * info.trade_contract_size * price
                report(
                    OK, f"Order size {snapped} lots is valid (~{notional:.2f} {acc.currency} notional per grid level)"
                )
                total = notional * num_grids
                if total > acc.margin_free * acc.leverage:
                    report(WARN, f"Total notional across all grids ~{total:.2f} may exceed available margin.")

        # 7. Grid range vs live price
        if price > 0:
            top, bottom = cm.get_top_range(), cm.get_bottom_range()
            if bottom <= price <= top:
                report(OK, f"Live price {price:.2f} is inside the configured grid range [{bottom}, {top}]")
            elif cm.is_dynamic_grid_enabled():
                report(
                    WARN,
                    f"Live price {price:.2f} is OUTSIDE range [{bottom}, {top}], but dynamic_grid is on "
                    f"so the grid will auto-recenter at startup.",
                )
            else:
                report(
                    FAIL,
                    f"Live price {price:.2f} is outside [{bottom}, {top}] and dynamic_grid is off — bot will idle.",
                )

        # 8. Risk settings actually armed
        if cm.is_stop_loss_enabled():
            sl_type = cm.get_stop_loss_type()
            trail = cm.get_stop_loss_trail_percent() or cm.get_stop_loss_trail_distance()
            if sl_type == "trailing" and not trail:
                report(FAIL, "Stop-loss is enabled in trailing mode but has no distance/percent — it can never fire.")
            else:
                report(OK, f"Stop-loss armed (type={sl_type}, trail={trail}, threshold={cm.get_stop_loss_threshold()})")
        else:
            report(WARN, "Stop-loss is DISABLED. Acceptable on demo; do not carry this to a real account.")

        # 9. Pre-existing state the bot will inherit
        positions = mt5.positions_get(symbol=symbol) or []
        orders = mt5.orders_get(symbol=symbol) or []
        if positions or orders:
            report(
                WARN,
                f"Account already has {len(positions)} open position(s) and {len(orders)} pending order(s) on {symbol}. "
                f"The bot adopts positions into its balance but does NOT yet attach them to grid levels.",
            )
        else:
            report(OK, f"No pre-existing positions or orders on {symbol} — clean start")

    finally:
        mt5.shutdown()

    print(f"\n=== {failures} failure(s), {warnings} warning(s) ===")
    if failures:
        print("Resolve the failures above before starting the bot.\n")
        return 1
    print("Preflight passed. Safe to start the bot.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
