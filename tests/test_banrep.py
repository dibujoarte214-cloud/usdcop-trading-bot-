"""Tests for the official BanRep TRM adapter (network-free)."""
import unittest
from datetime import date
from unittest.mock import Mock

import requests

from data.banrep import (
    BANREP_SDMX_BASE,
    BANREP_TRM_FLOW,
    BanrepDataError,
    fetch_trm_history,
)


class BanrepAdapterTests(unittest.TestCase):
    def make_session(self, csv_text):
        response = Mock()
        response.text = csv_text
        response.raise_for_status = Mock()
        session = Mock()
        session.get.return_value = response
        return session

    def test_parses_official_trm_csv_and_uses_documented_request_shape(self):
        session = self.make_session(
            "DATAFLOW,REF_AREA,FREQ,Fecha,Valor,A,0,3\n"
            "BANREP.CIE:DF_TRM(1.0),COL,D,2026-11-30,3490.25,A,0,3\n"
            "BANREP.CIE:DF_TRM(1.0),COL,D,2026-12-01,3495.77,A,0,3\n"
        )
        result = fetch_trm_history(
            date(2026, 11, 30), date(2026, 12, 1), session=session
        )
        self.assertEqual(len(result), 2)
        self.assertEqual(float(result.iloc[-1]["close"]), 3495.77)
        self.assertEqual(result.attrs["provider"], "Banco de la República (SDMX)")
        self.assertEqual(result.attrs["price_type"], "official_reference_rate")
        self.assertFalse(result.attrs["is_intraday"])

        args, kwargs = session.get.call_args
        self.assertEqual(args[0], f"{BANREP_SDMX_BASE}/{BANREP_TRM_FLOW}/")
        self.assertEqual(
            kwargs["params"],
            {
                "startPeriod": "2026-11-30",
                "endPeriod": "2026-12-01",
                "dimensionAtObservation": "TIME_PERIOD",
                "detail": "full",
                "format": "csv",
            },
        )

    def test_rejects_invalid_date_range(self):
        with self.assertRaises(ValueError):
            fetch_trm_history(date(2026, 12, 2), date(2026, 12, 1))

    def test_rejects_unexpected_csv_columns(self):
        session = self.make_session("day,price\n2026-12-01,3495.77\n")
        with self.assertRaises(BanrepDataError):
            fetch_trm_history(date(2026, 12, 1), date(2026, 12, 1), session=session)

    def test_rejects_duplicate_dates_instead_of_silently_deduplicating(self):
        session = self.make_session(
            "Fecha,Valor\\n2026-12-01,3495.77\\n2026-12-01,3496.00\\n"
        )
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
