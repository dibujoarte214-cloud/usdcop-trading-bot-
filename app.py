import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
import plotly.graph_objects as go
from datetime import date, timedelta

from data.banrep import BanrepDataError, fetch_trm_history
from data.close_series import calculate_close_indicators, close_technical_score, validate_close_series
from data.quality import validate_market_data
from data.provenance import build_market_data_metadata
from data.market_data import normalize_yfinance_history
from data.backtest import backtest_long_usd, backtest_out_of_sample
from data.forward_scenarios import historical_signal_scenarios
from data.validation import walk_forward_validation
from data.sensitivity import sensitivity_analysis
from data.regime_analysis import summarize_volatility_regimes
from data.technical import calculate_indicators
from data.macro_sources import fetch_macro_observations, fetch_rate_differential, fetch_inflation_differential
from data.fundamental import score_fundamentals
from data.calculator import calculate_spot_round_trip, calculate_usd_position_exit, required_sell_price_for_target_return
from data.quote_analysis import compare_executable_quotes
from data.decision import evaluate_exit_decision
from data.manual_quote_check import assess_manual_quote_context

st.set_page_config(page_title="USD/COP Intelligence", page_icon="💱", layout="wide")
st.title("USD/COP Intelligence")
st.caption("Asistente de decisión USD/COP: analiza cuándo COMPRAR, ESPERAR o VENDER. Tú decides y ejecutas; la aplicación nunca realiza operaciones.")

@st.cache_data(ttl=900)
def get_data():
    downloaded = yf.download(
        "COP=X", period="10y", interval="1d", auto_adjust=True, repair=True,
        progress=False, group_by="column", threads=False,
    )
    return normalize_yfinance_history(downloaded)

@st.cache_data(ttl=1800)
def get_macro_data():
    return fetch_macro_observations(as_of=date.today())

@st.cache_data(ttl=3600)
def get_rate_differential_data():
    return fetch_rate_differential(as_of=date.today())

@st.cache_data(ttl=21600)
def get_inflation_differential_data():
    return fetch_inflation_differential(as_of=date.today())

@st.cache_data(ttl=3600)
def get_official_trm():
    end = date.today()
    start = end - timedelta(days=365 * 5)
    return fetch_trm_history(start, end)

def indicators(d):
    return calculate_indicators(d)

def signal(x):
    z=x.iloc[-1]; s=0
    s += 1 if z.close>z.ema20 else -1
    s += 1 if z.ema20>z.ema50 else -1
    s += 1 if z.ema50>z.ema200 else -1
    s += 1 if z.macd>z.macd_signal else -1
    s += 1 if z.rsi>55 else (-1 if z.rsi<45 else 0)
    return ("Sesgo alcista" if s>=3 else "Sesgo bajista" if s<=-3 else "Neutral / esperar"),s,z

st.sidebar.warning("Yahoo Finance COP=X es una referencia secundaria y provisional. No es una cotización ejecutable de Littio ni una fuente suficiente para autorizar operaciones.")
if st.sidebar.button("Actualizar datos"): st.cache_data.clear(); st.rerun()
try:
    raw=get_data()
except Exception as exc:
    st.error(f"No se pudo descargar o normalizar el histórico Yahoo Finance COP=X: {exc}")
    raw = pd.DataFrame()
source_metadata = build_market_data_metadata(raw)
quality_report = validate_market_data(raw, min_rows=1000)
if quality_report.status == "REJECTED":
    st.error("Datos rechazados: no se calcularán señales técnicas.")
    for issue in quality_report.issues:
        st.write(f"- {issue}")
    raw = pd.DataFrame()
elif quality_report.status == "WARNING":
    st.warning("Calidad de datos con advertencias. Interpreta las señales con cautela.")
    for warning in quality_report.warnings:
        st.write(f"- {warning}")
else:
    st.success("Controles básicos de calidad de datos superados.")

# The quality report warns when timestamps are out of order. Sort explicitly
# before calculating indicators so the calculations follow chronological order.
if not raw.empty:
    raw = raw.sort_index()

with st.expander("Procedencia y antigüedad de los datos"):
    st.write(f"**Fuente:** {source_metadata['provider']}")
    st.write(f"**Instrumento:** {source_metadata['instrument']}")
    st.write(f"**Consulta realizada (UTC):** {source_metadata['retrieved_at_utc']}")
    st.write(f"**Última observación del mercado:** {source_metadata['latest_observation'] or 'No disponible'}")
    st.write(f"**Observaciones recibidas:** {source_metadata['observations']}")
    if source_metadata["age_days"] is not None:
        st.write(f"**Antigüedad de la última observación:** {source_metadata['age_days']:.2f} días")
    st.write(f"**Fechas duplicadas:** {source_metadata['duplicate_timestamps']}")
    st.write(f"**Fechas ordenadas:** {'Sí' if source_metadata['sorted_timestamps'] else 'No'}")

tabs=st.tabs(["Resumen","Semanal","Mensual","TRM oficial BanRep","Calculadora Littio","Backtesting experimental","Fundamentales"])

if raw.empty:
    st.warning("No fue posible obtener el histórico USD/COP. Intenta actualizar más tarde.")
