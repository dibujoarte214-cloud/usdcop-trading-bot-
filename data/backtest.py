"""Backtesting sin anticipación para una regla técnica exploratoria USD/COP.

Señales calculadas al cierre de una sesión y ejecutadas en la apertura siguiente.
No modela liquidez, deslizamiento intradía ni disponibilidad real de Littio.
"""
from __future__ import annotations

import math

import pandas as pd


# Five EMA200 spans reduce the initial EMA weighting below 0.01%.
INDICATOR_WARMUP_SESSIONS = 1000


def technical_score(close: pd.Series) -> pd.Series:
    """Reproduce la puntuación EMA/MACD/RSI usada por el prototipo."""
    c = pd.to_numeric(close, errors="coerce")
    ema20 = c.ewm(span=20, adjust=True).mean()
    ema50 = c.ewm(span=50, adjust=True).mean()
    ema200 = c.ewm(span=200, adjust=True).mean()
    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=True).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=True).mean()
    rs = gain / loss.replace(0, float("nan"))
    rsi = 100 - 100 / (1 + rs)
    rsi = rsi.where(loss != 0, gain.map(lambda value: 100.0 if value > 0 else 50.0))
    macd = c.ewm(span=12, adjust=True).mean() - c.ewm(span=26, adjust=True).mean()
    macd_signal = macd.ewm(span=9, adjust=True).mean()
    score = (
        (c > ema20).astype(int) * 2 - 1
        + (ema20 > ema50).astype(int) * 2 - 1
        + (ema50 > ema200).astype(int) * 2 - 1
        + (macd > macd_signal).astype(int) * 2 - 1
        + (rsi > 55).astype(int)
        - (rsi < 45).astype(int)
    )
    return score


