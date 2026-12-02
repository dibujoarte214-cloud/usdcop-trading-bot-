"""Unit tests for data.quality."""
import unittest
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from data.quality import validate_market_data


class MarketDataQualityTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
        dates = pd.date_range("2026-11-20", periods=10, freq="D", tz="UTC")
        self.valid = pd.DataFrame(
            {
                "open": [3900.0] * 10,
                "high": [3920.0] * 10,
                "low": [3880.0] * 10,
                "close": [3910.0] * 10,
            },
            index=dates,
        )

    def test_empty_data_is_rejected(self):
        report = validate_market_data(pd.DataFrame(), now=self.now)
        self.assertEqual(report.status, "REJECTED")
        self.assertFalse(report.is_usable)

    def test_missing_close_is_rejected(self):
        report = validate_market_data(self.valid.drop(columns=["close"]), now=self.now)
        self.assertEqual(report.status, "REJECTED")

    def test_missing_ohlc_column_is_rejected(self):
        incomplete = self.valid.drop(columns=["high"])
        report = validate_market_data(incomplete, now=self.now)
        self.assertEqual(report.status, "REJECTED")
        self.assertTrue(any("OHLC obligatorias" in issue for issue in report.issues))

    def test_duplicate_dates_are_rejected(self):
        duplicated = pd.concat([self.valid, self.valid.iloc[[-1]]])
        report = validate_market_data(duplicated, now=self.now)
        self.assertEqual(report.status, "REJECTED")
        self.assertTrue(any("duplicadas" in issue for issue in report.issues))

    def test_non_positive_close_is_rejected(self):
        invalid = self.valid.copy()
        invalid.iloc[-1, invalid.columns.get_loc("close")] = 0
        report = validate_market_data(invalid, now=self.now)
        self.assertEqual(report.status, "REJECTED")

    def test_non_finite_close_is_rejected(self):
        for value in (np.inf, -np.inf):
            invalid = self.valid.copy()
            invalid.iloc[-1, invalid.columns.get_loc("close")] = value
            report = validate_market_data(invalid, now=self.now)
            with self.subTest(value=value):
                self.assertEqual(report.status, "REJECTED")
                self.assertTrue(any("no finitos" in issue for issue in report.issues))

    def test_non_finite_ohlc_is_rejected(self):
        invalid = self.valid.copy()
        invalid.iloc[-1, invalid.columns.get_loc("high")] = np.inf
        report = validate_market_data(invalid, now=self.now)
        self.assertEqual(report.status, "REJECTED")
        self.assertTrue(any("no finitos" in issue for issue in report.issues))

    def test_stale_data_is_rejected(self):
        old = self.valid.copy()
        old.index = old.index - pd.Timedelta(days=20)
        report = validate_market_data(old, now=self.now, min_rows=5)
        self.assertEqual(report.status, "REJECTED")
        self.assertFalse(report.is_usable)
        self.assertTrue(any("bloquean las señales" in issue for issue in report.issues))

    def test_inconsistent_ohlc_is_rejected(self):
        invalid = self.valid.copy()
        invalid.iloc[-1, invalid.columns.get_loc("high")] = 3800
        report = validate_market_data(invalid, now=self.now)
        self.assertEqual(report.status, "REJECTED")
        self.assertTrue(any("incoherentes" in issue for issue in report.issues))

    def test_unsorted_dates_are_warning_not_silent_mutation(self):
        unsorted = self.valid.iloc[::-1]
        report = validate_market_data(unsorted, now=self.now)
        self.assertEqual(report.status, "WARNING")
        self.assertTrue(any("no están ordenadas" in warning for warning in report.warnings))
        self.assertTrue(report.is_usable)

    def test_history_below_ema200_stabilization_threshold_is_warning(self):
        report = validate_market_data(self.valid, now=self.now, min_rows=1000)
        self.assertEqual(report.status, "WARNING")
        self.assertTrue(any("al menos 1000" in warning for warning in report.warnings))

    def test_short_history_is_warning(self):
        report = validate_market_data(self.valid, now=self.now, min_rows=200)
        self.assertEqual(report.status, "WARNING")
        self.assertTrue(report.is_usable)


if __name__ == "__main__":
    unittest.main()