else:
    daily=indicators(raw)
    weekly=indicators(raw.resample("W-FRI").agg({"open":"first","high":"max","low":"min","close":"last","volume":"sum"}).dropna())
    monthly=indicators(raw.resample("ME").agg({"open":"first","high":"max","low":"min","close":"last","volume":"sum"}).dropna())
    with tabs[0]:
        lab,sc,last=signal(daily)
        a,b,c=st.columns(3); a.metric("Último cierre",f"${last.close:,.2f} COP"); b.metric("Fecha",daily.index[-1].strftime("%d/%m/%Y")); c.metric("Sesgo técnico",lab,f"{sc:+d}/5")
        fig=go.Figure()
        fig.add_trace(go.Scatter(x=daily.tail(260).index,y=daily.tail(260).close,name="USD/COP"))
        chart_data = daily.tail(260)
        for col in ["ema20", "ema50", "ema200"]:
            fig.add_trace(go.Scatter(x=chart_data.index, y=chart_data[col], name=col.upper()))
        fig.add_trace(go.Scatter(x=chart_data.index, y=chart_data["bb_upper"], name="Banda superior", line={"dash": "dot"}))
        fig.add_trace(go.Scatter(x=chart_data.index, y=chart_data["bb_lower"], name="Banda inferior", line={"dash": "dot"}))
        st.plotly_chart(fig,use_container_width=True)
        t1, t2, t3, t4 = st.columns(4)
        t1.metric("RSI (14)", f"{last.rsi:.1f}")
        t2.metric("ATR (14)", f"${last.atr14:,.2f} COP")
        t3.metric("Volatilidad anualizada (20)", f"{last.volatility20_pct:.2f}%")
        t4.metric("Ancho bandas Bollinger", f"{last.bb_width_pct:.2f}%")
        s1, s2, s3 = st.columns(3)
        s1.metric("Soporte 20 sesiones", f"${last.support20:,.2f}")
        s2.metric("Resistencia 20 sesiones", f"${last.resistance20:,.2f}")
        breakout = "Ruptura alcista" if last.breakout_up else ("Ruptura bajista" if last.breakout_down else "Sin ruptura")
        s3.metric("Estado de ruptura", breakout)
        st.warning("ANÁLISIS EXPLORATORIO: este sesgo se calcula con Yahoo Finance COP=X, una fuente secundaria/provisional. No debe usarse por sí solo para comprar o vender. Contrasta siempre con la TRM oficial y, sobre todo, con las cotizaciones reales de compra y venta de Littio.")
        st.caption("Puntuación heurística; no representa una probabilidad estadística de acierto ni demuestra una ventaja después de costos.")

        st.divider()
        st.subheader("Límites de la señal técnica")
        st.info(
            "El sesgo técnico es una pieza del análisis, no una orden ni una recomendación "
            "suficiente por sí sola. La decisión final debe combinar histórico fiable, "
            "fundamentales vigentes, cotizaciones actuales de Littio y resultados fuera de muestra."
        )
        st.caption(
            "COP=X es una referencia secundaria; no se interpreta como precio disponible en Littio."
        )
    with tabs[1]:
        lab,sc,last=signal(weekly); st.metric("Sesgo semanal (velas semanales)",lab,f"{sc:+d}/5"); st.write(f"RSI semanal: {last.rsi:.1f}")
    with tabs[2]:
        lab,sc,last=signal(monthly); st.metric("Sesgo mensual (velas mensuales)",lab,f"{sc:+d}/5"); st.write(f"RSI mensual: {last.rsi:.1f}")
