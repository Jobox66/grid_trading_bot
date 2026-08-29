import logging

from grid_trading_bot.core.domain.spacing_type import SpacingType
from grid_trading_bot.core.domain.strategy_type import StrategyType

from .exceptions import ConfigValidationError
from .trading_mode import TradingMode


class ConfigValidator:
    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)

    def validate(self, config):
        missing_fields = []
        invalid_fields = []
        missing_fields += self._validate_required_fields(config)
        invalid_fields += self._validate_exchange(config)
        missing_fields += self._validate_pair(config)
        missing_trading_settings, invalid_trading_settings = self._validate_trading_settings(config)
        missing_fields += missing_trading_settings
        invalid_fields += invalid_trading_settings
        missing_grid_settings, invalid_grid_settings = self._validate_grid_strategy(config)
        missing_fields += missing_grid_settings
        invalid_fields += invalid_grid_settings
        invalid_fields += self._validate_limits(config)
        invalid_fields += self._validate_optional_settings(config)
        missing_logging_settings, invalid_logging_settings = self._validate_logging(config)
        missing_fields += missing_logging_settings
        invalid_fields += invalid_logging_settings

        if missing_fields or invalid_fields:
            raise ConfigValidationError(missing_fields=missing_fields, invalid_fields=invalid_fields)

    def _validate_required_fields(self, config):
        required_fields = ["exchange", "pair", "trading_settings", "grid_strategy", "risk_management", "logging"]
        missing_fields = [field for field in required_fields if field not in config]
        if missing_fields:
            self.logger.error(f"Missing required fields: {missing_fields}")
        return missing_fields

    def _validate_exchange(self, config):
        invalid_fields = []
        exchange = config.get("exchange", {})

        if not exchange.get("name"):
            self.logger.error("Exchange name is missing.")
            invalid_fields.append("exchange.name")

        trading_fee = exchange.get("trading_fee")
        if trading_fee is None or not isinstance(trading_fee, float | int) or trading_fee < 0:
            self.logger.error("Invalid or missing trading fee.")
            invalid_fields.append("exchange.trading_fee")

        trading_mode_str = exchange.get("trading_mode")
        if not trading_mode_str:
            invalid_fields.append("exchange.trading_mode")
        else:
            try:
                TradingMode.from_string(trading_mode_str)
            except ValueError:
                invalid_fields.append("exchange.trading_mode")

        return invalid_fields

    def _validate_pair(self, config):
        missing_fields = []
        pair = config.get("pair", {})

        if not pair.get("base_currency"):
            missing_fields.append("pair.base_currency")
        if not pair.get("quote_currency"):
            missing_fields.append("pair.quote_currency")

        if missing_fields:
            self.logger.error(f"Missing pair configuration fields: {missing_fields}")

        return missing_fields

    def _validate_trading_settings(self, config):
        missing_fields = []
        invalid_fields = []
        trading_settings = config.get("trading_settings", {})

        if not trading_settings.get("initial_balance"):
            missing_fields.append("trading_settings.initial_balance")

        # Validate timeframe
        timeframe = trading_settings.get("timeframe")
        valid_timeframes = ["1s", "1m", "3m", "5m", "15m", "30m", "1h", "2h", "6h", "12h", "1d", "1w", "1M"]
        if timeframe not in valid_timeframes:
            self.logger.error(f"Invalid timeframe: {timeframe}. Must be one of {valid_timeframes}.")
            invalid_fields.append("trading_settings.timeframe")

        # Validate period
        period = trading_settings.get("period", {})
        start_date = period.get("start_date")
        end_date = period.get("end_date")

        if not start_date:
            missing_fields.append("trading_settings.period.start_date")
        if not end_date:
            missing_fields.append("trading_settings.period.end_date")

        return missing_fields, invalid_fields

    def _validate_grid_strategy(self, config):
        missing_fields = []
        invalid_fields = []
        grid = config.get("grid_strategy", {})

        grid_type = grid.get("type")
        if grid_type is None:
            missing_fields.append("grid_strategy.type")
        else:
            try:
                StrategyType.from_string(grid_type)

            except ValueError as e:
                self.logger.error(str(e))
                invalid_fields.append("grid_strategy.type")

        spacing = grid.get("spacing")
        if spacing is None:
            missing_fields.append("grid_strategy.spacing")
        else:
            try:
                SpacingType.from_string(spacing)

            except ValueError as e:
                self.logger.error(str(e))
                invalid_fields.append("grid_strategy.spacing")

        num_grids = grid.get("num_grids")
        if num_grids is None:
            missing_fields.append("grid_strategy.num_grids")
        elif not isinstance(num_grids, int) or num_grids <= 0:
            self.logger.error("Grid strategy 'num_grids' must be a positive integer.")
            invalid_fields.append("grid_strategy.num_grids")

        range_ = grid.get("range", {})
        top = range_.get("top")
        bottom = range_.get("bottom")
        if top is None:
            missing_fields.append("grid_strategy.range.top")
        if bottom is None:
            missing_fields.append("grid_strategy.range.bottom")

        if top is not None and bottom is not None:
            if not isinstance(top, int | float) or not isinstance(bottom, int | float):
                self.logger.error("'top' and 'bottom' in 'grid_strategy.range' must be numbers.")
                invalid_fields.append("grid_strategy.range.top")
                invalid_fields.append("grid_strategy.range.bottom")
            elif bottom >= top:
                self.logger.error("'grid_strategy.range.bottom' must be less than 'grid_strategy.range.top'.")
                invalid_fields.append("grid_strategy.range.top")
                invalid_fields.append("grid_strategy.range.bottom")

        return missing_fields, invalid_fields

    def _validate_limits(self, config):
        invalid_fields = []
        limits = config.get("risk_management", {})
        take_profit = limits.get("take_profit", {})
        stop_loss = limits.get("stop_loss", {})

        # Validate take profit
        if not isinstance(take_profit.get("enabled"), bool):
            self.logger.error("Take profit enabled flag must be a boolean.")
            invalid_fields.append("risk_management.take_profit.enabled")

        if take_profit.get("threshold") is None or not isinstance(take_profit.get("threshold"), float | int):
            self.logger.error("Invalid or missing take profit threshold.")
            invalid_fields.append("risk_management.take_profit.threshold")

        # Validate stop loss
        if not isinstance(stop_loss.get("enabled"), bool):
            self.logger.error("Stop loss enabled flag must be a boolean.")
            invalid_fields.append("risk_management.stop_loss.enabled")

        if stop_loss.get("threshold") is None or not isinstance(stop_loss.get("threshold"), float | int):
            self.logger.error("Invalid or missing stop loss threshold.")
            invalid_fields.append("risk_management.stop_loss.threshold")

        return invalid_fields

    def _validate_logging(self, config):
        missing_fields = []
        invalid_fields = []
        logging_settings = config.get("logging", {})

        # Validate log level
        log_level = logging_settings.get("log_level")
        valid_log_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if log_level is None:
            missing_fields.append("logging.log_level")
        elif log_level.upper() not in valid_log_levels:
            self.logger.error(f"Invalid log level: {log_level}. Must be one of {valid_log_levels}.")
            invalid_fields.append("logging.log_level")

        # Validate log to file
        if not isinstance(logging_settings.get("log_to_file"), bool):
            self.logger.error("log_to_file must be a boolean.")
            invalid_fields.append("logging.log_to_file")

        if missing_fields:
            self.logger.error(f"Missing logging fields: {missing_fields}")

        return missing_fields, invalid_fields

    def _validate_optional_settings(self, config):
        invalid_fields = []
        grid_strategy = config.get("grid_strategy", {})

        # 1. Entry settings (can be in root or under grid_strategy)
        entry_settings = config.get("entry_settings") or grid_strategy.get("entry_settings")
        if entry_settings is not None:
            if not isinstance(entry_settings.get("enabled"), bool):
                self.logger.error("entry_settings.enabled must be a boolean.")
                invalid_fields.append("entry_settings.enabled")
            valid_modes = ["immediate", "relative_limit", "rsi_oversold", "price_below"]
            mode = entry_settings.get("mode")
            if mode is not None and mode not in valid_modes:
                self.logger.error(f"Invalid entry_settings.mode: {mode}. Must be one of {valid_modes}.")
                invalid_fields.append("entry_settings.mode")
            offset = entry_settings.get("price_offset_percent")
            if offset is not None and (not isinstance(offset, (int, float)) or offset < 0):
                self.logger.error("entry_settings.price_offset_percent must be a non-negative number.")
                invalid_fields.append("entry_settings.price_offset_percent")

        # 2. Dynamic grid
        dynamic_grid = grid_strategy.get("dynamic_grid")
        if dynamic_grid is not None:
            if not isinstance(dynamic_grid.get("enabled"), bool):
                self.logger.error("dynamic_grid.enabled must be a boolean.")
                invalid_fields.append("grid_strategy.dynamic_grid.enabled")
            valid_dynamic_modes = ["reset", "trailing_up"]
            dynamic_mode = dynamic_grid.get("mode")
            if dynamic_mode is not None and dynamic_mode not in valid_dynamic_modes:
                self.logger.error(f"Invalid dynamic_grid.mode: {dynamic_mode}. Must be one of {valid_dynamic_modes}.")
                invalid_fields.append("grid_strategy.dynamic_grid.mode")

        # 3. Position sizing
        pos_sizing = grid_strategy.get("position_sizing")
        if pos_sizing is not None:
            valid_sizing_types = ["equal", "martingale", "anti_martingale", "dynamic_volatility"]
            sizing_type = pos_sizing.get("type")
            if sizing_type is not None and sizing_type not in valid_sizing_types:
                self.logger.error(f"Invalid position_sizing.type: {sizing_type}. Must be one of {valid_sizing_types}.")
                invalid_fields.append("grid_strategy.position_sizing.type")
            multiplier = pos_sizing.get("multiplier")
            if multiplier is not None and (not isinstance(multiplier, (int, float)) or multiplier < 1.0):
                self.logger.error("position_sizing.multiplier must be a number >= 1.0.")
                invalid_fields.append("grid_strategy.position_sizing.multiplier")

        # 4. Exposure control
        exposure_control = config.get("risk_management", {}).get("exposure_control")
        if exposure_control is not None:
            if not isinstance(exposure_control.get("enabled"), bool):
                self.logger.error("exposure_control.enabled must be a boolean.")
                invalid_fields.append("risk_management.exposure_control.enabled")
            max_ratio = exposure_control.get("max_exposure_ratio")
            if max_ratio is not None and (not isinstance(max_ratio, (int, float)) or max_ratio <= 0):
                self.logger.error("exposure_control.max_exposure_ratio must be a positive number.")
                invalid_fields.append("risk_management.exposure_control.max_exposure_ratio")

        # 5. Trend filter
        trend_filter = config.get("trend_filter") or grid_strategy.get("trend_filter")
        if trend_filter is not None and not isinstance(trend_filter.get("enabled"), bool):
            self.logger.error("trend_filter.enabled must be a boolean.")
            invalid_fields.append("trend_filter.enabled")

        # 6. Trailing SL/TP — a misconfigured trail silently disables the protection
        # the user believes is active, so validate it up front rather than at trigger time.
        risk_management = config.get("risk_management", {})
        for section_name in ("take_profit", "stop_loss"):
            invalid_fields += self._validate_trailing_section(
                risk_management.get(section_name, {}),
                f"risk_management.{section_name}",
            )

        return invalid_fields

    def _validate_trailing_section(self, section: dict, path: str) -> list:
        """
        Validates the trailing block of a take_profit / stop_loss section.

        A trailing configuration that is enabled but carries no usable distance or
        percent can never fire — that must be a startup error, not a silent no-op.
        """
        invalid_fields = []

        if not isinstance(section, dict):
            return invalid_fields

        trailing = section.get("trailing")

        # Flat layout: {"type": "trailing", "trail_distance": ..., "trail_percent": ...}
        if trailing is None:
            if section.get("type") == "trailing" and not (
                section.get("trail_distance") or section.get("trail_percent")
            ):
                self.logger.error(
                    f"{path}.type is 'trailing' but neither 'trail_distance' nor 'trail_percent' is set; "
                    f"the trailing stop could never trigger.",
                )
                invalid_fields.append(f"{path}.trail_distance")
            return invalid_fields

        # Nested layout: {"trailing": {"enabled": ..., "type": ..., "distance": ..., "percent": ...}}
        if not isinstance(trailing, dict):
            self.logger.error(f"{path}.trailing must be an object.")
            invalid_fields.append(f"{path}.trailing")
            return invalid_fields

        if not isinstance(trailing.get("enabled"), bool):
            self.logger.error(f"{path}.trailing.enabled must be a boolean.")
            invalid_fields.append(f"{path}.trailing.enabled")

        trail_type = trailing.get("type")
        valid_trail_types = ["percent", "absolute"]
        if trail_type is not None and trail_type not in valid_trail_types:
            self.logger.error(
                f"Invalid {path}.trailing.type: {trail_type}. Must be one of {valid_trail_types}.",
            )
            invalid_fields.append(f"{path}.trailing.type")

        for key in ("distance", "percent"):
            value = trailing.get(key)
            if value is not None and (not isinstance(value, int | float) or value < 0):
                self.logger.error(f"{path}.trailing.{key} must be a non-negative number.")
                invalid_fields.append(f"{path}.trailing.{key}")

        if trailing.get("enabled") is True:
            required_key = "percent" if trail_type == "percent" else "distance"
            if not trailing.get(required_key):
                self.logger.error(
                    f"{path}.trailing is enabled with type '{trail_type}' but "
                    f"'{required_key}' is missing or zero; the trailing stop could never trigger.",
                )
                invalid_fields.append(f"{path}.trailing.{required_key}")

        return invalid_fields
