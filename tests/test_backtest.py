import unittest
import numpy as np
import pandas as pd

from data.backtest import backtest_long_usd, backtest_out_of_sample, technical_score


class BacktestTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2025-01-01", periods=1300, freq="B", tz="UTC")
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

    def test_slippage_reduces_strategy_and_buy_hold_results(self):
        free = backtest_long_usd(self.data, entry_score=1, exit_score=-5)
        slipped = backtest_long_usd(
            self.data, entry_score=1, exit_score=-5,
            buy_slippage_pct=0.5, sell_slippage_pct=0.5,
        )
        self.assertLess(slipped["buy_hold_final_cop"], free["buy_hold_final_cop"])
        self.assertLess(slipped["strategy_final_cop"], free["strategy_final_cop"])
        self.assertAlmostEqual(slipped["buy_slippage_pct"], 0.5)
        self.assertAlmostEqual(slipped["sell_slippage_pct"], 0.5)

    def test_daily_equity_curves_reflect_net_liquidation_friction(self):
        reference = backtest_long_usd(
            self.data, entry_score=1, exit_score=-5
        )
        stressed = backtest_long_usd(
            self.data, entry_score=1, exit_score=-5,
            buy_slippage_pct=0.2, sell_slippage_pct=0.3,
            sell_fee_pct=0.2, sell_fixed_cop=100,
        )
        self.assertLess(
            stressed["equity_curve"].iloc[-2],
            reference["equity_curve"].iloc[-2],
        )
        self.assertLess(
            stressed["buy_hold_equity_curve"].iloc[-2],
            reference["buy_hold_equity_curve"].iloc[-2],
        )

    def test_trade_log_exposes_reference_and_execution_prices(self):
        result = backtest_long_usd(
            self.data, entry_score=1, exit_score=-5, buy_slippage_pct=1.0
        )
        buy = next(trade for trade in result["trades"] if trade["side"] == "BUY")
        self.assertGreater(buy["execution_price"], buy["price"])

    def test_rejects_invalid_slippage(self):
        for invalid in (-0.1, 100.0, float("nan"), float("inf")):
            for field in ("buy_slippage_pct", "sell_slippage_pct"):
                with self.subTest(value=invalid, field=field), self.assertRaises(ValueError):
                    backtest_long_usd(self.data, **{field: invalid})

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


    def test_default_backtest_reserves_indicator_warmup(self):
        result = backtest_long_usd(self.data, entry_score=1, exit_score=-5)
        self.assertEqual(result["trade_start_index"], 1000)
        self.assertTrue(all(
            trade["date"] >= self.data.index[1000] for trade in result["trades"]
        ))
        self.assertEqual(result["start_date"], self.data.index[1000].isoformat())

    def test_rejects_trade_start_before_indicator_warmup(self):
        for value in (1, 500, 999):
            with self.subTest(value=value), self.assertRaises(ValueError):
                backtest_long_usd(self.data, trade_start_index=value)

    def test_trade_start_index_keeps_pre_test_period_flat(self):
        start = 1020
        result = backtest_long_usd(
            self.data, trade_start_index=start, entry_score=1, exit_score=-5
        )
        self.assertTrue((result["equity_curve"].iloc[:start] == 100000.0).all())
        self.assertTrue((result["buy_hold_equity_curve"].iloc[:start] == 100000.0).all())
        self.assertTrue(all(
            trade["date"] >= self.data.index[start] for trade in result["trades"]
        ))
        self.assertEqual(result["start_date"], self.data.index[start].isoformat())

    def test_out_of_sample_uses_only_chronological_holdout_for_trades(self):
        result = backtest_out_of_sample(
            self.data, test_fraction=0.20, entry_score=1, exit_score=-5
        )
        split = result["split_index"]
        metrics = result["result"]
        self.assertEqual(result["train_rows"], split)
        self.assertEqual(result["test_rows"], len(self.data) - split)
        self.assertEqual(result["train_end_date"], self.data.index[split - 1].isoformat())
        self.assertEqual(result["test_start_date"], self.data.index[split].isoformat())
        self.assertTrue((metrics["equity_curve"].iloc[:split] == 100000.0).all())
        self.assertTrue(all(
            trade["date"] >= self.data.index[split] for trade in metrics["trades"]
        ))
        self.assertEqual(metrics["trade_start_index"], split)

    def test_out_of_sample_rejects_short_training_history(self):
        with self.assertRaises(ValueError):
            backtest_out_of_sample(self.data.iloc[:1000], test_fraction=0.25)

    def test_out_of_sample_rejects_invalid_fraction(self):
        for fraction in (0.0, 0.75, float("nan")):
            with self.subTest(fraction=fraction), self.assertRaises(ValueError):
                backtest_out_of_sample(self.data, test_fraction=fraction)

    def test_backtest_rejects_invalid_trade_start_index(self):
        for value in (True, 0, len(self.data), 1.5):
            with self.subTest(value=value), self.assertRaises(ValueError):
                backtest_long_usd(self.data, trade_start_index=value)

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

    def test_rejects_overlapping_or_reversed_signal_thresholds(self):
        for kwargs in (
            {"entry_score": 0, "exit_score": 0},
            {"entry_score": -2, "exit_score": 2},
        ):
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
