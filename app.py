import streamlit as st
import pandas as pd
import numpy as np
import yfinance as yf
import plotly.graph_objects as go
from datetime import datetime

st.set_page_config(page_title="USD/COP Trading Bot", page_icon="💱", layout="wide")

st.title("USD/COP Trading Bot")
st.caption("Analizador técnico semanal y mensual · Versión inicial de investigación, no ejecuta operaciones")

@st.cache_data(ttl=900)
def download_data(ticker, period="5y", interval="1d"):
    df = yf.download(ticker, period=period, interval=interval, auto_adjust=True, progress=False)
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df.columns = [str(c).lower() for c in df.columns]
    return df.dropna(subset=["close"])

def rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/period, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def add_indicators(df):
    x = df.copy()
    c = x["close"]
    x["ema20"] = c.ewm(span=20, adjust=False).mean()
    x["ema50"] = c.ewm(span=50, adjust=False).mean()
    x["ema200"] = c.ewm(span=200, adjust=False).mean()
    x["rsi"] = rsi(c)
    fast = c.ewm(span=12, adjust=False).mean()
    slow = c.ewm(span=26, adjust=False).mean()
    x["macd"] = fast - slow
    x["macd_signal"] = x["macd"].ewm(span=9, adjust=False).mean()
    prev = c.shift(1)
    tr = pd.concat([(x["high"]-x["low"]).abs(),
                    (x["high"]-prev).abs(),
                    (x["low"]-prev).abs()], axis=1).max(axis=1)
    x["atr"] = tr.rolling(14).mean()
    return x.dropna()

def score_signal(x):
    last = x.iloc[-1]
    score = 0
    score += 1 if last["close"] > last["ema20"] else -1
    score += 1 if last["ema20"] > last["ema50"] else -1
    score += 1 if last["ema50"] > last["ema200"] else -1
    score += 1 if last["macd"] > last["macd_signal"] else -1
    if last["rsi"] > 55:
        score += 1
    elif last["rsi"] < 45:
        score -= 1
    if score >= 3:
        label, direction = "Sesgo alcista", "ALCISTA"
    elif score <= -3:
        label, direction = "Sesgo bajista", "BAJISTA"
    else:
        label, direction = "Neutral / esperar", "ESPERAR"
    return label, direction, score, last

def build_chart(df, title):
    fig = go.Figure()
    fig.add_trace(go.Candlestick(
        x=df.index, open=df["open"], high=df["high"], low=df["low"], close=df["close"],
        name="USD/COP"
    ))
    for col, name in [("ema20","EMA 20"),("ema50","EMA 50"),("ema200","EMA 200")]:
        if col in df:
            fig.add_trace(go.Scatter(x=df.index, y=df[col], mode="lines", name=name))
    fig.update_layout(title=title, height=480, xaxis_rangeslider_visible=False,
                      yaxis_title="COP por USD", legend_orientation="h")
    return fig

with st.sidebar:
    st.header("Configuración")
    period = st.selectbox("Histórico", ["2y", "5y", "10y"], index=1)
    st.caption("Datos de mercado obtenidos de Yahoo Finance (ticker COP=X). Puede haber retrasos, vacíos o diferencias frente al precio negociable.")
    if st.button("Actualizar datos"):
        st.cache_data.clear()
        st.rerun()

with st.spinner("Consultando datos de USD/COP..."):
    daily = download_data("COP=X", period=period, interval="1d")

if daily.empty:
    st.error("No fue posible obtener la serie COP=X en este momento. Intenta actualizar más tarde o cambiaremos el proveedor de datos.")
    st.stop()

# Resample to true weekly/monthly candles
weekly = daily.resample("W-FRI").agg({"open":"first","high":"max","low":"min","close":"last","volume":"sum"}).dropna()
monthly = daily.resample("ME").agg({"open":"first","high":"max","low":"min","close":"last","volume":"sum"}).dropna()
daily_i = add_indicators(daily)
weekly_i = add_indicators(weekly)
monthly_i = add_indicators(monthly)

last_price = float(daily_i["close"].iloc[-1])
last_date = daily_i.index[-1].strftime("%d/%m/%Y")
c1, c2, c3 = st.columns(3)
c1.metric("Último cierre disponible", f"${last_price:,.2f} COP")
c2.metric("Fecha del dato", last_date)
c3.metric("Frecuencia de actualización", "15 min de caché")

st.info("El precio mostrado es el último cierre disponible de la fuente, no necesariamente una cotización en tiempo real ni el precio al que tu plataforma ejecutará una operación.")

tab1, tab2, tab3, tab4 = st.tabs(["Resumen", "Estrategia semanal", "Estrategia mensual", "Contexto fundamental"])

