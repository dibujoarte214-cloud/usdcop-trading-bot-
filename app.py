import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
import plotly.graph_objects as go
from datetime import date, timedelta

from data.banrep import BanrepDataError, fetch_trm_history
from data.quality import validate_market_data
from data.provenance import build_market_data_metadata

st.set_page_config(page_title="USD/COP Intelligence", page_icon="💱", layout="wide")
st.title("USD/COP Intelligence")
st.caption("Analista de mercado + calculadora de compra/venta al contado en Littio. No ejecuta operaciones.")

@st.cache_data(ttl=900)
def get_data():
    d = yf.download("COP=X", period="5y", interval="1d", auto_adjust=True, progress=False)
    if d.empty: return pd.DataFrame()
    if isinstance(d.columns, pd.MultiIndex): d.columns = d.columns.get_level_values(0)
    d.columns = [str(c).lower() for c in d.columns]
    return d

@st.cache_data(ttl=3600)
def get_official_trm():
    end = date.today()
    start = end - timedelta(days=365 * 5)
    return fetch_trm_history(start, end)

def indicators(d):
    x=d.copy(); c=x["close"]
    x["ema20"]=c.ewm(span=20).mean(); x["ema50"]=c.ewm(span=50).mean(); x["ema200"]=c.ewm(span=200).mean()
    delta=c.diff(); gain=delta.clip(lower=0).ewm(alpha=1/14).mean(); loss=(-delta.clip(upper=0)).ewm(alpha=1/14).mean()
    rs=gain/loss.replace(0,np.nan)
    x["rsi"]=100-100/(1+rs)
    x["rsi"]=x["rsi"].where(loss != 0, np.where(gain != 0, 100.0, 50.0))
    x["macd"]=c.ewm(span=12).mean()-c.ewm(span=26).mean()
    x["macd_signal"]=x["macd"].ewm(span=9).mean()
    return x.dropna()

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
raw=get_data()
source_metadata = build_market_data_metadata(raw)
quality_report = validate_market_data(raw, min_rows=250)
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

tabs=st.tabs(["Resumen","Semanal","Mensual","TRM oficial BanRep","Calculadora Littio","Fundamentales"])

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
        for col in ["ema20","ema50","ema200"]: fig.add_trace(go.Scatter(x=daily.tail(260).index,y=daily.tail(260)[col],name=col.upper()))
        st.plotly_chart(fig,use_container_width=True)
        st.warning("ANÁLISIS EXPLORATORIO: este sesgo se calcula con Yahoo Finance COP=X, una fuente secundaria/provisional. No debe usarse por sí solo para comprar o vender. Contrasta siempre con la TRM oficial y, sobre todo, con las cotizaciones reales de compra y venta de Littio.")
        st.caption("Puntuación heurística; no representa una probabilidad estadística de acierto ni demuestra una ventaja después de costos.")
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
        st.success("Consulta de la serie oficial completada.")
    except (BanrepDataError, ValueError, OSError) as exc:
        st.error(f"No fue posible cargar la TRM oficial en este momento: {exc}")
        st.info("La consulta puede reintentarse con el botón «Actualizar datos». La serie de Yahoo se mantiene separada.")

with tabs[4]:
    from data.calculator import calculate_spot_round_trip

    st.subheader("Compra y venta al contado en Littio")
    st.write("Introduce los precios y cargos que ves en Littio. La aplicación no accede a tu cuenta ni presupone sus comisiones.")
    st.caption("El precio de compra y el de venta ya incorporan el spread que te muestra Littio; no lo restes por segunda vez.")
    a, b = st.columns(2)
    with a:
        cop = st.number_input("Pesos que invertirías (COP)", min_value=0.0, value=100000.0, step=10000.0)
        buy = st.number_input("Precio al que Littio te vende USD (COP/USD)", min_value=0.0, value=0.0, step=1.0)
        fee_buy = st.number_input("Comisión porcentual de compra (%)", min_value=0.0, max_value=99.99, value=0.0, step=0.1)
        fixed_buy = st.number_input("Cargo fijo de compra (COP)", min_value=0.0, value=0.0, step=100.0)
    with b:
        sell = st.number_input("Precio al que Littio te compra USD (COP/USD)", min_value=0.0, value=0.0, step=1.0)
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
    st.info("Supuesto del simulador: el cargo fijo de compra se descuenta de los COP antes de convertir; la comisión porcentual de compra reduce los USD recibidos; la comisión porcentual y el cargo fijo de venta se descuentan de los COP al salir. Ajusta estos campos según el detalle real de Littio.")
    st.warning("Estimación manual, no una orden ni una garantía de ejecución. Si Littio aplica un cargo de otra forma, usa el monto neto que realmente recibirías para contrastar el cálculo.")
with tabs[5]:
    st.subheader("Variables fundamentales que añadiremos")
    st.markdown("- DXY y fortaleza global del dólar\n- Petróleo Brent\n- Tasas de la Fed y Banco de la República\n- Inflación, déficit fiscal y riesgo país\n- Calendario económico y noticias verificadas")
    st.info("La puntuación fundamental automática y el backtesting están pendientes. Esta versión no inventa noticias ni datos.")
st.caption("Prototipo v2 · Solo análisis y simulación. No ejecuta operaciones, no se conecta a Littio y no es asesoría financiera.")
