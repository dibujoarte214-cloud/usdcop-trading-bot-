import unittest

import numpy as np
import pandas as pd

from data.technical import calculate_indicators


class TechnicalIndicatorTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2025-01-01", periods=260, freq="B", tz="UTC")
        close = np.linspace(3900, 4200, len(dates))
        self.data = pd.DataFrame(
            {
                "open": close - 2,
                "high": close + 5,
                "low": close - 5,
                "close": close,
                "volume": 1000,
            },
            index=dates,
        )

    def test_calculates_required_technical_indicators(self):
        result = calculate_indicators(self.data)
        expected = {
            "ema20", "ema50", "ema200", "rsi", "macd", "macd_signal",
            "atr14", "bb_upper", "bb_mid", "bb_lower", "bb_width_pct",
            "volatility20_pct", "support20", "resistance20",
            "breakout_up", "breakout_down",
        }
        self.assertTrue(expected.issubset(result.columns))
        self.assertTrue(np.isfinite(result[list(expected - {"breakout_up", "breakout_down"})].to_numpy()).all())
        self.assertTrue((result["atr14"] > 0).all())
        self.assertTrue((result["bb_upper"] >= result["bb_mid"]).all())
        self.assertTrue((result["bb_mid"] >= result["bb_lower"]).all())

    def test_support_and_resistance_exclude_current_session(self):
        result = calculate_indicators(self.data)
        row = result.iloc[-1]
        previous = self.data.iloc[-21:-1]
        self.assertEqual(row["support20"], previous["low"].min())
        self.assertEqual(row["resistance20"], previous["high"].max())

    def test_rejects_missing_ohlc_columns(self):
        with self.assertRaises(ValueError):
            calculate_indicators(self.data[["open", "close"]])

    def test_rejects_non_finite_prices(self):
        broken = self.data.copy()
        broken.iloc[220, broken.columns.get_loc("close")] = float("inf")
        with self.assertRaises(ValueError):
            calculate_indicators(broken)

    def test_rejects_duplicate_timestamps(self):
        broken = pd.concat([self.data, self.data.iloc[[-1]]])
        with self.assertRaisesRegex(ValueError, "fechas duplicadas"):
            calculate_indicators(broken)

    def test_rejects_inconsistent_ohlc(self):
        broken = self.data.copy()
        broken.iloc[220, broken.columns.get_loc("high")] = 1
        with self.assertRaises(ValueError):
            calculate_indicators(broken)


if __name__ == "__main__":
    unittest.main()
