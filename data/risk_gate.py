"""Conservative pre-trade gate; this module never places orders."""
from __future__ import annotations

import math


def evaluate_trade_permission(
    *,
    data_status: str,
    volatility_pct: float | None,
    has_executable_quote: bool = False,
    quote_age_minutes: float | None = None,
    spread_pct: float | None = None,
    manual_confirmation: bool = False,
    max_volatility_pct: float = 25.0,
    max_quote_age_minutes: float = 15.0,
    max_spread_pct: float = 1.5,
) -> dict:
    """Return an explicit deny/allow decision and machine-readable reasons.

    Defaults are deliberately fail-closed: a secondary historical data feed
    alone cannot authorize a real-money trade.
    """
    reasons: list[str] = []
    if data_status != "OK":
        reasons.append("DATA_QUALITY_NOT_OK")
    if volatility_pct is None:
        reasons.append("VOLATILITY_UNAVAILABLE")
    elif not math.isfinite(float(volatility_pct)) or volatility_pct < 0:
        reasons.append("VOLATILITY_INVALID")
    elif volatility_pct > max_volatility_pct:
        reasons.append("VOLATILITY_LIMIT_EXCEEDED")
    if not has_executable_quote:
        reasons.append("EXECUTABLE_QUOTE_MISSING")
    if has_executable_quote:
        if quote_age_minutes is None:
            reasons.append("QUOTE_AGE_UNAVAILABLE")
        elif not math.isfinite(float(quote_age_minutes)) or quote_age_minutes < 0:
            reasons.append("QUOTE_AGE_INVALID")
        elif quote_age_minutes > max_quote_age_minutes:
            reasons.append("EXECUTABLE_QUOTE_STALE")
        if spread_pct is None:
            reasons.append("SPREAD_UNAVAILABLE")
        elif not math.isfinite(float(spread_pct)) or spread_pct < 0:
            reasons.append("SPREAD_INVALID")
        elif spread_pct > max_spread_pct:
            reasons.append("SPREAD_LIMIT_EXCEEDED")
    if not manual_confirmation:
        reasons.append("MANUAL_CONFIRMATION_MISSING")

    return {
        "decision": "ALLOW" if not reasons else "NO_OPERAR",
        "permitted": not reasons,
        "reasons": reasons,
        "limits": {
            "max_volatility_pct": max_volatility_pct,
            "max_quote_age_minutes": max_quote_age_minutes,
            "max_spread_pct": max_spread_pct,
        },
        "warning": (
            "Este control es una barrera informativa, no una orden ni una garantía. "
            "Los límites son parámetros conservadores configurables y requieren "
            "validación; el sistema no ejecuta operaciones."
        ),
    }
