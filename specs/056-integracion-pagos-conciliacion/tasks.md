# Tasks: Integración de pagos, conciliación bancaria, tarjetas y cuentas corrientes (056)

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/integracion-pagos-api.md](contracts/integracion-pagos-api.md), [quickstart.md](quickstart.md)

**Tests**: incluidos. La constitución (V) y el quickstart los exigen. Los tests usan mocks y no escriben en `WC`; los de SQL usan localdb.

**Reglas que valen para todas las tareas**: importes en `Decimal` redondeados a 2 decimales; nunca `float`. Nada se cuadra sin documento. Saldos antes = después. Las pantallas no muestran ids ni códigos. Formato de números es-AR con los helpers existentes (nunca `toLocaleString` ni `type=number`).

## Phase 1: Setup

- [X] T001 Decidir con Sergio qué pasa con las 10 órdenes de pago que hoy figuran "Emitida": cuáles ya están pagadas y con qué movimiento. Registrar la decisión en `specs/056-integracion-pagos-conciliacion/transicion-ordenes.md`
- [X] T002 Crear el módulo vacío `backend/src/features/integracion_pagos/` (`__init__.py`, `schemas.py`, `repository.py`, `router.py`) y registrar el router con prefijo `/api/integracion-pagos` en `backend/src/main.py`
- [X] T003 [P] Escribir `backend/scripts/listar_duplicados_aplicaciones_056.py`, solo lectura. Debe listar las aplicaciones vigentes (`Anulada = 0`) repetidas por (OrigenMovimiento, IdMovimientoOrigen, TipoDocumento, IdDocumentoAplicado) y confirmar que `Anulada` es bit NOT NULL. Ejecutarlo y guardar el informe en `specs/056-integracion-pagos-conciliacion/duplicados-vigentes.md`; si hay duplicados, mostrárselos a Sergio antes de T005
- [X] T004 [P] Inventariar quiénes escriben `AplicacionesPago` (`aplicaciones_pago`, `cajas_efectivo/service.py`, `cuentas_socios/repository.py`, `conciliacion_historico/repository.py`, `vinculos/lotes.py`, pastaje, ganadería) y decidir para cada uno si pasa por el orquestador o queda excluido a propósito. Completar R8 en `specs/056-integracion-pagos-conciliacion/research.md`

## Phase 2: Foundational (bloquea todas las historias)

- [X] T005 Escribir el DDL en `backend/scripts/crear_tablas_integracion_pagos.py`: idempotente (`IF NOT EXISTS`), con `backup_verificado` de `backend/src/features/vinculos/backup.py` antes de cualquier cambio (el DDL no se simula). Debe crear:
  - las tablas `IntegracionPropagaciones` (Estado CHECK `Aplicada`/`Revertida`/`Pendiente`/`Propuesta`, `Revisado bit`), `IntegracionPropagacionesEfectos` (Accion CHECK `crear`/`anular`/`reactivar`/`cambiar-estado`, `ValorAnterior nvarchar(max)`, Importe `decimal(18,2)`, TC `decimal(18,6)`, ImportePesos `decimal(18,2)`, FK a la propagación) y `OrdenesPago_MediosMovimientos` (N:M, Importe `decimal(18,2)`);
  - las columnas `OrdenesPago_Medios.NumeroValor varchar(30) NULL` (indexada) y `AplicacionesPago.IdPropagacion int NULL`;
  - el índice único filtrado `IntegracionPropagaciones (Evento, MedioOrigen, IdMovimientoOrigen) WHERE Estado = 'Aplicada'`;
  - los índices `(Estado, Fecha)`, `(IdOrdenPago)` y `OrdenesPago_MediosMovimientos (OrigenMovimiento, IdMovimiento)`.
- [X] T006 [P] Test localdb de las restricciones únicas y los CHECK en `backend/tests/localdb/test_integracion_pagos_ddl_localdb.py`
- [X] T007 Agregar en `backend/src/db/connection.py` `integracion_pagos_transaction()` (reusa `_applock_transaction`: bloqueos `conciliacion-documental` + `integracion-pagos` en orden fijo; lecturas y escrituras en la misma conexión y transacción; se suma si ya hay una abierta); test en `backend/tests/test_connection_transaccion_cursor.py`
- [X] T008 Cuentas cerradas: se usa `dbo.RevisionFichas` (036, `Estado` cerrada/cerrada-con-excepcion + `Corte`); período cerrado = fecha del documento o movimiento ≤ `Corte`. Sin tabla propia (la `CuentasCerradas` creada vacía se borró) ni carga
- [X] T009 [P] Tests de reglas en `backend/tests/test_integracion_pagos_reglas.py`:
  - orden de prioridad: orden > resumen del proveedor (propone) > vencidas por `dbo.[Vencimiento Compras]`;
  - una propuesta solo con coincidencia única y al centavo;
  - pago agrupado solo con suma exacta única;
  - exclusiones de FR-018 y propuestas de FR-019.