with tabs[3]:
    st.subheader("TRM oficial — Banco de la República")
    st.caption("Serie oficial diaria de referencia. No es una cotización intradía ni el precio al que Littio te compra o vende dólares.")
    try:
        trm = get_official_trm()
        latest_trm = trm.iloc[-1]["close"]
        latest_date = trm.index[-1]
        left, right = st.columns(2)
        left.metric("Última TRM oficial", f"${latest_trm:,.2f} COP/USD")
        right.metric("Fecha de la observación", latest_date.strftime("%d/%m/%Y"))
        trm_chart = go.Figure()
        trm_chart.add_trace(go.Scatter(x=trm.index, y=trm["close"], name="TRM oficial diaria", line={"width": 2}))
        trm_chart.update_layout(xaxis_title="Fecha", yaxis_title="COP por USD", margin={"l": 10, "r": 10, "t": 20, "b": 10})
        st.plotly_chart(trm_chart, use_container_width=True)
        st.write("**Fuente:** Banco de la República (SDMX)")
        st.write(f"**Observaciones recibidas:** {len(trm)}")
        st.write(f"**Periodo:** {trm.index.min().strftime('%d/%m/%Y')} a {latest_date.strftime('%d/%m/%Y')}")
        trm_quality = validate_close_series(trm, min_rows=500)
        if trm_quality.status == "REJECTED":
            st.error("La serie TRM no supera los controles de calidad; no se calcularán indicadores.")
            for issue in trm_quality.issues:
                st.write(f"- {issue}")
        else:
            trm_indicators = calculate_close_indicators(trm)
            trm_last = trm_indicators.iloc[-1]
            trm_score = close_technical_score(trm_last)
            st.subheader("Tendencia técnica sobre cierres oficiales (close-only)")
            st.caption("Indicadores calculados exclusivamente con cierres diarios TRM. No se inventan apertura, máximo, mínimo, ATR ni rupturas intradía. Esta tendencia describe la referencia oficial, no una cotización ejecutable.")
            tc1, tc2, tc3, tc4 = st.columns(4)
            tc1.metric("EMA 20", f"$ {trm_last['ema20']:,.2f}")
            tc2.metric("EMA 50", f"$ {trm_last['ema50']:,.2f}")
            tc3.metric("EMA 200", f"$ {trm_last['ema200']:,.2f}")
            tc4.metric("RSI 14", f"{trm_last['rsi14']:.1f}")
            st.metric("Sesgo técnico TRM", "Alcista" if trm_score >= 3 else ("Bajista" if trm_score <= -3 else "Neutral"), f"{trm_score:+d}/5")
            if trm_quality.status == "WARNING":
                for warning in trm_quality.warnings:
                    st.warning(warning)
            st.caption("Puntuación descriptiva, no probabilidad ni recomendación de compra/venta. La TRM es una referencia diaria.")
        st.success("Consulta de la serie oficial completada.")

        st.divider()
        st.subheader("Comparar cotizaciones ejecutables con la TRM")
        st.caption(
            "Introduce manualmente los precios que ves en Littio en ese momento. "
            "La TRM es una referencia diaria; esta comparación no descarga precios de Littio "
            "ni garantiza que una cotización siga vigente."
        )
        quote_left, quote_right = st.columns(2)
        with quote_left:
            platform_buy_quote = st.number_input(
                "Littio te vende 1 USD por (COP)", min_value=0.0, value=0.0,
                step=1.0, key="trm_compare_buy_quote"
            )
        with quote_right:
            platform_sell_quote = st.number_input(
                "Littio te compra 1 USD por (COP)", min_value=0.0, value=0.0,
                step=1.0, key="trm_compare_sell_quote"
            )
        if platform_buy_quote > 0 and platform_sell_quote > 0:
            try:
                quote_comparison = compare_executable_quotes(
                    official_trm=float(latest_trm),
                    platform_buy_cop_per_usd=platform_buy_quote,
                    platform_sell_cop_per_usd=platform_sell_quote,
                )
                q1, q2, q3 = st.columns(3)
                q1.metric(
                    "Prima al comprar USD vs. TRM",
                    f"{quote_comparison['buy_premium_vs_trm_pct']:+.2f}%",
                )
                q2.metric(
                    "Precio de venta vs. TRM",
                    f"{quote_comparison['sell_discount_vs_trm_pct']:+.2f}%",
                )
                q3.metric(
                    "Spread compra/venta",
                    f"${quote_comparison['platform_spread_cop']:,.2f} COP",
                    f"{quote_comparison['platform_spread_pct_midpoint']:.2f}% del punto medio",
                )
                st.caption(
                    "La prima compara el precio al que compras USD con la TRM. "
                    "El descuento compara el precio al que vendes USD con la TRM. "
                    "El spread se calcula sobre el punto medio de ambas cotizaciones."
                )

                st.subheader("Prechequeo informativo de la cotización manual")
                st.caption(
                    "Indica hace cuántos minutos observaste estos precios. Este dato es autodeclarado; "
                    "la aplicación no puede comprobar la hora, vigencia ni ejecutabilidad de la cotización."
                )
                quote_age_input = st.number_input(
                    "Antigüedad estimada de la cotización (minutos)",
                    min_value=0.0, value=999.0, step=1.0, key="manual_quote_age_minutes"
                )
                market_volatility_pct = None
                if not raw.empty and "volatility20_pct" in daily.columns:
                    latest_volatility = daily.iloc[-1]["volatility20_pct"]
                    if pd.notna(latest_volatility):
                        market_volatility_pct = float(latest_volatility)
                quote_context = assess_manual_quote_context(
                    quote_age_minutes=float(quote_age_input),
                    spread_pct=float(quote_comparison["platform_spread_pct_midpoint"]),
                    volatility_pct=market_volatility_pct,
                )
                if quote_context["flags"]:
                    st.warning("Prechequeo: REVISAR")
                    for flag in quote_context["flags"]:
                        st.write(f"- {flag}")
                else:
                    st.info("Prechequeo: sin alertas informativas en los datos introducidos.")
                st.caption(quote_context["warning"])
                st.caption(
                    "Incluso si no aparecen alertas, esto NO es una autorización para operar. "
                    "La cotización sigue siendo manual y no verificada por un proveedor."
                )

                st.divider()
                st.subheader("Simular el resultado neto de ida y vuelta")
                st.caption(
                    "La simulación usa los precios manuales de compra y venta anteriores. "
                    "Introduce las comisiones y cargos que realmente te muestra la plataforma. "
                    "No es una predicción: calcula qué ocurriría si ambos precios fueran aplicables."
                )
                sim_left, sim_right = st.columns(2)
                with sim_left:
                    sim_capital = st.number_input(
                        "Capital inicial (COP)", min_value=1000.0, value=100000.0,
                        step=10000.0, key="trm_round_trip_capital"
                    )
                    sim_buy_fee = st.number_input(
                        "Comisión de compra (%)", min_value=0.0, max_value=99.99,
                        value=0.0, step=0.1, key="trm_round_trip_buy_fee"
                    )
                    sim_buy_fixed = st.number_input(
                        "Cargo fijo de compra (COP)", min_value=0.0, value=0.0,
                        step=100.0, key="trm_round_trip_buy_fixed"
                    )
                with sim_right:
                    sim_sell_fee = st.number_input(
                        "Comisión de venta (%)", min_value=0.0, max_value=99.99,
                        value=0.0, step=0.1, key="trm_round_trip_sell_fee"
                    )
                    sim_sell_fixed = st.number_input(
                        "Cargo fijo de venta (COP)", min_value=0.0, value=0.0,
                        step=100.0, key="trm_round_trip_sell_fixed"
                    )
                    sim_target_return = st.number_input(
                        "Rentabilidad neta objetivo (%)", min_value=-99.0, max_value=500.0,
                        value=2.0, step=0.5, key="trm_round_trip_target_return"
                    )
                try:
                    round_trip = calculate_spot_round_trip(
                        cop_invested=sim_capital,
                        buy_cop_per_usd=platform_buy_quote,
                        sell_cop_per_usd=platform_sell_quote,
                        buy_fee_pct=sim_buy_fee,
                        sell_fee_pct=sim_sell_fee,
                        buy_fixed_cop=sim_buy_fixed,
                        sell_fixed_cop=sim_sell_fixed,
                    )
                    r1, r2, r3 = st.columns(3)
                    r1.metric(
                        "USD estimados recibidos",
                        f"USD {round_trip['usd_received']:,.4f}",
                    )
                    r2.metric(
                        "Resultado neto",
                        f"${round_trip['net_pnl']:,.0f} COP",
                        f"{round_trip['net_return_pct']:+.2f}%",
                    )
                    r3.metric(
                        "Precio de equilibrio",
                        f"${round_trip['break_even_sell_price']:,.2f} COP/USD",
                    )
                    st.write(
                        f"**COP netos al vender:** ${round_trip['cop_proceeds']:,.0f} · "
                        f"**Capital inicial:** ${sim_capital:,.0f}"
                    )
                    required_price = required_sell_price_for_target_return(
                        cop_invested=sim_capital,
                        buy_cop_per_usd=platform_buy_quote,
                        target_return_pct=sim_target_return,
                        buy_fee_pct=sim_buy_fee,
                        sell_fee_pct=sim_sell_fee,
                        buy_fixed_cop=sim_buy_fixed,
                        sell_fixed_cop=sim_sell_fixed,
                    )
                    st.metric(
                        "Precio de venta necesario para el objetivo",
                        f"${required_price:,.2f} COP/USD",
                        f"{sim_target_return:+.2f}% neto objetivo",
                    )
                    st.caption(
                        "Este precio incorpora los cargos y comisiones declarados. "
                        "No incorpora cambios de tarifa, deslizamiento ni variaciones "
                        "entre la cotización observada y la ejecución."
                    )
                    if round_trip["net_pnl"] <= 0:
                        st.warning(
                            "Con estos precios y costos, la operación completa produciría "
                            "una pérdida o no generaría ganancia. No hay ventaja demostrada."
                        )
                    else:
                        st.info(
                            "Con estos precios manuales y costos declarados, la simulación "
                            "arroja un resultado positivo. Esto no garantiza que puedas "
                            "ejecutar ambas operaciones a esos precios."
                        )
                except ValueError as simulation_error:
                    st.error(f"No se pudo calcular la operación: {simulation_error}")
            except ValueError as quote_error:
                st.error(f"No se pudo comparar la cotización: {quote_error}")
        else:
            st.info("Introduce ambos precios manuales para calcular prima, descuento y spread.")
    except (BanrepDataError, ValueError, OSError) as exc:
        st.error(f"No fue posible cargar la TRM oficial en este momento: {exc}")
        st.info("La consulta puede reintentarse con el botón «Actualizar datos». La serie de Yahoo se mantiene separada.")

