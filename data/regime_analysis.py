"""Descriptive volatility-regime summary for walk-forward results.

Regimes use fixed, declared annualized-volatility thresholds. This is a
small-sample diagnostic, not a calibrated forecast or a parameter optimizer.
"""
from __future__ import annotations

import math


def summarize_volatility_regimes(
    validation_result: dict,
    *,
    low_volatility_max_pct: float = 8.0,
    high_volatility_min_pct: float = 15.0,
) -> dict:
    """Group walk-forward folds by fixed annualized-volatility bands."""
    try:
        low = float(low_volatility_max_pct)
        high = float(high_volatility_min_pct)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Los límites de volatilidad deben ser numéricos.") from exc
    if not math.isfinite(low) or not math.isfinite(high) or low < 0 or high <= low:
        raise ValueError("Los límites deben ser finitos, no negativos y high > low.")

    if not isinstance(validation_result, dict):
        raise ValueError("validation_result debe ser un diccionario.")
    folds = validation_result.get("folds")
    if not isinstance(folds, list) or not folds:
        raise ValueError("Se requiere al menos una ventana walk-forward.")

    buckets: dict[str, list[dict]] = {
        "Baja": [],
        "Media": [],
        "Alta": [],
    }
    for index, fold in enumerate(folds, start=1):
        if not isinstance(fold, dict):
            raise ValueError(f"La ventana {index} no tiene formato válido.")
        required = (
            "test_volatility_annualized_pct",
            "strategy_return_pct",
            "buy_hold_return_pct",
            "strategy_max_drawdown_pct",
        )
        values: dict[str, float] = {}
        for key in required:
            try:
                value = float(fold[key])
            except (KeyError, TypeError, ValueError, OverflowError) as exc:
                raise ValueError(f"Falta un valor numérico válido: {key}.") from exc
            if not math.isfinite(value):
                raise ValueError(f"El valor {key} debe ser finito.")
            values[key] = value
        volatility = values["test_volatility_annualized_pct"]
        if volatility < 0:
            raise ValueError("La volatilidad no puede ser negativa.")
        regime = "Baja" if volatility < low else ("Alta" if volatility >= high else "Media")
        buckets[regime].append({**fold, **values})

    summaries = []
    for regime in ("Baja", "Media", "Alta"):
        members = buckets[regime]
        if not members:
            continue
        strategy = [item["strategy_return_pct"] for item in members]
        benchmark = [item["buy_hold_return_pct"] for item in members]
        summaries.append({
            "regime": regime,
            "folds": len(members),
            "mean_volatility_annualized_pct": sum(
                item["test_volatility_annualized_pct"] for item in members
            ) / len(members),
            "mean_strategy_return_pct": sum(strategy) / len(strategy),
            "median_strategy_return_pct": sorted(strategy)[len(strategy) // 2]
            if len(strategy) % 2 else (
                sorted(strategy)[len(strategy) // 2 - 1]
                + sorted(strategy)[len(strategy) // 2]
            ) / 2,
            "positive_strategy_folds": sum(value > 0 for value in strategy),
            "outperformance_folds": sum(
                left > right for left, right in zip(strategy, benchmark)
            ),
            "worst_strategy_drawdown_pct": min(
                item["strategy_max_drawdown_pct"] for item in members
            ),
        })

    return {
        "regimes": summaries,
        "low_volatility_max_pct": low,
        "high_volatility_min_pct": high,
        "warning": (
            "Resumen descriptivo de ventanas walk-forward clasificadas con umbrales "
            "fijos de volatilidad anualizada. Los grupos pueden contener pocas ventanas; "
            "no permiten inferencia estadística ni garantizan el comportamiento futuro. "
            "Los umbrales son referencias iniciales, no límites de riesgo calibrados."
        ),
    }
