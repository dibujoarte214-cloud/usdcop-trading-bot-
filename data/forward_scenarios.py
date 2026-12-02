'''Escenarios históricos condicionados a señales técnicas; no son pronósticos.'''
from __future__ import annotations

import math
import pandas as pd
from data.backtest import INDICATOR_WARMUP_SESSIONS, technical_score


def historical_signal_scenarios(
    data: pd.DataFrame, *, horizons: tuple[int, ...] = (5, 20, 60),
    entry_score: int = 3, initial_cop: float = 100_000.0,
    buy_fee_pct: float = 0.0, sell_fee_pct: float = 0.0,
    buy_slippage_pct: float = 0.0, sell_slippage_pct: float = 0.0,
    buy_fixed_cop: float = 0.0, sell_fixed_cop: float = 0.0,
    min_events: int = 30,
) -> dict:
    '''Measure non-overlapping historical returns after a close-confirmed signal.

    A signal on session t enters at the next session open and exits at the
    close after horizon held sessions. Cost inputs are stress assumptions.
    '''
    if data is None or data.empty or not {'open', 'close'}.issubset(data.columns):
        raise ValueError('Se requiere histórico no vacío con columnas open y close.')
    if not isinstance(horizons, tuple) or not horizons:
        raise ValueError('horizons debe ser una tupla no vacía.')
    if any(isinstance(h, bool) or not isinstance(h, int) or h < 1 for h in horizons):
        raise ValueError('Cada horizonte debe ser un entero positivo.')
    if len(set(horizons)) != len(horizons):
        raise ValueError('Los horizontes no deben repetirse.')
    if isinstance(entry_score, bool) or not isinstance(entry_score, int) or not -5 <= entry_score <= 5:
        raise ValueError('entry_score debe ser un entero entre -5 y 5.')
    if isinstance(min_events, bool) or not isinstance(min_events, int) or min_events < 1:
        raise ValueError('min_events debe ser un entero positivo.')

    raw_inputs = {
        'capital': initial_cop, 'comisión de compra': buy_fee_pct,
        'comisión de venta': sell_fee_pct, 'deslizamiento de compra': buy_slippage_pct,
        'deslizamiento de venta': sell_slippage_pct, 'cargo fijo de compra': buy_fixed_cop,
        'cargo fijo de venta': sell_fixed_cop,
    }
    values = {}
    for label, value in raw_inputs.items():
        try:
            number = float(value)
        except (TypeError, ValueError, OverflowError) as exc:
            raise ValueError(f'El valor de {label} debe ser numérico.') from exc
        if not math.isfinite(number) or number < 0:
            raise ValueError(f'El valor de {label} debe ser finito y no negativo.')
        values[label] = number
    initial_cop = values['capital']
    buy_fee_pct, sell_fee_pct = values['comisión de compra'], values['comisión de venta']
    buy_slippage_pct = values['deslizamiento de compra']
    sell_slippage_pct = values['deslizamiento de venta']
    buy_fixed_cop, sell_fixed_cop = values['cargo fijo de compra'], values['cargo fijo de venta']
    if initial_cop <= 0 or buy_fixed_cop >= initial_cop:
        raise ValueError('El capital debe ser positivo y superar el cargo fijo de compra.')
    if buy_fee_pct >= 100 or sell_fee_pct >= 100:
        raise ValueError('Las comisiones deben ser inferiores al 100%.')
    if buy_slippage_pct >= 100 or sell_slippage_pct >= 100:
        raise ValueError('El deslizamiento debe ser inferior al 100%.')
    if len(data) < INDICATOR_WARMUP_SESSIONS + max(horizons):
        raise ValueError(
            f'Histórico insuficiente: se requieren {INDICATOR_WARMUP_SESSIONS} sesiones '
            'para estabilizar indicadores y el horizonte completo.'
        )

    if not isinstance(data.index, pd.DatetimeIndex) or data.index.hasnans:
        raise ValueError('El histórico debe usar un índice de fechas válido.')
    frame = data[['open', 'close']].copy().sort_index()
    for column in ('open', 'close'):
        frame[column] = pd.to_numeric(frame[column], errors='coerce')
    if frame.isna().any().any():
        raise ValueError('El histórico contiene precios ausentes o no numéricos.')
    if not frame.apply(lambda column: column.map(math.isfinite)).all().all():
        raise ValueError('El histórico contiene precios no finitos.')
    if (frame <= 0).any().any():
        raise ValueError('Los precios deben ser positivos.')
    if frame.index.has_duplicates:
        raise ValueError('El histórico contiene fechas duplicadas.')

    scores = technical_score(frame['close'])
    daily_returns = frame['close'].pct_change()
    signal_volatility = daily_returns.rolling(20).std() * math.sqrt(252) * 100.0
    scenarios = []
    regime_scenarios = []
    for horizon in horizons:
        events, last_exit_index = [], -1
        for signal_index in range(INDICATOR_WARMUP_SESSIONS - 1, len(frame) - horizon):
            entry_index, exit_index = signal_index + 1, signal_index + horizon
            if exit_index >= len(frame) or entry_index <= last_exit_index:
                continue
            score = float(scores.iloc[signal_index])
            volatility = float(signal_volatility.iloc[signal_index])
            if not math.isfinite(score) or score < entry_score or not math.isfinite(volatility):
                continue
            regime = 'LOW' if volatility < 8.0 else ('MEDIUM' if volatility < 15.0 else 'HIGH')
            entry_reference = float(frame['open'].iloc[entry_index])
            exit_reference = float(frame['close'].iloc[exit_index])
            entry_price = entry_reference * (1 + buy_slippage_pct / 100)
            exit_price = exit_reference * (1 - sell_slippage_pct / 100)
            usd = ((initial_cop - buy_fixed_cop) / entry_price) * (1 - buy_fee_pct / 100)
            gross = usd * exit_price * (1 - sell_fee_pct / 100)
            if gross <= sell_fixed_cop:
                raise ValueError('El cargo fijo de venta iguala o supera el producto de la operación histórica.')
            net_proceeds = gross - sell_fixed_cop
            net_return = (net_proceeds / initial_cop - 1) * 100
            events.append({
                'signal_date': frame.index[signal_index].isoformat(),
                'entry_date': frame.index[entry_index].isoformat(),
                'exit_date': frame.index[exit_index].isoformat(),
                'technical_score': int(score), 'signal_volatility_20d_pct': volatility,
                'volatility_regime': regime, 'net_return_pct': net_return,
            })
            last_exit_index = exit_index
        returns = [event['net_return_pct'] for event in events]
        count = len(returns)
        sufficient = count >= min_events
        scenarios.append({
            'horizon_sessions': horizon, 'event_count': count,
            'positive_events': sum(value > 0 for value in returns),
            'win_rate_pct': sum(value > 0 for value in returns) / count * 100 if count else None,
            'mean_net_return_pct': sum(returns) / count if count else None,
            'median_net_return_pct': float(pd.Series(returns).median()) if count else None,
            'p10_net_return_pct': float(pd.Series(returns).quantile(0.10)) if count else None,
            'p25_net_return_pct': float(pd.Series(returns).quantile(0.25)) if count else None,
            'p75_net_return_pct': float(pd.Series(returns).quantile(0.75)) if count else None,
            'p90_net_return_pct': float(pd.Series(returns).quantile(0.90)) if count else None,
            'worst_net_return_pct': min(returns) if count else None,
            'best_net_return_pct': max(returns) if count else None,
            'sample_status': 'DESCRIPTIVE_ONLY' if sufficient else 'INSUFFICIENT_SAMPLE',
            'events': events,
        })
        for regime in ('LOW', 'MEDIUM', 'HIGH'):
            regime_returns = [
                event['net_return_pct'] for event in events
                if event['volatility_regime'] == regime
            ]
            regime_count = len(regime_returns)
            regime_scenarios.append({
                'horizon_sessions': horizon,
                'volatility_regime': regime,
                'event_count': regime_count,
                'positive_events': sum(value > 0 for value in regime_returns),
                'win_rate_pct': (
                    sum(value > 0 for value in regime_returns) / regime_count * 100
                    if regime_count else None
                ),
                'mean_net_return_pct': sum(regime_returns) / regime_count if regime_count else None,
                'median_net_return_pct': (
                    float(pd.Series(regime_returns).median()) if regime_count else None
                ),
                'p10_net_return_pct': (
                    float(pd.Series(regime_returns).quantile(0.10)) if regime_count else None
                ),
                'p25_net_return_pct': (
                    float(pd.Series(regime_returns).quantile(0.25)) if regime_count else None
                ),
                'p75_net_return_pct': (
                    float(pd.Series(regime_returns).quantile(0.75)) if regime_count else None
                ),
                'p90_net_return_pct': (
                    float(pd.Series(regime_returns).quantile(0.90)) if regime_count else None
                ),
                'worst_net_return_pct': min(regime_returns) if regime_count else None,
                'best_net_return_pct': max(regime_returns) if regime_count else None,
                'sample_status': (
                    'DESCRIPTIVE_ONLY' if regime_count >= min_events else 'INSUFFICIENT_SAMPLE'
                ),
            })
    return {
        'scenarios': scenarios, 'regime_scenarios': regime_scenarios,
        'entry_score': entry_score, 'min_events': min_events,
        'warning': (
            'Estudio retrospectivo de eventos técnicos no solapados. Cada señal se conoce al cierre '
            'y entra en la apertura siguiente; los horizontes se miden en sesiones. Comisiones y '
            'deslizamiento son supuestos, no tarifas ni ejecuciones de Littio. Estas estadísticas '
            'describen el pasado y NO estiman probabilidades futuras ni habilitan por sí solas COMPRAR_USD.'
        ),
    }
