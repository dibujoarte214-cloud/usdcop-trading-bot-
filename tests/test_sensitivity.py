import unittest

import numpy as np
import pandas as pd

from data.sensitivity import sensitivity_analysis


class SensitivityAnalysisTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2023-01-01", periods=1500, freq="B", tz="UTC")
        close = 4000 + np.linspace(0, 500, len(dates)) + 35 * np.sin(np.arange(len(dates)) / 17)
        self.data = pd.DataFrame({"open": close - 3, "close": close}, index=dates)

    def test_evaluates_full_declared_grid(self):
        result = sensitivity_analysis(
            self.data,
            fee_scenarios=(0.0, 0.5),
            slippage_scenarios=(0.0,),
            threshold_pairs=((2, -2), (3, -3)),
            n_splits=3,
        )
        self.assertEqual(result["scenario_count"], 4)
        self.assertEqual(len(result["scenarios"]), 4)
        self.assertIn("sin elegir un ganador", result["warning"])

    def test_higher_fees_do_not_improve_same_buy_hold_scenario(self):
        result = sensitivity_analysis(
            self.data,
            fee_scenarios=(0.0, 1.0),
            slippage_scenarios=(0.0,),
            threshold_pairs=((3, -3),),
            n_splits=3,
        )
        rows = sorted(result["scenarios"], key=lambda row: row["buy_fee_pct"])
        self.assertLessEqual(
            rows[1]["buy_hold_compounded_return_pct"],
            rows[0]["buy_hold_compounded_return_pct"],
        )

    def test_slippage_scenarios_expand_grid_and_are_reported(self):
        result = sensitivity_analysis(
            self.data,
            fee_scenarios=(0.0,),
            slippage_scenarios=(0.0, 0.25),
            threshold_pairs=((3, -3),),
            n_splits=3,
        )
        self.assertEqual(result["scenario_count"], 2)
        self.assertEqual(
            sorted(row["buy_slippage_pct"] for row in result["scenarios"]),
            [0.0, 0.25],
        )

    def test_rejects_invalid_fee_and_thresholds(self):
        with self.assertRaises(ValueError):
            sensitivity_analysis(self.data, fee_scenarios=(-0.1,))
        with self.assertRaises(ValueError):
            sensitivity_analysis(self.data, threshold_pairs=((6, -3),))
        with self.assertRaises(ValueError):
            sensitivity_analysis(self.data, threshold_pairs=((1, 2),))
        with self.assertRaises(ValueError):
            sensitivity_analysis(self.data, slippage_scenarios=(100.0,))


if __name__ == "__main__":
    unittest.main()
