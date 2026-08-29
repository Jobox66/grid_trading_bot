import json
import logging
import os

from grid_trading_bot.core.domain.spacing_type import SpacingType
from grid_trading_bot.core.domain.strategy_type import StrategyType

from .exceptions import ConfigFileNotFoundError, ConfigParseError
from .trading_mode import TradingMode


class ConfigManager:
    def __init__(self, config_file, config_validator):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.config_file = config_file
        self.config_validator = config_validator
        self.config = None
        self.load_config()

    def load_config(self):
        if not os.path.exists(self.config_file):
            self.logger.error(f"Config file {self.config_file} does not exist.")
            raise ConfigFileNotFoundError(self.config_file)

        with open(self.config_file) as file:
            try:
                self.config = json.load(file)
                self.logger.info(f"Loaded config from {self.config_file}: {self.config}")
                self.config_validator.validate(self.config)
            except json.JSONDecodeError as e:
                self.logger.error(f"Failed to parse config file {self.config_file}: {e}")
                raise ConfigParseError(self.config_file, e) from e

    def get(self, key, default=None):
        return self.config.get(key, default)

    # --- General Accessor Methods ---
    def get_exchange(self):
        return self.config.get("exchange", {})

    def get_exchange_name(self):
        exchange = self.get_exchange()
        return exchange.get("name", None)

    def get_exness_credentials(self):
        return {
            "login": int(os.getenv("EXNESS_LOGIN", 0)),
            "password": os.getenv("EXNESS_PASSWORD"),
            "server": os.getenv("EXNESS_SERVER"),
        }

    def get_trading_fee(self):
        exchange = self.get_exchange()
        return exchange.get("trading_fee", 0)

    def get_trading_mode(self) -> TradingMode | None:
        exchange = self.get_exchange()
        trading_mode = exchange.get("trading_mode", None)

        if trading_mode:
            return TradingMode.from_string(trading_mode)

    def get_pair(self):
        return self.config.get("pair", {})

    def get_trading_pair(self):
        pair = self.get_pair()
        return pair.get("symbol", "BTC/USD")

    def get_base_currency(self):
        pair = self.get_pair()
        return pair.get("base_currency", None)

    def get_quote_currency(self):
        pair = self.get_pair()
        return pair.get("quote_currency", None)

    def get_trading_settings(self):
        return self.config.get("trading_settings", {})

    def get_timeframe(self):
        trading_settings = self.get_trading_settings()
        return trading_settings.get("timeframe", "1h")

    def get_period(self):
        trading_settings = self.get_trading_settings()
        return trading_settings.get("period", {})

    def get_start_date(self):
        period = self.get_period()
        return period.get("start_date", None)

    def get_end_date(self):
        period = self.get_period()
        return period.get("end_date", None)

    def get_initial_balance(self):
        trading_settings = self.get_trading_settings()
        return trading_settings.get("initial_balance", 10000)

    def get_historical_data_file(self):
        trading_settings = self.get_trading_settings()
        return trading_settings.get("historical_data_file", None)

    # --- Grid Accessor Methods ---
    def get_grid_settings(self):
        return self.config.get("grid_strategy", {})

    def get_strategy_type(self) -> StrategyType | None:
        grid_settings = self.get_grid_settings()
        strategy_type = grid_settings.get("type", None)

        if strategy_type:
            return StrategyType.from_string(strategy_type)

    def get_spacing_type(self) -> SpacingType | None:
        grid_settings = self.get_grid_settings()
        spacing_type = grid_settings.get("spacing", None)

        if spacing_type:
            return SpacingType.from_string(spacing_type)

    def get_num_grids(self):
        grid_settings = self.get_grid_settings()
        return grid_settings.get("num_grids", 100)

    def get_dynamic_grid_settings(self):
        grid_settings = self.get_grid_settings()
        return grid_settings.get("dynamic_grid", {})

    def is_dynamic_grid_enabled(self):
        settings = self.get_dynamic_grid_settings()
        return settings.get("enabled", False)

    def get_dynamic_grid_threshold(self):
        settings = self.get_dynamic_grid_settings()
        return settings.get("reset_trigger_threshold", 0.0)

    def get_dynamic_grid_range_width(self):
        settings = self.get_dynamic_grid_settings()
        return settings.get("range_width_percent", None)

    def get_grid_range(self):
        grid_settings = self.get_grid_settings()
        return grid_settings.get("range", {})

    def get_top_range(self):
        grid_range = self.get_grid_range()
        return grid_range.get("top", None)

    def get_bottom_range(self):
        grid_range = self.get_grid_range()
        return grid_range.get("bottom", None)

    # --- Entry Settings Accessor Methods ---
    def get_entry_settings(self):
        if "entry_settings" in self.config:
            return self.config["entry_settings"]
        return self.get_grid_settings().get("entry_settings", {})

    def is_entry_enabled(self):
        settings = self.get_entry_settings()
        return settings.get("enabled", False)

    def get_entry_mode(self):
        settings = self.get_entry_settings()
        return settings.get("mode", "immediate")

    def get_entry_price_offset_percent(self):
        settings = self.get_entry_settings()
        return settings.get("price_offset_percent", 0.0)

    # --- Trend Filter Accessor Methods ---
    def get_trend_filter_settings(self):
        if "trend_filter" in self.config:
            return self.config["trend_filter"]
        return self.get_grid_settings().get("trend_filter", {})

    def is_trend_filter_enabled(self):
        settings = self.get_trend_filter_settings()
        return settings.get("enabled", False)

    def get_trend_filter_timeframe(self):
        settings = self.get_trend_filter_settings()
        return settings.get("timeframe", "1h")

    def get_trend_filter_ema_fast(self):
        settings = self.get_trend_filter_settings()
        return settings.get("ema_fast", 20)

    def get_trend_filter_ema_slow(self):
        settings = self.get_trend_filter_settings()
        return settings.get("ema_slow", 50)

    # --- Dynamic Grid Accessor Methods (Extended) ---
    def get_dynamic_grid_mode(self):
        settings = self.get_dynamic_grid_settings()
        return settings.get("mode", "reset")  # Default to 'reset' behavior


    # --- Risk management (Take Profit / Stop Loss) Accessor Methods ---
    def get_risk_management(self):
        return self.config.get("risk_management", {})

    def get_take_profit(self):
        risk_management = self.get_risk_management()
        return risk_management.get("take_profit", {})

    def is_take_profit_enabled(self):
        take_profit = self.get_take_profit()
        return take_profit.get("enabled", False)

    def get_take_profit_threshold(self):
        take_profit = self.get_take_profit()
        return take_profit.get("threshold", None)

    def get_stop_loss(self):
        risk_management = self.get_risk_management()
        return risk_management.get("stop_loss", {})

    def is_stop_loss_enabled(self):
        stop_loss = self.get_stop_loss()
        return stop_loss.get("enabled", False)

    def get_stop_loss_threshold(self):
        stop_loss = self.get_stop_loss()
        return stop_loss.get("threshold", None)

    # --- Trailing SL/TP Accessor Methods ---
    def get_take_profit_type(self) -> str:
        take_profit = self.get_take_profit()
        return take_profit.get("type", "fixed")

    def get_take_profit_trail_distance(self) -> float | None:
        take_profit = self.get_take_profit()
        return take_profit.get("trail_distance", None)

    def get_take_profit_trail_percent(self) -> float | None:
        take_profit = self.get_take_profit()
        return take_profit.get("trail_percent", None)

    def get_stop_loss_type(self) -> str:
        stop_loss = self.get_stop_loss()
        return stop_loss.get("type", "fixed")

    def get_stop_loss_trail_distance(self) -> float | None:
        stop_loss = self.get_stop_loss()
        return stop_loss.get("trail_distance", None)

    def get_stop_loss_trail_percent(self) -> float | None:
        stop_loss = self.get_stop_loss()
        return stop_loss.get("trail_percent", None)

    # --- Position Sizing Accessor Methods ---
    def get_position_sizing_settings(self) -> dict:
        grid_settings = self.get_grid_settings()
        return grid_settings.get("position_sizing", {})

    def get_position_sizing_type(self) -> str:
        settings = self.get_position_sizing_settings()
        return settings.get("type", "equal")

    def get_position_sizing_multiplier(self) -> float:
        settings = self.get_position_sizing_settings()
        return settings.get("multiplier", 1.5)

    # --- Exposure Control Accessor Methods ---
    def get_exposure_control_settings(self) -> dict:
        risk_management = self.get_risk_management()
        return risk_management.get("exposure_control", {})

    def is_exposure_control_enabled(self) -> bool:
        settings = self.get_exposure_control_settings()
        return settings.get("enabled", False)

    def get_max_exposure_ratio(self) -> float:
        settings = self.get_exposure_control_settings()
        return settings.get("max_exposure_ratio", 0.8)

    def get_rapid_fill_threshold(self) -> int:
        settings = self.get_exposure_control_settings()
        return settings.get("rapid_fill_threshold", 3)

    def get_rapid_fill_window_seconds(self) -> int:
        settings = self.get_exposure_control_settings()
        return settings.get("rapid_fill_window_seconds", 60)

    def get_exposure_control_action(self) -> str:
        settings = self.get_exposure_control_settings()
        return settings.get("action", "pause_and_reset")

    # --- Logging Accessor Methods ---
    def get_logging(self):
        return self.config.get("logging", {})

    def get_logging_level(self):
        logging = self.get_logging()
        return logging.get("log_level", {})

    def should_log_to_file(self) -> bool:
        logging = self.get_logging()
        return logging.get("log_to_file", False)
