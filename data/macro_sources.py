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
