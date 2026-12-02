# USD/COP Intelligence V3

Panel experimental de análisis USD/COP, consulta de TRM oficial y simulación manual spot. **Es exclusivamente consultivo: nunca ejecuta compras ni ventas, nunca envía órdenes y no se conecta a cuentas de Littio.** Las recomendaciones `COMPRAR`, `ESPERAR` y `VENDER` son mensajes informativos para que el usuario decida por su cuenta.

## Funcionalidad actual

- **TRM oficial:** adaptador SDMX del Banco de la República. Es una tasa diaria de referencia, no una cotización intradía ni el precio ejecutable de una plataforma.
- **Comparador de cotizaciones:** permite introducir manualmente los precios vigentes de compra y venta mostrados por Littio y medir prima de compra frente a TRM, descuento de venta frente a TRM y spread relativo al punto medio. No existe conexión automática con Littio; los datos son manuales y deben verificarse en el momento. Integra además la calculadora de ida y vuelta: estima USD recibidos, COP netos, P/L, retorno y precio de equilibrio después de comisiones porcentuales y cargos fijos introducidos por el usuario; el resultado es una simulación condicional, no una predicción ni una señal de compra.
- **Mercado de referencia:** histórico `COP=X` de Yahoo Finance (la aplicación solicita hasta 10 años) como fuente secundaria/provisional para indicadores y backtesting; no equivale a precios ejecutables. La calidad de datos advierte cuando hay menos de 1.000 sesiones, necesarias para estabilizar la EMA 200.
- **Calidad y procedencia:** validaciones OHLC, antigüedad, duplicados y metadatos de origen. La descarga Yahoo normaliza ambos órdenes posibles de columnas MultiIndex, exige OHLC completo y rechaza esquemas ambiguos; el diagnóstico en vivo opcional se ejecuta con `python scripts/check_market_data_live.py` o manualmente desde GitHub Actions → V3 tests → Run workflow; no forma parte del CI obligatorio porque Yahoo es un proveedor externo.
- **Técnicos:** EMA 20/50/200, RSI, MACD, ATR, Bollinger, volatilidad, soportes/resistencias y rupturas.
- **Calculadora spot:** el usuario introduce precios de compra/venta y comisiones/cargos observados en su plataforma. Los precios deben reflejar el spread mostrado.
- **Escenarios históricos tras señales alcistas:** estudio de eventos no solapados a 5, 20 y 60 sesiones. La señal se conoce al cierre, la entrada se simula en la apertura siguiente y la salida al cierre del horizonte. Se excluyen las primeras 1.000 sesiones para estabilizar la EMA 200 (aprox. cinco veces su periodo). Reporta cantidad de eventos, porcentaje positivo, media, mediana, percentiles 10/25/75/90 y extremos después de costos configurables. Desglosa además los resultados por volatilidad realizada de 20 sesiones disponible en la fecha de cada señal (baja < 8%, media 8–<15%, alta ≥ 15% anualizada). Marca muestras inferiores a 30 eventos como insuficientes. Es una descripción retrospectiva, no una predicción ni una probabilidad futura, y no habilita la recomendación de compra.
- **Backtesting:** estrategia técnica exploratoria con decisión al cierre y ejecución simulada en la apertura siguiente; compara estrategia, comprar y mantener USD y mantener COP. Los umbrales de entrada y salida deben estar ordenados (entrada estrictamente mayor que salida), para impedir señales contradictorias. Las curvas incorporan los costos de liquidación final. El backtest reserva las primeras 1.000 sesiones para estabilizar los indicadores EMA/RSI/MACD y no permite operar antes del warm-up. Permite introducir deslizamiento porcentual separado para compra y venta: empeora el precio de compra y reduce el precio de venta en cada ejecución, incluida la liquidación final y el benchmark USD pasivo. Es un supuesto de estrés configurable, no una medición histórica ni una tarifa atribuida a Littio. La sensibilidad amplía la cuadrícula a 27 combinaciones de comisión (0%, 0,5%, 1%), deslizamiento simétrico (0%, 0,1%, 0,25%) y umbrales (±2, ±3, ±4), sin elegir automáticamente un ganador. Incluye un holdout cronológico: el tramo anterior solo inicializa indicadores y las operaciones comienzan en la apertura de la primera sesión reservada para prueba. Incluye validación walk-forward expansiva con cinco ventanas de prueba no solapadas, precedidas por 1.000 sesiones de estabilización de indicadores, parámetros fijos y métricas por ventana; cada fold reinicia el capital y el retorno compuesto se etiqueta como agregación indicativa, no como cuenta continua. Cada ventana informa además la volatilidad realizada anualizada del periodo de prueba para facilitar el análisis por régimen, sin asumir que cinco ventanas basten para inferencia estadística. El panel resume además los resultados por bandas fijas de volatilidad (baja < 8%, media 8–15%, alta ≥ 15%); estos umbrales son referencias descriptivas iniciales, no límites calibrados ni prueba estadística. El panel incorpora una barrera preventiva fail-closed: no autoriza operar sin datos de calidad OK, volatilidad disponible, cotización ejecutable reciente, spread dentro del límite y confirmación manual; no ejecuta órdenes.
- **Motor fundamental base:** puntuación direccional explicable para dólar global, Brent, diferencial de tasas Colombia–EE. UU., prima de riesgo e inflación relativa. Exige fuente y fecha por observación, aplica límites de antigüedad según frecuencia y se abstiene cuando faltan factores.
- **Conectores macro iniciales:** descarga `DTWEXBGS` (índice amplio ponderado del dólar, proxy y NO DXY de ICE) y `DCOILBRENTEU` (Brent spot) desde FRED. Obtiene la TPM diaria de BanRep (`DF_TPM`) y los límites inferior/superior del rango objetivo FOMC (`DFEDTARL`/`DFEDTARU`) desde FRED; calcula el diferencial usando el punto medio del rango Fed y lo compara con hace aproximadamente 30 días.
  Para las series diarias del dólar y Brent, la interfaz marca como desactualizadas las observaciones de más de 7 días y no las considera vigentes para la puntuación fundamental. Los valores antiguos se conservan solo para diagnóstico con su fecha y antigüedad visibles.
