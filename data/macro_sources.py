"""Public FRED CSV adapters for a small, explicitly labeled USD/COP macro input set.

DTWEXBGS is a broad trade-weighted U.S. dollar index, NOT ICE's DXY.
DCOILBRENTEU is the Europe Brent spot price series. Neither is a Littio quote.
The FRED graph CSV export is used as a public download endpoint; it is not the
keyed FRED observations API and may change independently of this application.
"""
from __future__ import annotations

from datetime import date, timedelta
from io import StringIO
from html.parser import HTMLParser
from typing import Optional

import pandas as pd
import requests


FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
MACRO_SERIES = {
    "dollar_index": {
        "series_id": "DTWEXBGS",
        "label": "FRED DTWEXBGS — índice amplio ponderado del dólar (proxy, no DXY)",
    },
    "brent": {
        "series_id": "DCOILBRENTEU",
        "label": "FRED DCOILBRENTEU — Brent spot Europa",
    },
}


class MacroDataError(RuntimeError):
    """Raised when a FRED series cannot be retrieved or parsed safely."""


def parse_fred_csv(text: str, series_id: str) -> pd.Series:
    """Parse one FRED graph CSV series, dropping missing observations."""
    try:
        frame = pd.read_csv(StringIO(text), na_values=[".", ""])
    except (ValueError, pd.errors.ParserError) as exc:
        raise MacroDataError(f"FRED {series_id}: CSV inválido.") from exc

    date_col = "observation_date" if "observation_date" in frame.columns else (
        "DATE" if "DATE" in frame.columns else None
    )
    if date_col is None or series_id not in frame.columns:
        raise MacroDataError(f"FRED {series_id}: faltan columnas de fecha o valor.")

    dates = pd.to_datetime(frame[date_col], errors="coerce")
    values = pd.to_numeric(frame[series_id], errors="coerce")
    result = pd.Series(values.to_numpy(), index=dates, name=series_id)
    result = result.loc[~result.index.isna()].dropna().sort_index()
    result = result.loc[~result.index.duplicated(keep="last")]
    if result.empty:
        raise MacroDataError(f"FRED {series_id}: no hay observaciones numéricas.")
    if not result.map(lambda value: pd.notna(value) and abs(float(value)) != float("inf")).all():
        raise MacroDataError(f"FRED {series_id}: contiene valores no finitos.")
    return result


def fetch_macro_observations(
    *,
    as_of: Optional[date] = None,
    lookback_days: int = 120,
    session: Optional[requests.Session] = None,
    timeout: int = 15,
) -> tuple[dict, dict]:
    """Fetch the latest two valid observations per configured macro factor.

    Returns (observations, diagnostics). Individual series failures are
    isolated so one provider error cannot fabricate a score for another.
    """
    if isinstance(lookback_days, bool) or not isinstance(lookback_days, int) or lookback_days < 2:
        raise ValueError("lookback_days debe ser un entero de al menos 2.")
    if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout <= 0:
        raise ValueError("timeout debe ser un entero positivo.")

    today = as_of or date.today()
    start = today - timedelta(days=lookback_days)
    client = session or requests.Session()
    observations = {}
    diagnostics = {}

    for factor, metadata in MACRO_SERIES.items():
        series_id = metadata["series_id"]
        params = {"id": series_id, "cosd": start.isoformat(), "coed": today.isoformat()}
        try:
            response = client.get(FRED_CSV_URL, params=params, timeout=timeout)
            response.raise_for_status()
            series = parse_fred_csv(response.text, series_id)
            series = series.loc[series.index.date <= today]
            if len(series) < 2:
                raise MacroDataError(f"FRED {series_id}: se requieren dos observaciones.")
            previous_date, current_date = series.index[-2], series.index[-1]
            previous, current = float(series.iloc[-2]), float(series.iloc[-1])
            if not pd.notna(previous) or not pd.notna(current):
                raise MacroDataError(f"FRED {series_id}: valores inválidos.")
            age_days = (today - current_date.date()).days
            if age_days < 0:
                raise MacroDataError(f"FRED {series_id}: la observación más reciente está en el futuro.")
            observations[factor] = {
                "current": current,
                "previous": previous,
                "observed_at": current_date.date().isoformat(),
                "source": metadata["label"],
                "max_age_days": 7,
            }
            diagnostics[factor] = {
                "status": "OK" if age_days <= 7 else "STALE",
                "series_id": series_id,
                "current_date": current_date.date().isoformat(),
                "previous_date": previous_date.date().isoformat(),
                "current": current,
                "previous": previous,
                "age_days": age_days,
                "max_age_days": 7,
                "source": metadata["label"],
            }
            if age_days > 7:
                diagnostics[factor]["reason"] = (
                    f"Observación desactualizada: {age_days} días; máximo permitido 7."
                )
        except (requests.RequestException, MacroDataError, ValueError, TypeError) as exc:
            diagnostics[factor] = {
                "status": "ERROR",
                "series_id": series_id,
                "source": metadata["label"],
                "reason": str(exc),
            }

    return observations, diagnostics


