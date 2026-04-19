from __future__ import annotations
import logging
from typing import TYPE_CHECKING

import pandas as pd
from grid_trading_bot.core.indicators.indicator_calculator import IndicatorCalculator
from grid_trading_bot.core.bot_management.event_bus import Events, EventBus
from grid_trading_bot.core.services.exceptions import OrderExecutionFailedError
from grid_trading_bot.core.order_handling.order import OrderSide
from grid_trading_bot.core.bot_management.notification.notification_content import NotificationType
from grid_trading_bot.config.trading_mode import TradingMode

if TYPE_CHECKING:
    from grid_trading_bot.core.grid_management.grid_manager import GridManager
    from grid_trading_bot.core.validation.order_validator import OrderValidator
    from grid_trading_bot.core.order_handling.balance_tracker import BalanceTracker
    from grid_trading_bot.core.order_handling.order_book import OrderBook
    from grid_trading_bot.core.bot_management.event_bus import EventBus
    from grid_trading_bot.core.order_handling.execution_strategy.order_execution_strategy_interface import (
        OrderExecutionStrategyInterface,
    )
    from grid_trading_bot.core.bot_management.notification.notification_handler import NotificationHandler
    from grid_trading_bot.core.order_handling.order_simulator import OrderSimulator
    from grid_trading_bot.config.trading_mode import TradingMode
    from grid_trading_bot.core.domain.strategy_type import StrategyType
    from grid_trading_bot.config.config_manager import ConfigManager
    from grid_trading_bot.core.risk_management.exposure_manager import ExposureManager
    from grid_trading_bot.core.order_handling.order import Order

