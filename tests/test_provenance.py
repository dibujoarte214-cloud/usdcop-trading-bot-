"""Unit tests for market data provenance metadata."""
import unittest
from datetime import datetime, timezone

import pandas as pd

from data.provenance import build_market_data_metadata


class MarketDataProvenanceTests(unittest.TestCase):
    def setUp(self):
        self.retrieved = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)
        self.data = pd.DataFrame(
            {"close": [3900.0, 3910.0]},
            index=pd.to_datetime(["2026-11-30", "2026-12-01"], utc=True),
        )

    def test_records_provider_and_instrument(self):
        result = build_market_data_metadata(
            self.data, retrieved_at=self.retrieved
        )
        self.assertEqual(result["provider"], "Yahoo Finance")
        self.assertEqual(result["instrument"], "COP=X")

    def test_separates_retrieval_from_last_observation(self):
        result = build_market_data_metadata(
            self.data, retrieved_at=self.retrieved
        )
        self.assertEqual(result["retrieved_at_utc"], self.retrieved.isoformat())
        self.assertEqual(result["latest_observation"], "2026-12-01T00:00:00+00:00")
        self.assertEqual(result["age_days"], 0.5)

    def test_empty_data_is_described_without_crashing(self):
        result = build_market_data_metadata(
            pd.DataFrame(), retrieved_at=self.retrieved
        )
        self.assertEqual(result["observations"], 0)
        self.assertIsNone(result["latest_observation"])
        self.assertIsNone(result["age_days"])

    def test_duplicate_timestamps_are_counted(self):
        duplicated = pd.concat([self.data, self.data.iloc[[-1]]])
        result = build_market_data_metadata(
            duplicated, retrieved_at=self.retrieved
        )
        self.assertEqual(result["duplicate_timestamps"], 1)


if __name__ == "__main__":
    unittest.main()
