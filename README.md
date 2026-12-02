# USD/COP Intelligence V3

Panel experimental de análisis USD/COP, consulta de TRM oficial y simulación manual spot. **No ejecuta operaciones ni se conecta a cuentas de Littio.**

## Funcionalidad actual

- **TRM oficial:** adaptador SDMX del Banco de la República. Es una tasa diaria de referencia, no una cotización intradía ni el precio ejecutable de una plataforma.
- **Mercado de referencia:** histórico `COP=X` de Yahoo Finance como fuente secundaria/provisional para indicadores y backtesting; no equivale a precios ejecutables.
- **Calidad y procedencia:** validaciones OHLC, antigüedad, duplicados y metadatos de origen.
- **Técnicos:** EMA 20/50/200, RSI, MACD, ATR, Bollinger, volatilidad, soportes/resistencias y rupturas.
- **Calculadora spot:** el usuario introduce precios de compra/venta y comisiones/cargos observados en su plataforma. Los precios deben reflejar el spread mostrado.
- **Backtesting:** estrategia técnica exploratoria con decisión al cierre y ejecución simulada en la apertura siguiente; compara estrategia, comprar y mantener USD y mantener COP.

## Instalación

```bash
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\activate
pip install -r requirements.txt
streamlit run app.py
```

## Pruebas

```bash
python -m unittest discover -s tests -v
python scripts/check_banrep_live.py
```

El primer comando ejecuta pruebas unitarias. El segundo comprueba conectividad y compatibilidad con SDMX de BanRep y requiere internet.

## Límites metodológicos

1. `COP=X` no es una fuente de precios de ejecución de Littio. Horarios, liquidez, spread y metodología pueden diferir.
2. La TRM es una referencia diaria, no una tasa intradía.
3. El backtest es exploratorio: no incorpora deslizamiento, impuestos, liquidez, latencia ni todas las condiciones reales de ejecución. El pasado no predice rendimientos futuros.
4. Las comisiones son entradas manuales; no se atribuyen tarifas no verificadas a Littio.
5. El módulo fundamental automatizado y un motor de decisión calibrado y validado siguen pendientes. No presentar noticias, tasas ni datos macroeconómicos sin fuentes verificables.

## Próximas fases

1. Robustecer pruebas de backtesting: liquidación, drawdown, faltantes y sesgos temporales.
2. Diseñar un módulo fundamental con fuentes oficiales/primarias, fecha de publicación, frecuencia, rezago y procedencia.
3. Construir escenarios y gestión de riesgo sin prometer predicciones.
4. Integrar fundamentales y técnicos en un panel explicable, con estados de datos insuficientes y sin señal.
5. Documentar despliegue, monitoreo, fallos de proveedor y criterios de aceptación.

## Seguridad de cambios

Desarrollar esta línea en `dev/v3`. No fusionar automáticamente con `main`; revisar diferencias y pruebas antes de abrir o aprobar un PR.