BANREP_SDMX_BASE = "https://totoro.banrep.gov.co/sdmx/rest/data"
BANREP_TPM_FLOW = "BANREP.CIE,DF_TPM,1.0"
FED_TARGET_SERIES = ("DFEDTARU", "DFEDTARL")


def parse_banrep_tpm_csv(text: str) -> pd.Series:
    """Parse BanRep's daily policy-rate series (annual percent, effective rate)."""
    try:
        frame = pd.read_csv(StringIO(text), na_values=[".", ""])
    except (ValueError, pd.errors.ParserError) as exc:
        raise MacroDataError("BanRep TPM: CSV inválido.") from exc

    required = {"TIME_PERIOD", "OBS_VALUE", "FREQ", "REF_AREA", "MEASURE", "UNIT_MEASURE"}
    if not required.issubset(frame.columns):
        raise MacroDataError(
            "BanRep TPM: faltan columnas SDMX requeridas: "
            + ", ".join(sorted(required - set(frame.columns)))
        )

    selected = frame.loc[
        (frame["FREQ"].astype(str) == "D")
        & (frame["REF_AREA"].astype(str) == "COL")
        & (frame["MEASURE"].astype(str) == "IRCBRM01")
        & (frame["UNIT_MEASURE"].astype(str) == "PA")
    ].copy()
    if "OBS_STATUS" in selected.columns:
        selected = selected.loc[selected["OBS_STATUS"].astype(str).isin(["A", ""])]

    dates = pd.to_datetime(selected["TIME_PERIOD"], errors="coerce")
    values = pd.to_numeric(selected["OBS_VALUE"], errors="coerce")
    result = pd.Series(values.to_numpy(), index=dates, name="BANREP_TPM")
    result = result.loc[~result.index.isna()].dropna().sort_index()
    result = result.loc[~result.index.duplicated(keep="last")]
    if result.empty:
        raise MacroDataError("BanRep TPM: no se encontró la serie diaria COL/IRCBRM01/PA.")
    if not result.map(lambda value: pd.notna(value) and abs(float(value)) != float("inf")).all():
        raise MacroDataError("BanRep TPM: contiene valores no finitos.")
    return result


def parse_fred_multiple_csv(text: str, series_ids: tuple[str, ...]) -> pd.DataFrame:
    """Parse several named FRED graph CSV series on their observation dates."""
    try:
        frame = pd.read_csv(StringIO(text), na_values=[".", ""])
    except (ValueError, pd.errors.ParserError) as exc:
        raise MacroDataError("FRED: CSV de tasas inválido.") from exc
    date_col = "observation_date" if "observation_date" in frame.columns else (
        "DATE" if "DATE" in frame.columns else None
    )
    if date_col is None or any(series_id not in frame.columns for series_id in series_ids):
        raise MacroDataError("FRED: faltan columnas de fecha o series de tasas.")
    dates = pd.to_datetime(frame[date_col], errors="coerce")
    result = pd.DataFrame(
        {
            series_id: pd.to_numeric(frame[series_id], errors="coerce").to_numpy()
            for series_id in series_ids
        },
        index=dates,
    )
    result = result.loc[~result.index.isna()].sort_index()
    result = result.loc[~result.index.duplicated(keep="last")].dropna(how="any")
    if result.empty:
        raise MacroDataError("FRED: no hay observaciones completas para el rango objetivo.")
    if not all(result[column].map(lambda value: pd.notna(value) and abs(float(value)) != float("inf")).all() for column in series_ids):
        raise MacroDataError("FRED: contiene valores no finitos.")
    return result