- [X] T010 Implementar `backend/src/features/integracion_pagos/reglas.py` para que pasen los tests de T009: devuelve la decisión (`aplicar`, `proponer` o `pendiente` con motivo legible) sin escribir
- [X] T011 Implementar `backend/src/features/integracion_pagos/propagacion.py`. Debe cubrir:
  - `al_evento(tx, evento, **datos)`: calcula efectos con `reglas.py`, los aplica en la transacción de T007, los registra en `IntegracionPropagacionesEfectos` con `ValorAnterior` y marca `AplicacionesPago.IdPropagacion`;
  - idempotencia: el mismo evento no duplica;
  - un movimiento ya aplicado queda `Pendiente` con el motivo "ya aplicado";
  - un modo `simular=True` que no escribe.
- [X] T012 Implementar el deshacer en `propagacion.py`: `vista_previa(id)` y `deshacer(id, confirmar_cuenta_cerrada=False)`. Responde `409` si el estado actual de algún efecto no coincide con su `ValorAnterior` o si otra propagación o un lote lo tocó, y `423` si toca `CuentasCerradas` sin confirmación. Tests en `backend/tests/test_integracion_pagos_deshacer.py`
- [X] T013 [P] Textos de negocio para `eventoTexto` y `efectoTexto` (por ejemplo "Orden de Bayá pagada el 05/12 – $X") en `backend/src/features/integracion_pagos/textos.py`, con test de que no salen ids ni códigos

**Checkpoint**: base lista. Las historias pueden empezar.

## Phase 3: User Story 1 — Conciliar el banco cierra el pago en todos lados (P1) 🎯 MVP

**Prueba independiente**: con una orden "Emitida" y su débito en el extracto, conciliar el renglón y verificar que la orden queda "Pagada" y la cuenta corriente aplicada, sin otra acción.

- [X] T014 [P] [US1] Tests del evento `conciliar-renglon` en `backend/tests/test_integracion_pagos_us1.py`:
  - orden única → pagada y facturas aplicadas;
  - sin orden → vencidas primero;
  - dos órdenes iguales → pendiente;
  - proveedor con resumen propio → propuesta;
  - US$ → ND/NC propuesta, no creada.
- [X] T015 [US1] Identificar la orden desde el renglón en `backend/src/features/integracion_pagos/eventos.py`, en este orden: comprobante de `PagosEmitidosComprobantes` vinculado → número de valor → contacto + importe exacto con una sola orden impaga
- [X] T016 [US1] Hacer que `backend/src/features/conciliacion_tesoreria/repository.py` y `backend/src/features/tesoreria/auto_conciliacion.py` llamen a `al_evento('conciliar-renglon' / 'desconciliar-renglon')` dentro de su transacción, en lugar de escribir por su cuenta en órdenes o cuentas corrientes
- [X] T017 [US1] En `backend/src/features/ordenes_pago/repository.py`: al acreditarse un medio, insertarlo en `OrdenesPago_MediosMovimientos` y pasar la orden a `Pagada` cuando estén todos los medios acreditados. Anular la orden dispara `anular-orden`, que revierte por propagación y no toca nada de `backend/src/features/ordenes/` (órdenes de trabajo)
- [X] T018 [US1] ND/NC por diferencia de cambio confirmada: copia la imputación (cultivo, campaña, rubro) de la factura que ajusta. Debe cambiar el costo en pesos y no el costo en US$ (FR-020). Test en `backend/tests/test_integracion_pagos_nd_tc.py`
- [X] T019 [P] [US1] Componente común `frontend/src/components/integracion/AvisoImpacto.tsx` ("Pagado automáticamente desde el extracto Galicia del 05/12 · ver · deshacer"), que usa `GET /propagaciones?documento=&tipo=`, y servicio `frontend/src/services/integracionPagosApi.ts` con TanStack Query — RETIRADO 11/12: Sergio pidió no mostrar avisos de procesos internos; el resultado se ve en el dato y lo pendiente va a la lista de revisión (US4)
- [X] T020 [US1] Mostrar `AvisoImpacto` en la orden de pago (`frontend/src/app/finanzas/ordenes-pago/`) y en la cuenta corriente (`frontend/src/app/finanzas/cuentas-corrientes/`) — RETIRADO 11/12: Sergio pidió no mostrar avisos de procesos internos; el resultado se ve en el dato y lo pendiente va a la lista de revisión (US4)

## Phase 4: User Story 2 — Pagar el resumen cierra la deuda de la tarjeta (P1)

**Prueba independiente**: conciliar el débito del pago de un resumen y verificar el resumen pagado y la deuda de la tarjeta en cero, sin tocar las facturas de los comercios.

