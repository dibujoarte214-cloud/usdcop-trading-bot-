import unittest

import numpy as np
import pandas as pd

from data.forward_scenarios import historical_signal_scenarios


class HistoricalSignalScenarioTests(unittest.TestCase):
    def setUp(self):
        dates = pd.date_range("2021-01-01", periods=1600, freq="B", tz="UTC")
        t = np.arange(len(dates), dtype=float)
        close = 4000 + 0.35 * t + 55 * np.sin(t / 13.0) + 18 * np.sin(t / 3.7)
        self.data = pd.DataFrame(
            {"open": close - 2.0, "close": close},
            index=dates,
        )

    def test_reports_non_overlapping_forward_events_and_sample_status(self):
        result = historical_signal_scenarios(
            self.data, horizons=(5, 20), min_events=5
        )
        self.assertEqual([row["horizon_sessions"] for row in result["scenarios"]], [5, 20])
        for row in result["scenarios"]:
            self.assertGreater(row["event_count"], 0)
            self.assertIn(row["sample_status"], {"DESCRIPTIVE_ONLY", "INSUFFICIENT_SAMPLE"})
            events = row["events"]
            for previous, current in zip(events, events[1:]):
                self.assertGreater(current["entry_date"], previous["exit_date"])
                self.assertGreater(current["exit_date"], current["entry_date"])
            self.assertTrue(all(event["entry_date"] > event["signal_date"] for event in events))

    def test_groups_events_by_volatility_available_at_signal_time(self):
        result = historical_signal_scenarios(
            self.data, horizons=(5, 20), min_events=3
        )
        for scenario in result["scenarios"]:
            grouped = [
                row for row in result["regime_scenarios"]
                if row["horizon_sessions"] == scenario["horizon_sessions"]
            ]
            self.assertEqual({row["volatility_regime"] for row in grouped}, {"LOW", "MEDIUM", "HIGH"})
            self.assertEqual(sum(row["event_count"] for row in grouped), scenario["event_count"])
            for event in scenario["events"]:
                volatility = event["signal_volatility_20d_pct"]
                expected = "LOW" if volatility < 8 else ("MEDIUM" if volatility < 15 else "HIGH")
                self.assertEqual(event["volatility_regime"], expected)

    def test_event_signals_start_only_after_indicator_warmup(self):
        result = historical_signal_scenarios(
            self.data, horizons=(5,), min_events=2
        )
        events = result["scenarios"][0]["events"]
        self.assertTrue(events)
        self.assertTrue(all(
            event["signal_date"] >= self.data.index[999].isoformat()
            for event in events
        ))

    def test_requires_full_warmup_and_forward_horizon(self):
        short = self.data.iloc[:1004]
        with self.assertRaises(ValueError):
            historical_signal_scenarios(short, horizons=(5,))

    def test_costs_do_not_improve_historical_net_returns(self):
        free = historical_signal_scenarios(self.data, horizons=(5,), min_events=2)
        costly = historical_signal_scenarios(
            self.data, horizons=(5,), min_events=2,
            buy_fee_pct=1, sell_fee_pct=1,
            buy_slippage_pct=0.2, sell_slippage_pct=0.2,
            buy_fixed_cop=100, sell_fixed_cop=100,
        )
        free_returns = [event["net_return_pct"] for event in free["scenarios"][0]["events"]]
        costly_returns = [event["net_return_pct"] for event in costly["scenarios"][0]["events"]]
        self.assertEqual(len(free_returns), len(costly_returns))
        self.assertTrue(all(cost <= gross for cost, gross in zip(costly_returns, free_returns)))

    def test_marks_small_samples_as_insufficient(self):
        result = historical_signal_scenarios(
            self.data, horizons=(5, 20), min_events=10_000
        )
        self.assertTrue(all(row["sample_status"] == "INSUFFICIENT_SAMPLE" for row in result["scenarios"]))

    def test_rejects_invalid_horizons_and_costs(self):
        with self.assertRaises(ValueError):
            historical_signal_scenarios(self.data, horizons=(5, 5))
        with self.assertRaises(ValueError):
            historical_signal_scenarios(self.data, horizons=(0,))
        with self.assertRaises(ValueError):
            historical_signal_scenarios(self.data, horizons=(5,), buy_fee_pct=100)
        with self.assertRaises(ValueError):
            historical_signal_scenarios(self.data, horizons=(5,), sell_slippage_pct=float("nan"))

    def test_rejects_non_datetime_index(self):
        invalid = self.data.reset_index(drop=True)
        with self.assertRaises(ValueError):
            historical_signal_scenarios(invalid, horizons=(5,))

    def test_rejects_fixed_sell_fee_that_exceeds_event_proceeds(self):
        with self.assertRaises(ValueError):
            historical_signal_scenarios(
                self.data, horizons=(5,), min_events=2, sell_fixed_cop=1_000_000
            )

    def test_rejects_duplicate_dates_and_invalid_prices(self):
        duplicated = pd.concat([self.data.iloc[:10], self.data.iloc[[9]], self.data.iloc[10:]])
        with self.assertRaises(ValueError):
            historical_signal_scenarios(duplicated, horizons=(5,))
        invalid = self.data.copy()
        invalid.iloc[10, invalid.columns.get_loc("open")] = 0
        with self.assertRaises(ValueError):
            historical_signal_scenarios(invalid, horizons=(5,))


if __name__ == "__main__":
    unittest.main()
