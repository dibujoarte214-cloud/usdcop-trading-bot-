"""Tests for the official BanRep TRM adapter (network-free)."""
import unittest
from datetime import date
from unittest.mock import Mock

import pandas as pd
import requests

from data.banrep import BanrepDataError, fetch_trm_history


class BanrepAdapterTests(unittest.TestCase):
    def make_session(self, csv_text):
        response = Mock()
        response.text = csv_text
        response.raise_for_status = Mock()
        session = Mock()
        session.get.return_value = response
        return session

    def test_parses_official_trm_csv(self):
        session = self.make_session("Fecha,Valor\n2026-11-30,3490.25\n2026-12-01,3495.77\n")
        result = fetch_trm_history(
            date(2026, 11, 30), date(2026, 12, 1), session=session
        )
        self.assertEqual(len(result), 2)
        self.assertEqual(float(result.iloc[-1]["close"]), 3495.77)
        self.assertEqual(result.attrs["provider"], "Banco de la República (SDMX)")
        self.assertFalse(result.attrs["is_intraday"])

    def test_rejects_invalid_date_range(self):
        with self.assertRaises(ValueError):
            fetch_trm_history(date(2026, 12, 2), date(2026, 12, 1))

    def test_rejects_unexpected_csv_columns(self):
        session = self.make_session("day,price\n2026-12-01,3495.77\n")
        with self.assertRaises(BanrepDataError):
            fetch_trm_history(date(2026, 12, 1), date(2026, 12, 1), session=session)

    def test_rejects_empty_or_invalid_series(self):
        session = self.make_session("Fecha,Valor\n2026-12-01,0\n")
        with self.assertRaises(BanrepDataError):
            fetch_trm_history(date(2026, 12, 1), date(2026, 12, 1), session=session)

    def test_wraps_http_errors(self):
        session = Mock()
        session.get.side_effect = requests.Timeout("timeout")
        with self.assertRaises(BanrepDataError):
            fetch_trm_history(date(2026, 12, 1), date(2026, 12, 1), session=session)


if __name__ == "__main__":
    unittest.main()
