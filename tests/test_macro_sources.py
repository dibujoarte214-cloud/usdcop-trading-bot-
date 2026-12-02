import unittest
from unittest.mock import Mock
from datetime import date

import pandas as pd
import requests

from data.macro_sources import (
    MacroDataError,
    fetch_macro_observations,
    parse_fred_csv,
)


class FredCsvParsingTests(unittest.TestCase):
    def test_parses_values_and_drops_missing_rows(self):
        csv = "observation_date,TEST\n2026-11-27,10\n2026-11-28,.\n2026-11-30,12\n"
        result = parse_fred_csv(csv, "TEST")
        self.assertEqual(len(result), 2)
        self.assertEqual(float(result.iloc[-1]), 12.0)

    def test_rejects_wrong_schema_and_empty_values(self):
        with self.assertRaises(MacroDataError):
            parse_fred_csv("date,OTHER\n2026-11-30,12\n", "TEST")
        with self.assertRaises(MacroDataError):
            parse_fred_csv("observation_date,TEST\n2026-11-30,.\n", "TEST")


class MacroFetchTests(unittest.TestCase):
    def test_fetches_two_series_with_source_and_dates(self):
        session = Mock()
        response = Mock()
        response.raise_for_status.return_value = None
        response.text = "observation_date,DTWEXBGS\n2026-11-27,120\n2026-11-30,121\n"
        response2 = Mock()
        response2.raise_for_status.return_value = None
        response2.text = "observation_date,DCOILBRENTEU\n2026-11-27,70\n2026-11-30,72\n"
        session.get.side_effect = [response, response2]

        observations, diagnostics = fetch_macro_observations(
            as_of=date(2026, 11, 30), session=session
        )
        self.assertEqual(set(observations), {"dollar_index", "brent"})
        self.assertEqual(observations["dollar_index"]["current"], 121.0)
        self.assertEqual(observations["dollar_index"]["observed_at"], "2026-11-30")
        self.assertIn("no DXY", observations["dollar_index"]["source"])
        self.assertEqual(diagnostics["brent"]["status"], "OK")
        self.assertEqual(session.get.call_count, 2)

    def test_one_source_failure_does_not_fake_an_observation(self):
        session = Mock()
        response = Mock()
        response.raise_for_status.side_effect = requests.HTTPError("offline")
        good = Mock()
        good.raise_for_status.return_value = None
        good.text = "observation_date,DCOILBRENTEU\n2026-11-27,70\n2026-11-30,72\n"
        session.get.side_effect = [response, good]

        observations, diagnostics = fetch_macro_observations(
            as_of=date(2026, 11, 30), session=session
        )
        self.assertNotIn("dollar_index", observations)
        self.assertEqual(diagnostics["dollar_index"]["status"], "ERROR")
        self.assertIn("brent", observations)

    def test_rejects_future_observations(self):
        session = Mock()
        first = Mock()
        first.raise_for_status.return_value = None
        first.text = "observation_date,DTWEXBGS\n2026-11-27,120\n2026-12-01,121\n"
        second = Mock()
        second.raise_for_status.return_value = None
        second.text = "observation_date,DCOILBRENTEU\n2026-11-27,70\n2026-11-30,72\n"
        session.get.side_effect = [first, second]
        observations, _ = fetch_macro_observations(as_of=date(2026, 11, 30), session=session)
        self.assertNotIn("dollar_index", observations)

    def test_validates_lookback(self):
        with self.assertRaises(ValueError):
            fetch_macro_observations(lookback_days=1)


if __name__ == "__main__":
    unittest.main()
