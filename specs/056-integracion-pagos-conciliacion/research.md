# Research: 056 Integración de pagos

Relevamiento sobre `WC` el 11/12/2026.

## R1. ¿Hace falta una entidad "Pago" nueva?

- **Decision**: No. El pago es el movimiento de origen (`Medio` + `IdMovimiento`) y sus aplicaciones en `AplicacionesPago`. La orden de pago, el resumen de tarjeta y la conciliación pasan a apuntar a ese movimiento.
- **Rationale** (corregido 11/12 en T001): el crédito del pago en la cuenta corriente lo da la **conciliación** del renglón con el proveedor (`ConciliacionesTesoreria`, que lee `vw_MovimientosCuenta_Base`), y las retenciones; `AplicacionesPago` es la **imputación** de ese pago a facturas (no mueve el saldo). Crear otra tabla duplicaría la verdad, que es justo el problema. La propagación agrega imputación y estado de orden; el saldo lo sigue dando la conciliación.
- **Alternatives**: tabla `Pagos` central con FK desde todos los módulos — exige migrar ≈9.300 aplicaciones vigentes y cambiar la vista de saldos (alto riesgo para "no romper saldos").

## R2. Cómo se propaga sin acoplar los módulos

- **Decision**: orquestador síncrono (`integracion_pagos.propagacion`) llamado por cada módulo después de su escritura, en la misma transacción (`execute_write_transaction`). Sin cola ni triggers SQL.
- **Rationale**: `execute_write_transaction` actual no permite leer dentro de la transacción: se agrega una transacción con cursor y bloqueo (`UPDLOCK, HOLDLOCK`) sobre las candidatas; todo pasa en un solo servidor; la transacción garantiza que no quede un módulo actualizado y otro no; es revisable en Python (constitución VII).
- **Alternatives**: triggers de SQL Server (invisibles, difíciles de testear y revertir); cola asíncrona (complejidad sin necesidad).

## R3. Identificar la orden desde el renglón del banco

- **Decision**: en este orden: (1) comprobante de `PagosEmitidosComprobantes` ya vinculado al renglón (`IdMovimiento`) y a la orden; (2) número de eCheq / referencia; (3) contacto + importe exacto con una sola orden impaga. Si hay más de una candidata, queda pendiente (spec US1-3).
- **Rationale**: los comprobantes de la carpeta Cuentas a pagar ya se vinculan solos con el extracto (memoria `project_facturas_a_pagar_en_camino`).

## R4. Reglas de aplicación a facturas

- **Decision**: facturas de la orden → resumen del proveedor (Bayá Casal, Cargill, Lartirigoyen, FEDEA…) → vencidas más viejas por `dbo.[Vencimiento Compras]` (nunca `Compras.[Fecha Vto]`). US$ al TC del comprobante con ND/NC de diferencia. Retenciones de la orden se aplican como origen `retenciones`.
- **Rationale**: reglas acordadas (memorias `feedback_resumen_proveedor_manda`, `feedback_pago_vencidas_primero`, `feedback_regla_usd_tc_comprobante`, `feedback_vencimientos_compras`). FIFO-032 en cascada fue el problema masivo (auditoría 28/10): la regla de vencidas se aplica solo al pago nuevo, nunca recalcula aplicaciones anteriores.

## R5. Tarjetas: un solo vínculo línea → factura

- **Decision** (ajustada): la factura del comercio se cancela por su línea; el pago del resumen solo cancela la deuda con la tarjeta; se conserva la fecha de las aplicaciones existentes. Antes de crear aplicaciones `tarjetas` se verifica qué lee hoy `vw_MovimientosCuenta_Base` para no contar dos veces (alarma de la revisión forense, a verificar). `Tarjetas_Resumenes_Lineas_Compras` queda como el vínculo de conciliación del resumen; el pago a la factura del comercio es la aplicación con origen `tarjetas` que la propagación crea/borra a partir de ese vínculo. El control de coherencia verifica que coincidan.
- **Rationale**: hoy son dos registros escritos por caminos distintos; unificar la escritura evita diferencias sin migrar tablas.

**Verificación T021 (11/12/2026, solo lectura)**: `vw_MovimientosCuenta_Base` ya cancela la factura del comercio con el
vínculo línea→factura (`Tarjetas_Resumenes_Lineas_Compras`, origen "Tarjetas"), y la deuda con la tarjeta con el
débito del banco (el movimiento lleva el contacto de la tarjeta; los pagos con movimiento no se cuentan dos veces).
Por eso **no se crean aplicaciones `tarjetas`**: contarían dos veces. El pago del resumen ya se vincula desde el banco o
desde el resumen (19/11). Coherencia en WC: 0 débitos a tarjetas sin pago en su resumen y 0 pagos con movimiento que no
esté a la tarjeta (345 pagos con movimiento). Hueco encontrado y corregido: borrar el pago desde el resumen dejaba el
movimiento del banco con el contacto de la tarjeta (la cuenta seguía contando el pago con el resumen impago); ahora
lo libera si no tiene conciliaciones propias ni otro pago.

