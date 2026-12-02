import unittest
from datetime import date

from data.fundamental import score_fundamentals


class FundamentalScoreTests(unittest.TestCase):
    def setUp(self):
        self.as_of = date(2026, 12, 1)
        self.observations = {
            "dollar_index": {"current": 102, "previous": 100, "observed_at": "2026-11-30", "source": "FRED"},
            "brent": {"current": 70, "previous": 75, "observed_at": "2026-11-30", "source": "EIA"},
            "rate_differential_colombia_us": {"current": 5, "previous": 4, "observed_at": "2026-11-30", "source": "BanRep/Fed"},
            "country_risk_premium": {"current": 200, "previous": 180, "observed_at": "2026-11-30", "source": "J.P. Morgan"},
            "inflation_differential_colombia_us": {"current": 4, "previous": 3, "observed_at": "2026-11-30", "source": "DANE/BLS"},
        }

    def test_directional_score_and_explanation(self):
        result = score_fundamentals(self.observations, as_of=self.as_of)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["score"], 3)
        self.assertEqual(result["valid_factors"], 5)
        self.assertEqual(result["bias"], "Presión alcista USD/COP")
        self.assertEqual(result["factors"]["dollar_index"]["score"], 1)
        self.assertEqual(result["factors"]["brent"]["score"], 1)

    def test_insufficient_data_does_not_create_a_bias(self):
        result = score_fundamentals(
            {"dollar_index": self.observations["dollar_index"]},
            as_of=self.as_of,
        )
        self.assertEqual(result["status"], "INSUFFICIENT_DATA")
        self.assertIsNone(result["score"])

    def test_stale_observation_is_excluded(self):
        data = dict(self.observations)
        data["dollar_index"] = dict(data["dollar_index"], observed_at="2026-09-01")
        result = score_fundamentals(data, as_of=self.as_of, max_age_days=30)
        self.assertEqual(result["factors"]["dollar_index"]["status"], "STALE")
        self.assertEqual(result["valid_factors"], 4)

    def test_daily_factors_use_tighter_default_freshness(self):
        data = dict(self.observations)
        data["dollar_index"] = dict(data["dollar_index"], observed_at="2026-11-20")
        result = score_fundamentals(data, as_of=self.as_of)
        self.assertEqual(result["factors"]["dollar_index"]["status"], "STALE")

    def test_rejects_missing_source_and_non_finite_values(self):
        broken = dict(self.observations)
        broken["dollar_index"] = {"current": 1, "previous": 0, "observed_at": "2026-11-30"}
        with self.assertRaises(ValueError):
            score_fundamentals(broken, as_of=self.as_of)
        broken["dollar_index"] = dict(self.observations["dollar_index"], current=float("inf"))
        with self.assertRaises(ValueError):
            score_fundamentals(broken, as_of=self.as_of)

    def test_rejects_future_observations(self):
        broken = dict(self.observations)
        broken["dollar_index"] = dict(broken["dollar_index"], observed_at="2026-12-02")
        with self.assertRaises(ValueError):
            score_fundamentals(broken, as_of=self.as_of)

    def test_zero_change_is_neutral(self):
        data = dict(self.observations)
        data["dollar_index"] = dict(data["dollar_index"], current=100, previous=100)
        result = score_fundamentals(data, as_of=self.as_of)
        self.assertEqual(result["factors"]["dollar_index"]["score"], 0)


if __name__ == "__main__":
    unittest.main()
