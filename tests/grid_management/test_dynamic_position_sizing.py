import pytest
from grid_trading_bot.core.grid_management.position_sizing import PositionSizer, PositionSizingType

class TestDynamicPositionSizing:
    
    @pytest.fixture
    def sizer(self):
        vol_settings = {
            "min_lot_multiplier": 0.5,
            "max_lot_multiplier": 2.0
        }
        return PositionSizer(
            sizing_type=PositionSizingType.DYNAMIC_VOLATILITY, 
            volatility_settings=vol_settings
        )

    def test_base_sizing_dynamic(self, sizer):
        # Base size = 10000 / 5 / 100 = 20
        # Scalar = 1.0 -> no change
        size = sizer.calculate_order_size(
            total_balance=10000,
            current_price=100,
            num_grid_levels=5,
            grid_index=0,
            volatility_scalar=1.0
        )
        assert size == 20.0

    def test_high_volatility_scaling(self, sizer):
        # High Volatility -> Scalar < 1.0 (e.g., Ref=500, Current=1000 -> Scalar=0.5)
        # Wait, my logic in PositionSizer was: scaled = base_size * scalar
        # And in OrderManager: scalar = ref_atr / current_atr
        # So if Current ATR (1000) > Ref ATR (500) -> scalar = 0.5
        # Size should be HALVED.
        
        size = sizer.calculate_order_size(
            total_balance=10000,
            current_price=100,
            num_grid_levels=5,
            grid_index=0,
            volatility_scalar=0.5
        )
        assert size == 10.0  # 20 * 0.5

    def test_low_volatility_scaling(self, sizer):
        # Low Volatility -> Scalar > 1.0 (e.g., Ref=500, Current=250 -> Scalar=2.0)
        # Size should be DOUBLED.
        
        size = sizer.calculate_order_size(
            total_balance=10000,
            current_price=100,
            num_grid_levels=5,
            grid_index=0,
            volatility_scalar=2.0
        )
        assert size == 40.0 # 20 * 2.0

    def test_clamping_max(self, sizer):
        # Scalar 3.0 -> Should clamp to max_multiplier 2.0
        size = sizer.calculate_order_size(
            total_balance=10000,
            current_price=100,
            num_grid_levels=5,
            grid_index=0,
            volatility_scalar=3.0
        )
        assert size == 40.0 # 20 * 2.0 (Max limit)

    def test_clamping_min(self, sizer):
        # Scalar 0.1 -> Should clamp to min_multiplier 0.5
        size = sizer.calculate_order_size(
            total_balance=10000,
            current_price=100,
            num_grid_levels=5,
            grid_index=0,
            volatility_scalar=0.1
        )
        assert size == 10.0 # 20 * 0.5 (Min limit)
