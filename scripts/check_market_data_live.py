"""Optional live diagnostic for the Yahoo Finance COP=X history.

Run manually with: python scripts/check_market_data_live.py
This is deliberately not part of required CI because Yahoo availability is external.
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone

import yfinance as yf

from data.market_data import normalize_yfinance_history
from data.quality import validate_market_data


def main() -> int:
    print("Descargando COP=X: period=10y, interval=1d ...", flush=True)
    try:
        downloaded = yf.download(
            "COP=X",
            period="10y",
            interval="1d",
            auto_adjust=True,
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
    print(f"Filas recibidas: {len(history)}")
    if history.empty:
        print("Primera/última fecha: no disponible")
        print("Resultado: REJECTED")
        return 2

    print(f"Primera observación: {history.index.min().isoformat()}")
    print(f"Última observación: {history.index.max().isoformat()}")
    print(f"Antigüedad última observación (días): {report.age_days:.2f}")
    print(f"Amplitud calendario (días): {(history.index.max() - history.index.min()).days}")
    print(f"Columnas: {', '.join(history.columns)}")
    print(f"Fechas duplicadas: {int(history.index.has_duplicates)}")
    gaps = history.index.to_series().sort_values().diff().dt.total_seconds().div(86400)
    print(f"Mayor separación entre observaciones (días): {gaps.max():.1f}")
    print(f"Estado de calidad: {report.status}")
    for issue in report.issues:
        print(f"ERROR: {issue}")
    for warning in report.warnings:
        print(f"ADVERTENCIA: {warning}")

    if report.status != "OK":
        print("Resultado: NO VALIDADO para backtesting/señales.")
        return 1
    print("Resultado: histórico descargado y controles básicos superados.")
    print("Nota: esto no valida precios ejecutables Littio ni rentabilidad predictiva.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