with tabs[4]:
    st.subheader("Compra y venta al contado en Littio")
    st.write("Introduce los precios y cargos que ves en Littio. La aplicación no accede a tu cuenta ni presupone sus comisiones.")
    st.caption("El precio de compra y el de venta ya incorporan el spread que te muestra Littio; no lo restes por segunda vez.")
    a, b = st.columns(2)
    with a:
        cop = st.number_input("Pesos que invertirías (COP)", min_value=0.0, value=100000.0, step=10000.0)
        buy = st.number_input("Precio al que Littio te vende USD (COP/USD)", min_value=0.0, value=0.0, step=1.0, key="advice_buy_quote")
        fee_buy = st.number_input("Comisión porcentual de compra (%)", min_value=0.0, max_value=99.99, value=0.0, step=0.1)
        fixed_buy = st.number_input("Cargo fijo de compra (COP)", min_value=0.0, value=0.0, step=100.0)
    with b:
        sell = st.number_input("Precio al que Littio te compra USD (COP/USD)", min_value=0.0, value=0.0, step=1.0, key="advice_sell_quote")
        fee_sell = st.number_input("Comisión porcentual de venta (%)", min_value=0.0, max_value=99.99, value=0.0, step=0.1)
        fixed_sell = st.number_input("Cargo fijo de venta (COP)", min_value=0.0, value=0.0, step=100.0)
        target = st.number_input("Precio objetivo de venta (opcional)", min_value=0.0, value=0.0, step=1.0)

    if cop > 0 and buy > 0:
        if fixed_buy >= cop:
            st.error("El cargo fijo de compra debe ser menor que el capital.")
        else:
            usd_est = (cop - fixed_buy) / buy * (1 - fee_buy / 100)
            st.metric("USD estimados recibidos", f"USD {usd_est:,.4f}")
            if sell > 0:
                result = calculate_spot_round_trip(
                    cop, buy, sell, fee_buy, fee_sell, fixed_buy, fixed_sell
                )
                q, r, t = st.columns(3)
                q.metric("COP netos al vender", f"${result['cop_proceeds']:,.0f}")
                r.metric("Ganancia / pérdida neta", f"${result['net_pnl']:,.0f}", f"{result['net_return_pct']:+.2f}%")
                t.metric("Precio de equilibrio", f"${result['break_even_sell_price']:,.2f}")
            if target > 0:
                target_result = calculate_spot_round_trip(
                    cop, buy, target, fee_buy, fee_sell, fixed_buy, fixed_sell
                )
                st.metric("Resultado neto al precio objetivo", f"${target_result['net_pnl']:,.0f}", f"{target_result['net_return_pct']:+.2f}%")
    st.divider()
    st.subheader("Datos para la recomendación")
    has_usd_position = st.checkbox("Actualmente tengo dólares en Littio", key="advice_has_usd_position")
    if has_usd_position:
        position_left, position_right = st.columns(2)
        with position_left:
            position_usd_quantity = st.number_input(
                "Cantidad de USD que mantengo", min_value=0.0, value=0.0,
                step=10.0, key="advice_position_usd_quantity"
            )
        with position_right:
            position_average_entry = st.number_input(
                "Costo promedio de adquisición (COP por USD)",
                min_value=0.0, value=0.0, step=10.0,
                key="advice_position_average_entry"
            )
        st.caption(
            "Usa el costo histórico total por USD, incluyendo los costos de adquisición que ya pagaste. "
            "No se vuelven a cobrar aquí; solo se descuentan la comisión y el cargo de la venta actual."
        )
    quote_confirmed = st.checkbox("Confirmo que acabo de copiar los precios actuales que muestra Littio", key="advice_quote_confirmed")
    quote_age_minutes = st.number_input("¿Hace cuántos minutos copiaste esos precios?", min_value=0.0, value=999.0, step=1.0, key="advice_quote_age_minutes")
    st.caption("La confirmación es tuya: la app no puede verificar la cuenta ni la cotización. No se utilizarán precios viejos como si fueran actuales.")
    st.info("Supuesto del simulador: el cargo fijo de compra se descuenta de los COP antes de convertir; la comisión porcentual de compra reduce los USD recibidos; la comisión porcentual y el cargo fijo de venta se descuentan de los COP al salir. Ajusta estos campos según el detalle real de Littio.")
    st.warning("Estimación manual, no una orden ni una garantía de ejecución. Si Littio aplica un cargo de otra forma, usa el monto neto que realmente recibirías para contrastar el cálculo.")
