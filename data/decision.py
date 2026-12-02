"""Conservative, explainable decision gates for a USD/COP spot workflow.

This is a rules engine, not a predictive model or trading recommendation.
It refuses to emit BUY when data, executable quotes, risk inputs or edge
estimates are missing or unreliable.
"""
from __future__ import annotations

import math
from typing import Optional


def _finite_number(value, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{label} debe ser numérico.") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} debe ser finito.")
    return number


def evaluate_decision(
    *,
    technical_score: int,
    fundamental_result: dict,
    data_status: str,
    executable_quote_verified: bool,
    quote_age_hours: Optional[float],
    expected_net_return_pct: Optional[float],
    estimated_drawdown_pct: Optional[float],
    min_expected_return_pct: float = 0.5,
    max_drawdown_pct: float = 2.0,
    max_quote_age_hours: float = 1.0,
) -> dict:
    """Return COMPRAR_USD, ESPERAR or NO_OPERAR with explicit gate reasons.

    expected_net_return_pct must already include spread, fees and fixed costs.
    estimated_drawdown_pct is a non-negative risk estimate in percentage points.
    """
    reasons = []
    if isinstance(technical_score, bool) or not isinstance(technical_score, int) or not -5 <= technical_score <= 5:
        raise ValueError("technical_score debe ser un entero entre -5 y 5.")
    if not isinstance(fundamental_result, dict):
        raise ValueError("Se requiere el resultado del motor fundamental.")
    min_edge = _finite_number(min_expected_return_pct, "Retorno mínimo")
    risk_limit = _finite_number(max_drawdown_pct, "Límite de caída")
    quote_limit = _finite_number(max_quote_age_hours, "Antigüedad máxima de cotización")
    if min_edge < 0 or risk_limit <= 0 or quote_limit <= 0:
        raise ValueError("Los límites de retorno, riesgo y antigüedad deben ser positivos.")

    if data_status != "OK":
        reasons.append("La calidad de los datos no está en estado OK.")
    if executable_quote_verified is not True:
        reasons.append("No hay una cotización ejecutable verificada.")
    if quote_age_hours is None:
        reasons.append("No se conoce la antigüedad de la cotización.")
    else:
        age = _finite_number(quote_age_hours, "Antigüedad de cotización")
        if age < 0:
            raise ValueError("La antigüedad de cotización no puede ser negativa.")
        if age > quote_limit:
            reasons.append("La cotización ejecutable está desactualizada.")

    if fundamental_result.get("status") != "OK" or fundamental_result.get("score") is None:
        reasons.append("El análisis fundamental no tiene datos suficientes.")
        fundamental_score = None
    else:
        fundamental_score = _finite_number(fundamental_result["score"], "Puntuación fundamental")
        if not -5 <= fundamental_score <= 5:
            raise ValueError("La puntuación fundamental debe estar entre -5 y 5.")

    if expected_net_return_pct is None:
        reasons.append("No existe estimación del retorno neto después de costos.")
        expected_edge = None
    else:
        expected_edge = _finite_number(expected_net_return_pct, "Retorno neto esperado")
        if expected_edge <= min_edge:
            reasons.append("El retorno neto esperado no supera el umbral mínimo.")

    if estimated_drawdown_pct is None:
        reasons.append("No existe estimación de riesgo de caída.")
        estimated_risk = None
    else:
        estimated_risk = _finite_number(estimated_drawdown_pct, "Caída estimada")
        if estimated_risk < 0:
            raise ValueError("La caída estimada debe expresarse como magnitud no negativa.")
        if estimated_risk > risk_limit:
            reasons.append("La caída estimada supera el límite de riesgo.")

    if reasons:
        return {"decision": "NO_OPERAR", "reasons": reasons, "technical_score": technical_score,
                "fundamental_score": fundamental_score, "expected_net_return_pct": expected_edge,
                "estimated_drawdown_pct": estimated_risk}

    if technical_score >= 3 and fundamental_score >= 2:
        return {"decision": "COMPRAR_USD", "reasons": [
            "Los sesgos técnico y fundamental coinciden al alza.",
            "La cotización está verificada y vigente.",
            "El retorno neto supera el mínimo y el riesgo está dentro del límite.",
        ], "technical_score": technical_score, "fundamental_score": fundamental_score,
            "expected_net_return_pct": expected_edge, "estimated_drawdown_pct": estimated_risk}

    return {"decision": "ESPERAR", "reasons": [
        "Los filtros de datos, cotización y riesgo pasan, pero los sesgos no confirman una compra conjunta."
    ], "technical_score": technical_score, "fundamental_score": fundamental_score,
        "expected_net_return_pct": expected_edge, "estimated_drawdown_pct": estimated_risk}
