"""Tests for yfinance history normalization."""
import unittest

import pandas as pd

from data.market_data import normalize_yfinance_history


class YahooHistoryNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.index = pd.date_range("2024-01-01", periods=3, freq="D")
        self.values = {
            "Open": [3900.0, 3910.0, 3920.0],
            "High": [3950.0, 3960.0, 3970.0],
            "Low": [3880.0, 3890.0, 3900.0],
            "Close": [3920.0, 3930.0, 3940.0],
            "Volume": [100, 110, 120],
        }

    def test_price_ticker_multiindex_is_normalized(self):
        frame = pd.DataFrame(
            {(field, "COP=X"): values for field, values in self.values.items()},
            index=self.index,
        )
        result = normalize_yfinance_history(frame)
        self.assertEqual(list(result.columns), ["open", "high", "low", "close", "volume"])
        self.assertEqual(float(result["close"].iloc[-1]), 3940.0)

    def test_ticker_price_multiindex_is_normalized(self):
        frame = pd.DataFrame(
            {("COP=X", field): values for field, values in self.values.items()},
            index=self.index,
        )
        result = normalize_yfinance_history(frame)
        self.assertEqual(list(result.columns), ["open", "high", "low", "close", "volume"])

    def test_single_level_columns_are_normalized(self):
        frame = pd.DataFrame(self.values, index=self.index)
        result = normalize_yfinance_history(frame)
        self.assertEqual(list(result.columns), ["open", "high", "low", "close", "volume"])

    def test_missing_ohlc_field_is_rejected(self):
        frame = pd.DataFrame(
            {key: value for key, value in self.values.items() if key != "Low"},
            index=self.index,
        )
        with self.assertRaisesRegex(ValueError, "OHLC completo"):
            normalize_yfinance_history(frame)

    def test_duplicate_field_is_rejected(self):
        frame = pd.DataFrame(
            [[3900, 3901, 3950, 3880, 3920]] * 3,
            index=self.index,
            columns=[("Open", "COP=X"), ("COP=X", "Open"), ("High", "COP=X"),
                     ("Low", "COP=X"), ("Close", "COP=X")],
        )
        with self.assertRaisesRegex(ValueError, "más de una vez"):
            normalize_yfinance_history(frame)

    def test_duplicate_dates_are_not_silently_removed(self):
        frame = pd.DataFrame(self.values, index=[self.index[0], self.index[0], self.index[2]])
        result = normalize_yfinance_history(frame)
        self.assertTrue(result.index.has_duplicates)

    def test_empty_download_returns_empty_canonical_frame(self):
        result = normalize_yfinance_history(pd.DataFrame())
        self.assertTrue(result.empty)
        self.assertEqual(list(result.columns), ["open", "high", "low", "close", "volume"])


if __name__ == "__main__":
    unittest.main()