- [X] T021 [P] [US2] Antes de crear aplicaciones `tarjetas`, verificar con consultas de solo lectura qué lee hoy `vw_MovimientosCuenta_Base` de tarjetas, para no contar dos veces. Documentar el resultado en `research.md` R5
- [X] T022 [P] [US2] Tests en `backend/tests/test_integracion_pagos_us2.py`:
  - pago total → resumen pagado;
  - parcial o mínimo (caso AgroNación) → saldo pendiente y facturas de comercios intactas;
  - la línea vinculada cancela la factura del comercio conservando su fecha;
  - línea veterinaria sin factura → sin aplicación y sin alarma.
- [X] T023 [US2] Evento `pagar-resumen` en `eventos.py`: escribe `Tarjetas_Resumenes_Pagos` y cancela solo la deuda con la tarjeta. El vínculo línea→factura (`Tarjetas_Resumenes_Lineas_Compras`) crea o anula su aplicación `tarjetas` por propagación. Conectarlo en `backend/src/features/tarjetas_resumenes/` y `backend/src/features/tarjetas_cuenta/` — RESUELTO 11/12 sin evento nuevo: el vínculo banco↔resumen ya existía (19/11) y las aplicaciones `tarjetas` contarían dos veces (R5); se corrigió el deshacer del pago
- [X] T024 [US2] Mostrar `AvisoImpacto` en el resumen de tarjeta (`frontend/src/app/finanzas/tarjetas/`) — RETIRADO 11/12 (sin avisos de procesos internos)

## Phase 5: User Story 3 — eCheqs y pagos en camino (P2)

**Prueba independiente**: orden con eCheq → figura en pagos en camino; al importar el extracto con el débito, se concilia solo.

- [X] T025 [P] [US3] Tests en `backend/tests/test_integracion_pagos_us3.py`:
  - eCheq con número → se concilia solo;
  - eCheq sin número en el extracto → pendiente;
  - más de 15 días sin acreditar → demorado;
  - retención sin certificado → propuesta.
- [X] T026 [US3] Guardar `NumeroValor` al emitir la orden y agregar el evento `echeq-acreditado` en `eventos.py`, enganchado a la importación de extractos en `backend/src/features/tesoreria/` — 11/12: el número no se tipea, sale del comprobante del banco (PagosEmitidosComprobantes) al cruzarse con el débito; enganche en la conciliación automática que corre tras cada carga de extracto
- [X] T027 [US3] `GET /pagos-en-camino` en `backend/src/features/integracion_pagos/router.py`, como única fuente para la deuda a vencer y los valores propios. Reemplazar la lectura actual de Facturas a pagar por esta fuente — 11/12 PARCIAL: `GET /ordenes-pago/en-camino` ya era la fuente (carpeta + extracto); se agregaron los demorados. Valores propios unificado (cheques_entregados.py: una rutina lee la carpeta y actualiza cheques y pagos en camino; pantalla nueva con historial pre-2021). Deuda a vencer hecha 11/12: dentro de Facturas a pagar (plazos que filtran + vista Por mes con acumulado, incluye pagos en camino); la pestaña de Tesorería se sacó por redundante
- [X] T028 [US3] Mostrar pagos en camino y demorados dentro de Facturas a pagar (`frontend/src/app/finanzas/`, pantalla existente)

## Phase 6: User Story 4 — Lista de pagos aplicados automáticamente (P2)

**Prueba independiente**: importar un extracto con movimientos que propagan y otros que no; la lista muestra los dos grupos con su motivo, y deshacer revierte todo como una unidad.

- [X] T029 [P] [US4] Tests de contrato de `GET /propagaciones` (`{items, total, porEstado}`, orden pendientes → propuestas → aplicadas sin revisar), `vista-previa`, `revisado`, `confirmar`, `deshacer` (`409`/`423`) y `reintentar` en `backend/tests/test_integracion_pagos_api.py`
- [X] T030 [US4] Implementar esos endpoints en `backend/src/features/integracion_pagos/router.py`
- [X] T031 [US4] Pantalla "Pagos aplicados automáticamente" en `frontend/src/app/finanzas/tesoreria/pagos-automaticos/page.tsx`. Incluye: — REEMPLAZADO 11/12 (Sergio): sin pantalla propia; los casos para decidir se muestran en el renglón del extracto de Tesorería (CasoParaDecidir) y deshacer = desconciliar
  - pestañas Pendientes / Propuestas / Aplicados / Revertidos;
  - una fila por movimiento con estado en texto, ícono y color;
  - detalle de efectos en `SideDrawer`;
  - confirmar las propuestas;
  - deshacer con vista previa y toast;
  - filtro "sin revisar" y atajos de período.
  Usar `DataTable`, `FilterBar`, `RangoFechas`, `StatusBadge` y `CeldaNumerica` de `frontend/src/components/ui/`, US$ con su equivalente en pesos y entrada en el menú de Finanzas