with tabs[5]:
    st.subheader("Backtesting histórico — estrategia técnica exploratoria")
    st.warning("Simulación sobre COP=X de Yahoo Finance, no precios ejecutables de Littio. No prueba rentabilidad futura. Incluye comisiones, cargos fijos y un supuesto configurable de deslizamiento; no modela impuestos, liquidez, latencia ni todas las diferencias de ejecución.")
    if raw.empty or not {"open", "close"}.issubset(raw.columns):
        st.error("No hay datos OHLC utilizables para ejecutar el backtest.")
    else:
        bt_col1, bt_col2 = st.columns(2)
        with bt_col1:
            bt_capital = st.number_input("Capital inicial del backtest (COP)", min_value=1000.0, value=100000.0, step=10000.0, key="bt_capital")
            bt_years = st.selectbox("Periodo histórico", [1, 2, 3, 5], index=3, format_func=lambda value: f"Últimos {value} años")
            bt_buy_fee = st.number_input("Comisión de compra (%)", min_value=0.0, max_value=99.99, value=0.0, step=0.1, key="bt_buy_fee")
            bt_buy_fixed = st.number_input("Cargo fijo de compra (COP)", min_value=0.0, value=0.0, step=100.0, key="bt_buy_fixed")
            bt_buy_slippage = st.number_input("Deslizamiento supuesto de compra (%)", min_value=0.0, max_value=99.0, value=0.1, step=0.05, key="bt_buy_slippage")
        with bt_col2:
            bt_sell_fee = st.number_input("Comisión de venta (%)", min_value=0.0, max_value=99.99, value=0.0, step=0.1, key="bt_sell_fee")
            bt_sell_fixed = st.number_input("Cargo fijo de venta (COP)", min_value=0.0, value=0.0, step=100.0, key="bt_sell_fixed")
            bt_sell_slippage = st.number_input("Deslizamiento supuesto de venta (%)", min_value=0.0, max_value=99.0, value=0.1, step=0.05, key="bt_sell_slippage")
            bt_entry = st.slider("Puntuación mínima para comprar", min_value=1, max_value=5, value=3, key="bt_entry")
            bt_exit = st.slider("Puntuación máxima para vender", min_value=-5, max_value=-1, value=-3, key="bt_exit")
        st.caption("La señal se calcula al cierre y se ejecuta en la apertura siguiente. El deslizamiento empeora el precio de compra y reduce el de venta; es un supuesto de estrés configurable, no una estimación observada de Littio. La estrategia no usa apalancamiento ni posiciones cortas.")
        try:
            bt_start = raw.index.max() - pd.Timedelta(days=365 * bt_years)
            bt_data = raw.loc[raw.index >= bt_start, ["open", "close"]].copy()
            result = backtest_long_usd(bt_data, initial_cop=bt_capital, buy_fee_pct=bt_buy_fee, sell_fee_pct=bt_sell_fee, buy_fixed_cop=bt_buy_fixed, sell_fixed_cop=bt_sell_fixed, buy_slippage_pct=bt_buy_slippage, sell_slippage_pct=bt_sell_slippage, entry_score=bt_entry, exit_score=bt_exit)
            st.caption(f"Periodo evaluado: {result['start_date'][:10]} a {result['end_date'][:10]} · {len(bt_data)} observaciones")
            m1, m2, m3 = st.columns(3)
            m1.metric("Estrategia técnica", f"${result['strategy_final_cop']:,.0f} COP", f"{result['strategy_return_pct']:+.2f}%")
            m2.metric("Comprar y mantener USD", f"${result['buy_hold_final_cop']:,.0f} COP", f"{result['buy_hold_return_pct']:+.2f}%")
            m3.metric("No operar", f"${result['no_trade_final_cop']:,.0f} COP", "0.00%")
            d1, d2, d3 = st.columns(3)
            d1.metric("Caída máxima estrategia", f"{result['strategy_max_drawdown_pct']:.2f}%")
            d2.metric("Caída máxima comprar y mantener", f"{result['buy_hold_max_drawdown_pct']:.2f}%")
            d3.metric("Ciclos completos compra/venta", result["completed_round_trips"])
            equity_fig = go.Figure()
            equity_fig.add_trace(go.Scatter(x=result["equity_curve"].index, y=result["equity_curve"].values, name="Estrategia (valor diario)"))
            equity_fig.add_hline(y=bt_capital, line_dash="dash", annotation_text="Capital inicial")
            equity_fig.update_layout(xaxis_title="Fecha", yaxis_title="COP (valor estimado)", margin={"l": 10, "r": 10, "t": 20, "b": 10})
            st.plotly_chart(equity_fig, use_container_width=True)
            st.write(f"Transacciones: {result['transaction_count']} (compras y ventas por separado)")
            if result["trades"]:
                st.dataframe(pd.DataFrame(result["trades"]), use_container_width=True, hide_index=True)
            else:
                st.info("La estrategia no encontró operaciones con estos umbrales.")
            st.caption(result["warning"])

            st.divider()
            st.subheader("Validación fuera de muestra — holdout cronológico")
            st.caption(
                "Se reservan las últimas sesiones como prueba. El tramo anterior solo calienta "
                "los indicadores; no se permite abrir posiciones antes del holdout. Los umbrales "
                "se mantienen fijos y no se optimizan usando el periodo de prueba."
            )
            try:
                oos = backtest_out_of_sample(
                    bt_data,
                    test_fraction=0.20,
                    min_train_rows=1000,
                    initial_cop=bt_capital,
                    buy_fee_pct=bt_buy_fee,
                    sell_fee_pct=bt_sell_fee,
                    buy_fixed_cop=bt_buy_fixed,
                    sell_fixed_cop=bt_sell_fixed,
                    buy_slippage_pct=bt_buy_slippage,
                    sell_slippage_pct=bt_sell_slippage,
                    entry_score=bt_entry,
                    exit_score=bt_exit,
                )
                oos_result = oos["result"]
                st.caption(
                    f"Entrenamiento/precarga: {oos['train_start_date'][:10]} a "
                    f"{oos['train_end_date'][:10]} ({oos['train_rows']} sesiones). "
                    f"Prueba: {oos['test_start_date'][:10]} a {oos['test_end_date'][:10]} "
                    f"({oos['test_rows']} sesiones)."
                )
                o1, o2, o3 = st.columns(3)
                o1.metric(
                    "Estrategia — prueba",
                    f"${oos_result['strategy_final_cop']:,.0f} COP",
                    f"{oos_result['strategy_return_pct']:+.2f}%",
                )
                o2.metric(
                    "Comprar y mantener — prueba",
                    f"${oos_result['buy_hold_final_cop']:,.0f} COP",
                    f"{oos_result['buy_hold_return_pct']:+.2f}%",
                )
                o3.metric(
                    "No operar — prueba",
                    f"${oos_result['no_trade_final_cop']:,.0f} COP",
                    "0.00%",
                )
                st.write(
                    f"Caída máxima estrategia: {oos_result['strategy_max_drawdown_pct']:.2f}% · "
                    f"Operaciones en prueba: {oos_result['transaction_count']}"
                )
                st.caption(oos["warning"])
                st.warning(
                    "Un único holdout no demuestra robustez estadística. Hace falta repetir "
                    "la evaluación en ventanas temporales sucesivas y con datos/costos más realistas."
                )
            except ValueError as oos_error:
                st.info(f"No hay suficiente histórico para la prueba fuera de muestra: {oos_error}")

            st.divider()
            st.subheader("Validación walk-forward — ventanas sucesivas")
            st.caption(
                "Cada ventana usa únicamente su propio periodo de prueba; el historial anterior "
                "estabiliza los indicadores, incluida la EMA 200. Los parámetros permanecen fijos y no se ajustan "
                "con los resultados de prueba."
            )
            try:
                wf = walk_forward_validation(
                    bt_data,
                    n_splits=5,
                    min_train_rows=1000,
                    initial_cop=bt_capital,
                    buy_fee_pct=bt_buy_fee,
                    sell_fee_pct=bt_sell_fee,
                    buy_fixed_cop=bt_buy_fixed,
                    sell_fixed_cop=bt_sell_fixed,
                    buy_slippage_pct=bt_buy_slippage,
                    sell_slippage_pct=bt_sell_slippage,
                    entry_score=bt_entry,
                    exit_score=bt_exit,
                )
                w1, w2, w3, w4 = st.columns(4)
                w1.metric("Retorno medio por ventana", f"{wf['strategy_mean_return_pct']:+.2f}%")
                w2.metric("Retorno compuesto indicativo", f"{wf['strategy_compounded_return_pct']:+.2f}%")
                w3.metric("Ventanas positivas", f"{wf['strategy_positive_folds']} / {wf['n_splits']}")
                w4.metric("Ventanas que superan USD pasivo", f"{wf['strategy_outperformance_folds']} / {wf['n_splits']}")
                st.dataframe(pd.DataFrame(wf["folds"]), use_container_width=True, hide_index=True)
                st.caption(wf["warning"])

                st.subheader("Comportamiento por régimen de volatilidad")
                regime_summary = summarize_volatility_regimes(
                    wf,
                    low_volatility_max_pct=8.0,
                    high_volatility_min_pct=15.0,
                )
                st.dataframe(
                    pd.DataFrame(regime_summary["regimes"]),
                    use_container_width=True,
                    hide_index=True,
                )
                st.caption(
                    "Clasificación descriptiva fija: baja < 8%, media de 8% a < 15%, "
                    "alta ≥ 15% de volatilidad anualizada realizada en cada ventana. "
                    "Los umbrales son referencias iniciales, no parámetros calibrados."
                )
                st.warning(regime_summary["warning"])

                st.divider()
                st.subheader("Sensibilidad a comisiones, deslizamiento y umbrales")
                st.caption(
                    "Se comparan 27 escenarios: 3 niveles de comisión, 3 de deslizamiento simétrico "
                    "(0%, 0,1%, 0,25%) y 3 pares de umbrales. Es una cuadrícula descriptiva; "
                    "no selecciona automáticamente una configuración ganadora."
                )
                sensitivity = sensitivity_analysis(
                    bt_data,
                    fee_scenarios=(0.0, 0.5, 1.0),
                    slippage_scenarios=(0.0, 0.1, 0.25),
                    threshold_pairs=((2, -2), (3, -3), (4, -4)),
                    n_splits=5,
                    min_train_rows=1000,
                    initial_cop=bt_capital,
                    buy_fixed_cop=bt_buy_fixed,
                    sell_fixed_cop=bt_sell_fixed,
                )
                st.dataframe(
                    pd.DataFrame(sensitivity["scenarios"]),
                    use_container_width=True,
                    hide_index=True,
                )
                st.caption(sensitivity["warning"])

                st.divider()
                st.subheader("Escenarios históricos después de señales alcistas")
                st.caption(
                    "Estudio de eventos: una señal confirmada al cierre entra en la apertura siguiente "
                    "y se evalúa a 5, 20 y 60 sesiones. Los eventos no se solapan dentro de cada horizonte. "
                    "Se usan los mismos costos y supuestos de deslizamiento del backtest."
                )
                try:
                    forward = historical_signal_scenarios(
                        bt_data,
                        horizons=(5, 20, 60),
                        entry_score=bt_entry,
                        initial_cop=bt_capital,
                        buy_fee_pct=bt_buy_fee,
                        sell_fee_pct=bt_sell_fee,
                        buy_slippage_pct=bt_buy_slippage,
                        sell_slippage_pct=bt_sell_slippage,
                        buy_fixed_cop=bt_buy_fixed,
                        sell_fixed_cop=bt_sell_fixed,
                        min_events=30,
                    )
                    forward_rows = [
                        {key: value for key, value in scenario.items() if key != "events"}
                        for scenario in forward["scenarios"]
                    ]
                    st.dataframe(pd.DataFrame(forward_rows), use_container_width=True, hide_index=True)
                    st.markdown("**Resultados por volatilidad conocida en la fecha de cada señal**")
                    regime_rows = [
                        row for row in forward["regime_scenarios"]
                    ]
                    st.dataframe(
                        pd.DataFrame(regime_rows),
                        use_container_width=True,
                        hide_index=True,
                    )
                    st.caption(
                        "Régimen calculado con volatilidad realizada de 20 sesiones disponible al cierre de la señal: "
                        "baja < 8%, media 8–<15%, alta ≥ 15% anualizada. Las muestras pequeñas se identifican "
                        "como insuficientes; no se interpretan como evidencia estable."
                    )
                    for scenario in forward["scenarios"]:
                        if scenario["sample_status"] == "INSUFFICIENT_SAMPLE":
                            st.warning(
                                f"Horizonte {scenario['horizon_sessions']} sesiones: "
                                f"solo {scenario['event_count']} eventos no solapados; "
                                "muestra insuficiente para una lectura descriptiva estable."
                            )
                    st.warning(forward["warning"])
                except ValueError as scenario_error:
                    st.info(f"No se pudieron construir escenarios históricos: {scenario_error}")
            except ValueError as wf_error:
                st.info(f"No hay histórico suficiente para walk-forward: {wf_error}")

            if result["strategy_return_pct"] <= result["buy_hold_return_pct"] and result["strategy_return_pct"] <= 0:
                st.warning("En este periodo y con estos costos, la estrategia no superó comprar y mantener ni conservar COP. No hay ventaja histórica demostrada.")
            elif result["strategy_return_pct"] <= result["buy_hold_return_pct"]:
                st.warning("En este periodo la estrategia no superó comprar y mantener USD. No hay evidencia de que el cambio frecuente mejore el resultado.")
            else:
                st.info("La estrategia superó las referencias en este periodo histórico concreto. Esto no demuestra que vaya a repetirlo.")
        except (ValueError, KeyError, TypeError) as exc:
            st.error(f"No se pudo ejecutar el backtest: {exc}")
