import logging
import pandas as pd
import numpy as np


class IndicatorCalculator:
    """
    Utility class to calculate technical indicators from OHLCV data.
    """

    def __init__(self):
        self.logger = logging.getLogger(self.__class__.__name__)

    def calculate_atr(self, df: pd.DataFrame, period: int = 14) -> float | None:
        """
        Calculate the Average True Range (ATR) for the given DataFrame.

        Args:
            df: DataFrame containing 'high', 'low', 'close' columns.
            period: The period for ATR calculation.

        Returns:
            The latest ATR value, or None if calculation fails.
        """
        try:
            if df.empty or len(df) < period + 1:
                self.logger.warning(
                    f"Insufficient data for ATR calculation. Required: {period + 1}, Available: {len(df)}"
                )
                return None

            # Calculate True Range (TR)
            high = df['high']
            low = df['low']
            close = df['close']
            
            # TR = max(high - low, abs(high - close_prev), abs(low - close_prev))
            # Pandas shift(1) gives the previous close
            prev_close = close.shift(1)
            
            tr1 = high - low
            tr2 = (high - prev_close).abs()
            tr3 = (low - prev_close).abs()
            
            tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
            
            # Calculate ATR using Wilder's Smoothing (RMA)
            # RMA is equivalent to EMA with alpha = 1 / period
            atr = tr.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
            
            latest_atr = atr.iloc[-1]
            
            if pd.isna(latest_atr):
                 logging.warning("Calculated ATR is NaN.")
                 return None

            return float(latest_atr)

        except Exception as e:
            self.logger.error(f"Error calculating ATR: {e}", exc_info=True)
            return None

    def calculate_rsi(self, df: pd.DataFrame, period: int = 14) -> float | None:
        """
        Calculate the Relative Strength Index (RSI).

        Args:
            df: DataFrame containing 'close' column.
            period: The period for RSI calculation.
            
        Returns:
            The latest RSI value, or None if calculation fails.
        """
        try:
           if df.empty or len(df) < period + 1:
                return None
           
           delta = df['close'].diff()
           gain = (delta.where(delta > 0, 0)).fillna(0)
           loss = (-delta.where(delta < 0, 0)).fillna(0)
           
           avg_gain = gain.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
           avg_loss = loss.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
           
           rs = avg_gain / avg_loss
           rsi = 100 - (100 / (1 + rs))
           
           return float(rsi.iloc[-1])

        except Exception as e:
            self.logger.error(f"Error calculating RSI: {e}", exc_info=True)
            return None

    def calculate_sma(self, df: pd.DataFrame, period: int = 200) -> float | None:
        """
        Calculate Simple Moving Average (SMA).
        """
        try:
            if df.empty or len(df) < period:
                return None
            
            sma = df['close'].rolling(window=period).mean()
            return float(sma.iloc[-1])
        except Exception as e:
            self.logger.error(f"Error calculating SMA: {e}", exc_info=True)
            return None

    def calculate_ema(self, df: pd.DataFrame, period: int = 50) -> float | None:
        """
        Calculate Exponential Moving Average (EMA).
        """
        try:
            if df.empty or len(df) < period:
                return None

            ema = df['close'].ewm(span=period, adjust=False).mean()
            return float(ema.iloc[-1])
        except Exception as e:
            self.logger.error(f"Error calculating EMA: {e}", exc_info=True)
            return None