- **Diferencial de inflación:** descubre el anexo mensual de índices empalmados del IPC nacional en la página oficial del DANE y obtiene el IPC-U total sin ajuste estacional de la API pública BLS (`CUUR0000SA0`). Calcula inflación interanual para ambos países en los mismos meses y compara el diferencial actual con el del mes anterior. Requiere dos meses comparables consecutivos y datos con antigüedad máxima de 60 días. La interfaz muestra ambas tasas, el diferencial, el periodo y las fuentes.
- **Puertas de recomendación (no de ejecución):** actualmente la recomendación `COMPRAR` permanece bloqueada y el sistema se abstiene (`ESPERAR`) porque aún no existe un pronóstico prospectivo validado fuera de muestra. La recomendación de compra podrá habilitarse cuando exista evidencia reproducible con histórico real, pruebas cronológicas fuera de muestra y costos representativos. La recomendación `VENDER` también permanece bloqueada: una coincidencia de puntuaciones históricas no demuestra una ventaja prospectiva neta. Solo podrá habilitarse con validación cronológica fuera de muestra del resultado de salida frente al riesgo de mantener la posición, incorporando spread, comisiones y cargos representativos. **La ejecución automática o manual desde el bot de compras y ventas está permanentemente fuera del alcance del producto y no se habilitará nunca.**
- **Recomendación consultiva en el panel:** el usuario introduce manualmente las cotizaciones que ve en Littio, confirma que son actuales e indica si ya mantiene USD. Aunque existan señales técnicas/fundamentales bajistas y una posición USD, actualmente muestra `ESPERAR`: la señal de venta no cuenta todavía con validación prospectiva neta fuera de muestra. Sin posición USD, con datos insuficientes o cotización no confirmada/desactualizada, también se abstiene. La recomendación `COMPRAR` permanece bloqueada hasta contar con estimaciones prospectivas validadas de retorno neto y riesgo; podrá desbloquearse únicamente esa recomendación, nunca la ejecución de una compra. El resultado de una ida y vuelta inmediata no se confunde con una predicción. Las cotizaciones manuales son autodeclaradas, no verificadas por una API de Littio.