with tabs[6]:
    st.subheader("Fundamentales macroeconómicos — primera conexión")
    st.warning("Conectores iniciales de FRED: DTWEXBGS es un índice amplio ponderado del dólar y NO es el DXY de ICE. Brent es una serie spot de referencia. Estos datos no son cotizaciones ejecutables ni bastan para autorizar operaciones.")
    try:
        macro_observations, macro_diagnostics = get_macro_data()
        for factor, label in [
            ("dollar_index", "Dólar global — proxy DTWEXBGS, no DXY"),
            ("brent", "Petróleo Brent — DCOILBRENTEU"),
        ]:
            info = macro_diagnostics[factor]
            if info["status"] == "OK":
                left, right = st.columns(2)
                left.metric(label, f"{info['current']:,.3f}", f"{info['current'] - info['previous']:+,.3f}")
                right.caption(
                    f"Observación: {info['current_date']} · Antigüedad: {info['age_days']} días · "
                    f"Anterior: {info['previous_date']} · Fuente: {info['source']}"
                )
            elif info["status"] == "STALE":
                st.warning(
                    f"{label}: último valor {info['current']:,.3f} observado el "
                    f"{info['current_date']} ({info['age_days']} días). "
                    f"No se considera vigente: {info['reason']}"
                )
            else:
                st.error(f"{label}: dato no disponible. {info['reason']}")
        rate_observation, rate_diagnostic = get_rate_differential_data()
        if rate_observation is not None:
            macro_observations["rate_differential_colombia_us"] = rate_observation
            left, right = st.columns(2)
            left.metric(
                "Diferencial TPM Colombia – rango objetivo Fed",
                f"{rate_diagnostic['current_spread_pp']:.3f} pp",
                f"{rate_diagnostic['change_pp']:+.3f} pp vs. hace ~30 días",
            )
            right.caption(
                f"TPM Colombia: {rate_diagnostic['colombia_rate_pct']:.2f}% "
                f"({rate_diagnostic['colombia_observed_at']}) · "
                f"Punto medio objetivo Fed: {rate_diagnostic['us_target_midpoint_pct']:.3f}% "
                f"({rate_diagnostic['us_observed_at']})"
            )
            st.caption(
                "Comparación: TPM diaria de BanRep menos punto medio del rango objetivo FOMC. "
                "El diferencial se compara con su nivel de hace aproximadamente 30 días."
            )
        else:
            st.warning(
                "Diferencial de tasas no disponible: "
                + rate_diagnostic.get("reason", "fuente no disponible")
            )
        inflation_observation, inflation_diagnostic = get_inflation_differential_data()
        if inflation_observation is not None:
            macro_observations["inflation_differential_colombia_us"] = inflation_observation
            left, middle, right = st.columns(3)
            left.metric(
                "Inflación interanual Colombia",
                f"{inflation_diagnostic['colombia_yoy_pct']:.2f}%",
            )
            middle.metric(
                "Inflación interanual EE. UU.",
                f"{inflation_diagnostic['us_yoy_pct']:.2f}%",
            )
            right.metric(
                "Diferencial de inflación",
                f"{inflation_diagnostic['inflation_differential_pp']:+.2f} pp",
                f"{inflation_diagnostic['change_vs_previous_month_pp']:+.2f} pp vs. mes anterior",
            )
            st.caption(
                f"Periodo comparable: {inflation_diagnostic['period']} · "
                f"Observación: {inflation_diagnostic['observed_at']} · "
                "IPC total nacional DANE menos CPI-U no ajustado estacionalmente BLS."
            )
        else:
            st.warning(
                "Diferencial de inflación no disponible: "
                + inflation_diagnostic.get("reason", "fuente no disponible")
            )
        fundamental = score_fundamentals(macro_observations, as_of=date.today(), min_factors=3)
        st.metric("Estado del análisis fundamental", fundamental["status"])
        st.write(f"Factores vigentes: {fundamental['valid_factors']} de {fundamental['required_factors']} requeridos")
        st.info(fundamental["warning"])
        st.caption("La puntuación requiere al menos tres factores vigentes. El riesgo país todavía no está conectado.")
    except (ValueError, KeyError, TypeError) as exc:
        st.error(f"No se pudo construir el resumen macro: {exc}")
    st.markdown("**Pendiente de integración:** una fuente pública/licenciada y metodológicamente consistente de riesgo país. No se sustituirá con valores inventados.")