def fetch_rate_differential(
    *,
    as_of: Optional[date] = None,
    lookback_days: int = 120,
    session: Optional[requests.Session] = None,
    timeout: int = 15,
) -> tuple[dict, dict]:
    """Build Colombia TPM minus the midpoint of the U.S. FOMC target range.

    The factor compares the latest spread with its value around 30 days earlier.
    This is a policy-rate differential, not a market yield or executable quote.
    """
    if isinstance(lookback_days, bool) or not isinstance(lookback_days, int) or lookback_days < 45:
        raise ValueError("lookback_days debe ser un entero de al menos 45 para comparar con hace 30 días.")
    if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout <= 0:
        raise ValueError("timeout debe ser un entero positivo.")

    today = as_of or date.today()
    start = today - timedelta(days=lookback_days)
    client = session or requests.Session()
    diagnostics = {"status": "ERROR", "source": "Banco de la República / Board of Governors via FRED"}

    try:
        banrep_response = client.get(
            f"{BANREP_SDMX_BASE}/{BANREP_TPM_FLOW}/",
            params={
                "startPeriod": start.isoformat(),
                "endPeriod": today.isoformat(),
                "dimensionAtObservation": "TIME_PERIOD",
                "detail": "full",
                "format": "csv",
            },
            timeout=timeout,
        )
        banrep_response.raise_for_status()
        colombia = parse_banrep_tpm_csv(banrep_response.text)
        colombia = colombia.loc[colombia.index.date <= today]
        if colombia.empty:
            raise MacroDataError("BanRep TPM: no hay observaciones hasta la fecha solicitada.")

        fred_response = client.get(
            FRED_CSV_URL,
            params={
                "id": ",".join(FED_TARGET_SERIES),
                "cosd": start.isoformat(),
                "coed": today.isoformat(),
            },
            timeout=timeout,
        )
        fred_response.raise_for_status()
        fed = parse_fred_multiple_csv(fred_response.text, FED_TARGET_SERIES)
        fed = fed.loc[fed.index.date <= today]
        if fed.empty:
            raise MacroDataError("FRED: no hay observaciones de los límites de la tasa objetivo Fed.")

        fed_midpoint = (fed[FED_TARGET_SERIES[0]] + fed[FED_TARGET_SERIES[1]]) / 2.0
        combined = pd.concat(
            [colombia.rename("colombia"), fed_midpoint.rename("us")], axis=1
        ).sort_index().ffill().dropna()
        if combined.empty:
            raise MacroDataError("No hay fechas comunes para calcular el diferencial de tasas.")

        latest_colombia = colombia.index.max()
        latest_us = fed_midpoint.index.max()
        if (today - latest_colombia.date()).days > 7:
            raise MacroDataError("La tasa de política de BanRep está desactualizada (más de 7 días).")
        if (today - latest_us.date()).days > 7:
            raise MacroDataError("La tasa objetivo de la Fed está desactualizada (más de 7 días).")

        current_date = min(latest_colombia, latest_us)
        available = combined.loc[:current_date]
        if available.empty:
            raise MacroDataError("No hay observaciones alineadas para la fecha más reciente.")
        comparison_cutoff = current_date - pd.Timedelta(days=30)
        previous_window = available.loc[:comparison_cutoff]
        if previous_window.empty:
            raise MacroDataError("No hay una referencia histórica de tasas de hace aproximadamente 30 días.")

        current_row = available.iloc[-1]
        previous_row = previous_window.iloc[-1]
        previous_date = previous_window.index[-1]
        aligned_colombia_date = colombia.loc[:current_date].index.max()
        aligned_us_date = fed_midpoint.loc[:current_date].index.max()
        current_spread = float(current_row["colombia"] - current_row["us"])
        previous_spread = float(previous_row["colombia"] - previous_row["us"])

        observation = {
            "current": current_spread,
            "previous": previous_spread,
            "observed_at": current_date.date().isoformat(),
            "source": "BanRep TPM diaria menos punto medio del rango objetivo FOMC (FRED DFEDTARU/DFEDTARL)",
            "max_age_days": 7,
            "components": {
                "colombia_rate_pct": float(current_row["colombia"]),
                "colombia_observed_at": aligned_colombia_date.date().isoformat(),
                "us_target_midpoint_pct": float(current_row["us"]),
                "us_observed_at": aligned_us_date.date().isoformat(),
                "comparison_date": previous_date.date().isoformat(),
            },
        }
        diagnostics = {
            "status": "OK",
            "current_spread_pp": current_spread,
            "previous_spread_pp": previous_spread,
            "change_pp": current_spread - previous_spread,
            "colombia_rate_pct": float(current_row["colombia"]),
            "colombia_observed_at": aligned_colombia_date.date().isoformat(),
            "us_target_midpoint_pct": float(current_row["us"]),
            "us_observed_at": aligned_us_date.date().isoformat(),
            "comparison_date": previous_date.date().isoformat(),
            "source": observation["source"],
        }
        return observation, diagnostics
    except (requests.RequestException, MacroDataError, ValueError, TypeError) as exc:
        diagnostics["reason"] = str(exc)
        return None, diagnostics


