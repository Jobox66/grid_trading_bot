import logging
from enum import Enum


class PositionSizingType(Enum):
    EQUAL = "equal"
    MARTINGALE = "martingale"
    ANTI_MARTINGALE = "anti_martingale"
    DYNAMIC_VOLATILITY = "dynamic_volatility"

    @classmethod
    def from_string(cls, value: str) -> "PositionSizingType":
        try:
            return cls(value.lower())
        except ValueError:
            valid = [e.value for e in cls]
            msg = f"Invalid position sizing type: '{value}'. Valid: {valid}"
            raise ValueError(msg)


class PositionSizer:
    """Calculates order size per grid level based on the selected sizing strategy.

    Strategies:
    - EQUAL: All grid levels get the same order size (default, matches existing behavior).
    - MARTINGALE: Increase order size for grids farther from center price.
                  Useful for aggressive DCA / mean-reversion strategies.
    - ANTI_MARTINGALE: Decrease order size for grids farther from center.
                       Reduces exposure at extreme price levels (safer).
    - DYNAMIC_VOLATILITY: Adjust order size based on market volatility (ATR).
                          High Volatility -> Smaller Size.
                          Low Volatility -> Larger Size.
    """

    def __init__(
        self,
        sizing_type: PositionSizingType = PositionSizingType.EQUAL,
        multiplier: float = 1.5,
        volatility_settings: dict | None = None,
    ):
        self.logger = logging.getLogger(self.__class__.__name__)
        self.sizing_type = sizing_type
        self.multiplier = max(1.0, multiplier)  # Ensure multiplier >= 1.0
        self.volatility_settings = volatility_settings or {}

        # Parse volatility settings
        self.min_lot_multiplier = self.volatility_settings.get("min_lot_multiplier", 0.5)
        self.max_lot_multiplier = self.volatility_settings.get("max_lot_multiplier", 2.0)

        self.logger.info(
            f"PositionSizer initialized — type={self.sizing_type.value}, "
            f"multiplier={self.multiplier}, vol_settings={self.volatility_settings}"
        )

    def calculate_order_size(
        self,
        total_balance: float,
        current_price: float,
        num_grid_levels: int,
        grid_index: int,
        volatility_scalar: float = 1.0,
    ) -> float:
        """Calculate order size for a specific grid level.

        Args:
            total_balance: Total portfolio value in fiat.
            current_price: Current market price.
            num_grid_levels: Total number of grid levels.
            grid_index: Distance index from center (0 = closest to center).
            volatility_scalar: Scaling factor derived from volatility (Ref_ATR / Current_ATR).
                               Default is 1.0 (no change).

        Returns:
            Order size in base currency (crypto units).
        """
        if num_grid_levels <= 0 or current_price <= 0:
            return 0.0

        base_size = total_balance / num_grid_levels / current_price

        if self.sizing_type == PositionSizingType.EQUAL:
            return base_size

        if self.sizing_type == PositionSizingType.MARTINGALE:
            # Increase size for levels farther from center
            scaled = base_size * (self.multiplier ** grid_index)
            self.logger.debug(
                f"Martingale sizing: index={grid_index}, base={base_size:.8f}, "
                f"scaled={scaled:.8f} (x{self.multiplier ** grid_index:.2f})"
            )
            return scaled

        if self.sizing_type == PositionSizingType.ANTI_MARTINGALE:
            # Decrease size for levels farther from center
            scaled = base_size / (self.multiplier ** grid_index)
            self.logger.debug(
                f"Anti-martingale sizing: index={grid_index}, base={base_size:.8f}, "
                f"scaled={scaled:.8f} (x{1 / self.multiplier ** grid_index:.2f})"
            )
            return scaled

        if self.sizing_type == PositionSizingType.DYNAMIC_VOLATILITY:
            # Adjust base size by volatility scalar
            # Clamp the scalar between min and max multipliers
            final_scalar = max(self.min_lot_multiplier, min(volatility_scalar, self.max_lot_multiplier))
            
            scaled = base_size * final_scalar
            self.logger.info(
                f"Dynamic Volatility sizing: base={base_size:.8f}, raw_scalar={volatility_scalar:.2f}, "
                f"final_scalar={final_scalar:.2f}, scaled={scaled:.8f}"
            )
            return scaled

        return base_size

    @classmethod
    def from_config(cls, config_manager) -> "PositionSizer":
        """Factory method to create a PositionSizer from configuration."""
        sizing_type_str = config_manager.get_position_sizing_type()
        raw_multiplier = config_manager.get_position_sizing_multiplier()
        cfg = getattr(config_manager, "config", {})
        if not isinstance(cfg, dict):
            cfg = {}
        volatility_settings = cfg.get("grid_strategy", {}).get("position_sizing", {}).get("volatility_settings", {})

        try:
            multiplier = float(raw_multiplier)
        except (TypeError, ValueError):
            multiplier = 1.5

        try:
            sizing_type = PositionSizingType.from_string(sizing_type_str)
        except (ValueError, TypeError, AttributeError):
            logging.getLogger("PositionSizer").warning(
                f"Invalid position sizing type '{sizing_type_str}', defaulting to 'equal'."
            )
            sizing_type = PositionSizingType.EQUAL

        return cls(
            sizing_type=sizing_type,
            multiplier=multiplier,
            volatility_settings=volatility_settings
        )