def backtest_long_usd(
    data: pd.DataFrame,
    *,
    initial_cop: float = 100_000.0,
    buy_fee_pct: float = 0.0,
    sell_fee_pct: float = 0.0,
    buy_slippage_pct: float = 0.0,
    sell_slippage_pct: float = 0.0,
    buy_fixed_cop: float = 0.0,
    sell_fixed_cop: float = 0.0,
    entry_score: int = 3,
    exit_score: int = -3,
    trade_start_index: int = INDICATOR_WARMUP_SESSIONS,
) -> dict:
    """Compare strategy, buy-and-hold USD and no-trade in COP.

    The close at day t creates the decision; the next available day's open
    executes it. Strategy is long USD or in COP, never short or leveraged.
    Invalid price rows and duplicate timestamps are rejected, not silently
    discarded, to avoid creating artificial adjacent sessions in the test.
    """
    if data is None or data.empty or not {"open", "close"}.issubset(data.columns):
        raise ValueError("Se requiere histórico no vacío con columnas open y close.")

    numeric_inputs = {
        "capital": initial_cop,
        "comisión de compra": buy_fee_pct,
        "comisión de venta": sell_fee_pct,
        "deslizamiento de compra": buy_slippage_pct,
        "deslizamiento de venta": sell_slippage_pct,
        "cargo fijo de compra": buy_fixed_cop,
        "cargo fijo de venta": sell_fixed_cop,
    }
    for label, value in numeric_inputs.items():
        try:
            valid = math.isfinite(float(value))
        except (TypeError, ValueError, OverflowError):
            valid = False
        if not valid:
            raise ValueError(f"El valor de {label} debe ser finito.")
        if value < 0:
            raise ValueError(f"El valor de {label} no puede ser negativo.")
    if initial_cop <= 0:
        raise ValueError("El capital debe ser mayor que cero.")
    if buy_fixed_cop >= initial_cop:
        raise ValueError("El cargo fijo de compra debe ser inferior al capital.")
    if buy_fee_pct >= 100 or sell_fee_pct >= 100:
        raise ValueError("Las comisiones porcentuales deben ser inferiores al 100%.")
    if buy_slippage_pct >= 100 or sell_slippage_pct >= 100:
        raise ValueError("El deslizamiento porcentual debe ser inferior al 100%.")
    if isinstance(entry_score, bool) or isinstance(exit_score, bool):
        raise ValueError("Los umbrales de señal deben ser enteros.")
    if not isinstance(entry_score, int) or not isinstance(exit_score, int):
        raise ValueError("Los umbrales de señal deben ser enteros.")
    if not -5 <= entry_score <= 5 or not -5 <= exit_score <= 5:
        raise ValueError("Los umbrales deben estar entre -5 y 5.")
    if entry_score <= exit_score:
        raise ValueError("El umbral de entrada debe ser mayor que el umbral de salida para evitar señales solapadas.")
    if isinstance(trade_start_index, bool) or not isinstance(trade_start_index, int):
        raise ValueError("trade_start_index debe ser un entero.")
    if not INDICATOR_WARMUP_SESSIONS <= trade_start_index < len(data):
        raise ValueError(
            f"trade_start_index debe reservar al menos {INDICATOR_WARMUP_SESSIONS} sesiones "
            "para estabilizar los indicadores, incluida la EMA 200."
        )

    frame = data[["open", "close"]].copy()
    frame["open"] = pd.to_numeric(frame["open"], errors="coerce")
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    if frame[["open", "close"]].isna().any().any():
        raise ValueError("El histórico contiene precios ausentes o no numéricos.")
    if not frame[["open", "close"]].apply(lambda column: column.map(math.isfinite)).all().all():
        raise ValueError("El histórico contiene precios no finitos.")
    if (frame[["open", "close"]] <= 0).any().any():
        raise ValueError("El histórico contiene precios no positivos.")
    if frame.index.has_duplicates:
        raise ValueError("El histórico contiene fechas duplicadas.")
    if not frame.index.is_monotonic_increasing:
        frame = frame.sort_index()
    if len(frame) < INDICATOR_WARMUP_SESSIONS + 1:
        raise ValueError(
            f"Histórico insuficiente: se requieren al menos {INDICATOR_WARMUP_SESSIONS + 1} "
            "sesiones para estabilizar indicadores y evaluar operaciones."
        )

    frame["score"] = technical_score(frame["close"])
    frame["decision"] = 0
    frame.loc[frame["score"] >= entry_score, "decision"] = 1
    frame.loc[frame["score"] <= exit_score, "decision"] = -1
    cash, usd, in_usd = float(initial_cop), 0.0, False
    trades = []
    equity_values = [float(initial_cop)]
    for i in range(1, len(frame)):
        decision = int(frame.iloc[i - 1]["decision"])
        price = float(frame.iloc[i]["open"])
        if i < trade_start_index:
            equity_values.append(cash + usd * float(frame.iloc[i]["close"]))
            continue
        if not in_usd and decision == 1:
            spend = cash - buy_fixed_cop
            if spend > 0:
                execution_price = price * (1 + buy_slippage_pct / 100)
                usd = (spend / execution_price) * (1 - buy_fee_pct / 100)
                cash, in_usd = 0.0, True
                trades.append({"date": frame.index[i], "side": "BUY", "price": price, "execution_price": execution_price})
        elif in_usd and decision == -1:
            execution_price = price * (1 - sell_slippage_pct / 100)
            gross_proceeds = usd * execution_price * (1 - sell_fee_pct / 100)
            if gross_proceeds < sell_fixed_cop:
                raise ValueError("El cargo fijo de venta supera el producto neto de la operación.")
            cash = gross_proceeds - sell_fixed_cop
            usd, in_usd = 0.0, False
            trades.append({"date": frame.index[i], "side": "SELL", "price": price, "execution_price": execution_price})
        close_price = float(frame.iloc[i]["close"])
        if in_usd:
            net_liquidation = usd * close_price * (1 - sell_slippage_pct / 100) * (1 - sell_fee_pct / 100) - sell_fixed_cop
            equity_values.append(max(net_liquidation, 0.0))
        else:
            equity_values.append(cash)

    equity = pd.Series(equity_values, index=frame.index, dtype=float)
    final_price = float(frame.iloc[-1]["close"])
    strategy_value = cash + usd * final_price
    final_execution_price = final_price * (1 - sell_slippage_pct / 100)
    final_gross_proceeds = usd * final_execution_price * (1 - sell_fee_pct / 100)
    if in_usd and final_gross_proceeds < sell_fixed_cop:
        raise ValueError("El cargo fijo de venta supera el producto de la liquidación final.")
    strategy_liquidation = final_gross_proceeds - sell_fixed_cop if in_usd else cash
    # La última observación representa el valor neto realizable tras liquidar.
    equity.iloc[-1] = strategy_liquidation
    drawdown = (equity / equity.cummax() - 1.0) * 100.0

    first_reference_price = float(frame.iloc[trade_start_index]["open"])
    first_execution_price = first_reference_price * (1 + buy_slippage_pct / 100)
    held_usd = ((initial_cop - buy_fixed_cop) / first_execution_price) * (1 - buy_fee_pct / 100)
    buy_hold_execution_price = final_price * (1 - sell_slippage_pct / 100)
    buy_hold_gross = held_usd * buy_hold_execution_price * (1 - sell_fee_pct / 100)
    if buy_hold_gross < sell_fixed_cop:
        raise ValueError("El cargo fijo de venta supera el producto de comprar y mantener.")
    buy_hold_value = buy_hold_gross - sell_fixed_cop
    buy_hold_equity = pd.Series(
        [float(initial_cop)] * trade_start_index
        + [
            max(
                held_usd * float(price)
                * (1 - sell_slippage_pct / 100)
                * (1 - sell_fee_pct / 100)
                - sell_fixed_cop,
                0.0,
            )
            for price in frame["close"].iloc[trade_start_index:]
        ],
        index=frame.index,
        dtype=float,
    )
    # Incluir comisión y cargo fijo de salida en el último punto de la curva.
    buy_hold_equity.iloc[-1] = buy_hold_value
    buy_hold_drawdown = (buy_hold_equity / buy_hold_equity.cummax() - 1.0) * 100.0
    pct = lambda value: (value / initial_cop - 1) * 100
    return {
        "initial_cop": initial_cop,
        "strategy_final_cop": strategy_liquidation,
        "strategy_mark_to_market_cop": strategy_value,
        "strategy_return_pct": pct(strategy_liquidation),
        "strategy_max_drawdown_pct": float(drawdown.min()),
        "equity_curve": equity,
        "buy_hold_final_cop": buy_hold_value,
        "buy_hold_return_pct": pct(buy_hold_value),
        "buy_hold_max_drawdown_pct": float(buy_hold_drawdown.min()),
        "buy_hold_equity_curve": buy_hold_equity,
        "no_trade_final_cop": initial_cop,
        "no_trade_return_pct": 0.0,
        "transaction_count": len(trades),
        "completed_round_trips": sum(1 for trade in trades if trade["side"] == "SELL"),
        "trades": trades,
        "start_date": frame.index[trade_start_index].isoformat(),
        "end_date": frame.index[-1].isoformat(),
        "execution": "Señal al cierre; ejecución en apertura siguiente",
        "trade_start_index": trade_start_index,
        "buy_slippage_pct": buy_slippage_pct,
        "sell_slippage_pct": sell_slippage_pct,
        "warning": "Simulación histórica con datos de referencia; el deslizamiento es un supuesto configurable, no una medición de Littio. No incluye impuestos, liquidez, latencia ni diferencias específicas de ejecución.",
    }



