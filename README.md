# USD/COP Radar

Aplicación web de análisis de referencia USD/COP y simulador de compra/venta. Solo ofrece información y cálculos: **no ejecuta operaciones ni se conecta a cuentas de terceros**.

## Datos y limitaciones
- Histórico diario USD/COP: Frankfurter API (tipos de referencia, no cotización intradía ni precio ejecutable).
- Señal técnica heurística: EMA20/50/200, RSI(14) y MACD.
- Simulador: introduce manualmente los precios de compra/venta que muestra Littio y los cargos aplicables.
- No incluye todavía análisis fundamental automático, noticias verificadas ni backtesting validado. No interpreta la señal como probabilidad de acierto.

## Publicación
El workflow `.github/workflows/deploy-pages.yml` publica `index.html` en GitHub Pages cuando hay cambios en `main`. Si Pages no está habilitado en el repositorio, actívalo en **Settings → Pages → Build and deployment → Source: GitHub Actions** y vuelve a ejecutar el workflow.

Fuente de tasas: https://frankfurter.dev/