class OrderManager:
    def __init__(
        self,
        grid_manager: "GridManager",
        order_validator: "OrderValidator",
        balance_tracker: "BalanceTracker",
        order_book: "OrderBook",
        event_bus: "EventBus",
        order_execution_strategy: "OrderExecutionStrategyInterface",
        notification_handler: "NotificationHandler",
        order_simulator: "OrderSimulator",
        trading_mode: "TradingMode",
        trading_pair: str,
        strategy_type: "StrategyType",
        config_manager: "ConfigManager",
        exposure_manager: "ExposureManager | None" = None,
    ):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.config_manager = config_manager
        self.grid_manager = grid_manager
        self.order_validator = order_validator
        self.balance_tracker = balance_tracker
        self.order_book = order_book
        self.event_bus = event_bus
        self.order_execution_strategy = order_execution_strategy
        self.notification_handler = notification_handler
        self.order_simulator = order_simulator
        self.trading_mode: TradingMode = trading_mode
        self.trading_pair = trading_pair
        self.strategy_type: StrategyType = strategy_type
        self.exposure_manager = exposure_manager
        self.event_bus.subscribe(Events.ORDER_FILLED, self._on_order_filled)
        self.event_bus.subscribe(Events.ORDER_CANCELLED, self._on_order_cancelled)
        
        self.indicator_calculator = IndicatorCalculator()
        self.latest_volatility_scalar: float = 1.0

    async def initialize_grid_orders(
        self,
        current_price: float,
    ):
        """
        Places initial buy and sell orders for grid levels around the current price.
        """
        # Calculate volatility scalar once for the batch
        volatility_scalar = await self._calculate_volatility_scalar(current_price)
        
        await self._initialize_buy_orders(current_price, volatility_scalar)
        await self._initialize_sell_orders(current_price, volatility_scalar)

    async def _calculate_volatility_scalar(self, current_price: float) -> float:
        """Calculate the volatility scalar based on recent market data."""
        try:
            # Check if dynamic volatility is enabled in config
            pos_sizing_config = self.config_manager.config.get("grid_strategy", {}).get("position_sizing", {})
            if pos_sizing_config.get("type") != "dynamic_volatility":
                return 1.0

            vol_settings = pos_sizing_config.get("volatility_settings", {})
            period = vol_settings.get("period", 14)
            timeframe = vol_settings.get("timeframe", "1h")
            ref_atr = vol_settings.get("reference_value", 500)

            # We need to fetch OHLCV data
            # Assuming order_execution_strategy has access to exchange_service
            # If strictly decoupling, we should inject exchange_service or data_provider into OrderManager
            # For now, let's try to access it via strategy or a known service if available
            exchange_service = getattr(self.order_execution_strategy, "exchange_service", None)
            
            if not exchange_service:
                self.logger.warning("Exchange service not available for fetching OHLCV. Using default scalar 1.0.")
                return 1.0

            # Calculate start date for fetching (enough for ATR period)
            # Simple heuristic: period * 2 candles back
            # Since fetch_ohlcv api uses string dates, we might need a utility or just fetch 'recent' if supported
            # checking LiveExchangeService.fetch_ohlcv signature: (pair, timeframe, start_date, end_date)
            
            # For simplicity in this implementation step, let's assume we can fetch enough recent data
            # Or better, let's use a simpler approach if date calculation is complex: fetch fixed number of candles if possible
            # Standard CCXT/ExchangeService usually fetches recent candles if start_date is not strictly required or if we pass None
            # Let's check LiveExchangeService.fetch_ohlcv implementation... it requires start_date.
            
            from datetime import datetime, timedelta, timezone
            
            # Map timeframe to minutes
            tf_map = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "4h": 240, "1d": 1440}
            minutes = tf_map.get(timeframe, 60)
            
            # detailed lookback
            lookback_candles = period + 20 # buffer
            lookback_delta = timedelta(minutes=minutes * lookback_candles)
            
            end_date_dt = datetime.now(timezone.utc)
            start_date_dt = end_date_dt - lookback_delta
            
            start_date_str = start_date_dt.isoformat()
            end_date_str = end_date_dt.isoformat()
            
            ohlcv_data = await exchange_service.fetch_ohlcv(
                pair=self.trading_pair,
                timeframe=timeframe,
                start_date=start_date_str,
                end_date=end_date_str
            )

            if not ohlcv_data:
                self.logger.warning("No OHLCV data fetched. Using default scalar 1.0.")
                return 1.0
                
            # Convert to DataFrame
            df = pd.DataFrame(ohlcv_data, columns=['timestamp', 'open', 'high', 'low', 'close', 'volume'])
            
            current_atr = self.indicator_calculator.calculate_atr(df, period=period)
            
            if current_atr is None or current_atr <= 0:
                self.logger.warning("Could not calculate ATR. Using default scalar 1.0.")
                return 1.0
                
            scalar = ref_atr / current_atr
            self.logger.info(f"Dynamic Sizing: Ref ATR={ref_atr}, Current ATR={current_atr:.2f} -> Scalar={scalar:.2f}")
            self.latest_volatility_scalar = scalar
            return scalar

        except Exception as e:
            self.logger.error(f"Error calculating volatility scalar: {e}. Using default 1.0.")
            self.latest_volatility_scalar = 1.0
            return 1.0

    async def _initialize_buy_orders(self, current_price: float, volatility_scalar: float = 1.0) -> None:
        for price in self.grid_manager.sorted_buy_grids:
            if price >= current_price:
                self.logger.info(f"Skipping grid level at price: {price} for BUY order: Above current price.")
                continue

            grid_level = self.grid_manager.grid_levels[price]
            total_balance_value = self.balance_tracker.get_total_balance_value(current_price)
            order_quantity = self.grid_manager.get_order_size_for_grid_level(
                total_balance_value, current_price, grid_level_price=price, volatility_scalar=volatility_scalar
            )

            if self.grid_manager.can_place_order(grid_level, OrderSide.BUY):
                try:
                    adjusted_buy_order_quantity = self.order_validator.adjust_and_validate_buy_quantity(
                        balance=self.balance_tracker.balance,
                        order_quantity=order_quantity,
                        price=price,
                    )

                    self.logger.info(
                        f"Placing initial buy limit order at grid level {price} for "
                        f"{adjusted_buy_order_quantity} {self.trading_pair} (Scalar: {volatility_scalar:.2f}).",
                    )
                    # Calculate Stop Loss if enabled
                    stop_loss_price = None
                    sl_config = self.config_manager.config.get("risk_management", {}).get("stop_loss_per_order", {})
                    self.logger.info(f"DEBUG: sl_config: {sl_config}")
                    if sl_config.get("enabled", False):
                        sl_value = sl_config.get("value", 0.0)
                        stop_loss_price = grid_level.price - sl_value
                        self.logger.info(f"Calculated SL for Buy Limit at {grid_level.price}: {stop_loss_price}")

                    order = await self.order_execution_strategy.execute_limit_order(
                        OrderSide.BUY,
                        self.trading_pair,
                        adjusted_buy_order_quantity,
                        price,
                        stop_loss=stop_loss_price
                    )

                    if order is None:
                        raise OrderExecutionFailedError(
                            f"Buy order at {price} returned None",
                        )

                    await self.balance_tracker.reserve_funds_for_buy(adjusted_buy_order_quantity * price)
                    self.grid_manager.mark_order_pending(grid_level, order)
                    self.order_book.add_order(order, grid_level)

                except (OrderExecutionFailedError, Exception) as e:
                    await self._handle_order_init_error("buy", price, e)

    async def _initialize_sell_orders(self, current_price: float, volatility_scalar: float = 1.0) -> None:
        for price in self.grid_manager.sorted_sell_grids:
            if price <= current_price:
                self.logger.info(
                    f"Skipping grid level at price: {price} for SELL order: Below or equal to current price.",
                )
                continue

            grid_level = self.grid_manager.grid_levels[price]
            total_balance_value = self.balance_tracker.get_total_balance_value(current_price)
            order_quantity = self.grid_manager.get_order_size_for_grid_level(
                total_balance_value, current_price, grid_level_price=price, volatility_scalar=volatility_scalar
            )

            if self.grid_manager.can_place_order(grid_level, OrderSide.SELL):
                try:
                    adjusted_sell_order_quantity = self.order_validator.adjust_and_validate_sell_quantity(
                        crypto_balance=self.balance_tracker.crypto_balance,
                        order_quantity=order_quantity,
                    )

                    self.logger.info(
                        f"Placing initial sell limit order at grid level {price} for "
                        f"{adjusted_sell_order_quantity} {self.trading_pair} (Scalar: {volatility_scalar:.2f}).",
                    )
                    # Calculate Stop Loss if enabled
                    stop_loss_price = None
                    sl_config = self.config_manager.config.get("risk_management", {}).get("stop_loss_per_order", {})
                    if sl_config.get("enabled", False):
                        sl_value = sl_config.get("value", 0.0)
                        stop_loss_price = grid_level.price + sl_value
                        self.logger.info(f"Calculated SL for Sell Limit at {grid_level.price}: {stop_loss_price}")

                    order = await self.order_execution_strategy.execute_limit_order(
                        OrderSide.SELL,
                        self.trading_pair,
                        adjusted_sell_order_quantity,
                        price,
                        stop_loss=stop_loss_price
                    )

                    if order is None:
                        raise OrderExecutionFailedError(
                            f"Sell order at {price} returned None",
                        )

                    await self.balance_tracker.reserve_funds_for_sell(adjusted_sell_order_quantity)
                    self.grid_manager.mark_order_pending(grid_level, order)
                    self.order_book.add_order(order, grid_level)

                except (OrderExecutionFailedError, Exception) as e:
                    await self._handle_order_init_error("sell", price, e)

    async def _handle_order_init_error(self, side: str, price: float, error: Exception) -> None:
        if isinstance(error, OrderExecutionFailedError):
            self.logger.error(f"Failed to initialize {side} order at grid level {price} - {error!s}", exc_info=True)
            await self.notification_handler.async_send_notification(
                NotificationType.ORDER_FAILED,
                error_details=f"Error while placing initial {side} order. {error}",
            )
        else:
            self.logger.error(
                f"Unexpected error during {side} order initialization at grid level {price}: {error}",
                exc_info=True,
            )
            await self.notification_handler.async_send_notification(
                NotificationType.ERROR_OCCURRED,
                error_details=f"Error while placing initial {side} order: {error!s}",
            )

    async def _on_order_cancelled(
        self,
        order: Order,
    ) -> None:
        """
        Handles cancelled orders.

        Args:
            order: The cancelled Order instance.
        """
        self.logger.warning(f"Order cancelled at grid level — re-placement not yet implemented: {order}")
        await self.notification_handler.async_send_notification(
            NotificationType.ORDER_CANCELLED,
            order_details=str(order),
        )

    async def _on_order_filled(
        self,
        order: Order,
    ) -> None:
        """
        Handles filled orders and places paired orders as needed.

        Args:
            order: The filled Order instance.
        """
        try:
            grid_level = self.order_book.get_grid_level_for_order(order)

            if not grid_level:
                self.logger.error(
                    f"Could not handle Order completion - No grid level found for the given filled order {order}",
                )
                return

            await self._handle_order_completion(order, grid_level)

        except OrderExecutionFailedError as e:
            self.logger.error(f"Failed while handling filled order - {e!s}", exc_info=True)
            await self.notification_handler.async_send_notification(
                NotificationType.ORDER_FAILED,
                error_details=f"Failed handling filled order. {e}",
            )

        except Exception as e:
            self.logger.error(f"Error while handling filled order {order.identifier}: {e}", exc_info=True)
            await self.notification_handler.async_send_notification(
                NotificationType.ORDER_FAILED,
                error_details=f"Failed handling filled order. {e}",
            )

    async def _handle_order_completion(
        self,
        order: Order,
        grid_level: GridLevel,
    ) -> None:
        """
        Handles the completion of an order (buy or sell).

        Args:
            order: The filled Order instance.
            grid_level: The grid level associated with the filled order.
        """
        if order.side == OrderSide.BUY:
            await self._handle_buy_order_completion(order, grid_level)

        elif order.side == OrderSide.SELL:
            await self._handle_sell_order_completion(order, grid_level)

    async def _handle_buy_order_completion(
        self,
        order: Order,
        grid_level: GridLevel,
    ) -> None:
        """
        Handles the completion of a buy order.

        Args:
            order: The completed Buy Order instance.
            grid_level: The grid level associated with the completed buy order.
        """
        self.logger.info(f"Buy order completed at grid level {grid_level}.")
        self.grid_manager.complete_order(grid_level, OrderSide.BUY)

        # Notify exposure manager
        if self.exposure_manager:
            self.exposure_manager.on_order_filled(OrderSide.BUY)

        paired_sell_level = self.grid_manager.get_paired_sell_level(grid_level)

        if paired_sell_level and self.grid_manager.can_place_order(paired_sell_level, OrderSide.SELL):
            # Check exposure before placing paired order
            if self.exposure_manager and self.exposure_manager.should_pause_side(OrderSide.SELL):
                self.logger.warning(
                    f"Exposure limit reached — skipping paired SELL order at {paired_sell_level.price}."
                )
                return
            await self._place_order(OrderSide.SELL, grid_level, paired_sell_level, order.filled)
        else:
            self.logger.warning(
                f"No valid sell grid level found for buy grid level {grid_level}. Skipping sell order placement.",
            )

    async def _handle_sell_order_completion(
        self,
        order: Order,
        grid_level: GridLevel,
    ) -> None:
        """
        Handles the completion of a sell order.

        Args:
            order: The completed Sell Order instance.
            grid_level: The grid level associated with the completed sell order.
        """
        self.logger.info(f"Sell order completed at grid level {grid_level}.")
        self.grid_manager.complete_order(grid_level, OrderSide.SELL)

        # Notify exposure manager
        if self.exposure_manager:
            self.exposure_manager.on_order_filled(OrderSide.SELL)

        paired_buy_level = self._get_or_create_paired_buy_level(grid_level)

        if paired_buy_level:
            # Check exposure before placing paired order
            if self.exposure_manager and self.exposure_manager.should_pause_side(OrderSide.BUY):
                self.logger.warning(
                    f"Exposure limit reached — skipping paired BUY order at {paired_buy_level.price}."
                )
                return
            await self._place_order(OrderSide.BUY, grid_level, paired_buy_level, order.filled)
        else:
            self.logger.error(f"Failed to find or create a paired buy grid level for grid level {grid_level}.")

    def _get_or_create_paired_buy_level(self, sell_grid_level: GridLevel) -> GridLevel | None:
        """
        Retrieves or creates a paired buy grid level for the given sell grid level.

        Args:
            sell_grid_level: The sell grid level to find a paired buy level for.

        Returns:
            The paired buy grid level, or None if a valid level cannot be found.
        """
        paired_buy_level = sell_grid_level.paired_buy_level

        if paired_buy_level and self.grid_manager.can_place_order(paired_buy_level, OrderSide.BUY):
            self.logger.info(f"Found valid paired buy level {paired_buy_level} for sell level {sell_grid_level}.")
            return paired_buy_level

        fallback_buy_level = self.grid_manager.get_grid_level_below(sell_grid_level)

        if fallback_buy_level:
            self.logger.info(f"Paired fallback buy level {fallback_buy_level} with sell level {sell_grid_level}.")
            return fallback_buy_level

        self.logger.warning(f"No valid fallback buy level found below sell level {sell_grid_level}.")
        return None

    async def _place_order(
        self,
        order_side: OrderSide,
        source_grid_level: GridLevel,
        target_grid_level: GridLevel,
        quantity: float,
    ) -> None:
        """
        Places an order at the specified target grid level and pairs it with the source level.

        Args:
            order_side: The side of the order (BUY or SELL).
            source_grid_level: The grid level that triggered this order.
            target_grid_level: The grid level to place the order on.
            quantity: The quantity of the order.
        """
        if order_side == OrderSide.BUY:
            adjusted_quantity = self.order_validator.adjust_and_validate_buy_quantity(
                self.balance_tracker.balance,
                quantity,
                target_grid_level.price,
            )
        else:
            adjusted_quantity = self.order_validator.adjust_and_validate_sell_quantity(
                self.balance_tracker.crypto_balance,
                quantity,
            )

        order = await self.order_execution_strategy.execute_limit_order(
            order_side,
            self.trading_pair,
            adjusted_quantity,
            target_grid_level.price,
        )

        if order:
            pairing_type = "buy" if order_side == OrderSide.BUY else "sell"
            self.grid_manager.pair_grid_levels(source_grid_level, target_grid_level, pairing_type=pairing_type)
            if order_side == OrderSide.BUY:
                await self.balance_tracker.reserve_funds_for_buy(order.amount * target_grid_level.price)
            else:
                await self.balance_tracker.reserve_funds_for_sell(order.amount)
            self.grid_manager.mark_order_pending(target_grid_level, order)
            self.order_book.add_order(order, target_grid_level)
            await self.notification_handler.async_send_notification(
                NotificationType.ORDER_PLACED,
                order_details=str(order),
            )
        else:
            self.logger.error(
                f"Failed to place {order_side.value} order at grid level {target_grid_level}",
            )

    async def cancel_all_orders(self) -> None:
        """
        Cancels all open orders tracked by the order book.
        """
        open_orders = self.order_book.get_open_orders()
        self.logger.info(f"Cancelling {len(open_orders)} open orders...")

        for order_id, order in open_orders.items():
            try:
                # We need to use order_execution_strategy or exchange_service to cancel.
                # Currently OrderExecutionStrategy might not expose cancel, checking...
                # If not, we might need to access exchange_service directly or add method to execution strategy.
                
                # Assuming exchange_service is available via order_execution_strategy (it usually is)
                # But OrderManager receives `order_execution_strategy` which is an interface.
                # Let's check if we can add `cancel_order` to `OrderExecutionStrategyInterface` and implement it.
                
                # For now, let's assume we can cast or access it. 
                # Actually, `OrderExecutionStrategy` doesn't have cancel. 
                # `LiveExchangeService` has `cancel_order`.
                
                # We should probably expose `cancel_order` in `OrderExecutionStrategyInterface`
                # But to avoid touching too many files, we can try to access `exchange_service` if possible 
                # or use `order_execution_strategy.exchange_service.cancel_order` if it exists.
                
                # A better way for immediate fix:
                # `OrderManager` doesn't seem to hold reference to `exchange_service` directly, 
                # but `order_execution_strategy` does.
                
                if hasattr(self.order_execution_strategy, "exchange_service"):
                    await self.order_execution_strategy.exchange_service.cancel_order(order.id, self.trading_pair)
                else:
                    self.logger.error("OrderExecutionStrategy does not expose exchange_service for cancellation.")

                self.order_book.remove_order(order_id)
                self.logger.info(f"Cancelled order {order_id}")
                
            except Exception as e:
                self.logger.error(f"Failed to cancel order {order_id}: {e}")

    async def perform_initial_purchase(
        self,
        current_price: float,
    ) -> None:
        """
        Handles the initial crypto purchase for grid trading strategy if required.

        Args:
            current_price: The current price of the trading pair.
        """
        initial_quantity = self.grid_manager.get_initial_order_quantity(
            current_fiat_balance=self.balance_tracker.balance,
            current_crypto_balance=self.balance_tracker.crypto_balance,
            current_price=current_price,
        )

        if initial_quantity <= 0:
            self.logger.warning("Initial purchase quantity is zero or negative. Skipping initial purchase.")
            return

        self.logger.info(f"Performing initial crypto purchase: {initial_quantity} at price {current_price}.")

        try:
            buy_order = await self.order_execution_strategy.execute_market_order(
                OrderSide.BUY,
                self.trading_pair,
                initial_quantity,
                current_price,
            )
            self.logger.info(f"Initial crypto purchase completed. Order details: {buy_order}")
            self.order_book.add_order(buy_order)
            await self.notification_handler.async_send_notification(
                NotificationType.ORDER_PLACED,
                order_details=f"Initial purchase done: {buy_order!s}",
            )


            if self.trading_mode == TradingMode.BACKTEST:
                await self.order_simulator._simulate_fill(buy_order, buy_order.timestamp)
            else:
                # Update fiat and crypto balance in LIVE & PAPER_TRADING modes without simulating it
                await self.balance_tracker.update_after_initial_purchase(initial_order=buy_order)

        except OrderExecutionFailedError as e:
            self.logger.error(f"Failed while executing initial purchase - {e!s}", exc_info=True)
            await self.notification_handler.async_send_notification(
                NotificationType.ORDER_FAILED,
                error_details=f"Error while performing initial purchase. {e}",
            )

        except Exception as e:
            self.logger.error(
                f"Failed to perform initial purchase at current_price: {current_price} - error: {e}",
                exc_info=True,
            )
            from grid_trading_bot.core.bot_management.notification.notification_content import NotificationType
            await self.notification_handler.async_send_notification(
                NotificationType.ORDER_FAILED,
                error_details=f"Error while performing initial purchase. {e}",
            )

    async def execute_take_profit_or_stop_loss_order(
        self,
        current_price: float,
        take_profit_order: bool = False,
        stop_loss_order: bool = False,
    ) -> None:
        """
        Executes a sell order triggered by either a take-profit or stop-loss event.

        This method checks whether a take-profit or stop-loss condition has been met
        and places a market sell order accordingly. It uses the crypto balance tracked
        by the `BalanceTracker` and sends notifications upon success or failure.

        Args:
            current_price (float): The current market price triggering the event.
            take_profit_order (bool): Indicates whether this is a take-profit event.
            stop_loss_order (bool): Indicates whether this is a stop-loss event.
        """
        if not (take_profit_order or stop_loss_order):
            self.logger.warning("No take profit or stop loss action specified.")
            return

        event = "Take profit" if take_profit_order else "Stop loss"
        try:
            quantity = self.balance_tracker.crypto_balance
            order = await self.order_execution_strategy.execute_market_order(
                OrderSide.SELL,
                self.trading_pair,
                quantity,
                current_price,
            )

            if not order:
                raise OrderExecutionFailedError(
                    f"{event} order execution returned None at price {current_price}",
                )

            self.order_book.add_order(order)
            await self.notification_handler.async_send_notification(
                NotificationType.TAKE_PROFIT_TRIGGERED if take_profit_order else NotificationType.STOP_LOSS_TRIGGERED,
                order_details=str(order),
            )
            self.logger.info(f"{event} triggered at {current_price} and sell order executed.")

        except OrderExecutionFailedError as e:
            self.logger.error(f"Order execution failed: {e!s}")
            await self.notification_handler.async_send_notification(
                NotificationType.ORDER_FAILED,
                error_details=f"Failed to place {event} order: {e}",
            )

        except Exception as e:
            self.logger.error(f"Failed to execute {event} sell order at {current_price}: {e}")
            await self.notification_handler.async_send_notification(
                NotificationType.ERROR_OCCURRED,
                error_details=f"Failed to place {event} order: {e}",
            )