- [ ] T032 [P] [US4] e2e `frontend/tests/integracion-pagos.e2e.cjs` con el ciclo completo (conciliar → ver en la lista → deshacer → saldos iguales). También en celular (390 px), verificando que no se muestren ids y que el formato de números sea es-AR

## Phase 7: User Story 5 — Control de coherencia (P3)

**Prueba independiente**: un proveedor cerrado figura coherente; un pago aplicado sin movimiento figura como diferencia.

- [ ] T033 [P] [US5] Tests en `backend/tests/test_integracion_pagos_coherencia.py`: consignatarios, pastaje y Complemento B como compensación (no son diferencia), y exclusiones del inventario T004
- [ ] T034 [US5] Implementar `backend/src/features/integracion_pagos/coherencia.py` y los endpoints `GET /coherencia?buscar=&desde&hasta` y `GET /coherencia/{tipo}/{id}`
- [ ] T035 [US5] Pantalla `frontend/src/app/finanzas/tesoreria/coherencia/page.tsx`: búsqueda por nombre y una tarjeta por cuenta ("Coherente" o "N diferencias"), con documento, fecha e importe — 11/12: medido en WC antes de construir: 0 diferencias entre órdenes, medios, banco, tarjetas y cheques; el único hueco (transferencias de órdenes debitadas sin conciliar) se resolvió extendiendo el cruce automático. Sin pantalla nueva (regla sin avisos internos): pendiente de confirmar con Sergio

## Phase 8: Puesta en marcha y reproceso histórico

- [X] T036 Corrida de un mes completo en modo solo-mostrar (`simular=True`) con `backend/scripts/simular_mes_056.py`, incluida la medición de tiempo (menos de 30 s por extracto). Informe en `specs/056-integracion-pagos-conciliacion/simulacion-mes.md`. **Revisarlo con Sergio antes de activar la escritura.** — 11/12: corrida oct–dic hecha, 4 errores corregidos; decidido por reglas (ver simulacion-mes.md, Decisión)
- [X] T037 Generador del histórico `backend/src/features/integracion_pagos/historico.py`, que reusa `vinculos/lotes.py`:
  - solo agrega vínculos faltantes (orden↔movimiento, comprobante↔orden, medio↔renglón);
  - no modifica las imputaciones vigentes ni reactiva las anuladas;
  - excluye `CuentasCerradas` y las cuentas de proveedores con resumen propio;
  - backup por tanda de cuentas y una transacción por cuenta.
- [X] T038 Control del histórico en `backend/tests/test_integracion_pagos_historico.py` y en el informe por cuenta. Por cuenta y por factura, el saldo en $ y en US$ debe ser igual antes y después (`refrescar=True`), y el costo por cultivo y campaña tiene que dar igual; si algo cambia, se revierte esa cuenta y se rotula "a verificar"
- [X] T039 Ejecutar el histórico por tandas, de las cuentas fáciles a las complejas (método 036), con el informe revisable en `conciliacion-historico`. Avance en `specs/056-integracion-pagos-conciliacion/avance-historico.md` — 11/12: una sola tanda alcanzó (17 débitos, 10 cuentas); ver avance-historico.md

## Phase 9: Polish

- [X] T040 [P] Casos borde del quickstart (Sancor pide cuenta, canje de granos pendiente, débito de socio excluido, pago agrupado) en `backend/tests/test_integracion_pagos_bordes.py`
- [X] T041 Validación completa con `quickstart.md` contra el sistema reiniciado, y registro del resultado en `specs/056-integracion-pagos-conciliacion/validation.md`
- [X] T042 Revisión final por los agentes especialistas (`.github/agents/`) antes de dar por terminada la funcionalidad — hecha 11/12: agentes Python y forense; hallazgos corregidos (ver validation.md)

## Dependencias

- Setup (T001–T004) → Foundational (T005–T013) → historias.
- US1 y US2 pueden ir en paralelo después de la base. US3 depende de US1 (órdenes y medios). US4 usa los eventos de US1 y US2. US5 puede ir en paralelo a US3 y US4.
- Fase 8 después de US1–US4. T036 (solo-mostrar) tiene que estar aprobado por Sergio antes de activar la escritura automática y antes de T039.

## Paralelo

- Base: T006, T009 y T013 juntos; T003 y T004 juntos.
- US1: T014 y T019 juntos. US2: T021 y T022 juntos. US4: T029 y T032 en paralelo a T030 y T031.

## Estrategia

MVP = base + US1 (el banco cierra el pago en orden y cuenta corriente), validado con una orden real y en modo solo-mostrar. Después US2, US4 (para poder revisar y deshacer), US3, US5 y por último el histórico.
