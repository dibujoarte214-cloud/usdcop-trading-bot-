"""Normalización estricta de descargas Yahoo Finance para USD/COP."""
from __future__ import annotations

import pandas as pd


_FIELD_NAMES = {
    "OPEN": "open",
    "HIGH": "high",
    "LOW": "low",
    "CLOSE": "close",
    "VOLUME": "volume",
}


def normalize_yfinance_history(download: pd.DataFrame) -> pd.DataFrame:
    """Return canonical OHLC[V] columns from single- or multi-ticker yfinance output.

    yfinance has returned both (Price, Ticker) and (Ticker, Price) column
    layouts across versions/options. Identify the OHLC field in each tuple
    rather than assuming which MultiIndex level contains it. Ambiguous or
    incomplete schemas fail closed; duplicate dates are retained for the
    quality validator to reject instead of being silently dropped.
    """
    if download is None or download.empty:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])

    selected: dict[str, pd.Series] = {}
    for column in download.columns:
        parts = column if isinstance(column, tuple) else (column,)
        fields = {
            _FIELD_NAMES[str(part).strip().upper()]
            for part in parts
            if str(part).strip().upper() in _FIELD_NAMES
        }
        if len(fields) > 1:
            raise ValueError(f"Columna ambigua de Yahoo Finance: {column!r}.")
        if not fields:
            continue
        field = fields.pop()
        if field in selected:
            raise ValueError(f"Yahoo Finance devolvió la columna {field!r} más de una vez.")
        selected[field] = download[column]

    required = {"open", "high", "low", "close"}
    missing = sorted(required - selected.keys())
    if missing:
        raise ValueError(
            "La descarga de Yahoo Finance no contiene OHLC completo; faltan: "
            + ", ".join(missing)
        )

    result = pd.DataFrame(selected, index=download.index)
    try:
        dates = pd.to_datetime(result.index, errors="coerce")
    except (TypeError, ValueError) as exc:
        raise ValueError("Yahoo Finance devolvió un índice de fechas inválido.") from exc
    if dates.isna().any():
        raise ValueError("Yahoo Finance devolvió fechas inválidas.")
    result.index = pd.DatetimeIndex(dates, name=download.index.name)
    result.columns = [str(column).lower() for column in result.columns]
    return result.sort_index()
