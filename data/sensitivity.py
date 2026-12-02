"""Sensitivity analysis for fixed-rule USD/COP walk-forward tests.

This module reports a predeclared grid; it does not select or deploy a winning
parameter set. All combinations are evaluated on the same chronological folds.
"""
from __future__ import annotations

from itertools import product

import pandas as pd

from data.backtest import INDICATOR_WARMUP_SESSIONS
from data.validation import walk_forward_validation


def sensitivity_analysis(
    data: pd.DataFrame,
    *,
    fee_scenarios: tuple[float, ...] = (0.0, 0.5, 1.0),
    slippage_scenarios: tuple[float, ...] = (0.0, 0.1, 0.25),
    threshold_pairs: tuple[tuple[int, int], ...] = ((2, -2), (3, -3), (4, -4)),
    n_splits: int = 5,
    min_train_rows: int = INDICATOR_WARMUP_SESSIONS,
    initial_cop: float = 100_000.0,
    buy_fixed_cop: float = 0.0,
    sell_fixed_cop: float = 0.0,
) -> dict:
    """Evaluate every declared fee/threshold combination without ranking."""
    if not fee_scenarios or not slippage_scenarios or not threshold_pairs:
        raise ValueError("Se requiere al menos un escenario de comisión, deslizamiento y umbrales.")
    for fee in fee_scenarios:
        if isinstance(fee, bool) or not isinstance(fee, (int, float)) or fee < 0 or fee >= 100:
            raise ValueError("Cada comisión debe ser numérica y estar entre 0 y 100.")
    for slippage in slippage_scenarios:
        if isinstance(slippage, bool) or not isinstance(slippage, (int, float)) or not 0 <= slippage < 100:
            raise ValueError("Cada deslizamiento debe ser numérico y estar entre 0 y 100.")
    for pair in threshold_pairs:
        if (
            not isinstance(pair, tuple) or len(pair) != 2
            or any(isinstance(value, bool) or not isinstance(value, int) for value in pair)
            or any(value < -5 or value > 5 for value in pair)
            or pair[0] <= pair[1]
        ):
            raise ValueError(
                "Cada par debe tener entrada mayor que salida y ambos umbrales entre -5 y 5."
            )

    rows = []
    for fee, slippage, (entry, exit_) in product(fee_scenarios, slippage_scenarios, threshold_pairs):
        result = walk_forward_validation(
            data,
            n_splits=n_splits,
            min_train_rows=min_train_rows,
            initial_cop=initial_cop,
            buy_fee_pct=float(fee),
            sell_fee_pct=float(fee),
            buy_slippage_pct=float(slippage),
            sell_slippage_pct=float(slippage),
            buy_fixed_cop=buy_fixed_cop,
            sell_fixed_cop=sell_fixed_cop,
            entry_score=entry,
            exit_score=exit_,
        )
        rows.append({
            "buy_fee_pct": float(fee),
            "sell_fee_pct": float(fee),
            "buy_slippage_pct": float(slippage),
            "sell_slippage_pct": float(slippage),
            "entry_score": entry,
            "exit_score": exit_,
            "strategy_mean_return_pct": result["strategy_mean_return_pct"],
            "strategy_median_return_pct": result["strategy_median_return_pct"],
            "strategy_compounded_return_pct": result["strategy_compounded_return_pct"],
            "buy_hold_compounded_return_pct": result["buy_hold_compounded_return_pct"],
            "positive_folds": result["strategy_positive_folds"],
            "outperformance_folds": result["strategy_outperformance_folds"],
            "max_fold_drawdown_pct": min(
                fold["strategy_max_drawdown_pct"] for fold in result["folds"]
            ),
            "transactions": sum(fold["transaction_count"] for fold in result["folds"]),
        })
    return {
        "scenarios": rows,
        "scenario_count": len(rows),
        "warning": (
            "Análisis de sensibilidad descriptivo a comisiones, deslizamiento y umbrales: todos los escenarios se muestran "
            "sin elegir un ganador. Cambiar parámetros después de observar estos "
            "resultados puede producir sobreajuste; se necesita un periodo final "
            "intacto para cualquier confirmación."
        ),
    }
