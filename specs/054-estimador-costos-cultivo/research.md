# Research — 054 Estimador de costos de implantación

Base: cálculo manual de Soja primera 2026/27 del 10/12/2026 ([auditoria/costo-implantacion-soja1-2026-27-20261210.md](../../auditoria/costo-implantacion-soja1-2026-27-20261210.md)).

## R1. Fuente del bloque A
- **Decision**: usar `resultado_cultivo.costos.lineas_clasificadas(idCultivo, idCampania)`, filtrar implantación con `formularios_access._es_implantacion` y sumar `montoDolares` por rubro.
- **Rationale**: es el cálculo único de la pantalla Costo por cultivo/campaña (FR-002). Ya incluye el reparto FIFO de insumos por orden (origen `OrdenTrabajo`) y los renglones de factura (origen `Alcance050`).
- **Alternatives**: recalcular desde Det_Compras. Descartado: duplicaría reglas y daría otro número.
- **Fecha de corte**: las líneas no traen fecha. Se agrega la fecha desde la orden (`Ordenes_Trabajo.FechaEjecucion`) o la factura (`Compras.Fecha`) para filtrar si la fecha de corte es anterior a hoy.

## R2. Detección del bloque B (hecho sin valuar)
- **Decision**: una orden ejecutada (`Estado='Ejecutada'`, `FechaEjecucion` ≤ corte) con distribución en el cultivo y campaña, sin líneas de labor del rubro de la labor en A y sin vínculo en `Ordenes_Trabajo_Contratista_Factura`, queda en B por la superficie del cultivo (`Ordenes_Trabajo_Distrib.Superficie`, máximo por insumo, no suma).
- **Siembra parcial**: una orden de siembra "Planificada" con factura de siembra del cultivo ya imputada (A) se considera hecha para ese cultivo. Si no hay factura, no está hecha.
- **Caso de referencia**: las órdenes 167 y 169 (04/12) dan 33,8 + 54,83 = 88,63 ha.
- **Gotcha**: hay que sumar la superficie una vez por orden, no por renglón de insumo (la consulta inicial daba 169 ha por sumar los insumos).

## R3. Tarifa de labor
- **Decision**: última factura del contratista de la orden (`IdContratistaContacto`) con un renglón de rubro equivalente a la labor (Fumigación/Pulverización, Siembra, Disqueado…). Precio unitario por ha en la moneda del comprobante. Si no hay, la última de cualquier contratista para ese rubro, marcada "otra tarifa".
- **Caso de referencia**: Pérez 0002-00000740 a $13.000/ha (09/12/2026).

## R4. Momento del ciclo (pasadas típicas)
- **Decision**: clasificar cada orden de una campaña de referencia por su fecha respecto de la fecha de siembra del cultivo (orden de labor Siembra; si falta, la factura de siembra):
  - `presiembra`: antes de la siembra;
  - `siembra`;
  - `post_emergente`: de 0 a 30 días después de la siembra;
  - `proteccion`: más de 30 días después, con fungicida o insecticida;
  - `refertilizacion`: después de la siembra, con fertilizante nitrogenado (maíz, trigo);
  - `otra_post`: el resto.
- El costo de cada momento por campaña es la suma de líneas A de esas órdenes (insumos) dividida por la superficie sembrada de esa campaña. La labor se reemplaza por la tarifa vigente pasada a dólares.
- Una pasada va a C si en la campaña actual no existe ninguna orden ejecutada del mismo momento.
- **Caso de referencia**: protección de soja = (28,9 + 20,7 + 36,2) / 3 + 8,02 = 36,6 US$/ha. Los productos de 25/26 salieron de la orden 148, los de 23/24 de la 121 y los de 22/23 de la 108.
- **Mapeo orden heredada → Ordenes_Trabajo**: por `Observaciones` = "Migrado de Orden heredada #N". Desde 2025/26 se usan directamente las Ordenes_Trabajo.
- **Rationale**: Sergio pidió estimar lo pendiente en base a las campañas pasadas, pasada por pasada.
- **Alternatives**: promedio global del costo total de implantación menos lo hecho. Descartado: mezcla rubros y no deja ajustar.

## R5. Campañas de referencia
- **Decision**: las 3 últimas campañas del cultivo, anteriores a la actual, con superficie sembrada mayor que 0 (`campanias_de_cultivo` + `superficies`). El usuario las cambia. Se excluyen las no sembradas, como Trigo 25/26.

