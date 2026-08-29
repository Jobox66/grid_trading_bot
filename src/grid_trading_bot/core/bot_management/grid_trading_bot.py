import logging
import traceback
from typing import TYPE_CHECKING, Any

from grid_trading_bot.config.config_manager import ConfigManager
from grid_trading_bot.config.trading_mode import TradingMode
from grid_trading_bot.core.bot_management.event_bus import EventBus, Events
from grid_trading_bot.core.grid_management.grid_manager import GridManager
from grid_trading_bot.core.grid_management.position_sizing import PositionSizer
from grid_trading_bot.core.order_handling.balance_tracker import BalanceTracker
from grid_trading_bot.core.order_handling.execution_strategy.order_execution_strategy_factory import (
    OrderExecutionStrategyFactory,
)
from grid_trading_bot.core.order_handling.fee_calculator import FeeCalculator
from grid_trading_bot.core.order_handling.order import Order, OrderSide, OrderStatus, OrderType
from grid_trading_bot.core.order_handling.order_book import OrderBook
from grid_trading_bot.core.order_handling.order_manager import OrderManager
from grid_trading_bot.core.order_handling.order_simulator import OrderSimulator
from grid_trading_bot.core.order_handling.order_status_tracker import OrderStatusTracker
from grid_trading_bot.core.risk_management.exposure_manager import ExposureManager
from grid_trading_bot.core.risk_management.trailing_stop_manager import TrailingStopManager
from grid_trading_bot.core.services.exceptions import (
    DataFetchError,
    UnsupportedExchangeError,
    UnsupportedTimeframeError,
)
from grid_trading_bot.core.services.exchange_service_factory import ExchangeServiceFactory
from grid_trading_bot.core.validation.order_validator import OrderValidator
from grid_trading_bot.strategies.grid_trading_strategy import GridTradingStrategy
from grid_trading_bot.core.monitoring.monitoring_service import MonitoringService
from grid_trading_bot.strategies.plotter import Plotter
from grid_trading_bot.strategies.trading_performance_analyzer import TradingPerformanceAnalyzer

if TYPE_CHECKING:
    from grid_trading_bot.core.domain.strategy_type import StrategyType

from .notification.notification_handler import NotificationHandler

