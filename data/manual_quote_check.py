"""Informational checks for manually entered USD/COP quotes.

This module never verifies a provider quote and never authorizes a trade.
"""
from __future__ import annotations

import math


def assess_manual_quote_context(
    *,
    quote_age_minutes: float | None,
    spread_pct: float | None,
    volatility_pct: float | None,
    max_quote_age_minutes: float = 15.0,
    max_spread_pct: float = 1.5,
    max_volatility_pct: float = 25.0,
) -> dict:
    """Flag stale/wide/high-volatility scenarios without granting permission."""
    raw_limits = {
        "max_quote_age_minutes": max_quote_age_minutes,
        "max_spread_pct": max_spread_pct,
        "max_volatility_pct": max_volatility_pct,
    }
    limits: dict[str, float] = {}
    for name, value in raw_limits.items():
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"El límite {name} debe ser numérico.") from exc
        if not math.isfinite(number) or number < 0:
            raise ValueError(f"El límite {name} debe ser finito y no negativo.")
        limits[name] = number

    flags: list[str] = []
    normalized: dict[str, float | None] = {}
    for name, value in (
        ("quote_age_minutes", quote_age_minutes),
        ("spread_pct", spread_pct),
        ("volatility_pct", volatility_pct),
    ):
        if value is None:
            flags.append(f"{name.upper()}_UNAVAILABLE")
            normalized[name] = None
            continue
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"{name} debe ser numérico.") from exc
        if not math.isfinite(number) or number < 0:
            raise ValueError(f"{name} debe ser finito y no negativo.")
        normalized[name] = number

    if normalized["quote_age_minutes"] is not None and normalized["quote_age_minutes"] > limits["max_quote_age_minutes"]:
        flags.append("MANUAL_QUOTE_OLD")
    if normalized["spread_pct"] is not None and normalized["spread_pct"] > limits["max_spread_pct"]:
        flags.append("SPREAD_ABOVE_REFERENCE_LIMIT")
    if normalized["volatility_pct"] is not None and normalized["volatility_pct"] > limits["max_volatility_pct"]:
        flags.append("VOLATILITY_ABOVE_REFERENCE_LIMIT")

    return {
        "status": "REVISAR" if flags else "SIN_ALERTAS_INFORMATIVAS",
        "flags": flags,
        "limits": limits,
        "authorization": False,
        "quote_is_provider_verified": False,
        "warning": (
            "Prechequeo informativo de datos introducidos manualmente. "
            "No verifica que la cotización exista, esté vigente o sea ejecutable; "
            "no autoriza ni recomienda operar."
        ),
    }
