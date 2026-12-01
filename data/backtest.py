"""Backtesting sin anticipación para una regla técnica exploratoria USD/COP.

Señales calculadas al cierre de una sesión y ejecutadas en la apertura siguiente.
No modela liquidez, deslizamiento intradía ni disponibilidad real de Littio.
"""
from __future__ import annotations

import pandas as pd


def technical_score(close: pd.Series) -> pd.Series:
    """Reproduce la puntuación EMA/MACD/RSI usada por el prototipo."""
    c = pd.to_numeric(close, errors="coerce")
    ema20 = c.ewm(span=20, adjust=True).mean()
    ema50 = c.ewm(span=50, adjust=True).mean()
    ema200 = c.ewm(span=200, adjust=True).mean()
    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=True).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=True).mean()
    rsi = 100 - 100 / (1 + gain / loss.replace(0, float("nan")))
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
    buy_fixed_cop: float = 0.0,
    sell_fixed_cop: float = 0.0,
    entry_score: int = 3,
    exit_score: int = -3,
) -> dict:
    """Compare strategy, buy-and-hold USD and no-trade in COP.

    The close at day t creates the decision; the next available day's open
    executes it. Strategy is long USD or in COP, never short or leveraged.
    Fixed fees are applied on each completed buy/sell leg.
    """
    if data is None or data.empty or not {"open", "close"}.issubset(data.columns):
        raise ValueError("Se requiere histórico no vacío con columnas open y close.")
    if initial_cop <= 0 or min(buy_fee_pct, sell_fee_pct, buy_fixed_cop, sell_fixed_cop) < 0:
        raise ValueError("Capital y costes deben ser válidos y no negativos.")
    if buy_fee_pct >= 100 or sell_fee_pct >= 100:
        raise ValueError("Las comisiones porcentuales deben ser inferiores al 100%.")

    frame = data[["open", "close"]].copy()
    frame["open"] = pd.to_numeric(frame["open"], errors="coerce")
    frame["close"] = pd.to_numeric(frame["close"], errors="coerce")
    frame = frame.dropna().sort_index()
    if len(frame) < 205 or (frame[["open", "close"]] <= 0).any().any():
        raise ValueError("Histórico insuficiente o con precios no positivos.")
    if frame.index.has_duplicates:
        raise ValueError("El histórico contiene fechas duplicadas.")

    frame["score"] = technical_score(frame["close"])
    frame["decision"] = 0
    frame.loc[frame["score"] >= entry_score, "decision"] = 1
    frame.loc[frame["score"] <= exit_score, "decision"] = -1

    cash = float(initial_cop)
    usd = 0.0
    in_usd = False
    trades = []
    equity_values = []

    # Execute yesterday's close decision at today's open.
    for i in range(1, len(frame)):
        row = frame.iloc[i]
        decision = int(frame.iloc[i - 1]["decision"])
        price = float(row["open"])

        if not in_usd and decision == 1:
            spend = cash - buy_fixed_cop
            if spend > 0:
                usd = (spend / price) * (1 - buy_fee_pct / 100)
                cash = 0.0
                in_usd = True
                trades.append({"date": frame.index[i], "side": "BUY", "price": price})
        elif in_usd and decision == -1:
            cash = usd * price * (1 - sell_fee_pct / 100) - sell_fixed_cop
            usd = 0.0
            in_usd = False
            trades.append({"date": frame.index[i], "side": "SELL", "price": price})

        equity_values.append(cash + usd * float(row["close"]))

    final_price = float(frame.iloc[-1]["close"])
    strategy_value = cash + usd * final_price
    # If strategy ends holding USD, charge the hypothetical exit costs.
    strategy_liquidation = (
        usd * final_price * (1 - sell_fee_pct / 100) - sell_fixed_cop
        if in_usd else cash
    )

    first_execution_price = float(frame.iloc[1]["open"])
    held_usd = ((initial_cop - buy_fixed_cop) / first_execution_price) * (1 - buy_fee_pct / 100)
    buy_hold_value = held_usd * final_price * (1 - sell_fee_pct / 100) - sell_fixed_cop

    def pct(value: float) -> float:
        return (value / initial_cop - 1) * 100

    return {
        "initial_cop": initial_cop,
        "strategy_final_cop": strategy_liquidation,
        "strategy_mark_to_market_cop": strategy_value,
        "strategy_return_pct": pct(strategy_liquidation),
        "buy_hold_final_cop": buy_hold_value,
        "buy_hold_return_pct": pct(buy_hold_value),
        "no_trade_final_cop": initial_cop,
        "no_trade_return_pct": 0.0,
        "trade_count": len(trades),
        "trades": trades,
        "start_date": frame.index[1].isoformat(),
        "end_date": frame.index[-1].isoformat(),
        "execution": "Señal al cierre; ejecución en apertura siguiente",
        "warning": "Simulación histórica con datos de referencia; no incluye deslizamiento, impuestos, liquidez ni diferencias específicas de Littio.",
    }
