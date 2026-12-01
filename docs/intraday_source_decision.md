# Decisión de fuente intradía USD/COP (1 de diciembre de 2026)

## Decisión

**No integrar todavía una cotización intradía externa como fuente de señales.** La V3 debe seguir usando la TRM oficial para contexto diario y exigir que el usuario introduzca manualmente los precios reales de compra y venta que muestra Littio para calcular una operación.

Una cotización pública de referencia no equivale al precio ejecutable de Littio. No se debe generar una recomendación operativa a partir de una fuente cuya procedencia, licencia o disponibilidad no estén suficientemente verificadas.

## Evaluación

| Fuente | Qué ofrece | Restricción / riesgo | Decisión para V3 |
|---|---|---|---|
| Banco de la República / Superintendencia Financiera | TRM oficial diaria e histórica | No es una cotización intradía ni un precio ejecutable en Littio | Mantener como referencia oficial diaria |
| Dólar en Colombia API | Endpoint público de spot y serie histórica; acceso anunciado sin llave y con atribución | El propio sitio informa que el proveedor intradía subyacente es una API no documentada, sin garantía de disponibilidad ni licencia comercial | No usar para señales ni para autorizar operaciones |
| SET-ICAP / SET-FX | Fuente del mercado colombiano spot USD/COP en tiempo real; ofrece servicios de transmisión de datos (DAPI) y herramientas de información | La documentación pública consultada no acredita un feed/API gratuito, abierto y sin credenciales para integrar en esta aplicación | No integrar hasta verificar acceso, condiciones y coste |
| PrecioDelDolar API | Tarifas publicadas por entidades de cambio y mejor compra/venta | Requiere cuenta y API key; plan gratuito limitado a 1.000 solicitudes al mes y 10 por minuto; datos referenciales, no oferta vinculante | No adoptar: añade credenciales y dependencia externa; no reemplaza el precio de Littio |
| Littio (entrada manual) | Precio de compra y venta que ve el usuario en su propia cuenta | Requiere introducir la cotización vigente y la comisión real mostrada por Littio | Usar para el cálculo de rentabilidad neta y decisión manual |

## Reglas de implementación

1. No presentar la TRM como precio de compra/venta disponible en Littio.
2. No presentar cotizaciones intradía de terceros como precio ejecutable.
3. No guardar ni inventar una comisión fija de Littio; el usuario debe introducir la comisión que efectivamente le muestra la aplicación.
4. No integrar APIs que requieran pago, tarjeta, periodo de prueba o llave hasta que el usuario cambie expresamente la restricción de coste cero.
5. Antes de aceptar una fuente intradía para análisis, verificar en una respuesta real: proveedor, instrumento, marca temporal, zona horaria, frecuencia, continuidad, licencia y condiciones de uso.
6. Una fuente referencial puede servir en el futuro como comparación visual, claramente identificada y sin producir señales, si se verifica su procedencia y sus condiciones de uso.
7. No afirmar que existe una ventaja estadística ni recomendar comprar/vender hasta completar pruebas históricas sin sesgo de anticipación, con comisiones, spread, deslizamiento y comparación contra no operar.

## Fuentes consultadas

- Dólar en Colombia, documentación de API pública: https://dolarencolombia.co/api-publica
- Dólar en Colombia, transparencia de fuentes: https://dolarencolombia.co/fuentes
- SET-ICAP FX, productos y servicios: https://set-icap.com/set-icap-fx/todos-los-productos-y-servicios-de-set-icap-fx-de-negociacon-registro-y-post-trade-para-el-analisis-de-informacion-sobre-divisas-somos-la-principal-fuente-de-informacion-de-divisas-en-colombia/
- PrecioDelDolar, documentación de API: https://preciodeldolar.com.co/docs/api
- Portal Nacional de Datos Abiertos, conjunto TRM: https://www.datos.gov.co/Econom-a-y-Finanzas/TRM/ceyp-9c7c

## Estado

Esta es una decisión de arquitectura basada en la documentación pública consultada el 1 de diciembre de 2026. No se ha contratado ni activado ningún proveedor, no se ha probado acceso autenticado a SET-ICAP y no se afirma que una API de terceros esté disponible de forma continua.
