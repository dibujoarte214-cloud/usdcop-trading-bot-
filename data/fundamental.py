"""Explainable directional fundamental score for USD/COP.

This module scores supplied, sourced macro observations. It does not fetch data,
infer missing values, or claim a probability of future exchange-rate moves.
A positive score means the supplied changes lean toward higher COP per USD.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import math
from typing import Mapping, Optional


# +1 means the factor's increase tends to support a higher USD/COP rate;
# -1 means it tends to support a lower USD/COP rate.
FACTOR_DIRECTIONS = {
    "dollar_index": 1,
    "brent": -1,
    "rate_differential_colombia_us": -1,
    "country_risk_premium": 1,
    "inflation_differential_colombia_us": 1,
}

# Different macro series have different publication frequencies.
DEFAULT_MAX_AGE_DAYS = {
    "dollar_index": 7,
    "brent": 7,
    "rate_differential_colombia_us": 45,
    "country_risk_premium": 30,
    "inflation_differential_colombia_us": 60,
}


def _parse_date(value) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value[:10])
        except ValueError as exc:
            raise ValueError("La fecha de observación debe ser ISO YYYY-MM-DD.") from exc
    raise ValueError("Cada factor debe incluir una fecha de observación válida.")


def score_fundamentals(
    observations: Mapping[str, Mapping],
    *,
    as_of: Optional[date] = None,
    max_age_days: Optional[int] = None,
    min_factors: int = 3,
) -> dict:
    """Score sourced current-vs-previous macro observations.

    Each observation requires: current, previous, observed_at and source.
    Changes are scored by direction only (equal factor weights), not magnitude.
    Stale, missing, malformed or non-finite observations are excluded/rejected.
    """
    if not isinstance(observations, Mapping):
        raise ValueError("Las observaciones deben ser un diccionario por factor.")
    if max_age_days is not None and (
        isinstance(max_age_days, bool) or not isinstance(max_age_days, int) or max_age_days < 0
    ):
        raise ValueError("max_age_days debe ser un entero no negativo.")
    if isinstance(min_factors, bool) or not isinstance(min_factors, int) or not 1 <= min_factors <= len(FACTOR_DIRECTIONS):
        raise ValueError("min_factors debe estar entre 1 y 5.")

    today = as_of or datetime.now(timezone.utc).date()
    results = {}
    valid_scores = []

    for factor, direction in FACTOR_DIRECTIONS.items():
        item = observations.get(factor)
        if item is None:
            results[factor] = {"status": "MISSING", "score": None, "reason": "Sin observación."}
            continue
        if not isinstance(item, Mapping):
            raise ValueError(f"La observación de {factor} debe ser un diccionario.")
        missing = {"current", "previous", "observed_at", "source"} - set(item)
        if missing:
            raise ValueError(f"Faltan campos en {factor}: {', '.join(sorted(missing))}.")
        source = str(item["source"]).strip()
        if not source:
            raise ValueError(f"El factor {factor} requiere una fuente identificable.")
        try:
            current = float(item["current"])
            previous = float(item["previous"])
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f"Los valores de {factor} deben ser numéricos.") from exc
        if not math.isfinite(current) or not math.isfinite(previous):
            raise ValueError(f"Los valores de {factor} deben ser finitos.")
        observed = _parse_date(item["observed_at"])
        age = (today - observed).days
        factor_max_age = item.get("max_age_days", max_age_days)
        if factor_max_age is None:
            factor_max_age = DEFAULT_MAX_AGE_DAYS[factor]
        if isinstance(factor_max_age, bool) or not isinstance(factor_max_age, int) or factor_max_age < 0:
            raise ValueError(f"max_age_days inválido para {factor}.")
        if age < 0:
            raise ValueError(f"La fecha de {factor} no puede estar en el futuro.")
        if age > factor_max_age:
            results[factor] = {
                "status": "STALE", "score": None, "age_days": age,
                "source": source, "reason": "Observación demasiado antigua.",
            }
            continue

        change = current - previous
        factor_score = 0 if change == 0 else direction * (1 if change > 0 else -1)
        valid_scores.append(factor_score)
        results[factor] = {
            "status": "OK",
            "score": factor_score,
            "change": change,
            "age_days": age,
            "source": source,
            "observed_at": observed.isoformat(),
        }

    count = len(valid_scores)
    if count < min_factors:
        return {
            "status": "INSUFFICIENT_DATA",
            "score": None,
            "bias": "Sin conclusión fundamental",
            "valid_factors": count,
            "required_factors": min_factors,
            "factors": results,
            "warning": "No hay suficientes factores vigentes y con fuente. No se genera sesgo.",
        }

    total = sum(valid_scores)
    bias = "Presión alcista USD/COP" if total >= 2 else (
        "Presión bajista USD/COP" if total <= -2 else "Fundamentales mixtos / neutrales"
    )
    return {
        "status": "OK",
        "score": total,
        "max_score": count,
        "bias": bias,
        "valid_factors": count,
        "required_factors": min_factors,
        "factors": results,
        "warning": "Puntuación direccional exploratoria; no es una probabilidad ni una señal de operación.",
    }