## R6. Reproceso histórico (P2-B)

- **Decision** (ajustada 11/12): solo agrega vínculos faltantes; no modifica imputaciones vigentes ni reactiva las ≈20.000 anuladas; excluye cuentas cerradas y de proveedores con resumen propio; control por cuenta, por factura y por costo de cultivo/campaña. Generador de lotes que reusa `vinculos/lotes.py` (crear, revisar, aplicar con `backup_verificado`, revertir). Un lote por cuenta, orden de fáciles a complejas (método 036). Criterio de aceptación por cuenta: saldo $ y US$ antes = después al centavo; si no, la cuenta queda excluida y listada.
- **Rationale**: infraestructura ya probada en 031/032, con backup y reversión.
- **Alternatives**: script único sobre toda la base — no reversible por cuenta.

## R7. Deshacer en cascada (P3-A) y cuentas cerradas

- **Decision**: cada propagación guarda sus efectos; deshacer un movimiento revierte su propagación entera en una transacción. Si algún efecto cae en una cuenta cerrada (036) o en un registro modificado después (estado actual ≠ guardado), no se revierte: se muestra la vista previa y se pide confirmación (`423`/`409`) (memoria `feedback_reasignar_sin_reabrir`).

## R8. Quiénes escriben `AplicacionesPago` y `ConciliacionesTesoreria` (T004, relevado 11/12)

Escritores en la aplicación (`backend/src/features/`); los ~30 scripts `backend/scripts/*_036.py` son correcciones puntuales ya ejecutadas, no corren en el sistema y quedan fuera.

| Escritor | Qué escribe | Decisión 056 |
| --- | --- | --- |
| `conciliacion_tesoreria/repository.py` | `ConciliacionesTesoreria` (renglón → proveedor: da el crédito en la cuenta corriente) | **Pasa por el orquestador**: conciliar/desconciliar disparan el evento (US1, US2) |
| `aplicaciones_pago/repository.py` | imputación manual pago → factura | Escritor legítimo; la imputación manual no propaga (es la decisión del usuario), pero la propagación la respeta: un pago ya imputado queda "ya aplicado" |
| `cajas_efectivo/service.py` | pagos en efectivo | Fuera de la etapa 1; el control de coherencia lo rotula "efectivo, sin banco" (no es diferencia) |
| `cuentas_socios/repository.py` | cuenta de socios | Excluido (FR-018, socios) |
| `conciliacion_historico/repository.py`, `vinculos/lotes.py` | lotes históricos 031/032 | Herramientas de lote; el histórico de 056 reusa `lotes.py`. Sus aplicaciones se reconocen por `Origen`/`MotivoAnulacion` y no se revierten desde una propagación (409) |

`tesoreria/auto_conciliacion.py` no escribe ninguna de las dos tablas directamente.

## R9. Diferencia de cambio y costo por cultivo

- **Decision**: la ND/NC por diferencia de cambio (propuesta, confirmada por Sergio) copia la imputación de la factura que ajusta: modifica el costo en pesos y no el costo en US$ (indicación de Sergio 11/12).

## Hallazgo 11/12/2026 — ND/NC de TC sin factura relacionada

237 comprobantes marcados "Ajusta Tipo Cambio"; 139 sin factura relacionada (2013–2026: Cargill 2024 6 notas por $17,7 M,
Lartirigoyen, Bayá Casal, FEDEA, Nidera, Nación Seguros, Allianz…). Sin la relación no copian el reparto por cultivo: su
diferencia en pesos no llega al costo del cultivo (en US$ ya suman 0, correcto). No se relacionan solas: espera decisión
de Sergio. Las nuevas que confirme 056 pasan por `integracion_pagos/nd_tc.confirmar` (marca + relación).

## Aplicado 11/12/2026 — ND/NC de TC históricas (grupo A)

- 98 notas relacionadas con sus facturas (179 relaciones; backup WC_antes_056_nd_tc_relaciones_20261211_182630_732591).
- Reparto aplicado sin tocar comprobantes: ImputacionPropuestas Origen 'NotaTC' Aprobada, 1.156 renglones (backup
  WC_antes_056_reparto_nd_tc_20261211_183137_991863). El costo heredado excluye esos renglones y suma
  `costos.costos_notas_tc` (pesos; US$ 0). Control: total conservado ($1.959.633,46 → $1.959.633,50, redondeo);
  cultivos +$44.476,52 (salen de stock/general); US$ sin cambio en los 75 pares cultivo/campaña.
- Scripts: evidencia_nd_tc_056, simular_costo_nd_tc_056, aplicar_reparto_nd_tc_056 (idempotente: saltea lo ya aplicado).
