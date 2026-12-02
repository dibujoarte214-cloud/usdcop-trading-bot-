import unittest
from unittest.mock import Mock
from datetime import date

import pandas as pd
import requests
from io import BytesIO
from openpyxl import Workbook

from data.macro_sources import (
    MacroDataError,
    fetch_macro_observations,
    parse_fred_csv,
    parse_banrep_tpm_csv,
    parse_fred_multiple_csv,
    fetch_rate_differential,
    find_dane_index_workbook_url,
    parse_dane_linked_index_workbook,
    parse_bls_cpi_json,
    fetch_inflation_differential,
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

    def test_daily_macro_observations_are_flagged_stale_after_seven_days(self):
        session = Mock()
        old_dollar = Mock()
        old_dollar.raise_for_status.return_value = None
        old_dollar.text = (
            "observation_date,DTWEXBGS\\n"
            "2026-11-10,120\\n2026-11-11,121\\n"
        )
        fresh_brent = Mock()
        fresh_brent.raise_for_status.return_value = None
        fresh_brent.text = (
            "observation_date,DCOILBRENTEU\\n"
            "2026-11-27,70\\n2026-11-30,72\\n"
        )
        session.get.side_effect = [old_dollar, fresh_brent]
        observations, diagnostics = fetch_macro_observations(
            as_of=date(2026, 11, 30), session=session
        )
        self.assertIn("dollar_index", observations)
        self.assertEqual(diagnostics["dollar_index"]["status"], "STALE")
        self.assertEqual(diagnostics["dollar_index"]["age_days"], 19)
        self.assertEqual(diagnostics["brent"]["status"], "OK")
        self.assertEqual(observations["dollar_index"]["max_age_days"], 7)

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

    def test_multi_series_fred_parser_aligns_values_to_dates(self):
        csv = (
            "observation_date,UPPER,LOWER\n"
            "2026-11-27,4.00,3.75\n"
            "2026-11-30,4.00,3.75\n"
        )
        result = parse_fred_multiple_csv(csv, ("UPPER", "LOWER"))
        self.assertEqual(result.index[-1].date(), date(2026, 11, 30))
        self.assertEqual(float(result.iloc[-1]["UPPER"]), 4.00)
        self.assertEqual(float(result.iloc[-1]["LOWER"]), 3.75)

    def test_banrep_tpm_parser_selects_daily_policy_rate(self):
        csv = (
            "FREQ,REF_AREA,MEASURE,UNIT_MEASURE,TIME_PERIOD,OBS_VALUE,OBS_STATUS\n"
            "D,COL,IRCBRM01,PA,2026-11-27,10.00,A\n"
            "D,COL,IRCBRM01,PA,2026-11-30,10.25,A\n"
            "M,COL,IRCBRM01,PA,2026-11,10.10,A\n"
            "D,COL,IRCBRM02,PA,2026-11-30,9.00,A\n"
        )
        result = parse_banrep_tpm_csv(csv)
        self.assertEqual(len(result), 2)
        self.assertEqual(float(result.iloc[-1]), 10.25)

    def test_rate_differential_uses_target_midpoint_and_30_day_comparison(self):
        session = Mock()
        banrep = Mock()
        banrep.raise_for_status.return_value = None
        banrep.text = (
            "FREQ,REF_AREA,MEASURE,UNIT_MEASURE,TIME_PERIOD,OBS_VALUE,OBS_STATUS\n"
            "D,COL,IRCBRM01,PA,2026-10-30,10.00,A\n"
            "D,COL,IRCBRM01,PA,2026-11-30,10.25,A\n"
        )
        fred = Mock()
        fred.raise_for_status.return_value = None
        fred.text = (
            "observation_date,DFEDTARU,DFEDTARL\n"
            "2026-10-30,4.00,3.75\n"
            "2026-11-30,4.00,3.75\n"
        )
        session.get.side_effect = [banrep, fred]

        observation, diagnostic = fetch_rate_differential(
            as_of=date(2026, 11, 30), session=session
        )
        self.assertAlmostEqual(observation["current"], 6.375)
        self.assertAlmostEqual(observation["previous"], 6.125)
        self.assertEqual(observation["max_age_days"], 7)
        self.assertEqual(observation["components"]["us_target_midpoint_pct"], 3.875)
        self.assertEqual(diagnostic["status"], "OK")

    def test_rate_differential_validates_lookback_and_timeout(self):
        with self.assertRaises(ValueError):
            fetch_rate_differential(lookback_days=30)
        with self.assertRaises(ValueError):
            fetch_rate_differential(timeout=0)

    def test_rate_differential_fails_closed_when_banrep_is_stale(self):
        session = Mock()
        banrep = Mock()
        banrep.raise_for_status.return_value = None
        banrep.text = (
            "FREQ,REF_AREA,MEASURE,UNIT_MEASURE,TIME_PERIOD,OBS_VALUE,OBS_STATUS\n"
            "D,COL,IRCBRM01,PA,2026-10-01,10.00,A\n"
        )
        fred = Mock()
        fred.raise_for_status.return_value = None
        fred.text = (
            "observation_date,DFEDTARU,DFEDTARL\n"
            "2026-10-01,4.00,3.75\n"
            "2026-11-30,4.00,3.75\n"
        )
        session.get.side_effect = [banrep, fred]
        observation, diagnostic = fetch_rate_differential(
            as_of=date(2026, 11, 30), session=session
        )
        self.assertIsNone(observation)
        self.assertEqual(diagnostic["status"], "ERROR")
        self.assertIn("desactualizada", diagnostic["reason"])


class InflationAdapterTests(unittest.TestCase):
    @staticmethod
    def make_dane_workbook():
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Indices"
        sheet.append(["Índices IPC total nacional", None, None, None])
        sheet.append(["Mes", 2024, 2025, 2026])
        months = [
            "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
            "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
        ]
        for month_number, month in enumerate(months, start=1):
            sheet.append([month, 90 + month_number, 100 + month_number, 106 + month_number])
        output = BytesIO()
        workbook.save(output)
        return output.getvalue()

    @staticmethod
    def make_bls_payload():
        rows = []
        for year, base, last_month in [(2026, 306, 10), (2025, 300, 12), (2024, 290, 12)]:
            for month in range(last_month, 0, -1):
                rows.append({
                    "year": str(year),
                    "period": f"M{month:02d}",
                    "periodName": "Month",
                    "value": str(base + month),
                    "footnotes": [],
                })
        return {
            "status": "REQUEST_SUCCEEDED",
            "Results": {"series": [{"seriesID": "CUUR0000SA0", "data": rows}]},
        }

    def test_dane_page_discovers_linked_index_workbook(self):
        html = '<a href="/files/indices.xlsx"><img alt="Índices. Series de empalme"></a>'
        self.assertEqual(
            find_dane_index_workbook_url(html),
            "https://www.dane.gov.co/files/indices.xlsx",
        )

    def test_dane_workbook_extracts_monthly_index_by_year(self):
        series = parse_dane_linked_index_workbook(
            self.make_dane_workbook(), as_of=date(2026, 11, 30)
        )
        self.assertEqual(float(series.loc[pd.Period("2026-10", freq="M")]), 116.0)
        self.assertNotIn(pd.Period("2026-12", freq="M"), series.index)

    def test_bls_parser_extracts_monthly_cpi_and_ignores_annual_average(self):
        payload = self.make_bls_payload()
        payload["Results"]["series"][0]["data"].append({
            "year": "2026", "period": "M13", "value": "9999"
        })
        series = parse_bls_cpi_json(payload)
        self.assertIn(pd.Period("2026-10", freq="M"), series.index)
        self.assertTrue(all(period.month <= 12 for period in series.index))

    def test_inflation_differential_aligns_same_months_and_returns_components(self):
        session = Mock()
        page = Mock()
        page.raise_for_status.return_value = None
        page.text = '<a href="/files/indices.xlsx">Índices. Series de empalme</a>'
        xlsx = Mock()
        xlsx.raise_for_status.return_value = None
        xlsx.content = self.make_dane_workbook()
        bls = Mock()
        bls.raise_for_status.return_value = None
        bls.json.return_value = self.make_bls_payload()
        session.get.side_effect = [page, xlsx]
        session.post.return_value = bls

        observation, diagnostic = fetch_inflation_differential(
            as_of=date(2026, 11, 30), session=session
        )
        self.assertIsNotNone(observation)
        self.assertEqual(diagnostic["status"], "OK")
        self.assertEqual(diagnostic["period"], "2026-10")
        self.assertEqual(observation["max_age_days"], 60)
        self.assertEqual(observation["components"]["previous_period"], "2026-09")
        self.assertAlmostEqual(
            observation["current"],
            diagnostic["colombia_yoy_pct"] - diagnostic["us_yoy_pct"],
        )
        self.assertEqual(session.get.call_count, 2)
        self.assertEqual(session.post.call_count, 1)
        self.assertEqual(session.post.call_args.kwargs["json"]["seriesid"], ["CUUR0000SA0"])

    def test_inflation_differential_fails_closed_on_invalid_dane_page(self):
        session = Mock()
        page = Mock()
        page.raise_for_status.return_value = None
        page.text = "<html>sin enlace al archivo oficial</html>"
        session.get.return_value = page
        observation, diagnostic = fetch_inflation_differential(
            as_of=date(2026, 11, 30), session=session
        )
        self.assertIsNone(observation)
        self.assertEqual(diagnostic["status"], "ERROR")
        self.assertIn("no se encontró", diagnostic["reason"])

    def test_inflation_adapter_validates_parameters(self):
        with self.assertRaises(ValueError):
            fetch_inflation_differential(lookback_years=1)
        with self.assertRaises(ValueError):
            fetch_inflation_differential(timeout=0)


if __name__ == "__main__":
    unittest.main()
