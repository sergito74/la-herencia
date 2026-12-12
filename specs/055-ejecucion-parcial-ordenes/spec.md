# 055 — Ejecución parcial de órdenes, superficie sembrada según factura y varias facturas por orden

Pedido de Sergio (11/12/2026), caso orden 168 (siembra de Lanzillotta, contacto 637, campaña 2026/2027: soja
primera, maíz, maíz diferido y sorgo): se sembró la soja, después el maíz, y el sorgo queda pendiente. La factura
00001-00000085 (siembra de soja, 88 ha) no se podía vincular a la orden.

## Causa de que no se pudiera vincular

1. Compras solo ofrecía órdenes en estado "Ejecutada"; la 168 estaba "Planificada".
2. Regla del 06/11: una orden que ya tenía otra factura dejaba de ofrecerse. Con siembras por cultivo facturadas
   aparte, eso impedía vincular la segunda factura.

## Decisiones (Sergio, 11/12/2026)

- **Ejecución parcial por cultivo** (no por lote): cada cultivo/campaña de la orden tiene su fecha de ejecución.
  Con algunos ejecutados la orden sigue "Planificada" y se muestra como "Ejecución parcial"; con todos pasa a
  "Ejecutada" con la última fecha. "Deshacer" vuelve un cultivo a pendiente. "Marcar ejecutada" completa los
  pendientes con esa fecha.
- **Superficie según factura: solo se registra y se muestra.** Por cultivo, a partir de los renglones de rubro
  Siembra de las facturas vinculadas a la orden, con las reglas de la superficie real del Resultado (12/11): sin
  resiembras, diferencias de cambio, ajustes financieros ni NC/ND; la misma superficie repetida para un lote en una
  factura cuenta una vez; con varias facturas para el mismo cultivo se toma la mayor. No cambia el reparto de
  insumos entre lotes.
- **Vínculo:** se puede vincular una factura a órdenes ejecutadas o con ejecución parcial. Una orden admite varias
  facturas y una factura varias órdenes. Las órdenes que ya tienen otra factura se ofrecen igual (al final, con la
  aclaración "con otra factura"). Reemplaza la regla del 06/11.
- El reparto de la factura entre lotes no cambia: el motor ya manda cada renglón a los lotes de la orden con ese
  cultivo/campaña (regla del 13/11), así que la factura de soja va solo a los lotes de soja de la 168.
- Una orden con ejecución parcial ya no se puede editar (como una con factura o devoluciones).

## Implementación

- Tabla `dbo.OrdenesTrabajoEjecucionCultivo` (PK orden × cultivo × campaña; FechaEjecucion, SuperficieFacturada,
  Usuario, FechaRegistro). Script `backend/scripts/crear_tabla_ordenes_ejecucion_cultivo.py`, aplicado en WC el
  11/12/2026 (tabla nueva, sin datos previos; se revierte con DROP TABLE).
- `backend/src/features/ordenes/ejecucion_cultivo.py`: ejecución por cultivo, estado parcial, superficie facturada.
- `PUT /api/ordenes/{id}/ejecucion-cultivos` `{cultivos: [{idCultivo, idCampania, fechaEjecucion|null}]}`.
- `GET /api/ordenes/{id}` agrega `ejecucionParcial` y `ejecucionPorCultivo`; el listado agrega `ejecucionParcial`.
- `documentos_contratista`: candidatas y validación aceptan ejecución parcial; sin la exclusión por otra factura;
  al fijar vínculos se recalcula la superficie facturada de las órdenes afectadas. Campo `parcial` en candidatas.
- Frontend: panel "Ejecución por cultivo" en el detalle de la orden (si tiene más de un cultivo o superficie
  facturada), insignia "Ejecución parcial" en detalle y listado, aclaraciones en el panel de órdenes de Compras.

## Verificación

- 43 pruebas de órdenes/048/motor pasan (incluye prueba nueva de la superficie por factura). `tsc` sin errores.
- Lectura de la orden 168 en WC: 4 cultivos, ninguno ejecutado todavía; la factura de soja 00001-00000085 existe.
- Pendiente: recorrido en pantalla después de reiniciar el sistema (el lanzador no pudo cerrar los servidores
  abiertos el 11/12).

## Pendiente / fuera de alcance

- La superficie facturada se recalcula al cambiar vínculos desde Compras; si después se corrigen los renglones de
  una factura ya vinculada, hay que volver a guardar el vínculo para actualizarla.
- No se marca automáticamente un cultivo como ejecutado al vincular su factura (no se pidió).
