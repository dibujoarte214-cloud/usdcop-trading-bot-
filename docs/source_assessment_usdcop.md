# Evaluación de fuentes USD/COP (1 de diciembre de 2026)

## Decisión operativa

No existe todavía una fuente intradía gratuita que hayamos verificado como suficientemente transparente, estable y licenciada para usarla como fuente principal de señales de compra/venta en este proyecto. Por tanto, no se debe presentar ninguna señal basada en Yahoo Finance COP=X como recomendación operativa.

## Fuentes evaluadas

### 1. Banco de la República — SDMX / TRM
- Tipo: serie oficial diaria de TRM.
- Uso: referencia oficial, histórico y contraste.
- Limitación: no es intradía y no representa el precio ejecutable de Littio.
- Estado: adaptador implementado y consulta real validada en GitHub Actions el 1-dic-2026.

### 2. Superintendencia Financiera — datos.gov.co
- Tipo: conjunto de datos abiertos de TRM, suministrado por la Superintendencia Financiera.
- Frecuencia publicada: diaria.
- Uso posible: fuente redundante para contrastar la TRM de BanRep.
- Limitación: no resuelve la necesidad de una cotización intradía.
- Referencia: https://www.datos.gov.co/Econom-a-y-Finanzas/Tasa-de-Cambio-Representativa-del-Mercado-TRM/32sa-8pi3

### 3. Dólar en Colombia — API pública
- La documentación publica endpoints de TRM y cotización intradía (/v1/spot/latest, /v1/spot/series) y anuncia acceso sin llave con límite de 60 peticiones por minuto.
- La documentación aclara que el spot es referencial y puede diferir del precio de una casa de cambio.
- Su página de fuentes reconoce que el proveedor intradía por defecto es una API pública no documentada, sin garantías de disponibilidad ni licencia comercial.
- Decisión: no integrar todavía como fuente principal ni alimentar señales. Solo considerar como contraste experimental después de validar respuesta, timestamp, proveedor subyacente, licencia y continuidad.
- Referencias: https://dolarencolombia.co/api-publica ; https://dolarencolombia.co/fuentes ; https://dolarencolombia.co/metodologia

### 4. SET-ICAP / SET-FX
- Tipo: mercado colombiano de negociación/registro de divisas; ofrece servicios de información, cotización spot y herramientas de análisis.
- Ventaja: fuente más cercana al mercado local spot que un conversor genérico.
- Limitación: no se ha verificado un feed público gratuito y sin credenciales apto para este proyecto.
- Decisión: no asumir acceso gratuito ni integrar sin confirmar condiciones y costos.
- Referencia: https://set-icap.com/set-icap-fx/todos-los-productos-y-servicios-de-set-icap-fx-de-negociacon-registro-y-post-trade-para-el-analisis-de-informacion-sobre-divisas-somos-la-principal-fuente-de-informacion-de-divisas-en-colombia/

## Regla de seguridad de datos
1. Mantener la TRM oficial separada de cualquier cotización intradía.
2. Mantener las cotizaciones de Littio como entrada manual del usuario; nunca inferirlas desde TRM o un proxy.
3. Toda fuente secundaria debe mostrar proveedor, hora de observación, hora de consulta y estado de calidad.
4. Si no se puede verificar antigüedad, proveedor o licencia, no usarla para señales.
5. No declarar rentabilidad ni ventaja estadística hasta completar backtesting sin sesgo de anticipación, con spread, comisiones y comparación contra no operar.

## Estado
La TRM oficial ya está integrada y validada. El feed intradía primario sigue pendiente; no se ha encontrado aún una alternativa gratuita con garantías suficientes. No se han añadido servicios pagos ni claves API.