with tab1:
    st.subheader("Lectura general")
    w_label, w_dir, w_score, w_last = score_signal(daily_i)
    m_label, m_dir, m_score, m_last = score_signal(weekly_i)
    a, b = st.columns(2)
    with a:
        st.markdown("**Horizonte semanal (señal basada en velas diarias)**")
        st.metric("Sesgo", w_label, f"Puntuación {w_score:+d}/5")
        st.write(f"RSI: **{w_last['rsi']:.1f}** · ATR(14): **{w_last['atr']:.2f} COP**")
    with b:
        st.markdown("**Horizonte mensual (señal basada en velas semanales)**")
        st.metric("Sesgo", m_label, f"Puntuación {m_score:+d}/5")
        st.write(f"RSI: **{m_last['rsi']:.1f}** · ATR(14): **{m_last['atr']:.2f} COP**")
    st.plotly_chart(build_chart(daily_i.tail(260), "USD/COP · Diario · Últimos 12 meses aprox."), use_container_width=True)
    st.caption("Las etiquetas son sesgos técnicos mecánicos, no probabilidades de éxito ni recomendaciones de inversión.")

with tab2:
    st.subheader("Estrategia semanal")
    st.write("Señal calculada con datos diarios. Horizonte orientativo: 5 a 10 días hábiles.")
    label, direction, score, last = score_signal(daily_i)
    st.metric("Lectura actual", label, f"Puntuación {score:+d}/5")
    entry = float(last["close"])
    atr = float(last["atr"])
    if direction == "ALCISTA":
        stop, target = entry - 1.5*atr, entry + 2.5*atr
    elif direction == "BAJISTA":
        stop, target = entry + 1.5*atr, entry - 2.5*atr
    else:
        stop = target = np.nan
    d1, d2, d3 = st.columns(3)
    d1.metric("Referencia de análisis", f"{entry:,.2f}")
    d2.metric("Stop técnico ilustrativo", f"{stop:,.2f}" if np.isfinite(stop) else "No definido")
    d3.metric("Objetivo ilustrativo", f"{target:,.2f}" if np.isfinite(target) else "No definido")
    st.plotly_chart(build_chart(daily_i.tail(180), "USD/COP · Diario"), use_container_width=True)
    st.warning("Los niveles se calculan con ATR como demostración. No son órdenes recomendadas. Deben validarse con soportes/resistencias, spread, costos y tamaño de posición.")

with tab3:
    st.subheader("Estrategia mensual")
    st.write("Señal calculada con velas semanales. Horizonte orientativo: 1 a 3 meses.")
    label, direction, score, last = score_signal(weekly_i)
    st.metric("Lectura actual", label, f"Puntuación {score:+d}/5")
    entry = float(last["close"])
    atr = float(last["atr"])
    if direction == "ALCISTA":
        stop, target = entry - 2*atr, entry + 3*atr
    elif direction == "BAJISTA":
        stop, target = entry + 2*atr, entry - 3*atr
    else:
        stop = target = np.nan
    d1, d2, d3 = st.columns(3)
    d1.metric("Referencia de análisis", f"{entry:,.2f}")
    d2.metric("Stop técnico ilustrativo", f"{stop:,.2f}" if np.isfinite(stop) else "No definido")
    d3.metric("Objetivo ilustrativo", f"{target:,.2f}" if np.isfinite(target) else "No definido")
    st.plotly_chart(build_chart(weekly_i.tail(104), "USD/COP · Semanal"), use_container_width=True)
    st.warning("La señal mensual puede ser más lenta y cambiar después de cierres semanales. Los niveles son ilustrativos, no órdenes.")

with tab4:
    st.subheader("Contexto fundamental")
    st.write("En USD/COP conviene seguir, como mínimo:")
    st.markdown("""
    - **DXY:** fortaleza general del dólar estadounidense.
    - **Petróleo Brent:** relevante para los ingresos externos de Colombia.
    - **Tasas Fed y Banco de la República:** diferenciales de tasas y expectativas.
    - **Inflación, déficit fiscal y riesgo país:** percepción de riesgo sobre Colombia.
    - **Calendario económico y noticias:** decisiones de bancos centrales y eventos políticos.
    """)
    st.caption("Esta versión inicial todavía no incorpora una puntuación fundamental automática ni noticias en vivo. No inventa esos datos. Esa integración será el siguiente módulo, con fuentes verificables.")

st.divider()
st.subheader("Reglas de uso responsable")
st.markdown("""
1. No operar únicamente por una señal de este panel.
2. Confirmar el precio en el intermediario donde realmente comprarías o venderías.
3. Incluir spread, comisiones, impuestos y costos de transferencia.
4. No interpretar la puntuación como una probabilidad estadística.
5. Probar primero en simulación y realizar backtesting sin mirar el futuro.
""")
st.caption(f"Prototipo local · Generado {datetime.now().strftime('%d/%m/%Y %H:%M')} · No ejecuta operaciones.")
