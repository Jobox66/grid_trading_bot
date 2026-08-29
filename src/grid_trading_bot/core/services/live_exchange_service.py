import asyncio
from collections.abc import Callable
import logging
import math
import os
from typing import Any

try:
    from ccxt.base.errors import BaseError, ExchangeError, NetworkError, OrderNotFound
    import ccxt.pro as ccxtpro
except ImportError:
    ccxtpro = None

    class BaseError(Exception):
        pass

    class ExchangeError(BaseError):
        pass

    class NetworkError(BaseError):
        pass

    class OrderNotFound(BaseError):  # noqa: N818 - mirrors the ccxt class name
        pass


import pandas as pd

try:
    import MetaTrader5 as mt5
except ImportError:
    mt5 = None

from grid_trading_bot.config.config_manager import ConfigManager

from .exceptions import (
    DataFetchError,
    MissingEnvironmentVariableError,
    OrderCancellationError,
    UnsupportedExchangeError,
)
from .exchange_interface import ExchangeInterface


class LiveExchangeService(ExchangeInterface):
    def __init__(
        self,
        config_manager: ConfigManager,
        is_paper_trading_activated: bool,
    ):
        self.config_manager = config_manager
        self.is_paper_trading_activated = is_paper_trading_activated
        self.logger = logging.getLogger(self.__class__.__name__)
        self.exchange_name = self.config_manager.get_exchange_name()

        # Load credentials based on exchange
        if self.exchange_name == "exness":
            self.credentials = self.config_manager.get_exness_credentials()
            self.api_key = None
            self.secret_key = None
        else:
            self.api_key = self._get_env_variable("EXCHANGE_API_KEY")
            self.secret_key = self._get_env_variable("EXCHANGE_SECRET_KEY")

        self.exchange = self._initialize_exchange()
        self.connection_active = False

    def _get_env_variable(self, key: str) -> str:
        value = os.getenv(key)
        if value is None:
            raise MissingEnvironmentVariableError(f"Missing required environment variable: {key}")
        if not value.strip():
            raise MissingEnvironmentVariableError(f"Environment variable {key} is empty")
        return value.strip()

    def _initialize_exchange(self) -> Any:
        # Exness / MT5 Initialization
        if self.exchange_name == "exness":
            if mt5 is None:
                raise UnsupportedExchangeError(
                    "MetaTrader5 package is not installed. Please install it using 'pip install MetaTrader5'."
                )

            # Initialize MT5
            if not mt5.initialize(
                login=self.credentials["login"],
                password=self.credentials["password"],
                server=self.credentials["server"],
            ):
                error_code = mt5.last_error()
                raise NetworkError(f"Failed to initialize MT5 for Exness. Error code: {error_code}")

            self.logger.info(f"Connected to Exness via MT5 Server: {self.credentials['server']}")
            return mt5

        # CCXT WebSocket Initialization
        if ccxtpro is None:
            raise UnsupportedExchangeError("CCXT is not available. Please ensure your environment supports it.")

        try:
            exchange = getattr(ccxtpro, self.exchange_name)(
                {
                    "apiKey": self.api_key,
                    "secret": self.secret_key,
                    "enableRateLimit": True,
                },
            )

            if self.is_paper_trading_activated:
                self._enable_sandbox_mode(exchange)
            return exchange
        except AttributeError:
            raise UnsupportedExchangeError(f"The exchange '{self.exchange_name}' is not supported.") from None

    def _enable_sandbox_mode(self, exchange: Any) -> None:
        if self.exchange_name == "binance":
            exchange.urls["api"] = "https://testnet.binance.vision/api"
        elif self.exchange_name == "kraken":
            exchange.urls["api"] = "https://api.demo-futures.kraken.com"
        elif self.exchange_name == "bitmex":
            exchange.urls["api"] = "https://testnet.bitmex.com"
        elif self.exchange_name == "bybit":
            exchange.set_sandbox_mode(True)
        else:
            self.logger.warning(f"No sandbox mode available for {self.exchange_name}. Running in live mode.")

    async def _subscribe_to_ticker_updates(
        self,
        pair: str,
        on_ticker_update: Callable[[float], None],
        update_interval: float,
        max_retries: int = 5,
    ) -> None:
        self.connection_active = True
        retry_count = 0

        # MT5 Polling Strategy
        if self.exchange_name == "exness":
            normalized_pair = pair.replace("/", "")
            self.logger.info(f"Starting MT5 polling for {normalized_pair}")
            while self.connection_active:
                try:
                    # MT5 is synchronous, running in thread to avoid blocking loop
                    tick = await asyncio.to_thread(mt5.symbol_info_tick, normalized_pair)

                    if tick is None:
                        # self.logger.warning(f"MT5: No tick data for {normalized_pair}")
                        await asyncio.sleep(update_interval)
                        continue

                    current_price = tick.last
                    if current_price == 0.0 and (tick.bid > 0 or tick.ask > 0):
                        self.logger.debug(f"MT5 Last price is 0. Using Bid/Ask average: {(tick.bid + tick.ask) / 2}")
                        current_price = (tick.bid + tick.ask) / 2

                    if not self.connection_active:
                        break

                    if asyncio.iscoroutinefunction(on_ticker_update):
                        await on_ticker_update(current_price)
                    else:
                        on_ticker_update(current_price)

                    await asyncio.sleep(update_interval)
                    retry_count = 0

                except Exception as e:
                    self.logger.error(f"MT5 polling error: {e}")
                    await asyncio.sleep(5)
            return

        # CCXT WebSocket Strategy
        while self.connection_active:
            try:
                ticker = await self.exchange.watch_ticker(pair)
                current_price: float = ticker["last"]
                self.logger.info(f"Connected to WebSocket for {pair} ticker current price: {current_price}")

                if not self.connection_active:
                    break

                await on_ticker_update(current_price)
                await asyncio.sleep(update_interval)
                retry_count = 0  # Reset retry count after a successful operation

            except (NetworkError, ExchangeError) as e:
                retry_count += 1
                retry_interval = min(retry_count * 5, 60)
                self.logger.error(
                    f"Error connecting to WebSocket for {pair}: {e}. "
                    f"Retrying in {retry_interval} seconds ({retry_count}/{max_retries}).",
                )

                if retry_count >= max_retries:
                    self.logger.error("Max retries reached. Stopping WebSocket connection.")
                    self.connection_active = False
                    break

                await asyncio.sleep(retry_interval)

            except asyncio.CancelledError:
                self.logger.error(f"WebSocket subscription for {pair} was cancelled.")
                self.connection_active = False
                break

            except Exception as e:
                self.logger.error(f"WebSocket connection error: {e}. Reconnecting...")
                await asyncio.sleep(5)

            finally:
                if not self.connection_active and self.exchange_name != "exness":
                    try:
                        self.logger.info("Connection to Websocket no longer active.")
                        await self.exchange.close()

                    except Exception as e:
                        self.logger.error(f"Error while closing WebSocket connection: {e}", exc_info=True)

    async def listen_to_ticker_updates(
        self,
        pair: str,
        on_price_update: Callable[[float], None],
        update_interval: float,
    ) -> None:
        await self._subscribe_to_ticker_updates(pair, on_price_update, update_interval)

    async def close_connection(self) -> None:
        self.connection_active = False
        self.logger.info("Closing connection...")
        if self.exchange_name == "exness" and mt5:
            mt5.shutdown()

    async def get_balance(self) -> dict[str, Any]:
        if self.exchange_name == "exness":
            account_info = await asyncio.to_thread(mt5.account_info)
            if account_info is None:
                raise DataFetchError(f"MT5 Balance Error: {mt5.last_error()}")

            # Construct a CCXT-like balance structure
            # USD assumed for total/free if equity/balance are used
            return {
                "free": {"USD": account_info.margin_free},
                "total": {"USD": account_info.balance},
                "used": {"USD": account_info.margin},
                "timestamp": None,
                "datetime": None,
                "info": account_info._asdict(),
            }

        try:
            balance = await self.exchange.fetch_balance()
            return balance

        except BaseError as e:
            raise DataFetchError(f"Error fetching balance: {e!s}") from e

    async def get_current_price(self, pair: str) -> float:
        if self.exchange_name == "exness":
            normalized_pair = pair.replace("/", "")
            tick = await asyncio.to_thread(mt5.symbol_info_tick, normalized_pair)
            if tick is None:
                raise DataFetchError(f"MT5 Price Error: {mt5.last_error()}")

            price = tick.last
            if price == 0.0 and (tick.bid > 0 or tick.ask > 0):
                self.logger.debug(f"MT5 Last price is 0. Using Bid/Ask average: {(tick.bid + tick.ask) / 2}")
                price = (tick.bid + tick.ask) / 2

            return price

        try:
            ticker = await self.exchange.fetch_ticker(pair)
            return ticker["last"]

        except BaseError as e:
            raise DataFetchError(f"Error fetching current price: {e!s}") from e

    def _normalize_mt5_volume(self, symbol: str, amount: float) -> float:
        """
        Snaps an order volume to the symbol's real broker constraints.

        The previous implementation assumed a 0.01 step for every instrument. Reading
        volume_step / volume_min / volume_max from the symbol keeps this correct across
        instruments, and turns an unfillable size into a clear error instead of an
        order the broker silently rejects.
        """
        info = mt5.symbol_info(symbol)
        if info is None:
            raise DataFetchError(f"MT5: symbol {symbol} not found. Check the exact name in Market Watch.")

        step = getattr(info, "volume_step", 0.01) or 0.01
        vol_min = getattr(info, "volume_min", step) or step
        vol_max = getattr(info, "volume_max", 0.0)

        # Snap down to a whole number of steps, then round away binary float dust.
        steps = math.floor(round(amount / step, 8))
        normalized = round(steps * step, 8)

        if normalized < vol_min:
            raise DataFetchError(
                f"MT5: computed volume {amount:.8f} for {symbol} rounds to {normalized}, "
                f"below the broker minimum of {vol_min}. Increase initial_balance, reduce "
                f"num_grids, or pick an instrument with a smaller minimum lot.",
            )

        if vol_max and normalized > vol_max:
            self.logger.warning(
                f"MT5: volume {normalized} exceeds the maximum {vol_max} for {symbol}; capping to the maximum.",
            )
            normalized = vol_max

        if abs(normalized - amount) > 1e-9:
            self.logger.info(
                f"MT5: volume for {symbol} adjusted {amount:.8f} -> {normalized} (step={step}, min={vol_min}).",
            )
        return normalized

    async def place_order(
        self,
        pair: str,
        order_type: str,
        order_side: str,
        amount: float,
        price: float | None = None,
        stop_loss: float | None = None,
        take_profit: float | None = None,
    ) -> dict[str, str | float]:
        if self.exchange_name == "exness":
            normalized_pair = pair.replace("/", "")
            # Basic mapping for Market/Limit orders
            action = mt5.TRADE_ACTION_DEAL
            type_order = mt5.ORDER_TYPE_BUY if order_side == "buy" else mt5.ORDER_TYPE_SELL

            if order_type == "limit":
                action = mt5.TRADE_ACTION_PENDING
                type_order = mt5.ORDER_TYPE_BUY_LIMIT if order_side == "buy" else mt5.ORDER_TYPE_SELL_LIMIT

            current_tick = mt5.symbol_info_tick(normalized_pair)
            filling_mode = mt5.ORDER_FILLING_IOC  # May need adjustment based on broker

            amount = self._normalize_mt5_volume(normalized_pair, amount)

            request = {
                "action": action,
                "symbol": normalized_pair,
                "volume": amount,
                "type": type_order,
                "price": price if price else (current_tick.ask if order_side == "buy" else current_tick.bid),
                "sl": stop_loss if stop_loss else 0.0,
                "tp": take_profit if take_profit else 0.0,
                "deviation": 20,
                "magic": 234000,
                "comment": "grid_bot",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": filling_mode,
            }

            self.logger.info(f"Sending MT5 Order Request: {request}")
            result = await asyncio.to_thread(mt5.order_send, request)

            if result is None:
                raise DataFetchError("MT5 order_send returned None. Check connection or request parameters.")

            if result.retcode != mt5.TRADE_RETCODE_DONE:
                raise DataFetchError(f"MT5 Order Failed: {result.comment} ({result.retcode})")

            # Determine status and filled amount based on order type
            is_market = order_type != "limit"
            status = "closed" if is_market else "open"
            filled = result.volume if is_market else 0.0

            return {
                "id": str(result.order),
                "symbol": pair,
                "status": status,
                "type": order_type,
                "side": order_side,
                "amount": result.volume,
                "filled": filled,
                "remaining": 0.0 if is_market else result.volume,
                "price": result.price,
                "info": result._asdict(),
            }

        try:
            order = await self.exchange.create_order(pair, order_type, order_side, amount, price)
            return order

        except NetworkError as e:
            raise DataFetchError(f"Network issue occurred while placing order: {e!s}") from e

        except BaseError as e:
            raise DataFetchError(f"Error placing order: {e!s}") from e

        except Exception as e:
            raise DataFetchError(f"Unexpected error placing order: {e!s}") from e

    async def fetch_order(
        self,
        order_id: str,
        pair: str,
    ) -> dict[str, str | float]:
        if self.exchange_name == "exness":
            ticket = int(order_id)

            # Check Open Orders first
            orders = await asyncio.to_thread(mt5.orders_get, ticket=ticket)
            if orders:
                order = orders[0]
                status = "open"
            else:
                # Check History Orders
                history = await asyncio.to_thread(mt5.history_orders_get, ticket=ticket)
                if history:
                    order = history[0]
                    # Map state to status
                    if order.state == mt5.ORDER_STATE_FILLED:
                        status = "closed"
                    elif order.state in (mt5.ORDER_STATE_CANCELED, mt5.ORDER_STATE_EXPIRED):
                        status = "canceled"
                    else:
                        status = "open"
                else:
                    raise DataFetchError(f"Order {order_id} not found in open or history.")

            # Map Type and Side
            # MT5 Order Types:
            # 0: BUY, 1: SELL
            # 2: BUY_LIMIT, 3: SELL_LIMIT
            # 4: BUY_STOP, 5: SELL_STOP ...

            mt5_type = order.type
            if mt5_type in (mt5.ORDER_TYPE_BUY, mt5.ORDER_TYPE_BUY_LIMIT, mt5.ORDER_TYPE_BUY_STOP):
                side = "buy"
            else:
                side = "sell"

            order_type_str = "market" if mt5_type in (mt5.ORDER_TYPE_BUY, mt5.ORDER_TYPE_SELL) else "limit"

            return {
                "id": str(order.ticket),
                "symbol": pair,
                "status": status,
                "type": order_type_str,
                "side": side,
                "amount": order.volume_initial,
                "filled": order.volume_initial - order.volume_current if status == "open" else order.volume_initial,
                "remaining": order.volume_current if status == "open" else 0.0,
                "price": order.price_open,
                "info": order._asdict(),
            }

        try:
            return await self.exchange.fetch_order(order_id, pair)

        except NetworkError as e:
            raise DataFetchError(f"Network issue occurred while fetching order status: {e!s}") from e

        except BaseError as e:
            raise DataFetchError(f"Exchange-specific error occurred: {e!s}") from e

        except Exception as e:
            raise DataFetchError(f"Failed to fetch order status: {e!s}") from e

    async def cancel_order(
        self,
        order_id: str,
        pair: str,
    ) -> dict:
        if self.exchange_name == "exness":
            # Just attempt to remove/close
            request = {
                "action": mt5.TRADE_ACTION_REMOVE,
                "order": int(order_id),
            }
            result = await asyncio.to_thread(mt5.order_send, request)
            if result.retcode != mt5.TRADE_RETCODE_DONE:
                raise OrderCancellationError(f"MT5 Cancel Failed: {result.comment}")
            return {"id": order_id, "status": "canceled"}

        try:
            self.logger.info(f"Attempting to cancel order {order_id} for pair {pair}")
            cancellation_result = await self.exchange.cancel_order(order_id, pair)

            if cancellation_result["status"] in ["canceled", "closed"]:
                self.logger.info(f"Order {order_id} successfully canceled.")
                return cancellation_result
            else:
                self.logger.warning(f"Order {order_id} cancellation status: {cancellation_result['status']}")
                return cancellation_result

        except OrderNotFound:
            raise OrderCancellationError(
                f"Order {order_id} not found for cancellation. It may already be completed or canceled.",
            ) from None

        except NetworkError as e:
            raise OrderCancellationError(f"Network error while canceling order {order_id}: {e!s}") from e

        except BaseError as e:
            raise OrderCancellationError(f"Exchange error while canceling order {order_id}: {e!s}") from e

        except Exception as e:
            raise OrderCancellationError(f"Unexpected error while canceling order {order_id}: {e!s}") from e

    async def get_exchange_status(self) -> dict:
        if self.exchange_name == "exness":
            terminal_info = mt5.terminal_info()
            return {
                "status": "ok" if terminal_info.connected else "disconnected",
                "info": terminal_info._asdict() if terminal_info else {},
            }

        try:
            status = await self.exchange.fetch_status()
            return {
                "status": status.get("status", "unknown"),
                "updated": status.get("updated"),
                "eta": status.get("eta"),
                "url": status.get("url"),
                "info": status.get("info", "No additional info available"),
            }

        except AttributeError:
            return {"status": "unsupported", "info": "fetch_status not supported by this exchange."}

        except Exception as e:
            return {"status": "error", "info": f"Failed to fetch exchange status: {e}"}

    async def fetch_open_orders(self, pair: str) -> list[dict[str, Any]]:
        """
        Fetches all open orders for a specific trading pair.

        Args:
            pair: The trading pair symbol.

        Returns:
            A list of dictionaries representing open orders.
        """
        if self.exchange_name == "exness":
            normalized_pair = pair.replace("/", "")
            orders = await asyncio.to_thread(mt5.orders_get, symbol=normalized_pair)

            if orders is None:
                error = mt5.last_error()
                if error[0] == 1:  # "No orders" often returns None with error 1
                    return []
                raise DataFetchError(f"MT5 fetch_open_orders failed: {error}")

            self.logger.debug(f"MT5 returned {len(orders)} open order(s) for {normalized_pair}.")

            mapped_orders = []
            for order in orders:
                self.logger.debug(
                    f"Mapping MT5 order ticket={order.ticket} type={order.type} "
                    f"volume={order.volume_initial} price={order.price_open}",
                )
                # Map Type
                if order.type in (mt5.ORDER_TYPE_BUY, mt5.ORDER_TYPE_BUY_LIMIT, mt5.ORDER_TYPE_BUY_STOP):
                    side = "buy"
                else:
                    side = "sell"

                # MT5 order types: 0=BUY 1=SELL 2=BUY_LIMIT 3=SELL_LIMIT 4=BUY_STOP 5=SELL_STOP
                if order.type in (0, 1):  # Market Buy/Sell
                    order_type_str = "market"
                elif order.type in (2, 3):  # Limit
                    order_type_str = "limit"
                elif order.type in (4, 5):  # Stop
                    order_type_str = "market"  # Treat stop as market for now or separate?
                else:
                    order_type_str = "limit"  # Default?

                mapped_orders.append(
                    {
                        "id": str(order.ticket),
                        "symbol": pair,
                        "status": "open",
                        "type": order_type_str,
                        "side": side,
                        "amount": order.volume_initial,
                        "filled": order.volume_initial - order.volume_current,
                        "remaining": order.volume_current,
                        "price": order.price_open,
                        "timestamp": int(order.time_setup * 1000),  # order.time_setup is seconds
                        "info": order._asdict(),
                    }
                )
            return mapped_orders

        try:
            orders = await self.exchange.fetch_open_orders(pair)
            return orders
        except BaseError as e:
            raise DataFetchError(f"Error fetching open orders: {e!s}") from e

    async def fetch_positions(self, pair: str) -> list[dict[str, Any]]:
        """
        Fetches all active positions for a specific trading pair.

        Args:
            pair: The trading pair symbol.

        Returns:
            A list of dictionaries representing active positions.
        """
        if self.exchange_name == "exness":
            normalized_pair = pair.replace("/", "")
            positions = await asyncio.to_thread(mt5.positions_get, symbol=normalized_pair)

            if positions is None:
                error = mt5.last_error()
                if error[0] == 1:  # "No positions"
                    return []
                raise DataFetchError(f"MT5 fetch_positions failed: {error}")

            self.logger.debug(f"MT5 returned {len(positions)} open position(s) for {normalized_pair}.")

            mapped_positions = []
            for pos in positions:
                self.logger.debug(
                    f"Mapping MT5 position ticket={pos.ticket} type={pos.type} volume={pos.volume}",
                )
                side = "buy" if pos.type == mt5.POSITION_TYPE_BUY else "sell"

                mapped_positions.append(
                    {
                        "id": str(pos.ticket),
                        "symbol": pair,
                        "side": side,
                        "amount": pos.volume,
                        "price": pos.price_open,  # Entry price
                        "current_price": pos.price_current,
                        "profit": pos.profit,
                        "timestamp": int(pos.time * 1000),
                        "info": pos._asdict(),
                    }
                )
            return mapped_positions

        # For CCXT, typically this data is in fetch_balance (for spot) or fetch_positions (for futures)
        # Assuming CCXT standard fetch_positions if supported, or falling back to empty if Spot
        try:
            if hasattr(self.exchange, "fetch_positions"):
                return await self.exchange.fetch_positions([pair])
            return []
        except Exception:
            self.logger.warning("fetch_positions not supported or failed for this exchange.")
            return []

    def fetch_ohlcv(
        self,
        pair: str,
        timeframe: str,
        start_date: str,
        end_date: str,
    ) -> pd.DataFrame:
        """
        Fetches historical/recent OHLCV data.
        For Exness / MT5: Fetches rates via MT5 copy_rates_from_pos.
        For CCXT exchanges: Fetches OHLCV using sync CCXT REST API.
        """
        if self.exchange_name == "exness":
            if mt5 is None:
                raise DataFetchError("MetaTrader5 package is not available.")

            normalized_pair = pair.replace("/", "")
            tf_map = {
                "1m": mt5.TIMEFRAME_M1,
                "5m": mt5.TIMEFRAME_M5,
                "15m": mt5.TIMEFRAME_M15,
                "30m": mt5.TIMEFRAME_M30,
                "1h": mt5.TIMEFRAME_H1,
                "4h": mt5.TIMEFRAME_H4,
                "1d": mt5.TIMEFRAME_D1,
                "1w": mt5.TIMEFRAME_W1,
            }
            mt5_tf = tf_map.get(timeframe, mt5.TIMEFRAME_H1)

            rates = mt5.copy_rates_from_pos(normalized_pair, mt5_tf, 0, 100)
            if rates is None or len(rates) == 0:
                self.logger.warning(f"MT5: Failed to fetch OHLCV for {normalized_pair}. Error: {mt5.last_error()}")
                return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])

            df = pd.DataFrame(rates)
            df.rename(columns={"time": "timestamp", "tick_volume": "volume"}, inplace=True)
            df["timestamp"] = pd.to_datetime(df["timestamp"], unit="s")
            return df[["timestamp", "open", "high", "low", "close", "volume"]]

        # CCXT Fallback
        try:
            import ccxt

            exchange_class = getattr(ccxt, self.exchange_name, None)
            if exchange_class:
                sync_ex = exchange_class(
                    {
                        "apiKey": self.api_key,
                        "secret": self.secret_key,
                        "enableRateLimit": True,
                    }
                )
                if self.is_paper_trading_activated:
                    self._enable_sandbox_mode(sync_ex)
                raw_ohlcv = sync_ex.fetch_ohlcv(pair, timeframe=timeframe, limit=100)
                df = pd.DataFrame(raw_ohlcv, columns=["timestamp", "open", "high", "low", "close", "volume"])
                df["timestamp"] = pd.to_datetime(df["timestamp"], unit="ms")
                return df
        except Exception as e:
            self.logger.error(f"Error fetching OHLCV via CCXT: {e}")

        return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])
