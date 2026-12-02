"""Validación walk-forward cronológica para la estrategia técnica USD/COP.

Cada fold es un holdout independiente con capital inicial restablecido. Los
indicadores se precargan con datos anteriores al fold; las operaciones solo
pueden comenzar en la primera apertura del periodo de prueba. No optimiza
parámetros dentro de los periodos de prueba.
"""
from __future__ import annotations

import math

import pandas as pd

from data.backtest import INDICATOR_WARMUP_SESSIONS, backtest_long_usd


def walk_forward_validation(
    data: pd.DataFrame,
    *,
    n_splits: int = 5,
    min_train_rows: int = INDICATOR_WARMUP_SESSIONS,
    initial_cop: float = 100_000.0,
    buy_fee_pct: float = 0.0,
    sell_fee_pct: float = 0.0,
    buy_slippage_pct: float = 0.0,
    sell_slippage_pct: float = 0.0,
    buy_fixed_cop: float = 0.0,
    sell_fixed_cop: float = 0.0,
    entry_score: int = 3,
    exit_score: int = -3,
) -> dict:
    """Run expanding-history, non-overlapping chronological test folds."""
    if data is None or data.empty or not {"open", "close"}.issubset(data.columns):
        raise ValueError("Se requiere histórico no vacío con columnas open y close.")
    if isinstance(n_splits, bool) or not isinstance(n_splits, int) or n_splits < 2:
        raise ValueError("n_splits debe ser un entero de al menos 2.")
    if (
        isinstance(min_train_rows, bool) or not isinstance(min_train_rows, int)
        or min_train_rows < INDICATOR_WARMUP_SESSIONS
    ):
        raise ValueError(
            f"min_train_rows debe ser un entero de al menos {INDICATOR_WARMUP_SESSIONS}."
        )

    ordered = data.sort_index()
    available = len(ordered) - min_train_rows
    if available < n_splits * 2:
        raise ValueError(
            f"Histórico insuficiente: se requieren al menos {min_train_rows + n_splits * 2} sesiones."
        )

    base_size = available // n_splits
    folds = []
    for fold_index in range(n_splits):
        start = min_train_rows + fold_index * base_size
        end = len(ordered) if fold_index == n_splits - 1 else start + base_size
        # Use only data available by this fold's end; earlier rows warm indicators.
        window = ordered.iloc[:end]
        result = backtest_long_usd(
            window,
            initial_cop=initial_cop,
            buy_fee_pct=buy_fee_pct,
            sell_fee_pct=sell_fee_pct,
            buy_slippage_pct=buy_slippage_pct,
            sell_slippage_pct=sell_slippage_pct,
            buy_fixed_cop=buy_fixed_cop,
            sell_fixed_cop=sell_fixed_cop,
            entry_score=entry_score,
            exit_score=exit_score,
            trade_start_index=start,
        )
        test_rows = end - start
        test_close = pd.to_numeric(ordered["close"].iloc[start:end], errors="coerce")
        test_returns = test_close.pct_change().dropna()
        realized_volatility = (
            float(test_returns.std(ddof=1) * math.sqrt(252) * 100.0)
            if len(test_returns) > 1 else float("nan")
        )
        folds.append({
            "fold": fold_index + 1,
            "train_rows": start,
            "test_rows": test_rows,
            "test_volatility_annualized_pct": realized_volatility,
            "train_end_date": ordered.index[start - 1].isoformat(),
            "test_start_date": ordered.index[start].isoformat(),
            "test_end_date": ordered.index[end - 1].isoformat(),
            "strategy_return_pct": result["strategy_return_pct"],
            "buy_hold_return_pct": result["buy_hold_return_pct"],
            "no_trade_return_pct": 0.0,
            "strategy_max_drawdown_pct": result["strategy_max_drawdown_pct"],
            "buy_hold_max_drawdown_pct": result["buy_hold_max_drawdown_pct"],
            "transaction_count": result["transaction_count"],
            "completed_round_trips": result["completed_round_trips"],
            "strategy_final_cop": result["strategy_final_cop"],
            "buy_hold_final_cop": result["buy_hold_final_cop"],
        })

    strategy_returns = [fold["strategy_return_pct"] for fold in folds]
    benchmark_returns = [fold["buy_hold_return_pct"] for fold in folds]
    compounded = math.prod(1.0 + value / 100.0 for value in strategy_returns) - 1.0
    benchmark_compounded = math.prod(1.0 + value / 100.0 for value in benchmark_returns) - 1.0
    return {
        "folds": folds,
        "n_splits": n_splits,
        "min_train_rows": min_train_rows,
        "total_rows": len(ordered),
        "strategy_mean_return_pct": sum(strategy_returns) / len(strategy_returns),
        "strategy_median_return_pct": float(pd.Series(strategy_returns).median()),
        "strategy_positive_folds": sum(value > 0 for value in strategy_returns),
        "strategy_outperformance_folds": sum(
            strategy > benchmark
            for strategy, benchmark in zip(strategy_returns, benchmark_returns)
        ),
        "strategy_compounded_return_pct": compounded * 100.0,
        "buy_hold_compounded_return_pct": benchmark_compounded * 100.0,
        "warning": (
            "Validación walk-forward expansiva con folds de prueba no solapados. "
            "Cada fold se evalúa de forma independiente y reinicia el capital; "
            "el retorno compuesto es una agregación matemática, no una cuenta "
            "continua con posiciones transferidas entre folds. Parámetros fijos, "
            "sin optimización en los periodos de prueba."
        ),
    }
