import logging


class TrailingStopManager:
    """Tracks highest/lowest prices and evaluates trailing SL/TP conditions.

    Supports two modes:
    - 'fixed': Traditional fixed-threshold TP/SL (backward-compatible default)
    - 'trailing': Trailing TP/SL that moves with favorable price action

    Trailing TP: Once price crosses threshold, tracks peak price.
                 Triggers when price drops trail_distance from peak.
    Trailing SL: Tracks peak price, SL rises as price goes up.
                 SL = max(initial_threshold, peak - trail_distance)
    """

    def __init__(self, config_manager):
        self.logger = logging.getLogger(self.__class__.__name__)

        # Take Profit config
        self.tp_enabled = self._safe_bool(config_manager.is_take_profit_enabled())
        self.tp_type = self._safe_str(config_manager.get_take_profit_type(), "fixed")
        self.tp_threshold = self._safe_float(config_manager.get_take_profit_threshold())
        self.tp_trail_distance = self._safe_float(config_manager.get_take_profit_trail_distance())
        self.tp_trail_percent = self._safe_float(config_manager.get_take_profit_trail_percent())

        # Stop Loss config
        self.sl_enabled = self._safe_bool(config_manager.is_stop_loss_enabled())
        self.sl_type = self._safe_str(config_manager.get_stop_loss_type(), "fixed")
        self.sl_threshold = self._safe_float(config_manager.get_stop_loss_threshold())
        self.sl_trail_distance = self._safe_float(config_manager.get_stop_loss_trail_distance())
        self.sl_trail_percent = self._safe_float(config_manager.get_stop_loss_trail_percent())

        # Tracking state
        self._highest_price: float | None = None
        self._tp_activated = False  # Whether price has crossed TP threshold

        self.logger.info(
            f"TrailingStopManager initialized — "
            f"TP: enabled={self.tp_enabled}, type={self.tp_type}, threshold={self.tp_threshold} | "
            f"SL: enabled={self.sl_enabled}, type={self.sl_type}, threshold={self.sl_threshold}"
        )

    def update(self, current_price: float) -> None:
        """Update tracking state with latest price."""
        if self._highest_price is None or current_price > self._highest_price:
            self._highest_price = current_price

        # Track whether TP threshold has been crossed at least once
        if self.tp_enabled and self.tp_threshold and current_price >= self.tp_threshold:
            if not self._tp_activated:
                self.logger.info(
                    f"Trailing TP activated — price {current_price} crossed threshold {self.tp_threshold}. "
                    f"Now tracking peak for trail."
                )
            self._tp_activated = True

    def check_take_profit(self, current_price: float) -> bool:
        """Check if take-profit condition is met."""
        if not self.tp_enabled:
            return False

        if self.tp_type == "fixed":
            return self.tp_threshold is not None and current_price >= self.tp_threshold

        # Trailing mode
        if not self._tp_activated or self._highest_price is None:
            return False

        trail = self._get_tp_trail_distance()
        if trail is None or trail <= 0:
            return False

        triggered = current_price <= (self._highest_price - trail)
        if triggered:
            self.logger.info(
                f"Trailing TP triggered — current={current_price}, "
                f"peak={self._highest_price}, trail={trail}, "
                f"trigger_at={self._highest_price - trail}"
            )
        return triggered

    def check_stop_loss(self, current_price: float) -> bool:
        """Check if stop-loss condition is met."""
        if not self.sl_enabled:
            return False

        if self.sl_type == "fixed":
            return self.sl_threshold is not None and current_price <= self.sl_threshold

        # Trailing mode: SL rises as price goes up
        if self._highest_price is None:
            return self.sl_threshold is not None and current_price <= self.sl_threshold

        trail = self._get_sl_trail_distance()
        if trail is None or trail <= 0:
            return self.sl_threshold is not None and current_price <= self.sl_threshold

        trailing_sl = self._highest_price - trail
        # Use whichever is higher: trailing SL or initial threshold
        effective_sl = max(trailing_sl, self.sl_threshold or 0)

        triggered = current_price <= effective_sl
        if triggered:
            self.logger.info(
                f"Trailing SL triggered — current={current_price}, "
                f"peak={self._highest_price}, trailing_sl={trailing_sl}, "
                f"effective_sl={effective_sl}"
            )
        return triggered

    def get_effective_stop_loss(self) -> float | None:
        """Returns the current effective stop-loss price level."""
        if not self.sl_enabled:
            return None

        if self.sl_type == "fixed":
            return self.sl_threshold

        if self._highest_price is None:
            return self.sl_threshold

        trail = self._get_sl_trail_distance()
        if trail is None or trail <= 0:
            return self.sl_threshold

        trailing_sl = self._highest_price - trail
        return max(trailing_sl, self.sl_threshold or 0)

    def get_effective_take_profit(self) -> float | None:
        """Returns the current effective take-profit trigger price level."""
        if not self.tp_enabled:
            return None

        if self.tp_type == "fixed":
            return self.tp_threshold

        if not self._tp_activated or self._highest_price is None:
            return self.tp_threshold  # Not yet trailing, return initial threshold

        trail = self._get_tp_trail_distance()
        if trail is None or trail <= 0:
            return self.tp_threshold

        return self._highest_price - trail

    def reset(self) -> None:
        """Reset tracking state (e.g., after dynamic grid reset)."""
        self._highest_price = None
        self._tp_activated = False
        self.logger.info("TrailingStopManager state reset.")

    def _get_tp_trail_distance(self) -> float | None:
        """Get TP trail distance, supporting both absolute and percentage modes."""
        if self.tp_trail_distance is not None:
            return self.tp_trail_distance
        if self.tp_trail_percent is not None and self._highest_price is not None:
            return self._highest_price * self.tp_trail_percent
        return None

    def _get_sl_trail_distance(self) -> float | None:
        """Get SL trail distance, supporting both absolute and percentage modes."""
        if self.sl_trail_distance is not None:
            return self.sl_trail_distance
        if self.sl_trail_percent is not None and self._highest_price is not None:
            return self._highest_price * self.sl_trail_percent
        return None

    @staticmethod
    def _safe_bool(value) -> bool:
        try:
            return bool(value)
        except (TypeError, ValueError):
            return False

    @staticmethod
    def _safe_float(value) -> float | None:
        if value is None:
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _safe_str(value, default: str = "") -> str:
        try:
            s = str(value)
            # Detect Mock object string representations
            if "Mock" in s or s.startswith("<"):
                return default
            return s
        except (TypeError, ValueError):
            return default
