import asyncio
from collections import deque
import logging
import math

import pandas as pd

from grid_trading_bot.config.config_manager import ConfigManager
from grid_trading_bot.config.trading_mode import TradingMode
from grid_trading_bot.core.bot_management.event_bus import EventBus, Events
from grid_trading_bot.core.grid_management.grid_manager import GridManager
from grid_trading_bot.core.order_handling.balance_tracker import BalanceTracker
from grid_trading_bot.core.order_handling.order import OrderSide, OrderStatus
from grid_trading_bot.core.order_handling.order_manager import OrderManager
from grid_trading_bot.core.order_handling.order_simulator import OrderSimulator
from grid_trading_bot.core.risk_management.exposure_manager import ExposureManager
from grid_trading_bot.core.risk_management.trailing_stop_manager import TrailingStopManager
from grid_trading_bot.core.services.exchange_interface import ExchangeInterface
from grid_trading_bot.strategies.plotter import Plotter
from grid_trading_bot.strategies.trading_performance_analyzer import TradingPerformanceAnalyzer

from .trading_strategy_interface import TradingStrategyInterface


class GridTradingStrategy(TradingStrategyInterface):
    TICKER_REFRESH_INTERVAL = 3  # in seconds
    MAX_LIVE_METRICS = 86_400  # 24h at ~1 data point per 3 seconds

    def __init__(
        self,
        config_manager: ConfigManager,
        event_bus: EventBus,
        exchange_service: ExchangeInterface,
        grid_manager: GridManager,
        order_manager: OrderManager,
        balance_tracker: BalanceTracker,
        trading_performance_analyzer: TradingPerformanceAnalyzer,
        trading_mode: TradingMode,
        trading_pair: str,
        plotter: Plotter | None = None,
        order_simulator: OrderSimulator | None = None,
        trailing_stop_manager: TrailingStopManager | None = None,
        exposure_manager: ExposureManager | None = None,
    ):
        super().__init__(config_manager, balance_tracker)
        self.logger = logging.getLogger(self.__class__.__name__)
        self.event_bus = event_bus
        self.exchange_service = exchange_service
        self.grid_manager = grid_manager
        self.order_manager = order_manager
        self.order_simulator = order_simulator
        self.trading_performance_analyzer = trading_performance_analyzer
        self.trading_mode = trading_mode
        self.trading_pair = trading_pair
        self.plotter = plotter
        self.trailing_stop_manager = trailing_stop_manager
        self.exposure_manager = exposure_manager
        self.data: pd.DataFrame | None = None
        self.close_prices = None
        self.live_trading_metrics: deque = deque(maxlen=self.MAX_LIVE_METRICS)
        self._running = True

    async def _initialize_historical_data(self) -> pd.DataFrame | None:
        """
        Initializes historical market data (OHLCV).
        In LIVE or PAPER_TRADING mode returns None.
        Uses asyncio.to_thread to avoid blocking the event loop during I/O.
        """
        if self.trading_mode != TradingMode.BACKTEST:
            return None

        try:
            timeframe, start_date, end_date = self._extract_config()
            return await asyncio.to_thread(
                self.exchange_service.fetch_ohlcv, self.trading_pair, timeframe, start_date, end_date
            )
        except Exception as e:
            self.logger.error(f"Failed to initialize data for backtest trading mode: {e}")
            return None

    def _extract_config(self) -> tuple[str, str, str]:
        """
        Extracts configuration values for timeframe, start date, and end date.

        Returns:
            tuple: A tuple containing the timeframe, start date, and end date as strings.
        """
        timeframe = self.config_manager.get_timeframe()
        start_date = self.config_manager.get_start_date()
        end_date = self.config_manager.get_end_date()
        return timeframe, start_date, end_date

    def initialize_strategy(self):
        """
        Initializes the trading strategy by setting up the grid and levels.
        This method prepares the strategy to be ready for trading.
        """
        self.grid_manager.initialize_grids_and_levels()

    async def stop(self):
        """
        Stops the trading execution.

        This method halts all trading activities, closes active exchange
        connections, and updates the internal state to indicate the bot
        is no longer running.
        """
        self._running = False
        await self.exchange_service.close_connection()
        self.logger.info("Trading execution stopped.")

    async def restart(self):
        """
        Restarts the trading session. If the strategy is not running, starts it.
        """
        if not self._running:
            self.logger.info("Restarting trading session.")
            await self.run()

    async def run(self):
        """
        Starts the trading session based on the configured mode.

        For backtesting, this simulates the strategy using historical data.
        For live or paper trading, this interacts with the exchange to manage
        real-time trading.

        Raises:
            Exception: If any error occurs during the trading session.
        """
        self._running = True
        self.data = await self._initialize_historical_data()
        trigger_price = self.grid_manager.get_trigger_price()

        if self.trading_mode == TradingMode.BACKTEST:
            await self._run_backtest(trigger_price)
            self.logger.info("Ending backtest simulation")
            self._running = False
        else:
            await self._run_live_or_paper_trading(trigger_price)

    async def _run_live_or_paper_trading(self, trigger_price: float):
        """
        Executes live or paper trading sessions based on real-time ticker updates.

        The method listens for ticker updates, initializes grid orders when
        the trigger price is reached, and manages take-profit and stop-loss events.

        Args:
            trigger_price (float): The price at which grid orders are triggered.
        """
        self.logger.info(f"Starting {'live' if self.trading_mode == TradingMode.LIVE else 'paper'} trading")
        last_price: float | None = None
        grid_orders_initialized = False
        waiting_for_entry = self.config_manager.is_entry_enabled()
        entry_price_target: float | None = None

        async def on_ticker_update(current_price):
            nonlocal last_price, grid_orders_initialized, entry_price_target, waiting_for_entry
            try:
                if not self._running:
                    self.logger.info("Trading stopped; halting price updates.")
                    return

                account_value = self.balance_tracker.get_total_balance_value(current_price)
                self.live_trading_metrics.append((pd.Timestamp.now(), account_value, current_price))

                # Update trailing stop manager tracking
                if self.trailing_stop_manager:
                    self.trailing_stop_manager.update(current_price)

                # --- ENTRY LOGIC ---
                if waiting_for_entry:
                    mode = self.config_manager.get_entry_mode()
                    if entry_price_target is None:
                        if mode == "relative_limit":
                            offset_percent = self.config_manager.get_entry_price_offset_percent()
                            entry_price_target = current_price * (1 - offset_percent / 100)
                            self.logger.info(
                                f"Entry Mode: Relative Limit. Current: {current_price}, "
                                f"Offset: {offset_percent}%. Target: {entry_price_target:.2f}"
                            )
                        elif mode == "price_below":
                            entry_price_target = float(
                                self.config_manager.get_entry_settings().get("price", current_price)
                            )
                            self.logger.info(f"Entry Mode: Price Below. Target: {entry_price_target:.2f}")
                        elif mode == "rsi_oversold":
                            self.logger.info(f"Entry Mode: RSI Oversold. Current: {current_price}. Waiting for dip...")
                        else:
                            waiting_for_entry = False

                    if waiting_for_entry:
                        entry_condition_met = False
                        if mode in ("relative_limit", "price_below") and entry_price_target is not None:
                            if current_price <= entry_price_target:
                                entry_condition_met = True
                        elif mode == "rsi_oversold":
                            try:
                                exchange_service = getattr(
                                    self.order_manager.order_execution_strategy, "exchange_service", None
                                )
                                if exchange_service:
                                    ohlcv = await asyncio.to_thread(
                                        exchange_service.fetch_ohlcv, self.trading_pair, "1h", "", ""
                                    )
                                    if ohlcv is not None and len(ohlcv) >= 15:
                                        rsi = self.order_manager.indicator_calculator.calculate_rsi(ohlcv, period=14)
                                        rsi_thresh = self.config_manager.get_entry_settings().get("rsi_threshold", 40)
                                        if rsi is not None and rsi <= rsi_thresh:
                                            self.logger.info(f"RSI Oversold met (RSI={rsi:.1f} <= {rsi_thresh}).")
                                            entry_condition_met = True
                            except Exception as e:
                                self.logger.debug(f"Error checking RSI entry: {e}")

                        if entry_condition_met:
                            self.logger.info(f"Entry condition met at price {current_price}. Starting grid...")
                            waiting_for_entry = False
                        else:
                            return

                # --- END ENTRY LOGIC ---

                # Update GridManager with current price for monitoring purposes
                self.grid_manager.current_price = current_price
                try:
                    from grid_trading_bot.web.state_bridge import global_state_bridge

                    global_state_bridge.update_price(current_price)
                except Exception as e:  # dashboard is optional; never block trading on it
                    self.logger.debug(f"Could not push price to web dashboard: {e}")

                grid_orders_initialized = await self._initialize_grid_orders_once(
                    current_price,
                    trigger_price,
                    grid_orders_initialized,
                    last_price,
                )

                if not grid_orders_initialized:
                    last_price = current_price
                    return

                # Trend Filter Check
                await self._evaluate_trend_filter(current_price)

                if self.grid_manager.check_out_of_range(current_price):
                    if self.config_manager.is_dynamic_grid_enabled():
                        dynamic_mode = self.config_manager.get_dynamic_grid_mode()
                        if dynamic_mode == "trailing_up":
                            await self._handle_trailing_grid_shift(current_price)
                        else:
                            await self._handle_dynamic_grid_reset(current_price)
                        last_price = current_price
                        return
                    else:
                        self.logger.warning(
                            f"Price {current_price} is out of grid range, but dynamic grid is disabled."
                        )

                # Check for exposure-triggered early reset
                if (
                    self.exposure_manager
                    and self.exposure_manager.should_trigger_early_reset()
                    and self.config_manager.is_dynamic_grid_enabled()
                ):
                    self.logger.warning(f"Exposure limit triggered early grid reset at price {current_price}.")
                    await self._handle_dynamic_grid_reset(current_price)
                    last_price = current_price
                    return

                # Check exposure status for logging
                if self.exposure_manager:
                    crypto_value = self.balance_tracker.crypto_balance * current_price
                    self.exposure_manager.check_exposure(crypto_value, account_value)

                if await self._handle_take_profit_stop_loss(current_price):
                    return

                last_price = current_price

            except Exception as e:
                self.logger.error(f"Error during ticker update: {e}", exc_info=True)

        try:
            await self.exchange_service.listen_to_ticker_updates(
                self.trading_pair,
                on_ticker_update,
                self.TICKER_REFRESH_INTERVAL,
            )

        except Exception as e:
            self.logger.error(f"Error in live/paper trading loop: {e}", exc_info=True)

        finally:
            self.logger.info("Exiting live/paper trading loop.")

    async def _handle_dynamic_grid_reset(self, current_price: float) -> None:
        """
        Handles the logic for resetting the grid when the price moves out of range.
        1. Cancels all open orders.
        2. Resets grid levels based on current price.
        3. Resets trailing stop and exposure tracking.
        4. Initializes new grid orders.
        """
        self.logger.info(f"Price {current_price} triggered Dynamic Grid Reset.")

        # 1. Cancel all open orders
        try:
            await self.order_manager.cancel_all_orders()
            self.logger.info("All open orders cancelled for grid reset.")
        except Exception as e:
            self.logger.error(f"Failed to cancel orders during grid reset: {e}")

        # 2. Reset Grid Manager
        self.grid_manager.reset_grids(current_price)

        # 3. Reset risk management tracking
        if self.trailing_stop_manager:
            self.trailing_stop_manager.reset()
        if self.exposure_manager:
            self.exposure_manager.reset()

        # 4. Re-initialize orders
        try:
            await self._initialize_grid_orders(current_price)
            self.logger.info("New grid orders placed after reset.")
        except Exception as e:
            self.logger.error(f"Failed to place new orders after grid reset: {e}")

    async def _handle_trailing_grid_shift(self, current_price: float) -> None:
        """
        Handles True Trailing Grid by shifting the grid upwards:
        1. Calls grid_manager.trail_up(current_price) to get obsolete & new levels.
        2. Cancels open orders on obsolete levels (below new bottom range).
        3. Initializes orders on newly added levels in the expanded range.
        4. Keeps existing intermediate levels and positions intact!
        """
        self.logger.info(f"Price {current_price} triggered Trailing Grid Shift.")
        obsolete_levels, new_levels = self.grid_manager.trail_up(current_price)

        # 1. Cancel open orders on obsolete levels
        for level in obsolete_levels:
            for order in list(level.orders):
                if order.status == OrderStatus.OPEN:
                    try:
                        await self.order_manager.cancel_order(order.identifier)
                    except Exception as e:
                        self.logger.warning(
                            f"Failed to cancel order {order.identifier} on obsolete level {level.price}: {e}"
                        )

        # 2. Place new grid orders for newly added levels
        try:
            volatility_scalar = getattr(self.order_manager, "latest_volatility_scalar", 1.0)
            await self.order_manager._initialize_buy_orders(current_price, volatility_scalar)
            await self.order_manager._initialize_sell_orders(current_price, volatility_scalar)
            self.logger.info(f"Trailing Grid Shift Complete: {len(new_levels)} new levels processed.")
        except Exception as e:
            self.logger.error(f"Failed placing orders after trailing grid shift: {e}")

    async def _evaluate_trend_filter(self, current_price: float) -> None:
        """
        Evaluates market trend using EMA fast/slow and instructs ExposureManager
        to pause or resume orders accordingly.
        """
        if not self.config_manager.is_trend_filter_enabled() or not self.exposure_manager:
            return

        try:
            exchange_service = getattr(self.order_manager.order_execution_strategy, "exchange_service", None)
            if not exchange_service:
                return

            timeframe = self.config_manager.get_trend_filter_timeframe()
            ema_fast_p = self.config_manager.get_trend_filter_ema_fast()
            ema_slow_p = self.config_manager.get_trend_filter_ema_slow()

            ohlcv = await asyncio.to_thread(exchange_service.fetch_ohlcv, self.trading_pair, timeframe, "", "")
            if ohlcv is None or len(ohlcv) < ema_slow_p:
                return

            ema_fast = self.order_manager.indicator_calculator.calculate_ema(ohlcv, period=ema_fast_p)
            ema_slow = self.order_manager.indicator_calculator.calculate_ema(ohlcv, period=ema_slow_p)

            if ema_fast is None or ema_slow is None:
                return

            # Strong Downtrend: EMA fast < EMA slow and price < ema_fast
            if ema_fast < ema_slow and current_price < ema_fast:
                self.exposure_manager.pause_side(
                    OrderSide.BUY,
                    reason=(
                        f"Strong Downtrend detected: EMA{ema_fast_p}={ema_fast:.2f} < EMA{ema_slow_p}={ema_slow:.2f}"
                    ),
                )
            else:
                self.exposure_manager.resume_side(OrderSide.BUY, reason="Downtrend cleared")
        except Exception as e:
            self.logger.debug(f"Trend filter evaluation error: {e}")

    async def _run_backtest(self, trigger_price: float) -> None:
        """
        Executes the backtesting simulation based on historical OHLCV data.

        This method simulates trading using preloaded data, managing grid levels,
        executing orders, and updating account values over the timeframe.

        Args:
            trigger_price (float): The price at which grid orders are triggered.
        """
        if self.data is None:
            self.logger.error("No data available for backtesting.")
            return

        self.logger.info("Starting backtest simulation")
        self.data["account_value"] = math.nan
        self.close_prices = self.data["close"].values
        high_prices = self.data["high"].values
        low_prices = self.data["low"].values
        timestamps = self.data.index
        self.data.loc[timestamps[0], "account_value"] = self.balance_tracker.get_total_balance_value(
            price=self.close_prices[0],
        )
        grid_orders_initialized = False
        last_price = None

        for i, (current_price, high_price, low_price, timestamp) in enumerate(
            zip(self.close_prices, high_prices, low_prices, timestamps, strict=False),
        ):
            grid_orders_initialized = await self._initialize_grid_orders_once(
                current_price,
                trigger_price,
                grid_orders_initialized,
                last_price,
            )

            if not grid_orders_initialized:
                self.data.loc[timestamps[i], "account_value"] = self.balance_tracker.get_total_balance_value(
                    price=current_price,
                )
                last_price = current_price
                continue

            await self.order_simulator.simulate_order_fills(high_price, low_price, timestamp)

            # Update trailing stop tracking during backtest
            if self.trailing_stop_manager:
                self.trailing_stop_manager.update(current_price)

            if await self._handle_take_profit_stop_loss(current_price):
                break

            self.data.loc[timestamp, "account_value"] = self.balance_tracker.get_total_balance_value(current_price)
            last_price = current_price

    async def _initialize_grid_orders_once(
        self,
        current_price: float,
        trigger_price: float,
        grid_orders_initialized: bool,
        last_price: float | None = None,
    ) -> bool:
        """
        Performs the initial purchase and grid order setup when the trigger price is first crossed.

        Returns:
            bool: True if grid orders have been initialized, False otherwise.
        """
        if grid_orders_initialized:
            return True

        if last_price is None:
            self.logger.debug("No previous price recorded yet. Waiting for the next price update.")
            return False

        # Check if price is within the grid range for immediate start
        lower_bound = self.grid_manager.price_grids[0]
        upper_bound = self.grid_manager.price_grids[-1]

        is_price_in_range = lower_bound <= current_price <= upper_bound

        # If price is in range, we can start immediately without waiting for a cross
        if is_price_in_range:
            self.logger.info(
                f"Current price {current_price} is within grid range [{lower_bound}, {upper_bound}]. "
                "Initializing grid orders immediately.",
            )
            await self._initialize_grid_orders(current_price)
            return True

        # Dynamic grid auto-reset: if price is out of range at startup and dynamic grid
        # is enabled, auto-reset the grid to center on current price before initializing.
        # This prevents the deadlock where grid can never initialize because price is out
        # of range, and dynamic grid reset can never trigger because grid isn't initialized.
        if self.config_manager.is_dynamic_grid_enabled():
            self.logger.warning(
                f"Price {current_price} is outside grid range [{lower_bound}, {upper_bound}] at startup. "
                f"Dynamic grid is enabled — auto-resetting grid to center on current price.",
            )
            self.grid_manager.reset_grids(current_price)
            await self._initialize_grid_orders(current_price)
            return True

        # Fallback: check for trigger-price crossing (original logic)
        price_crossed_above = last_price < trigger_price <= current_price
        price_crossed_below = last_price > trigger_price >= current_price

        if price_crossed_above or price_crossed_below:
            self.logger.info(
                f"Trigger price {trigger_price} crossed. Initializing grid orders.",
            )
            await self._initialize_grid_orders(current_price)
            return True

        self.logger.debug(
            f"Current price {current_price} is outside grid range [{lower_bound}, {upper_bound}]. Waiting...",
        )
        return False

    async def _initialize_grid_orders(self, current_price: float) -> None:
        """
        Helper to perform initial purchase and place grid orders.
        """
        await self.order_manager.perform_initial_purchase(current_price)
        self.logger.info("Initial purchase done, will initialize grid orders")
        await self.order_manager.initialize_grid_orders(current_price)

    def generate_performance_report(self) -> tuple[dict, list]:
        """
        Generates a performance report for the trading session.

        It evaluates the strategy's performance by analyzing
        the account value, fees, and final price over the given timeframe.

        Returns:
            tuple: A dictionary summarizing performance metrics and a list of formatted order details.
        """
        if self.trading_mode == TradingMode.BACKTEST:
            initial_price = self.close_prices[0]
            final_price = self.close_prices[-1]
            return self.trading_performance_analyzer.generate_performance_summary(
                self.data,
                initial_price,
                self.balance_tracker.get_adjusted_fiat_balance(),
                self.balance_tracker.get_adjusted_crypto_balance(),
                final_price,
                self.balance_tracker.total_fees,
            )
        else:
            if not self.live_trading_metrics:
                self.logger.warning("No account value data available for live/paper trading mode.")
                return {}, []

            live_data = pd.DataFrame(self.live_trading_metrics, columns=["timestamp", "account_value", "price"])
            live_data.set_index("timestamp", inplace=True)
            initial_price = live_data.iloc[0]["price"]
            final_price = live_data.iloc[-1]["price"]

            return self.trading_performance_analyzer.generate_performance_summary(
                live_data,
                initial_price,
                self.balance_tracker.get_adjusted_fiat_balance(),
                self.balance_tracker.get_adjusted_crypto_balance(),
                final_price,
                self.balance_tracker.total_fees,
            )

    def plot_results(self) -> None:
        """
        Plots the backtest results using the provided plotter.

        This method generates and displays visualizations of the trading
        strategy's performance during backtesting. If the bot is running
        in live or paper trading mode, plotting is not available.
        """
        if self.trading_mode == TradingMode.BACKTEST:
            self.plotter.plot_results(self.data)
        else:
            self.logger.info("Plotting is not available for live/paper trading mode.")

    async def _handle_take_profit_stop_loss(self, current_price: float) -> bool:
        """
        Handles take-profit or stop-loss events based on the current price.
        Publishes a STOP_BOT event if either condition is triggered.
        """
        tp_or_sl_triggered = await self._evaluate_tp_or_sl(current_price)
        if tp_or_sl_triggered:
            self.logger.info("Take-profit or stop-loss triggered, ending trading session.")
            await self.event_bus.publish(Events.STOP_BOT, "TP or SL hit.")
            return True
        return False

    async def _evaluate_tp_or_sl(self, current_price: float) -> bool:
        """
        Evaluates whether take-profit or stop-loss conditions are met.
        Returns True if any condition is triggered.
        """
        if self.balance_tracker.crypto_balance == 0:
            self.logger.debug("No crypto balance available; skipping TP/SL checks.")
            return False

        return await self._handle_take_profit(current_price) or await self._handle_stop_loss(current_price)

    async def _handle_take_profit(self, current_price: float) -> bool:
        """
        Handles take-profit logic and executes a TP order if conditions are met.
        Delegates to TrailingStopManager when available, falls back to config-based check.
        Returns True if take-profit is triggered.
        """
        if self.trailing_stop_manager:
            if self.trailing_stop_manager.check_take_profit(current_price):
                eff_tp = self.trailing_stop_manager.get_effective_take_profit()
                self.logger.info(
                    f"Take-profit triggered at {current_price} (effective TP={eff_tp}). Executing TP order..."
                )
                await self.order_manager.execute_take_profit_or_stop_loss_order(
                    current_price=current_price,
                    take_profit_order=True,
                )
                return True
            return False

        # Fallback: original fixed-threshold logic
        if (
            self.config_manager.is_take_profit_enabled()
            and current_price >= self.config_manager.get_take_profit_threshold()
        ):
            self.logger.info(f"Take-profit triggered at {current_price}. Executing TP order...")
            await self.order_manager.execute_take_profit_or_stop_loss_order(
                current_price=current_price,
                take_profit_order=True,
            )
            return True
        return False

    async def _handle_stop_loss(self, current_price: float) -> bool:
        """
        Handles stop-loss logic and executes an SL order if conditions are met.
        Delegates to TrailingStopManager when available, falls back to config-based check.
        Returns True if stop-loss is triggered.
        """
        if self.trailing_stop_manager:
            if self.trailing_stop_manager.check_stop_loss(current_price):
                eff_sl = self.trailing_stop_manager.get_effective_stop_loss()
                self.logger.info(
                    f"Stop-loss triggered at {current_price} (effective SL={eff_sl}). Executing SL order..."
                )
                await self.order_manager.execute_take_profit_or_stop_loss_order(
                    current_price=current_price,
                    stop_loss_order=True,
                )
                return True
            return False

        # Fallback: original fixed-threshold logic
        if (
            self.config_manager.is_stop_loss_enabled()
            and current_price <= self.config_manager.get_stop_loss_threshold()
        ):
            self.logger.info(f"Stop-loss triggered at {current_price}. Executing SL order...")
            await self.order_manager.execute_take_profit_or_stop_loss_order(
                current_price=current_price,
                stop_loss_order=True,
            )
            return True
        return False

    def get_formatted_orders(self):
        """
        Retrieves a formatted summary of all orders.

        Returns:
            list: A list of formatted orders.
        """
        return self.trading_performance_analyzer.get_formatted_orders()
