"""Public FRED CSV adapters for a small, explicitly labeled USD/COP macro input set.

DTWEXBGS is a broad trade-weighted U.S. dollar index, NOT ICE's DXY.
DCOILBRENTEU is the Europe Brent spot price series. Neither is a Littio quote.
The FRED graph CSV export is used as a public download endpoint; it is not the
keyed FRED observations API and may change independently of this application.
"""
from __future__ import annotations

from datetime import date, timedelta
from io import StringIO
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
            observations[factor] = {
                "current": current,
                "previous": previous,
                "observed_at": current_date.date().isoformat(),
                "source": metadata["label"],
            }
            diagnostics[factor] = {
                "status": "OK",
                "series_id": series_id,
                "current_date": current_date.date().isoformat(),
                "previous_date": previous_date.date().isoformat(),
                "current": current,
                "previous": previous,
                "source": metadata["label"],
            }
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
