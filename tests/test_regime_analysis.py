import unittest

from data.regime_analysis import summarize_volatility_regimes


class VolatilityRegimeTests(unittest.TestCase):
    def setUp(self):
        self.validation = {
            "folds": [
                {
                    "test_volatility_annualized_pct": 5.0,
                    "strategy_return_pct": 2.0,
                    "buy_hold_return_pct": 1.0,
                    "strategy_max_drawdown_pct": -1.0,
                },
                {
                    "test_volatility_annualized_pct": 10.0,
                    "strategy_return_pct": -1.0,
                    "buy_hold_return_pct": 0.5,
                    "strategy_max_drawdown_pct": -3.0,
                },
                {
                    "test_volatility_annualized_pct": 20.0,
                    "strategy_return_pct": 3.0,
                    "buy_hold_return_pct": 2.0,
                    "strategy_max_drawdown_pct": -4.0,
                },
                {
                    "test_volatility_annualized_pct": 18.0,
                    "strategy_return_pct": 1.0,
                    "buy_hold_return_pct": 1.5,
                    "strategy_max_drawdown_pct": -2.0,
                },
            ]
        }

    def test_groups_folds_using_fixed_volatility_bands(self):
        result = summarize_volatility_regimes(self.validation)
        self.assertEqual(
            [(row["regime"], row["folds"]) for row in result["regimes"]],
            [("Baja", 1), ("Media", 1), ("Alta", 2)],
        )
        high = result["regimes"][2]
        self.assertEqual(high["positive_strategy_folds"], 2)
        self.assertEqual(high["outperformance_folds"], 1)
        self.assertAlmostEqual(high["mean_volatility_annualized_pct"], 19.0)

    def test_thresholds_are_configurable_but_not_optimized(self):
        result = summarize_volatility_regimes(
            self.validation,
            low_volatility_max_pct=6,
            high_volatility_min_pct=19,
        )
        self.assertEqual(result["low_volatility_max_pct"], 6.0)
        self.assertEqual(result["high_volatility_min_pct"], 19.0)

    def test_rejects_invalid_thresholds_and_fold_values(self):
        for low, high in ((-1, 15), (10, 10), (float("nan"), 15)):
            with self.subTest(low=low, high=high), self.assertRaises(ValueError):
                summarize_volatility_regimes(
                    self.validation,
                    low_volatility_max_pct=low,
                    high_volatility_min_pct=high,
                )
        invalid = {"folds": [{**self.validation["folds"][0],
                              "test_volatility_annualized_pct": float("inf")}]}
        with self.assertRaises(ValueError):
            summarize_volatility_regimes(invalid)


if __name__ == "__main__":
    unittest.main()
