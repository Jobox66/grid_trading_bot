import numpy as np
import pandas as pd
import pytest

from grid_trading_bot.core.indicators.indicator_calculator import IndicatorCalculator


class TestIndicatorCalculator:
    @pytest.fixture
    def sample_ohlcv_data(self):
        # Create 60 candles of synthetic data
        np.random.seed(42)
        n = 60
        base_price = 100.0
        returns = np.random.normal(0.001, 0.02, n)
        close = base_price * np.cumprod(1 + returns)
        high = close * (1 + np.random.uniform(0.005, 0.015, n))
        low = close * (1 - np.random.uniform(0.005, 0.015, n))
        open_p = close * (1 + np.random.uniform(-0.005, 0.005, n))
        volume = np.random.uniform(10, 100, n)

        return pd.DataFrame(
            {
                "timestamp": pd.date_range("2026-01-01", periods=n, freq="1h"),
                "open": open_p,
                "high": high,
                "low": low,
                "close": close,
                "volume": volume,
            }
        )

    def test_calculate_atr_valid(self, sample_ohlcv_data):
        calc = IndicatorCalculator()
        atr = calc.calculate_atr(sample_ohlcv_data, period=14)
        assert atr is not None
        assert atr > 0

    def test_calculate_atr_insufficient_data(self):
        calc = IndicatorCalculator()
        short_df = pd.DataFrame({"high": [10, 11], "low": [9, 10], "close": [9.5, 10.5]})
        assert calc.calculate_atr(short_df, period=14) is None

    def test_calculate_rsi_valid(self, sample_ohlcv_data):
        calc = IndicatorCalculator()
        rsi = calc.calculate_rsi(sample_ohlcv_data, period=14)
        assert rsi is not None
        assert 0 <= rsi <= 100

    def test_calculate_sma_valid(self, sample_ohlcv_data):
        calc = IndicatorCalculator()
        sma = calc.calculate_sma(sample_ohlcv_data, period=20)
        assert sma is not None
        assert sma > 0

    def test_calculate_ema_valid(self, sample_ohlcv_data):
        calc = IndicatorCalculator()
        ema = calc.calculate_ema(sample_ohlcv_data, period=20)
        assert ema is not None
        assert ema > 0