# DANE publishes a monthly Excel annex containing the linked national CPI index
# series. The current page is used to discover the current workbook URL rather
# than hard-coding a month-specific file path.
DANE_IPC_HISTORY_URL = (
    "https://www.dane.gov.co/index.php/estadisticas-por-tema/precios-y-costos/"
    "indice-de-precios-al-consumidor-ipc/ipc-informacion-tecnica"
)
BLS_CPI_URL = "https://api.bls.gov/publicAPI/v1/timeseries/data/"
BLS_CPI_SERIES = "CUUR0000SA0"


class _DaneAnchorParser(HTMLParser):
    """Collect anchor hrefs and visible/alt text without a third-party parser."""

    def __init__(self):
        super().__init__()
        self.links = []
        self._href = None
        self._parts = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "a":
            self._href = attrs.get("href")
            self._parts = []
        elif tag.lower() == "img" and self._href:
            self._parts.append(attrs.get("alt", ""))

    def handle_data(self, data):
        if self._href:
            self._parts.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "a" and self._href:
            self.links.append((self._href, " ".join(self._parts)))
            self._href = None
            self._parts = []


def find_dane_index_workbook_url(html: str) -> str:
    """Find the official DANE linked-index workbook in the current IPC page."""
    parser = _DaneAnchorParser()
    parser.feed(html)
    for href, label in parser.links:
        normalized = " ".join(label.lower().split())
        if "índices. series de empalme" in normalized or "indices. series de empalme" in normalized:
            if href.startswith("/"):
                return "https://www.dane.gov.co" + href
            if href.startswith("http://") or href.startswith("https://"):
                return href
    raise MacroDataError("DANE: no se encontró el enlace oficial de índices de empalme.")


def _month_number(value) -> Optional[int]:
    import unicodedata

    if value is None:
        return None
    name = unicodedata.normalize("NFKD", str(value).strip().lower())
    name = "".join(char for char in name if not unicodedata.combining(char))
    name = name.rstrip(".")
    months = {
        "enero": 1, "febrero": 2, "marzo": 3, "abril": 4,
        "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
        "septiembre": 9, "setiembre": 9, "octubre": 10,
        "noviembre": 11, "diciembre": 12,
    }
    return months.get(name)


