"""Close-only analytics for official daily USD/COP reference series.

Never manufactures OHLC fields. TRM is a daily reference rate, not an
executable intraday price; indicators are descriptive trend context only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import math
from typing import Optional

import numpy as np
import pandas as pd


@dataclass
class CloseSeriesReport:
    status: str
    rows: int
    latest_date: Optional[str] = None
    age_days: Optional[float] = None
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def validate_close_series(
    data: pd.DataFrame,
    *,
    now: Optional[datetime] = None,
    max_age_days: float = 4.0,
    min_rows: int = 200,
) -> CloseSeriesReport:
    """Validate a positive, unique, daily close-only reference series."""
    if data is None or data.empty or "close" not in data.columns:
        return CloseSeriesReport("REJECTED", 0, issues=["No hay una serie close válida."])
    frame = data.copy()
    try:
        idx = pd.to_datetime(frame.index, errors="coerce", utc=True)
    except (TypeError, ValueError):
        return CloseSeriesReport("REJECTED", len(frame), issues=["Índice de fechas inválido."])
    issues, warnings = [], []
    if idx.isna().any():
        issues.append("Hay fechas inválidas.")
    if idx.duplicated().any():
        issues.append("Hay fechas duplicadas.")
    close = pd.to_numeric(frame["close"], errors="coerce")
    if close.isna().any():
        issues.append("Hay cierres ausentes o no numéricos.")
    elif not np.isfinite(close.to_numpy(dtype=float)).all():
        issues.append("Hay cierres no finitos.")
    elif (close <= 0).any():
        issues.append("Hay cierres no positivos.")
    latest_date, age_days = None, None
    valid = idx[~idx.isna()]
    if len(valid):
        latest = valid.max()
        latest_date = latest.strftime("%Y-%m-%d")
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        age_days = max(0.0, (current.astimezone(timezone.utc) - latest.to_pydatetime()).total_seconds()/86400)
        if age_days > max_age_days:
            issues.append(f"El último cierre tiene {age_days:.1f} días; supera el máximo de {max_age_days:.1f}.")
        if not idx.is_monotonic_increasing:
            warnings.append("Las fechas no están ordenadas; se ordenarán para calcular indicadores.")
    if len(frame) < min_rows:
        warnings.append(f"Histórico corto: {len(frame)} observaciones; referencia mínima {min_rows}.")
    status = "REJECTED" if issues else ("WARNING" if warnings else "OK")
    return CloseSeriesReport(status, len(frame), latest_date, age_days, issues, warnings)


def calculate_close_indicators(data: pd.DataFrame) -> pd.DataFrame:
    """Calculate only indicators supported by a close-only series."""
    if data is None or data.empty or "close" not in data.columns:
        raise ValueError("Se requiere una serie close no vacía.")
    if data.index.has_duplicates:
        raise ValueError("La serie contiene fechas duplicadas.")
    x = data[["close"]].copy().sort_index()
    x["close"] = pd.to_numeric(x["close"], errors="coerce")
    if x["close"].isna().any() or not np.isfinite(x["close"].to_numpy(dtype=float)).all():
        raise ValueError("La serie close contiene valores inválidos.")
    if (x["close"] <= 0).any():
        raise ValueError("Los cierres deben ser positivos.")
    close = x["close"]
    x["ema20"] = close.ewm(span=20, adjust=False).mean()
    x["ema50"] = close.ewm(span=50, adjust=False).mean()
    x["ema200"] = close.ewm(span=200, adjust=False).mean()
    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    x["rsi14"] = (100 - 100/(1+rs)).where(loss != 0, np.where(gain != 0, 100.0, 50.0))
    x["macd"] = close.ewm(span=12, adjust=False).mean() - close.ewm(span=26, adjust=False).mean()
    x["macd_signal"] = x["macd"].ewm(span=9, adjust=False).mean()
    x["volatility20_pct"] = close.pct_change().rolling(20).std() * math.sqrt(252) * 100
    x.attrs.update(data.attrs)
    return x.replace([np.inf, -np.inf], np.nan)


def close_technical_score(row: pd.Series) -> int:
    """Descriptive score in [-5, 5], not a probability or standalone advice."""
    required = {"close", "ema20", "ema50", "ema200", "rsi14", "macd", "macd_signal"}
    if not required.issubset(row.index) or row[list(required)].isna().any():
        raise ValueError("Faltan indicadores close-only para puntuar.")
    return int(
        (1 if row["close"] > row["ema20"] else -1)
        + (1 if row["ema20"] > row["ema50"] else -1)
        + (1 if row["ema50"] > row["ema200"] else -1)
        + (1 if row["macd"] > row["macd_signal"] else -1)
        + (1 if row["rsi14"] > 55 else (-1 if row["rsi14"] < 45 else 0))
    )
