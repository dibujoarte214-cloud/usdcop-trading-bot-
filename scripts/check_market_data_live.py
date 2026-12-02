"""Optional live diagnostic for the Yahoo Finance COP=X history.

Run manually with: python scripts/check_market_data_live.py
This is deliberately not part of required CI because Yahoo availability is external.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

# Allow direct execution as "python scripts/check_market_data_live.py"
# from the repository root, as used by GitHub Actions and the README.
REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
if str(REPOSITORY_ROOT) not in sys.path:
    sys.path.insert(0, str(REPOSITORY_ROOT))

import pandas as pd
import yfinance as yf

from data.market_data import normalize_yfinance_history
from data.quality import validate_market_data


def main() -> int:
    print("Descargando COP=X: period=10y, interval=1d, repair=True ...", flush=True)
    try:
        downloaded = yf.download(
            "COP=X",
            period="10y",
            interval="1d",
            auto_adjust=True,
            repair=True,
            progress=False,
            group_by="column",
            threads=False,
        )
        history = normalize_yfinance_history(downloaded)
    except Exception as exc:
        print(f"ERROR de descarga/normalización: {type(exc).__name__}: {exc}")
        return 2

    report = validate_market_data(
        history,
        now=datetime.now(timezone.utc),
        max_age_days=4.0,
        max_gap_days=7,
        min_rows=1000,
    )
    print("Reparación automática de Yahoo Finance activada (yfinance repair=True).")
    print(f"Filas recibidas: {len(history)}")
    if history.empty:
        print("Primera/última fecha: no disponible")
        print("Resultado: REJECTED")
        return 2

    print(f"Primera observación: {history.index.min().isoformat()}")
    print(f"Última observación: {history.index.max().isoformat()}")
    print(f"Antigüedad última observación (días): {report.age_days:.2f}")
    calendar_span_days = (history.index.max() - history.index.min()).days
    minimum_ten_year_coverage_days = int(365.25 * 9.5)
    print(f"Amplitud calendario (días): {calendar_span_days}")
    print(f"Cobertura mínima exigida para validar 10 años (días): {minimum_ten_year_coverage_days}")
    print(f"Columnas: {', '.join(history.columns)}")
    print(f"Fechas duplicadas: {int(history.index.has_duplicates)}")
    gaps = history.index.to_series().sort_values().diff().dt.total_seconds().div(86400)
    print(f"Mayor separación entre observaciones (días): {gaps.max():.1f}")
    print(f"Estado de calidad: {report.status}")
    for issue in report.issues:
        print(f"ERROR: {issue}")

    # Show the exact offending OHLC rows without dropping or repairing them.
    ohlc_columns = ["open", "high", "low", "close"]
    if set(ohlc_columns).issubset(history.columns):
        values = history[ohlc_columns].apply(pd.to_numeric, errors="coerce")
        invalid_ohlc = (
            (values["high"] < values[["open", "low", "close"]].max(axis=1))
            | (values["low"] > values[["open", "high", "close"]].min(axis=1))
            | (values <= 0).any(axis=1)
            | values.isna().any(axis=1)
        )
        bad_rows = values.loc[invalid_ohlc]
        print(f"Filas OHLC incoherentes: {len(bad_rows)}")
        if not bad_rows.empty:
            print("Muestra de filas OHLC incoherentes (máximo 10):")
            print(bad_rows.head(10).to_string())
    for warning in report.warnings:
        print(f"ADVERTENCIA: {warning}")

    if calendar_span_days < minimum_ten_year_coverage_days:
        print("ERROR: Yahoo no entregó al menos 9,5 años de histórico; la solicitud de 10 años no queda validada.")
        return 1
    if report.status != "OK":
        print("Resultado: NO VALIDADO para backtesting/señales.")
        return 1
    print("Resultado: histórico descargado y controles básicos superados.")
    print("Nota: esto no valida precios ejecutables Littio ni rentabilidad predictiva.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
