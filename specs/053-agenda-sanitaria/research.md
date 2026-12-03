# Research: Agenda Sanitaria 2027 (053)

Decisiones de diseño de la capa de agenda. Formato: Decisión · Fundamento · Alternativas descartadas. Sin NEEDS CLARIFICATION pendientes: los puntos abiertos (vacunador 2027, custodia de actas FUNDEBO) están fuera del alcance de esta capa y quedan como decisiones de Sergio, no bloquean el primer tramo (ver spec Assumptions y avance-20261201).

## R1 — La agenda es una capa de enlace, no un registro nuevo

**Decisión.** Modelar una tabla `GanTarea` (cabecera de la tarea prevista) con FKs **opcionales** hacia los registros de ejecución del 052: `IdTrabajo` (`GanTrabajoVeterinario`), `IdAplicacion` (`GanAplicacionSanitaria`), `IdActa` (`GanActaVacunacion`). Al cerrar, la tarea **crea o referencia** el registro del 052 por las funciones ya existentes (`veterinaria.crear_trabajo`, `veterinaria.crear_observado`, `sanidad.registrar_aplicacion`, `veterinaria.importar_acta`) y guarda su id; nunca inserta una copia del trabajo/aplicación/acta.

**Fundamento.** FR-005 y el edge case "doble registro": cerrar una tarea cuyo trabajo/aplicación/acta ya existe debe enlazar, no recrear. El 052 ya tiene toda la lógica de validación, baja de stock, factura, carencia y observados. SC-004: el descuento de stock debe ser una única baja por el mecanismo existente.

**Alternativas descartadas.** Duplicar campos de resultado en `GanTarea` (rompe trazabilidad y SC-001/SC-004); un módulo de agenda independiente con su propia persistencia (persistencia paralela, prohibida por Constitución VII y la guía).

## R2 — Serialización del cierre (bloqueo)

**Decisión.** Las escrituras de la agenda que **solo** cambian la tarea (crear, cambiar estado, reprogramar) usan una operación de bloqueo nueva `"agenda"` agregada a `_OPERACIONES_GANADERIA` (recurso `LaHerencia:ganaderia:agenda`). El **cierre** de una tarea, que además escribe en el 052 (trabajo/aplicación/observado/acta), toma el bloqueo `"sanidad"` ya existente —el mismo que usan `veterinaria` y `sanidad`— para serializar con esas escrituras y con la baja de stock.

**Fundamento.** FR-024 del 052 (regla de oro: leer + decidir + escribir atómico bajo el bloqueo tomado antes de leer). El cierre convive con `registrar_aplicacion`/`crear_trabajo`, que ya corren bajo `"sanidad"`; usar el mismo recurso evita que dos cierres o un cierre y una aplicación manual pisen el mismo stock. Las operaciones puramente de agenda no tocan stock ni el 052, así que un recurso propio evita contención innecesaria con la carga sanitaria.

**Alternativas descartadas.** Reusar `"sanidad"` para todo (contención innecesaria entre planificar y aplicar); no bloquear la agenda (dos cambios de estado concurrentes podrían perder el historial).

## R3 — Ciclo de estados

**Decisión.** Estados: `prevista` → `validada` (por veterinario) → `aprobada` (por Sergio) → `hecha`; más los de excepción `reprogramada` y `pendiente`, y la marca derivada `atrasada` (calculada, no persistida: fecha programada < hoy y estado no es `hecha`). Cada transición se guarda en `GanTareaEvento` (estado anterior, estado nuevo, usuario, fecha, motivo). La reprogramación exige motivo (FR-003) y mueve la fecha programada conservando el historial.

**Fundamento.** FR-002 (ciclo con quién y cuándo), FR-003 (reprogramación con motivo e historial), FR-014 (atrasada se muestra, no se cierra sola), edge "tarea vencida sin ejecutar" y "cambio clínico" (vuelve a `pendiente` de validación del veterinario). `atrasada` derivada evita un job que mantenga estado.

**Alternativas descartadas.** Un campo `Estado` libre sin historial (pierde trazabilidad FR-002); persistir `atrasada` (requiere proceso que recalcule a diario).

## R4 — Recorridos y tipo de tarea

**Decisión.** `TipoRecorrido` ∈ {`trabajo`, `aplicacion`, `campania`}. El tipo decide qué registro del 052 enlaza el cierre y qué campos de fecha aplican:
- `trabajo`: una fecha efectiva; enlaza `GanTrabajoVeterinario` (+ `GanObservado` para los observados). Cubre revisación de toros (P1) y tacto (P2).
- `aplicacion`: enlaza `GanAplicacionSanitaria` con su baja de stock y reglas de vencido/carencia del 052 (P3).
- `campania`: distingue `VentanaOficialDesde/Hasta`, `FechaProgramada` y `FechaEfectiva`; enlaza `GanActaVacunacion` (P3).

El destete (P2) es un `trabajo` con atributos extra de identificación electrónica y constancia SIGSA (ver R5).

**Fundamento.** FR-004 (tres recorridos; campañas distinguen las tres fechas). Un solo `TipoRecorrido` con cierre polimórfico evita tres tablas de tarea casi iguales.

**Alternativas descartadas.** Una tabla por recorrido (duplica cabecera, estados y reprogramación).

## R5 — Destete: identificación electrónica y SIGSA como atributos

**Decisión.** La tarea de destete (P2) es `trabajo` con columnas `IdentificacionElectronica bit`, `ConstanciaSigsa nvarchar`, `IdentificacionAdelantada bit` (+ fecha) para el caso de movimiento previo al destete. No hay integración con SENASA/SIGSA.

**Fundamento.** Assumption de la spec y FR-007: se modela como constancia/atributo de la tarea, no como sistema externo de trazabilidad en este tramo.

**Alternativas descartadas.** Integración SIGSA/SENASA (fuera de alcance, no autorizada).

## R6 — Presupuesto de insumos/servicios sin disparar compras

**Decisión.** `GanTareaNecesidad` (concepto, cantidad estimada, unidad, nota) como información de la tarea. No genera orden de compra, no vincula a Compras, no emite avisos externos. Un aumento de costo se señala en pantalla como "revisar recursos con la dirección" (vuelve a Sergio), sin automatizar nada.

**Fundamento.** FR-012 y SC-005 (ninguna necesidad dispara compra ni aviso externo); edge "gasto nuevo".

**Alternativas descartadas.** Vincular la necesidad a una orden de compra o a un flujo de aprobación automático (prohibido por la spec).

## R7 — Alcance propia vs terceros

**Decisión.** `Alcance` ∈ {`propia`, `terceros`} en la cabecera. El piloto crea solo `propia`. Una tarea `terceros` no permite enlazar una baja de stock propio al cerrar (el 052 ya distingue dueño propio/tercero en la aplicación) y muestra la nota "a cargo del dueño"; no genera costo propio.

**Fundamento.** FR-011 y edge "hacienda de terceros". Reutiliza la distinción dueño propio/tercero que ya existe en `GanAplicacionDetalle`.

**Alternativas descartadas.** Ignorar el alcance (mezcla hacienda propia y de terceros, prohibido).