class GridTradingBot:
    def __init__(
        self,
        config_path: str,
        config_manager: ConfigManager,
        notification_handler: NotificationHandler,
        event_bus: EventBus,
        save_performance_results_path: str | None = None,
        no_plot: bool = False,
    ):
        try:
            self.logger = logging.getLogger(self.__class__.__name__)
            self.config_path = config_path
            self.config_manager = config_manager
            self.notification_handler = notification_handler
            self.event_bus = event_bus
            self.event_bus.subscribe(Events.STOP_BOT, self._handle_stop_bot_event)
            self.event_bus.subscribe(Events.START_BOT, self._handle_start_bot_event)
            self.save_performance_results_path = save_performance_results_path
            self.no_plot = no_plot
            self.trading_mode: TradingMode = self.config_manager.get_trading_mode()
            base_currency: str = self.config_manager.get_base_currency()
            quote_currency: str = self.config_manager.get_quote_currency()
            exchange_name = self.config_manager.get_exchange_name()
            if exchange_name == "exness":
                trading_pair = f"{base_currency}{quote_currency}"
            else:
                trading_pair = f"{base_currency}/{quote_currency}"
            strategy_type: StrategyType = self.config_manager.get_strategy_type()
            self.logger.info(
                f"Starting Grid Trading Bot in {self.trading_mode.value} mode with strategy: {strategy_type.value}",
            )
            self.is_running = False

            self.exchange_service = ExchangeServiceFactory.create_exchange_service(
                self.config_manager,
                self.trading_mode,
            )
            order_execution_strategy = OrderExecutionStrategyFactory.create(self.config_manager, self.exchange_service)

            # Create new risk management components
            position_sizer = PositionSizer.from_config(self.config_manager)
            trailing_stop_manager = TrailingStopManager(self.config_manager)
            exposure_manager = ExposureManager(self.config_manager)

            grid_manager = GridManager(self.config_manager, strategy_type, position_sizer=position_sizer)
            order_validator = OrderValidator()
            if self.config_manager.get_exchange_name() == "exness":
                self.logger.info("Enabling Short Selling/Margin mode for Exness")
                order_validator.set_allow_short_selling(True)
            
            fee_calculator = FeeCalculator(self.config_manager)

            self.balance_tracker = BalanceTracker(
                event_bus=self.event_bus,
                fee_calculator=fee_calculator,
                trading_mode=self.trading_mode,
                base_currency=base_currency,
                quote_currency=quote_currency,
            )
            if self.config_manager.get_exchange_name() == "exness":
                self.balance_tracker.set_allow_short_selling(True)
            order_book = OrderBook()

            self.order_status_tracker = OrderStatusTracker(
                order_book=order_book,
                order_execution_strategy=order_execution_strategy,
                event_bus=self.event_bus,
                polling_interval=5.0,
            )

            order_simulator = OrderSimulator(
                order_book=order_book,
                grid_manager=grid_manager,
                event_bus=self.event_bus,
            )

            order_manager = OrderManager(
                grid_manager,
                order_validator,
                self.balance_tracker,
                order_book,
                self.event_bus,
                order_execution_strategy,
                self.notification_handler,
                order_simulator,
                self.trading_mode,
                trading_pair,
                strategy_type,
                self.config_manager,
                exposure_manager=exposure_manager,
            )
        
            self.monitoring_service = MonitoringService(
                balance_tracker=self.balance_tracker,
                grid_manager=grid_manager,
                order_manager=order_manager,
                config_manager=self.config_manager,
                notification_handler=self.notification_handler
            )

            trading_performance_analyzer = TradingPerformanceAnalyzer(self.config_manager, order_book)
            plotter = Plotter(grid_manager, order_book) if self.trading_mode == TradingMode.BACKTEST else None
            self.strategy = GridTradingStrategy(
                self.config_manager,
                self.event_bus,
                self.exchange_service,
                grid_manager,
                order_manager,
                self.balance_tracker,
                trading_performance_analyzer,
                self.trading_mode,
                trading_pair,
                plotter,
                order_simulator,
                trailing_stop_manager=trailing_stop_manager,
                exposure_manager=exposure_manager,
            )

        except (UnsupportedExchangeError, DataFetchError, UnsupportedTimeframeError) as e:
            self.logger.error(f"{type(e).__name__}: {e}")
            raise

        except Exception:
            self.logger.error("An unexpected error occurred.")
            self.logger.error(traceback.format_exc())
            if hasattr(self, "exchange_service"):
                # self.exchange_service.close() # Implementation depends on exchange service
                pass
            if hasattr(self, "monitoring_service"):
                self.monitoring_service.stop()
            raise

    async def run(self) -> dict[str, Any] | None:
        try:
            self.is_running = True

            await self.balance_tracker.setup_balances(
                initial_balance=self.config_manager.get_initial_balance(),
                initial_crypto_balance=0.0,
                exchange_service=self.exchange_service,
            )

            # Sync Open Orders for Live/Paper Trading
            if self.trading_mode in (TradingMode.LIVE, TradingMode.PAPER_TRADING):
                try:
                    # Sync Open Orders
                    self.logger.info("Syncing open orders from exchange...")
                    open_orders_data = await self.exchange_service.fetch_open_orders(
                        self.config_manager.get_trading_pair() # e.g. BTC/USD
                    )
                    
                    order_book = self.strategy.order_manager.order_book
                    count_orders = 0
                    for data in open_orders_data:
                        try:
                            # Map string status/side/type to Enums
                            # Handle potential casing issues or mapping
                            status_str = data.get("status", "open").lower()
                            if status_str == "open":
                                status = OrderStatus.OPEN
                            elif status_str == "closed":
                                status = OrderStatus.FILLED
                            else:
                                status = OrderStatus.UNKNOWN # Should be open given fetch_open_orders

                            side_str = data.get("side", "").lower()
                            side = OrderSide(side_str)
                            
                            type_str = data.get("type", "").lower()
                            order_type = OrderType(type_str)

                            order = Order(
                                identifier=str(data["id"]),
                                status=status,
                                order_type=order_type,
                                side=side,
                                price=float(data["price"]),
                                average=data.get("average"),
                                amount=float(data["amount"]),
                                filled=float(data.get("filled", 0)),
                                remaining=float(data.get("remaining", data["amount"])),
                                timestamp=int(data["timestamp"]),
                                datetime=data.get("datetime"),
                                last_trade_timestamp=None,
                                symbol=data["symbol"],
                                time_in_force=data.get("info", {}).get("time_in_force"),
                                trades=[],
                                fee=None,
                                cost=None,
                                info=data.get("info")
                            )
                            order_book.add_order(order)
                            count_orders += 1
                        except Exception as e:
                            self.logger.warning(f"Failed to parse synced order {data.get('id')}: {e}")
                    
                    self.logger.info(f"Successfully synced {count_orders} open orders from exchange.")

                    # Sync Active Positions (Holdings) for MT5/Margin
                    self.logger.info("Syncing active positions from exchange...")
                    positions_data = await self.exchange_service.fetch_positions(
                         self.config_manager.get_trading_pair()
                    )
                    
                    count_positions = 0
                    total_position_size = 0.0
                    
                    for pos_data in positions_data:
                        try:
                            # For now, we mainly need to update BalanceTracker to reflect we hold this asset.
                            # Grid Strategy might not easily 'adopt' random positions into grid levels without more logic.
                            # But at least the Dashboard will show correct Net Position.
                            
                            amount = float(pos_data["amount"])
                            if pos_data["side"] == "buy":
                                total_position_size += amount
                            elif pos_data["side"] == "sell":
                                total_position_size -= amount
                                
                            count_positions += 1
                            
                            # Optional: We could create 'FILLED' orders in OrderBook to represent these?
                            # For now, let's just update balance tracker's crypto balance.
                            
                        except Exception as e:
                             self.logger.warning(f"Failed to parse synced position {pos_data.get('id')}: {e}")

                    if count_positions > 0:
                        self.logger.info(f"Found {count_positions} active positions. Updating crypto balance.")
                        # Manually inject into balance_tracker
                        # Note: This ADDS to whatever get_balance returned. 
                        # If get_balance returned 0 (MT5), this is correct.
                        # If get_balance returned total (Spot), this might double count?
                        # For Exness/MT5, get_balance returns USD (quote), so crypto (base) is 0. 
                        # So this is safe for Exness.
                        if self.config_manager.get_exchange_name() == "exness":
                             self.balance_tracker.crypto_balance += total_position_size
                             self.logger.info(f"Updated Crypto Balance to: {self.balance_tracker.crypto_balance}")

                    self.logger.info(f"Successfully synced {count_positions} active positions.")
                    
                except Exception as e:
                    self.logger.error(f"Failed to sync state from exchange: {e}", exc_info=True)
            
            print(f"DEBUG: Post-Sync Crypto Balance: {self.balance_tracker.crypto_balance}")

            self.order_status_tracker.start_tracking()
            self.strategy.initialize_strategy()
        
            cfg = getattr(self.config_manager, "config", {})
            dashboard_enabled = cfg.get("monitoring", {}).get("console_dashboard", {}).get("enabled", False) if isinstance(cfg, dict) else False
            if dashboard_enabled:
                self.monitoring_service.start()
                self.logger.info("Console Dashboard started.")
            else:
                self.logger.info("Console Dashboard disabled via config.")
        
            await self.strategy.run()

            if not self.no_plot:
                self.strategy.plot_results()

            return self._generate_and_log_performance()

        except Exception as e:
            self.logger.error(f"An unexpected error occurred {e}")
            self.logger.error(traceback.format_exc())
            raise

        finally:
            self.is_running = False

    async def _handle_stop_bot_event(self, reason: str) -> None:
        self.logger.info(f"Handling STOP_BOT event: {reason}")
        await self._stop()

    async def _handle_start_bot_event(self, reason: str) -> None:
        self.logger.info(f"Handling START_BOT event: {reason}")
        await self.restart()

    async def _stop(self) -> None:
        if not self.is_running:
            self.logger.info("Bot is not running. Nothing to stop.")
            return

        self.logger.info("Stopping Grid Trading Bot...")

        try:
            await self.order_status_tracker.stop_tracking()
            await self.strategy.stop()
            if hasattr(self, "monitoring_service"):
                self.monitoring_service.stop()
            self.is_running = False

        except Exception as e:
            self.logger.error(f"Error while stopping components: {e}", exc_info=True)

        self.logger.info("Grid Trading Bot has been stopped.")

    async def restart(self) -> None:
        if self.is_running:
            self.logger.info("Bot is already running. Restarting...")
            await self._stop()

        self.logger.info("Restarting Grid Trading Bot...")
        self.is_running = True

        try:
            self.order_status_tracker.start_tracking()
            await self.strategy.restart()

        except Exception as e:
            self.logger.error(f"Error while restarting components: {e}", exc_info=True)

        self.logger.info("Grid Trading Bot has been restarted.")

    def _generate_and_log_performance(self) -> dict[str, Any] | None:
        performance_summary, formatted_orders = self.strategy.generate_performance_report()
        return {
            "config": self.config_path,
            "performance_summary": performance_summary,
            "orders": formatted_orders,
        }

    async def get_bot_health_status(self) -> dict:
        health_status = {
            "strategy": await self._check_strategy_health(),
            "exchange_status": await self._get_exchange_status(),
        }

        health_status["overall"] = all(health_status.values())
        return health_status

    async def _check_strategy_health(self) -> bool:
        if not self.is_running:
            self.logger.warning("Bot has stopped unexpectedly.")
            return False
        return True

    async def _get_exchange_status(self) -> str:
        exchange_status = await self.exchange_service.get_exchange_status()
        return exchange_status.get("status", "unknown")

    def get_balances(self) -> dict[str, float]:
        return {
            "fiat": self.balance_tracker.balance,
            "reserved_fiat": self.balance_tracker.reserved_fiat,
            "crypto": self.balance_tracker.crypto_balance,
            "reserved_crypto": self.balance_tracker.reserved_crypto,
        }