def backtest_out_of_sample(
    data: pd.DataFrame,
    *,
    test_fraction: float = 0.25,
    min_train_rows: int = INDICATOR_WARMUP_SESSIONS,
    **backtest_kwargs,
) -> dict:
    """Evaluate fixed technical rules only on a chronological final holdout.

    The full pre-test history is retained solely to warm up causal indicators.
    No position is opened before the holdout start. Thresholds and rules are
    supplied in advance; this function does not optimize them on the holdout.
    """
    if data is None or data.empty or not {"open", "close"}.issubset(data.columns):
        raise ValueError("Se requiere histórico no vacío con columnas open y close.")
    try:
        fraction = float(test_fraction)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("test_fraction debe ser numérico.") from exc
    if not math.isfinite(fraction) or not 0.05 <= fraction <= 0.5:
        raise ValueError("test_fraction debe estar entre 0.05 y 0.50.")
    if (
        isinstance(min_train_rows, bool) or not isinstance(min_train_rows, int)
        or min_train_rows < INDICATOR_WARMUP_SESSIONS
    ):
        raise ValueError(
            f"min_train_rows debe ser un entero de al menos {INDICATOR_WARMUP_SESSIONS}."
        )

    ordered = data.sort_index()
    split_index = int(len(ordered) * (1.0 - fraction))
    if split_index < min_train_rows:
        raise ValueError(
            f"Histórico insuficiente para holdout: se requieren {min_train_rows} filas previas "
            f"y al menos una fila de prueba."
        )
    if split_index >= len(ordered) - 1:
        raise ValueError("El periodo fuera de muestra debe contener al menos dos sesiones.")

    result = backtest_long_usd(
        ordered,
        trade_start_index=split_index,
        **backtest_kwargs,
    )
    return {
        "split_index": split_index,
        "train_start_date": ordered.index[0].isoformat(),
        "train_end_date": ordered.index[split_index - 1].isoformat(),
        "test_start_date": ordered.index[split_index].isoformat(),
        "test_end_date": ordered.index[-1].isoformat(),
        "train_rows": split_index,
        "test_rows": len(ordered) - split_index,
        "test_fraction": fraction,
        "result": result,
        "warning": (
            "Holdout cronológico único. El historial anterior solo inicializa indicadores; "
            "las operaciones empiezan en la apertura de la primera sesión de prueba. "
            "No se han optimizado parámetros con este periodo."
        ),
    }
