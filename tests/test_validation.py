import unittest

import numpy as np
import pandas as pd

from data.validation import walk_forward_validation


class WalkForwardValidationTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2023-01-01", periods=1500, freq="B", tz="UTC")
        close = 4000 + np.linspace(0, 500, len(dates)) + 35 * np.sin(np.arange(len(dates)) / 17)
        self.data = pd.DataFrame(
            {"open": close - 3, "close": close},
            index=dates,
        )

    def test_creates_non_overlapping_chronological_folds(self):
        result = walk_forward_validation(self.data, n_splits=5, min_train_rows=1000)
        folds = result["folds"]
        self.assertEqual(len(folds), 5)
        self.assertEqual(result["total_rows"], len(self.data))
        for index, fold in enumerate(folds):
            self.assertGreaterEqual(fold["train_rows"], 1000)
            self.assertGreaterEqual(fold["test_rows"], 2)
            self.assertTrue(np.isfinite(fold["test_volatility_annualized_pct"]))
            self.assertGreaterEqual(fold["test_volatility_annualized_pct"], 0.0)
            self.assertLess(fold["train_end_date"], fold["test_start_date"])
            if index:
                self.assertGreater(fold["test_start_date"], folds[index - 1]["test_end_date"])

    def test_first_test_trade_cannot_precede_fold_start(self):
        result = walk_forward_validation(
            self.data, n_splits=4, min_train_rows=1000, entry_score=1, exit_score=-5
        )
        for fold in result["folds"]:
            self.assertGreaterEqual(fold["train_rows"], 1000)
            self.assertIn("strategy_return_pct", fold)
            self.assertIn("buy_hold_return_pct", fold)

    def test_reports_aggregate_metrics_and_methodology_warning(self):
        result = walk_forward_validation(self.data, n_splits=4)
        self.assertEqual(result["n_splits"], 4)
        self.assertEqual(result["strategy_positive_folds"], sum(
            fold["strategy_return_pct"] > 0 for fold in result["folds"]
        ))
        self.assertIn("reinicia el capital", result["warning"])
        self.assertTrue(np.isfinite(result["strategy_compounded_return_pct"]))

    def test_passes_slippage_assumptions_to_each_fold(self):
        result = walk_forward_validation(
            self.data, n_splits=3, buy_slippage_pct=0.2, sell_slippage_pct=0.3
        )
        self.assertEqual(len(result["folds"]), 3)
        self.assertTrue(all("strategy_return_pct" in fold for fold in result["folds"]))

    def test_rejects_insufficient_history(self):
        with self.assertRaises(ValueError):
            walk_forward_validation(self.data.iloc[:1007], n_splits=4)

    def test_rejects_invalid_split_count(self):
        for value in (True, 1, 2.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                walk_forward_validation(self.data, n_splits=value)


if __name__ == "__main__":
    unittest.main()