def parse_dane_linked_index_workbook(content: bytes, *, as_of: Optional[date] = None) -> pd.Series:
    """Extract monthly national CPI linked-index values from DANE's XLSX annex."""
    from io import BytesIO
    from openpyxl import load_workbook

    if not isinstance(content, (bytes, bytearray)) or not content:
        raise MacroDataError("DANE: el archivo XLSX está vacío o no es binario.")
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise MacroDataError("DANE: no se pudo abrir el anexo XLSX.") from exc

    latest_year = (as_of or date.today()).year
    observations = {}
    try:
        for sheet in workbook.worksheets:
            rows = sheet.iter_rows(values_only=True)
            materialized = list(rows)
            for header_index, header in enumerate(materialized):
                year_columns = {}
                for column_index, value in enumerate(header):
                    try:
                        year = int(float(str(value).strip()))
                    except (TypeError, ValueError, OverflowError):
                        continue
                    if 2003 <= year <= latest_year:
                        year_columns[column_index] = year
                if len(year_columns) < 3:
                    continue

                for row in materialized[header_index + 1:]:
                    month = None
                    for cell in row[:3]:
                        month = _month_number(cell)
                        if month is not None:
                            break
                    if month is None:
                        continue
                    for column_index, year in year_columns.items():
                        if column_index >= len(row):
                            continue
                        raw = row[column_index]
                        if raw is None:
                            continue
                        if isinstance(raw, str):
                            raw = raw.strip().replace(" ", "")
                            if "," in raw and "." in raw:
                                raw = raw.replace(".", "").replace(",", ".")
                            elif "," in raw:
                                raw = raw.replace(",", ".")
                        try:
                            value = float(raw)
                        except (TypeError, ValueError, OverflowError):
                            continue
                        if pd.notna(value) and value > 0 and year <= latest_year:
                            period = pd.Period(year=year, month=month, freq="M")
                            if period.end_time.date() <= (as_of or date.today()):
                                observations[period] = value
                if observations:
                    break
            if observations:
                break
    finally:
        workbook.close()

    if not observations:
        raise MacroDataError("DANE: no se pudo localizar la tabla mensual de índices (mes/años).")
    result = pd.Series(observations, dtype=float, name="DANE_CPI_INDEX").sort_index()
    return result


def parse_bls_cpi_json(payload: dict) -> pd.Series:
    """Parse the BLS public API CPI-U all-items, not-seasonally-adjusted index."""
    if not isinstance(payload, dict) or payload.get("status") != "REQUEST_SUCCEEDED":
        raise MacroDataError("BLS: la API no devolvió REQUEST_SUCCEEDED.")
    try:
        result_block = payload["Results"]
        if isinstance(result_block, list):
            series_list = result_block[0]["series"]
        else:
            series_list = result_block["series"]
        series = next(item for item in series_list if item.get("seriesID") == BLS_CPI_SERIES)
        rows = series["data"]
    except (KeyError, StopIteration, TypeError) as exc:
        raise MacroDataError("BLS: falta la serie CPI-U CUUR0000SA0.") from exc

    values = {}
    for item in rows:
        period_code = str(item.get("period", ""))
        if not (len(period_code) == 3 and period_code.startswith("M") and period_code[1:].isdigit()):
            continue
        month = int(period_code[1:])
        if not 1 <= month <= 12:
            continue
        try:
            year = int(item["year"])
            value = float(item["value"])
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if year < 1900 or not pd.notna(value) or value <= 0 or abs(value) == float("inf"):
            continue
        values[pd.Period(year=year, month=month, freq="M")] = value

    if not values:
        raise MacroDataError("BLS: no hay observaciones mensuales válidas de CPI-U.")
    return pd.Series(values, dtype=float, name=BLS_CPI_SERIES).sort_index()


