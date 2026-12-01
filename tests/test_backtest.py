import unittest
import numpy as np
import pandas as pd
from data.backtest import backtest_long_usd, technical_score

class BacktestTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2025-01-01", periods=260, freq="B", tz="UTC")
        close = np.linspace(3900, 4200, len(dates))
        self.data = pd.DataFrame({"open": close - 2, "close": close}, index=dates)

    def test_no_trade_baseline_is_zero(self):
        result = backtest_long_usd(self.data, entry_score=6, exit_score=-6)
        self.assertEqual(result["no_trade_final_cop"], 100000)
        self.assertEqual(result["no_trade_return_pct"], 0.0)
        self.assertIn("strategy_max_drawdown_pct", result)
        self.assertEqual(len(result["equity_curve"]), len(self.data))
        self.assertEqual(result["equity_curve"].iloc[0], 100000.0)
        self.assertLessEqual(result["strategy_max_drawdown_pct"], 0.0)
        self.assertLessEqual(result["buy_hold_max_drawdown_pct"], 0.0)

    def test_costs_reduce_buy_and_hold_result(self):
        free = backtest_long_usd(self.data, entry_score=6, exit_score=-6)
        costly = backtest_long_usd(self.data, entry_score=6, exit_score=-6,
            buy_fee_pct=1, sell_fee_pct=1, buy_fixed_cop=500, sell_fixed_cop=500)
        self.assertLess(costly["buy_hold_final_cop"], free["buy_hold_final_cop"])

    def test_signals_are_calculated_from_close_series(self):
        score = technical_score(self.data["close"])
        self.assertEqual(len(score), len(self.data))
        self.assertTrue(score.dropna().isin([-5,-4,-3,-2,-1,0,1,2,3,4,5]).all())
        self.assertTrue(np.isfinite(score).all())

    def test_reports_transactions_and_completed_round_trips_separately(self):
        result = backtest_long_usd(self.data, entry_score=6, exit_score=-6)
        self.assertEqual(result["transaction_count"], 0)
        self.assertEqual(result["completed_round_trips"], 0)

    def test_uptrend_records_one_open_position_without_round_trip(self):
        result = backtest_long_usd(self.data)
        self.assertEqual(result["transaction_count"], 1)
        self.assertEqual(result["completed_round_trips"], 0)
        self.assertEqual(result["trades"][0]["side"], "BUY")

    def test_rejects_infinite_prices(self):
        broken = self.data.copy()
        broken.iloc[220, broken.columns.get_loc("close")] = float("inf")
        with self.assertRaises(ValueError):
            backtest_long_usd(broken)

    def test_rejects_buy_fixed_fee_equal_to_capital(self):
        with self.assertRaises(ValueError):
            backtest_long_usd(self.data, buy_fixed_cop=100000)

    def test_rejects_non_finite_costs(self):
        with self.assertRaises(ValueError):
            backtest_long_usd(self.data, buy_fee_pct=float("nan"))

    def test_rejects_missing_open_column(self):
        with self.assertRaises(ValueError):
            backtest_long_usd(self.data[["close"]])

    def test_rejects_short_history(self):
        with self.assertRaises(ValueError):
            backtest_long_usd(self.data.iloc[:100])

if __name__ == "__main__":
    unittest.main()
