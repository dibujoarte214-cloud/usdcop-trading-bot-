"""Live smoke check for the public Banco de la República TRM SDMX endpoint.

This is deliberately separate from deterministic unit tests. It verifies that
GitHub Actions can reach the real service and that the current CSV response
matches the adapter. It does not treat TRM as an intraday or Littio quote.
"""
from datetime import date, timedelta
from pathlib import Path
import sys

# When executed as ``python scripts/check_banrep_live.py``, Python puts the
# scripts directory (not the repository root) first on sys.path.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.banrep import fetch_trm_history


def main() -> None:
    end = date.today()
    start = end - timedelta(days=45)
    data = fetch_trm_history(start, end)

    if data.empty:
        raise SystemExit("BanRep devolvió una serie vacía.")

    latest = data.index.max().date()
    if latest > end:
        raise SystemExit(f"BanRep devolvió una fecha futura: {latest}.")

    print("BanRep SDMX live check: OK")
    print(f"Periodo consultado: {start} a {end}")
    print(f"Observaciones recibidas: {len(data)}")
    print(f"Última observación: {latest}")
    print(f"Último valor TRM: {data.iloc[-1]['close']:.2f} COP/USD")
    print("Tipo de dato: TRM oficial diaria; no es cotización intradía de Littio.")


if __name__ == "__main__":
    main()
