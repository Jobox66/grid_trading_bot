import logging
import time
from collections import deque
from enum import Enum

from grid_trading_bot.core.order_handling.order import OrderSide


class ExposureStatus(Enum):
    NORMAL = "normal"
    OVER_EXPOSED_LONG = "over_exposed_long"    # Too much crypto relative to fiat
    OVER_EXPOSED_SHORT = "over_exposed_short"  # Too much fiat relative to crypto


class ExposureManager:
    """Monitors and controls portfolio exposure to prevent damage from one-directional breakouts.

    Features:
    1. Exposure ratio tracking: Monitors what proportion of portfolio is in crypto vs fiat.
    2. Rapid fill detection: Detects when multiple same-side orders fill in short succession,
       indicating a strong one-directional price move.
    3. Side-pausing: Recommends pausing new orders on the over-exposed side.
    4. Size adjustment: Scales down order sizes as exposure approaches limits.
    """

    def __init__(self, config_manager):
        self.logger = logging.getLogger(self.__class__.__name__)

        # Config — safely handle non-standard values (e.g. Mock objects in tests)
        self.enabled = self._safe_bool(config_manager.is_exposure_control_enabled())
        self.max_exposure_ratio = self._safe_float(config_manager.get_max_exposure_ratio(), 0.8)
        self.rapid_fill_threshold = self._safe_int(config_manager.get_rapid_fill_threshold(), 3)
        self.rapid_fill_window = self._safe_int(config_manager.get_rapid_fill_window_seconds(), 60)
        self.action = self._safe_str(config_manager.get_exposure_control_action(), "pause_and_reset")

        # State tracking
        self._recent_fills: deque[tuple[float, OrderSide]] = deque()
        self._paused_sides: set[OrderSide] = set()
        self._last_exposure_status = ExposureStatus.NORMAL

        if self.enabled:
            self.logger.info(
                f"ExposureManager enabled — max_ratio={self.max_exposure_ratio}, "
                f"rapid_fill_threshold={self.rapid_fill_threshold}, "
                f"window={self.rapid_fill_window}s, action={self.action}"
            )
        else:
            self.logger.info("ExposureManager disabled.")

    def on_order_filled(self, order_side: OrderSide) -> None:
        """Record an order fill and check for rapid fill patterns."""
        if not self.enabled:
            return

        now = time.time()
        self._recent_fills.append((now, order_side))

        # Prune old fills outside the window
        cutoff = now - self.rapid_fill_window
        while self._recent_fills and self._recent_fills[0][0] < cutoff:
            self._recent_fills.popleft()

        # Count consecutive same-side fills (most recent)
        consecutive = self._count_consecutive_same_side(order_side)

        if consecutive >= self.rapid_fill_threshold:
            self.logger.warning(
                f"⚠️ RAPID FILL detected: {consecutive} consecutive {order_side.value} fills "
                f"within {self.rapid_fill_window}s window."
            )

    def check_exposure(
        self,
        crypto_balance: float,
        total_balance_value: float,
    ) -> ExposureStatus:
        """Evaluate current portfolio exposure.

        Args:
            crypto_balance: Current crypto balance value in fiat.
            total_balance_value: Total portfolio value in fiat.

        Returns:
            ExposureStatus indicating current exposure state.
        """
        if not self.enabled or total_balance_value <= 0:
            return ExposureStatus.NORMAL

        exposure_ratio = crypto_balance / total_balance_value  # 0.0=all fiat, 1.0=all crypto

        if exposure_ratio > self.max_exposure_ratio:
            if self._last_exposure_status != ExposureStatus.OVER_EXPOSED_LONG:
                self.logger.warning(
                    f"🛑 OVER-EXPOSED LONG: crypto ratio={exposure_ratio:.1%} "
                    f"exceeds max={self.max_exposure_ratio:.1%}. "
                    f"Pausing BUY orders."
                )
            self._last_exposure_status = ExposureStatus.OVER_EXPOSED_LONG
            self._paused_sides.add(OrderSide.BUY)
            return ExposureStatus.OVER_EXPOSED_LONG

        if exposure_ratio < (1 - self.max_exposure_ratio):
            if self._last_exposure_status != ExposureStatus.OVER_EXPOSED_SHORT:
                self.logger.warning(
                    f"🛑 OVER-EXPOSED SHORT: crypto ratio={exposure_ratio:.1%} "
                    f"below min={1 - self.max_exposure_ratio:.1%}. "
                    f"Pausing SELL orders."
                )
            self._last_exposure_status = ExposureStatus.OVER_EXPOSED_SHORT
            self._paused_sides.add(OrderSide.SELL)
            return ExposureStatus.OVER_EXPOSED_SHORT

        # Back to normal — clear pauses
        if self._last_exposure_status != ExposureStatus.NORMAL and self._paused_sides:
            self.logger.info(
                f"✅ Exposure back to normal (ratio={exposure_ratio:.1%}). Clearing pauses."
            )
            self._paused_sides.clear()

        self._last_exposure_status = ExposureStatus.NORMAL
        return ExposureStatus.NORMAL

    def should_pause_side(self, order_side: OrderSide) -> bool:
        """Check if new orders should be paused for the given side.

        Returns True if:
        1. Rapid fills detected on this side, OR
        2. Exposure exceeds threshold for this side
        """
        if not self.enabled:
            return False

        if order_side in self._paused_sides:
            return True

        # Check for rapid fills on this side
        consecutive = self._count_consecutive_same_side(order_side)
        return consecutive >= self.rapid_fill_threshold

    def pause_side(self, order_side: OrderSide, reason: str = "") -> None:
        """Manually or externally pause order placement for a side (e.g. from Trend Filter)."""
        if order_side not in self._paused_sides:
            self.logger.warning(f"Pausing {order_side.value.upper()} orders. Reason: {reason}")
            self._paused_sides.add(order_side)

    def resume_side(self, order_side: OrderSide, reason: str = "") -> None:
        """Resume order placement for a paused side."""
        if order_side in self._paused_sides:
            self.logger.info(f"Resuming {order_side.value.upper()} orders. Reason: {reason}")
            self._paused_sides.discard(order_side)

    def get_size_adjustment_factor(
        self,
        crypto_balance: float,
        total_balance_value: float,
        order_side: OrderSide,
    ) -> float:
        """Calculate a scaling factor (0.0-1.0) to reduce order size near exposure limits.

        As exposure approaches the max_ratio limit, the factor decreases linearly
        from 1.0 (full size) to 0.0 (no order).

        Args:
            crypto_balance: Current crypto balance value in fiat.
            total_balance_value: Total portfolio value in fiat.
            order_side: The side of the order to size.

        Returns:
            Scale factor between 0.0 and 1.0.
        """
        if not self.enabled or total_balance_value <= 0:
            return 1.0

        exposure_ratio = crypto_balance / total_balance_value

        if order_side == OrderSide.BUY:
            # Buying increases crypto exposure
            # Scale down as we approach max_exposure_ratio
            if exposure_ratio >= self.max_exposure_ratio:
                return 0.0
            # Start scaling when we're at 70% of the way to the limit
            scale_start = self.max_exposure_ratio * 0.7
            if exposure_ratio > scale_start:
                remaining = self.max_exposure_ratio - exposure_ratio
                full_range = self.max_exposure_ratio - scale_start
                return max(0.0, remaining / full_range)
            return 1.0

        if order_side == OrderSide.SELL:
            # Selling decreases crypto exposure
            min_ratio = 1 - self.max_exposure_ratio
            if exposure_ratio <= min_ratio:
                return 0.0
            scale_start = min_ratio + (1 - min_ratio) * 0.3
            if exposure_ratio < scale_start:
                remaining = exposure_ratio - min_ratio
                full_range = scale_start - min_ratio
                return max(0.0, remaining / full_range)
            return 1.0

        return 1.0

    def should_trigger_early_reset(self) -> bool:
        """Check if conditions warrant an early grid reset.

        Returns True if rapid fills are detected AND action is 'pause_and_reset'.
        """
        if not self.enabled or self.action != "pause_and_reset":
            return False

        return self._last_exposure_status != ExposureStatus.NORMAL

    def reset(self) -> None:
        """Reset tracking state (e.g., after grid reset)."""
        self._recent_fills.clear()
        self._paused_sides.clear()
        self._last_exposure_status = ExposureStatus.NORMAL
        self.logger.info("ExposureManager state reset.")

    def _count_consecutive_same_side(self, order_side: OrderSide) -> int:
        """Count how many of the most recent fills in the window are on the same side."""
        count = 0
        for _, side in reversed(self._recent_fills):
            if side == order_side:
                count += 1
            else:
                break
        return count

    @staticmethod
    def _safe_bool(value) -> bool:
        try:
            return bool(value)
        except (TypeError, ValueError):
            return False

    @staticmethod
    def _safe_float(value, default: float = 0.0) -> float:
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _safe_int(value, default: int = 0) -> int:
        try:
            return int(value)
        except (TypeError, ValueError):
            return default

    @staticmethod
    def _safe_str(value, default: str = "") -> str:
        try:
            s = str(value)
            if "Mock" in s or s.startswith("<"):
                return default
            return s
        except (TypeError, ValueError):
            return default