- **Resultado neto de salida de una posición USD existente:** permite introducir cantidad de dólares y costo promedio histórico por USD, y estima COP netos al vender, P/L neto, retorno y precio de equilibrio con la comisión/cargo actual de venta. El costo promedio se trata como costo total de adquisición para no volver a descontar comisiones pasadas; el precio de venta manual ya incluye el spread. La pérdida/ganancia calculada es contexto económico, no una regla automática que anule la señal direccional.
- **Precio objetivo después de costos:** la calculadora despeja el precio mínimo de venta necesario para alcanzar una rentabilidad neta objetivo, incluyendo comisiones porcentuales y cargos fijos de compra/venta. Es un cálculo algebraico sobre los supuestos ingresados, no una predicción ni una cotización disponible.
- **Prechequeo de cotizaciones manuales:** muestra alertas informativas por antigüedad autodeclarada, spread relativo y volatilidad de referencia. No valida la hora ni la ejecutabilidad del precio, no equivale a una cotización verificada y nunca autoriza operar; la barrera fail-closed permanece separada.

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
3. El backtest es exploratorio: el deslizamiento se modela mediante supuestos porcentuales manuales, no mediante datos históricos de ejecución; tampoco incorpora impuestos, liquidez, latencia ni todas las condiciones reales de ejecución. El holdout fuera de muestra es una sola partición cronológica, no una validación walk-forward ni una prueba de robustez estadística. El pasado no predice rendimientos futuros.
4. Las comisiones son entradas manuales; no se atribuyen tarifas no verificadas a Littio.
5. Los conectores FRED usan el endpoint de exportación CSV del gráfico, no la API oficial de observaciones con clave; es una dependencia pública que puede cambiar. Las series `DTWEXBGS` y `DCOILBRENTEU` son indicadores de contexto, no el DXY de ICE ni precios ejecutables.
6. La tasa colombiana se compara con el punto medio del rango objetivo FOMC, no con la tasa efectiva del mercado monetario. El diferencial se calcula solo si ambas fuentes están vigentes (máximo 7 días) y existe una observación histórica de comparación.
7. El diferencial de inflación compara el IPC total nacional del DANE con el CPI-U de EE. UU. no ajustado estacionalmente. Se alinean los periodos mensuales comunes y se usa el mes inmediatamente anterior como referencia. No se equipara una tasa mensual con una anual. Si el DANE cambia la estructura del Excel o falla una fuente, el factor se excluye.
8. Riesgo país aún no está conectado; el motor se abstiene mientras no haya al menos tres factores vigentes.
9. La recomendación de compra seguirá deshabilitada hasta validar estimaciones prospectivas de retorno neto y riesgo. La recomendación de venta requiere una posición USD declarada, señales bajistas alineadas y cotización manual reciente confirmada por el usuario.

## Próximas fases

1. Conectar fuentes oficiales/primarias para cada factor fundamental y conservar fecha de publicación, frecuencia, rezago y procedencia.
2. Ampliar la validación con análisis por regímenes de volatilidad y costos de ejecución más realistas; mantener intacto un periodo final para confirmación.
3. Construir escenarios y gestión de riesgo sin prometer predicciones.
4. Conectar las puertas de decisión al panel solo cuando existan adaptadores de datos y estimaciones de retorno/riesgo validadas.
5. Documentar despliegue, monitoreo, fallos de proveedor y criterios de aceptación.

## Seguridad de cambios

Desarrollar esta línea en `dev/v3`. No fusionar automáticamente con `main`; revisar diferencias y pruebas antes de abrir o aprobar un PR.