st.divider()
st.header("Recomendación consultiva USD/COP")
st.caption("El sistema solo analiza. No accede a Littio ni realiza compras o ventas.")
if raw.empty:
    st.warning("ESPERAR: no hay histórico técnico utilizable para emitir una recomendación.")
elif "fundamental" not in locals() or fundamental.get("status") != "OK":
    st.warning("ESPERAR: faltan al menos tres factores fundamentales vigentes para emitir una recomendación direccional.")
    st.write("Espera la actualización de las fuentes macroeconómicas. No se inventa una puntuación fundamental.")
elif buy <= 0 or sell <= 0 or sell > buy:
    st.warning("ESPERAR: introduce cotizaciones válidas de compra y venta de Littio para evaluar el costo real de entrada y salida.")
elif not quote_confirmed or quote_age_minutes > 15:
    st.warning("ESPERAR: confirma que los precios son actuales y que fueron copiados hace 15 minutos o menos.")
else:
    current_technical_score = signal(daily)[1]
    exit_advice = evaluate_exit_decision(
        technical_score=int(current_technical_score),
        fundamental_result=fundamental,
        data_status=quality_report.status,
        quote_confirmed_by_user=True,
        quote_age_hours=float(quote_age_minutes) / 60.0,
        has_usd_position=bool(has_usd_position and position_usd_quantity > 0),
    )
    if exit_advice["decision"] == "VENDER_USD":
        st.warning("VENDER USD — señal de salida para una posición existente.")
        if position_usd_quantity > 0 and position_average_entry > 0 and sell > 0:
            try:
                position_exit = calculate_usd_position_exit(
                    usd_quantity=float(position_usd_quantity),
                    average_entry_price_cop=float(position_average_entry),
                    current_sell_quote_cop=float(sell),
                    sell_fee_pct=float(fee_sell),
                    sell_fixed_cop=float(fixed_sell),
                )
                px1, px2, px3 = st.columns(3)
                px1.metric(
                    "COP netos si vendes ahora",
                    f"${position_exit['net_proceeds_cop']:,.0f}",
                )
                px2.metric(
                    "Pérdida / ganancia neta estimada",
                    f"${position_exit['net_pnl_cop']:,.0f}",
                    f"{position_exit['net_return_pct']:+.2f}%",
                )
                px3.metric(
                    "Precio de equilibrio",
                    f"${position_exit['break_even_sell_price']:,.2f} COP/USD",
                )
                st.caption(
                    "Estimación sobre tu costo promedio declarado y la cotización manual actual. "
                    "Una pérdida al vender no invalida por sí sola la alerta de salida: compara "
                    "el costo de salir ahora con el riesgo de mantener la posición."
                )
            except ValueError as position_error:
                st.error(f"No se pudo estimar el resultado de salida: {position_error}")
        else:
            st.info(
                "Para calcular la pérdida o ganancia neta de tu posición, introduce la cantidad "
                "de USD y el costo promedio de adquisición. La señal direccional no los sustituye."
            )
        for reason in exit_advice["reasons"]:
            st.write(f"- {reason}")
    elif exit_advice["decision"] == "NO_OPERAR":
        st.warning("ESPERAR: los controles de datos o cotización no permiten emitir una recomendación fiable.")
        for reason in exit_advice["reasons"]:
            st.write(f"- {reason}")
    else:
        st.info("ESPERAR: no hay confirmación bajista conjunta para vender los USD que indicas tener.")
        for reason in exit_advice["reasons"]:
            st.write(f"- {reason}")
    st.subheader("¿Es buen momento para comprar dólares?")
    st.warning("ESPERAR — el sistema todavía no dispone de una estimación prospectiva validada de retorno neto y riesgo de caída. No sería responsable recomendar COMPRAR basándose solo en indicadores históricos. El resultado de una compra y venta inmediata mide spread y comisiones; no predice rentabilidad futura.")

st.caption("Prototipo v3 · Solo análisis y simulación. No ejecuta operaciones, no se conecta a Littio y no es asesoría financiera.")
