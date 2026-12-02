"""Indicadores técnicos descriptivos para el análisis USD/COP."""
from __future__ import annotations

import numpy as np
import pandas as pd


def calculate_indicators(data: pd.DataFrame) -> pd.DataFrame:
    """Calcula tendencia, momentum, volatilidad, ATR, bandas y rupturas.

    Los niveles de soporte/resistencia usan las 20 sesiones anteriores
    (desplazadas un día) para evitar incluir el precio actual en el umbral.
    """
    required = {"open", "high", "low", "close"}
    if data is None or data.empty or not required.issubset(data.columns):
        raise ValueError("Se requieren datos OHLC no vacíos.")

    x = data.copy()
    if x.index.has_duplicates:
        raise ValueError("El histórico contiene fechas duplicadas.")
    for column in required:
        x[column] = pd.to_numeric(x[column], errors="coerce")
    x = x.sort_index()
    if x[list(required)].isna().any().any():
        raise ValueError("Los datos OHLC contienen valores ausentes o no numéricos.")
    if not np.isfinite(x[list(required)].to_numpy(dtype=float)).all():
        raise ValueError("Los datos OHLC contienen valores no finitos.")
    if (x[["open", "high", "low", "close"]] <= 0).any().any():
        raise ValueError("Los precios OHLC deben ser positivos.")
    if (x["high"] < x[["open", "low", "close"]].max(axis=1)).any():
        raise ValueError("El máximo OHLC es inconsistente.")
    if (x["low"] > x[["open", "high", "close"]].min(axis=1)).any():
        raise ValueError("El mínimo OHLC es inconsistente.")

    close = x["close"]
    x["ema20"] = close.ewm(span=20).mean()
    x["ema50"] = close.ewm(span=50).mean()
    x["ema200"] = close.ewm(span=200).mean()

    delta = close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14).mean()
    rs = gain / loss.replace(0, np.nan)
    x["rsi"] = 100 - 100 / (1 + rs)
    x["rsi"] = x["rsi"].where(loss != 0, np.where(gain != 0, 100.0, 50.0))

    x["macd"] = close.ewm(span=12).mean() - close.ewm(span=26).mean()
    x["macd_signal"] = x["macd"].ewm(span=9).mean()

    previous_close = close.shift(1)
    true_range = pd.concat(
        [
            x["high"] - x["low"],
            (x["high"] - previous_close).abs(),
            (x["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    x["atr14"] = true_range.ewm(alpha=1 / 14, adjust=False).mean()

    x["bb_mid"] = close.rolling(20).mean()
    bb_std = close.rolling(20).std(ddof=0)
    x["bb_upper"] = x["bb_mid"] + 2 * bb_std
    x["bb_lower"] = x["bb_mid"] - 2 * bb_std
    x["bb_width_pct"] = (
        (x["bb_upper"] - x["bb_lower"]) / x["bb_mid"] * 100
    )

    daily_returns = close.pct_change()
    x["volatility20_pct"] = daily_returns.rolling(20).std() * np.sqrt(252) * 100

    x["support20"] = x["low"].rolling(20).min().shift(1)
    x["resistance20"] = x["high"].rolling(20).max().shift(1)
    x["breakout_up"] = close > x["resistance20"]
    x["breakout_down"] = close < x["support20"]

    return x.replace([np.inf, -np.inf], np.nan).dropna()
