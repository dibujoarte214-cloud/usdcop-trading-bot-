"""Validaciones de calidad para series históricas USD/COP.

Este módulo no descarga datos ni genera señales. Evalúa el contenido recibido
y devuelve un diagnóstico explícito para que la aplicación pueda decidir si
es seguro continuar con el análisis.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import math
from datetime import datetime, timezone
from typing import Optional

import pandas as pd


@dataclass
class DataQualityReport:
    status: str
    issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    rows: int = 0
    latest_date: Optional[str] = None
    age_days: Optional[float] = None

    @property
    def is_usable(self) -> bool:
        """True only when there are no blocking data-quality issues."""
        return self.status in {"OK", "WARNING"}


def validate_market_data(
    data: pd.DataFrame,
    *,
    now: Optional[datetime] = None,
    max_age_days: float = 4.0,
    max_gap_days: int = 7,
    min_rows: int = 200,
) -> DataQualityReport:
    """Validate a daily OHLC/close series without modifying the input.

    Blocking issues:
    - Empty data or missing/non-numeric/non-positive OHLC prices.
    - Duplicate timestamps.
    - Invalid OHLC relationships when all OHLC columns are available.

    Warnings:
    - Stale last observation, large calendar gaps, short history, or unsorted
      timestamps. Warnings remain usable but must be visible to the user.
    """
    if data is None or data.empty:
        return DataQualityReport(
            status="REJECTED",
            issues=["No hay datos disponibles."],
        )

    frame = data.copy()
    frame.columns = [str(column).lower() for column in frame.columns]
    required_ohlc = {"open", "high", "low", "close"}
    missing_ohlc = sorted(required_ohlc - set(frame.columns))
    if missing_ohlc:
        return DataQualityReport(
            status="REJECTED",
            issues=["Faltan columnas OHLC obligatorias: " + ", ".join(missing_ohlc) + "."],
            rows=len(frame),
        )

    issues: list[str] = []
    warnings: list[str] = []

    try:
        index = pd.to_datetime(frame.index, errors="coerce", utc=True)
    except (TypeError, ValueError):
        index = pd.DatetimeIndex([pd.NaT] * len(frame), tz="UTC")

    if index.isna().any():
        issues.append("Hay fechas inválidas en el histórico.")
    if index.duplicated().any():
        issues.append("Hay fechas duplicadas en el histórico.")
    if not index.is_monotonic_increasing:
        warnings.append("Las fechas no están ordenadas; se ordenarán antes del análisis.")

    close = pd.to_numeric(frame["close"], errors="coerce")
    if close.isna().any():
        issues.append("El cierre contiene valores vacíos o no numéricos.")
    elif not close.map(lambda value: math.isfinite(float(value))).all():
        issues.append("El cierre contiene precios no finitos.")
    elif (close <= 0).any():
        issues.append("El cierre contiene precios iguales o inferiores a cero.")

    ohlc = {"open", "high", "low", "close"}
    if ohlc.issubset(frame.columns):
        values = frame[list(ohlc)].apply(pd.to_numeric, errors="coerce")
        if values.isna().any().any():
            issues.append("Hay valores OHLC vacíos o no numéricos.")
        elif not values.apply(lambda column: column.map(lambda value: math.isfinite(float(value)))).all().all():
            issues.append("Hay valores OHLC no finitos.")
        else:
            invalid = (
                (values["high"] < values[["open", "low", "close"]].max(axis=1))
                | (values["low"] > values[["open", "high", "close"]].min(axis=1))
                | (values[["open", "high", "low", "close"]] <= 0).any(axis=1)
            )
            if invalid.any():
                issues.append("Hay velas OHLC con precios incoherentes.")

    valid_dates = index[~index.isna()]
    latest_date = None
    age_days = None
    if len(valid_dates):
        latest = valid_dates.max()
        latest_date = latest.strftime("%Y-%m-%d")
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        age_days = max(0.0, (current.astimezone(timezone.utc) - latest.to_pydatetime()).total_seconds() / 86400)
        if age_days > max_age_days:
            issues.append(
                f"El último dato tiene {age_days:.1f} días y supera el límite de "
                f"{max_age_days:.1f}; se bloquean las señales por antigüedad."
            )

        ordered = pd.DatetimeIndex(valid_dates).sort_values()
        if len(ordered) > 1:
            gaps = ordered.to_series().diff().dt.total_seconds().div(86400)
            if (gaps > max_gap_days).any():
                warnings.append("Hay interrupciones amplias en las fechas del histórico.")

    if len(frame) < min_rows:
        warnings.append(
            f"Histórico corto: {len(frame)} filas; se esperaban al menos {min_rows}."
        )

    status = "REJECTED" if issues else ("WARNING" if warnings else "OK")
    return DataQualityReport(
        status=status,
        issues=issues,
        warnings=warnings,
        rows=len(frame),
        latest_date=latest_date,
        age_days=age_days,
    )