def fetch_inflation_differential(
    *,
    as_of: Optional[date] = None,
    lookback_years: int = 3,
    session: Optional[requests.Session] = None,
    timeout: int = 20,
) -> tuple[Optional[dict], dict]:
    """Fetch DANE and BLS CPI indices and compare YoY inflation in common months.

    The current factor is Colombia YoY CPI inflation minus U.S. YoY CPI
    inflation. The previous value is the same differential one month earlier.
    The DANE linked-index workbook is discovered from DANE's current IPC page;
    U.S. CPI-U is retrieved from the BLS public API.
    """
    if isinstance(lookback_years, bool) or not isinstance(lookback_years, int) or lookback_years < 2:
        raise ValueError("lookback_years debe ser un entero de al menos 2.")
    if isinstance(timeout, bool) or not isinstance(timeout, int) or timeout <= 0:
        raise ValueError("timeout debe ser un entero positivo.")

    today = as_of or date.today()
    client = session or requests.Session()
    diagnostic = {
        "status": "ERROR",
        "source": "DANE IPC total nacional / BLS CPI-U all items NSA",
    }
    try:
        page_response = client.get(DANE_IPC_HISTORY_URL, timeout=timeout)
        page_response.raise_for_status()
        workbook_url = find_dane_index_workbook_url(page_response.text)

        xlsx_response = client.get(workbook_url, timeout=timeout)
        xlsx_response.raise_for_status()
        colombia_index = parse_dane_linked_index_workbook(xlsx_response.content, as_of=today)

        start_year = today.year - lookback_years
        bls_response = client.post(
            BLS_CPI_URL,
            json={
                "seriesid": [BLS_CPI_SERIES],
                "startyear": str(start_year),
                "endyear": str(today.year),
            },
            headers={"Content-Type": "application/json"},
            timeout=timeout,
        )
        bls_response.raise_for_status()
        us_index = parse_bls_cpi_json(bls_response.json())

        colombia_yoy = colombia_index / colombia_index.shift(12) - 1.0
        us_yoy = us_index / us_index.shift(12) - 1.0
        common = sorted(set(colombia_yoy.dropna().index) & set(us_yoy.dropna().index))
        if not common:
            raise MacroDataError("No hay meses comunes para comparar la inflación interanual.")
        current_period = common[-1]
        previous_period = current_period - 1
        if previous_period not in common:
            raise MacroDataError("Falta el mes inmediatamente anterior para medir el cambio del diferencial.")

        col_current = float(colombia_yoy.loc[current_period] * 100.0)
        us_current = float(us_yoy.loc[current_period] * 100.0)
        col_previous = float(colombia_yoy.loc[previous_period] * 100.0)
        us_previous = float(us_yoy.loc[previous_period] * 100.0)
        current_diff = col_current - us_current
        previous_diff = col_previous - us_previous
        observed_at = current_period.end_time.date()
        age_days = (today - observed_at).days
        if age_days < 0 or age_days > 60:
            raise MacroDataError(
                f"IPC comparable desactualizado: último mes común {current_period}, antigüedad {age_days} días."
            )

        observation = {
            "current": current_diff,
            "previous": previous_diff,
            "observed_at": observed_at.isoformat(),
            "source": "DANE IPC total nacional (índice empalmado) menos BLS CPI-U NSA (inflación interanual)",
            "max_age_days": 60,
            "components": {
                "period": str(current_period),
                "colombia_yoy_pct": col_current,
                "us_yoy_pct": us_current,
                "previous_period": str(previous_period),
                "previous_colombia_yoy_pct": col_previous,
                "previous_us_yoy_pct": us_previous,
                "dane_workbook_url": workbook_url,
                "bls_series_id": BLS_CPI_SERIES,
            },
        }
        diagnostic = {
            "status": "OK",
            "period": str(current_period),
            "observed_at": observed_at.isoformat(),
            "colombia_yoy_pct": col_current,
            "us_yoy_pct": us_current,
            "inflation_differential_pp": current_diff,
            "change_vs_previous_month_pp": current_diff - previous_diff,
            "previous_period": str(previous_period),
            "source": observation["source"],
            "dane_workbook_url": workbook_url,
            "bls_series_id": BLS_CPI_SERIES,
        }
        return observation, diagnostic
    except (requests.RequestException, MacroDataError, ValueError, TypeError, KeyError) as exc:
        diagnostic["reason"] = str(exc)
        return None, diagnostic
