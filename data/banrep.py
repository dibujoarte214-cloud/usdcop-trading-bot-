"""Official Banco de la República SDMX source for Colombia's TRM.

This is an official daily reference series, not an executable intraday quote.
It must never be presented as the live buy/sell price offered by Littio.
"""
from __future__ import annotations

from datetime import date
from io import StringIO
from typing import Optional

import pandas as pd
import requests

BANREP_SDMX_BASE = "https://totoro.banrep.gov.co/sdmx/rest/data"
BANREP_TRM_FLOW = "BANREP.CIE,DF_TRM,1.0"


class BanrepDataError(RuntimeError):
    """Raised when the official BanRep SDMX series cannot be retrieved."""


def fetch_trm_history(
    start: date,
    end: date,
    *,
    session: Optional[requests.Session] = None,
    timeout: int = 20,
) -> pd.DataFrame:
    """Fetch official daily TRM from BanRep SDMX as a close-only DataFrame."""
    if start > end:
        raise ValueError("La fecha inicial no puede ser posterior a la fecha final.")

    client = session or requests.Session()
    url = f"{BANREP_SDMX_BASE}/{BANREP_TRM_FLOW}/"
    params = {
        "startPeriod": start.isoformat(),
        "endPeriod": end.isoformat(),
        "dimensionAtObservation": "TIME_PERIOD",
        "detail": "full",
        "format": "csv",
    }
    try:
        response = client.get(url, params=params, timeout=timeout)
        response.raise_for_status()
    except requests.RequestException as exc:
        raise BanrepDataError(f"No fue posible consultar la TRM oficial: {exc}") from exc

    try:
        frame = pd.read_csv(StringIO(response.text))
    except (ValueError, pd.errors.ParserError) as exc:
        raise BanrepDataError("La respuesta SDMX de BanRep no contiene un CSV válido.") from exc

    # The October 2026 BanRep SDMX guide's CSV example uses Fecha/Valor.
    # Standard SDMX column names remain as fallbacks for compatible responses.
    date_column = next(
        (name for name in ("Fecha", "TIME_PERIOD", "TIME_PERIOD_START") if name in frame.columns),
        None,
    )
    value_column = next(
        (name for name in ("Valor", "OBS_VALUE") if name in frame.columns),
        None,
    )
    if date_column is None or value_column is None:
        raise BanrepDataError(
            "La respuesta de BanRep no contiene las columnas de fecha y valor esperadas."
        )

    dates = pd.to_datetime(frame[date_column], errors="coerce")
    values = pd.to_numeric(frame[value_column], errors="coerce")
    if dates.isna().any():
        raise BanrepDataError("La serie TRM contiene fechas inválidas.")
    if dates.duplicated().any():
        raise BanrepDataError("La serie TRM contiene fechas duplicadas; no se eliminarán silenciosamente.")
    if values.isna().any() or not values.map(lambda value: pd.notna(value) and float(value) > 0).all():
        raise BanrepDataError("La serie TRM contiene valores vacíos o no positivos.")
    result = pd.DataFrame({"close": values.to_numpy()}, index=dates).sort_index()
    result = result.loc[(result.index.date >= start) & (result.index.date <= end)]
    result.index.name = "date"

    if result.empty:
        raise BanrepDataError("La serie TRM recibida está vacía para el rango solicitado.")

    result.attrs.update(
        {
            "provider": "Banco de la República (SDMX)",
            "instrument": "TRM COP/USD",
            "frequency": "daily",
            "price_type": "official_reference_rate",
            "is_intraday": False,
        }
    )
    return result