## R6. Seguimiento agrícola
- **Decision**: facturas de Fideicomiso La Esperanza (rubro "Seguimiento cultivos") del ciclo septiembre–agosto que contiene la campaña. Cuotas pendientes = 12 − facturadas. Valor = última cuota imputada al cultivo, en US$.
- **Caso de referencia**: 4 facturadas (US$ 602 en total), 8 × 168,05 = US$ 1.344.
- **Ciclo**: para campañas "AAAA/AAAA+1", de septiembre del año AAAA a agosto de AAAA+1. Para campañas de un año ("2026"), de septiembre del año anterior a agosto.

## R7. Tipo de cambio
- **Decision**: lo facturado usa `montoDolares` (TC del comprobante). B y la labor de C se pasan con `flujo_caja.cotizacion.cargar_serie` / `cotizacion_del_dia` a la fecha de corte, o la última anterior. Se muestra la fecha usada (07/12/2026 → $1.621 en el caso de referencia).

## R8. Informe y exportación (actualizado 10/12, decisión de Sergio: PDF generado en el servidor)
- **Decision**:
  - **Informe:** una página Next.js `/informes/estimador-costos` que se abre en una pestaña nueva (`target="_blank"`), sin el menú de la aplicación, con estilos de página A4 (`@page`).
  - **PDF:** se genera en el servidor con **reportlab**, que ya se usa en `features/ordenes/retiro_pdf.py`, así que no es una dependencia nueva. Endpoint `GET /informe.pdf`.
  - **Excel:** openpyxl, con las hojas Resumen, Avance, Costos y Pendiente.
  - Los tres formatos salen del mismo objeto `Informe` del backend, para garantizar SC-007.
- **Rationale**: un PDF descargable con un botón, como pidió Sergio, sin depender del diálogo de impresión.
- **Alternatives**: WeasyPrint, que también está instalada y funciona en Windows (probada el 10/12), y renderizaría el mismo HTML. Descartada por ahora: no está en uso en el proyecto y suma dependencias nativas (GTK). Queda como opción si el diseño de reportlab no alcanza.
- **Pendiente técnico**: `reportlab` y `openpyxl` se usan pero `reportlab` no está en `backend/requirements.txt`. Hay que agregarlo.

## R10. Plantilla teórica (agente agrícola)
- **Decision**: el agente `agricultural-production-specialist` redacta [plantillas-teoricas.md](plantillas-teoricas.md), que Sergio revisa. Lo aprobado se codifica como un archivo JSON versionado por cultivo, `backend/src/features/estimador_costos/plantillas/<cultivo>.json`, con versión, fecha y "aprobada por". Una plantilla nueva es un cambio revisable en Git.
- **Rationale**: es la forma más simple y trazable (principio VII). No hace falta pantalla de edición, porque se cambian una vez por campaña.
- **Alternatives**: tablas en WC con ABM. Descartado por ahora: suma DDL y una pantalla para algo que se edita una vez por año.

## R11. Contraste avance vs. plantilla
- **Decision**: cada orden ejecutada del cultivo y campaña (hasta la fecha de corte) se asigna a la etapa cuyo momento del ciclo y familias de insumos coinciden (R4), dentro de su ventana. La siembra se toma de la orden de Siembra ejecutada o, si la orden está cumplida parcialmente, de la factura de siembra imputada al cultivo.
  - **Estado:** Cumplida si las hectáreas cubiertas alcanzan al 95% o más de la superficie del cultivo; Parcial entre 0 y 95%; Pendiente si no hay evidencia y la etapa es obligatoria; Condicional si no hay evidencia y la etapa es condicional; No aplica si la ventana terminó y la etapa era condicional.
  - Las órdenes sin etapa quedan como "Fuera de plantilla".
- **Seguimiento**: Parcial con "n de 12 cuotas".

## R9. Suma asegurable (agente 11)
- **Decision**: el total de implantación excluye el seguro agrícola contratado (rubro Seguros Agrícolas), la cosecha, el flete, la comercialización y el arrendamiento. El rubro Seguros Agrícolas se muestra aparte, informativo, si existe.

## R12. Cultivo antecesor por lote (respuestas de Sergio del 10/12)
- **Decision**: el antecesor de un lote es el cultivo que tuvo en la campaña anterior, según `PlanAgricola` (IdLote, IdCultivo, IdCampaña). Si fue girasol, la etapa de rolo triturador pasa a "esperada" en esos lotes y se estima con su superficie.
- **Doble cultivo**: los lotes que comparten trigo y soja segunda en el mismo ciclo reparten la cuota de seguimiento 50/50.
- **Fuera del estimador**: Pastura (cultivo 7).
- **Ojo con los datos**: `Ordenes_Trabajo_Distrib.IdCampania` no siempre coincide con los ids de `Campañas` (detectado por el agente agrícola). Antes de implementar hay que verificar el mapeo, y ante una duda ubicar la campaña por la fecha de la orden.
