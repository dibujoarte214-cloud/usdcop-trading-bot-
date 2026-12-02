import unittest
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from data.close_series import calculate_close_indicators, close_technical_score, validate_close_series


class CloseSeriesTests(unittest.TestCase):
    def setUp(self):
        self.index = pd.date_range("2020-01-01", periods=500, freq="B", tz="UTC")
        self.data = pd.DataFrame({"close": np.linspace(3400, 3900, len(self.index))}, index=self.index)

    def test_close_only_validation_accepts_reference_series(self):
        report = validate_close_series(self.data, now=datetime(2021, 12, 1, tzinfo=timezone.utc))
        self.assertEqual(report.status, "OK")

    def test_close_only_validation_rejects_duplicates_and_bad_prices(self):
        duplicate = pd.concat([self.data, self.data.iloc[[-1]]])
        self.assertEqual(validate_close_series(duplicate).status, "REJECTED")
        bad = self.data.copy()
        bad.iloc[-1, 0] = 0
        self.assertEqual(validate_close_series(bad).status, "REJECTED")

    def test_stale_data_is_rejected(self):
        report = validate_close_series(self.data, now=datetime(2025, 1, 1, tzinfo=timezone.utc))
        self.assertEqual(report.status, "REJECTED")

    def test_indicators_do_not_create_ohlc(self):
        result = calculate_close_indicators(self.data)
        self.assertFalse({"open", "high", "low"}.intersection(result.columns))
        self.assertTrue({"ema20", "ema50", "ema200", "rsi14", "macd", "macd_signal"}.issubset(result.columns))
        self.assertGreaterEqual(close_technical_score(result.iloc[-1]), -5)
        self.assertLessEqual(close_technical_score(result.iloc[-1]), 5)

    def test_invalid_series_fails_closed(self):
        with self.assertRaises(ValueError):
            calculate_close_indicators(pd.DataFrame({"close": [1, np.nan]}))


if __name__ == "__main__":
    unittest.main()
