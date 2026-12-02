import unittest
import numpy as np
import pandas as pd

from data.backtest import backtest_long_usd, technical_score


class BacktestTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2025-01-01", periods=260, freq="B", tz="UTC")
        close = np.linspace(3900, 4200, len(dates))
        self.data = pd.DataFrame({"open": close - 2, "close": close}, index=dates)
        self.flat_data = pd.DataFrame(
            {"open": np.full(len(dates), 4000.0), "close": np.full(len(dates), 4000.0)},
            index=dates,
        )

    def test_no_trade_baseline_and_equity_curve(self):
        result = backtest_long_usd(self.flat_data, entry_score=3, exit_score=-5)
        self.assertEqual(result["no_trade_final_cop"], 100000)
        self.assertEqual(result["no_trade_return_pct"], 0.0)
        self.assertEqual(len(result["equity_curve"]), len(self.flat_data))
        self.assertEqual(result["equity_curve"].iloc[0], 100000.0)
        self.assertEqual(result["transaction_count"], 0)
        self.assertLessEqual(result["strategy_max_drawdown_pct"], 0.0)
        self.assertLessEqual(result["buy_hold_max_drawdown_pct"], 0.0)

    def test_costs_reduce_buy_and_hold_result(self):
        free = backtest_long_usd(self.data)
        costly = backtest_long_usd(
            self.data, buy_fee_pct=1, sell_fee_pct=1,
            buy_fixed_cop=500, sell_fixed_cop=500
        )
        self.assertLess(costly["buy_hold_final_cop"], free["buy_hold_final_cop"])

    def test_equity_curves_include_final_liquidation_costs(self):
        result = backtest_long_usd(
            self.data, buy_fee_pct=1, sell_fee_pct=2,
            buy_fixed_cop=300, sell_fixed_cop=700,
        )
        self.assertAlmostEqual(
            result["equity_curve"].iloc[-1], result["strategy_final_cop"]
        )
        self.assertAlmostEqual(
            result["buy_hold_equity_curve"].iloc[-1], result["buy_hold_final_cop"]
        )

    def test_score_is_finite_and_bounded(self):
        score = technical_score(self.data["close"])
        self.assertEqual(len(score), len(self.data))
        self.assertTrue(score.dropna().isin(range(-5, 6)).all())
        self.assertTrue(np.isfinite(score).all())

    def test_reports_transactions_and_round_trips_separately(self):
        result = backtest_long_usd(self.flat_data, entry_score=3, exit_score=-5)
        self.assertEqual(result["transaction_count"], 0)
        self.assertEqual(result["completed_round_trips"], 0)

    def test_uptrend_records_open_position(self):
        result = backtest_long_usd(self.data)
        self.assertEqual(result["transaction_count"], 1)
        self.assertEqual(result["completed_round_trips"], 0)
        self.assertEqual(result["trades"][0]["side"], "BUY")

    def test_rejects_non_finite_prices(self):
        for invalid in (float("nan"), float("inf"), float("-inf")):
            broken = self.data.copy()
            broken.iloc[220, broken.columns.get_loc("close")] = invalid
            with self.subTest(value=invalid), self.assertRaises(ValueError):
                backtest_long_usd(broken)

    def test_rejects_missing_prices_instead_of_silently_dropping_rows(self):
        broken = self.data.copy()
        broken.iloc[220, broken.columns.get_loc("open")] = np.nan
        with self.assertRaises(ValueError):
            backtest_long_usd(broken)

    def test_rejects_duplicate_timestamps(self):
        broken = pd.concat([self.data, self.data.iloc[[-1]]])
        with self.assertRaises(ValueError):
            backtest_long_usd(broken)

    def test_rejects_buy_fixed_fee_equal_to_capital(self):
        with self.assertRaises(ValueError):
            backtest_long_usd(self.data, buy_fixed_cop=100000)

    def test_rejects_non_finite_costs(self):
        for invalid in (float("nan"), float("inf"), float("-inf")):
            for field in ("buy_fee_pct", "sell_fee_pct", "buy_fixed_cop", "sell_fixed_cop"):
                with self.subTest(value=invalid, field=field), self.assertRaises(ValueError):
                    backtest_long_usd(self.data, **{field: invalid})

    def test_rejects_invalid_signal_thresholds(self):
        for kwargs in ({"entry_score": 6}, {"exit_score": -6}, {"entry_score": 1.5}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                backtest_long_usd(self.data, **kwargs)

    def test_rejects_missing_open_column(self):
        with self.assertRaises(ValueError):
            backtest_long_usd(self.data[["close"]])

    def test_rejects_short_history(self):
        with self.assertRaises(ValueError):
            backtest_long_usd(self.data.iloc[:100])


if __name__ == "__main__":
    unittest.main()
