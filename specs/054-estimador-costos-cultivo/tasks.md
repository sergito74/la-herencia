# Tasks: Estimador de costos de implantación por cultivo (054)

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/api-estimador.md](contracts/api-estimador.md), [quickstart.md](quickstart.md), [plantillas-teoricas.md](plantillas-teoricas.md) (aprobadas 2026.1)

**Tests**: los pide el plan (pytest con datos simulados y lectura del caso de referencia contra WC). Ningún test escribe en WC.

**Caso de referencia**: Soja primera (IdCultivo 3), 2026/2027 (IdCampania 32), corte 10/12/2026 → US$ 32.489 ± 1%, 369,2 US$/ha. Ver [auditoria/costo-implantacion-soja1-2026-27-20261210.md](../../auditoria/costo-implantacion-soja1-2026-27-20261210.md).

Mapeo de historias: US0 = avance contra la plantilla; US1 = foto A+B+C; US2 = pendiente por campañas; US3 = ajustar y guardar; US4 = informe en pestaña con PDF y Excel; US5 = resumen de la campaña.

## Phase 1: Setup

- [X] T001 Crear el paquete `backend/src/features/estimador_costos/` con `__init__.py` y un `router.py` vacío (prefijo `/api/estimador-costos`, tag "Estimador de costos"), y registrarlo en `backend/src/main.py` junto a `resultado_cultivo_router`.
- [X] T002 [P] Agregar `reportlab` a `backend/requirements.txt`: ya se usa en `backend/src/features/ordenes/retiro_pdf.py` y no está declarado (research R8).
- [X] T003 [P] Crear `frontend/src/services/estimadorCostosApi.ts` con tipos TS que reflejen el contrato (`Foto`, `Renglon`, `AvanceEtapa`, `Informe`, `FotoGuardada`) y funciones fetch para cada endpoint de [contracts/api-estimador.md](contracts/api-estimador.md).

## Phase 2: Foundational (bloquea todas las historias)

- [X] T004 Codificar las plantillas aprobadas de [plantillas-teoricas.md](plantillas-teoricas.md) como JSON en `backend/src/features/estimador_costos/plantillas/`:
  - Un archivo por cultivo: `soja_primera.json`, `soja_segunda.json`, `maiz.json`, `maiz_diferido.json`, `girasol.json`, `trigo.json`, `sorgo.json`.
  - Campos: `{idCultivo, cultivo, version:"2026.1", aprobada:"2026-12-10", aprobadaPor:"Sergio", asegurable, etapas:[{codigo, orden, nombre, momento, ventana, labor, familias[], tipo, disparador, evidencia}]}`.
  - `asegurable` es `false` para el sorgo (spec, Assumptions).
  - El momento pertenece a: presiembra | siembra | post_emergente | proteccion | refertilizacion | seguimiento | otra_post.
  - La ventana va en días respecto de la siembra (`desdeDiasSiembra`/`hastaDiasSiembra`) o en meses (`desdeMes`/`hastaMes`).
  - Incluir las respuestas de Sergio: SJ1-04 rolo condicionado al antecesor girasol; SJ2 sin arrancador; MZD-04 hasta el 15/01; GI-06 condicional; TR-01 condicional; seguimiento 50/50 en doble cultivo.
  - La Pastura (cultivo 7) queda excluida.
- [X] T005 Implementar la carga y validación de plantillas en `backend/src/features/estimador_costos/plantillas.py`:
  - `cargar(idCultivo) -> Plantilla`: códigos únicos, momento válido y ventana coherente; si el cultivo no tiene plantilla, error 404.
  - `cultivos_con_plantilla()`.
- [X] T006 [P] Implementar la cotización en `backend/src/features/estimador_costos/cotizacion.py`: `bna(fecha) -> {valor, fecha}` usando `src.features.flujo_caja.cotizacion.cargar_serie`/`cotizacion_del_dia`. Si no hay cotización del día, usar la última anterior y devolver su fecha (research R7).
- [X] T007 [P] Implementar las tarifas en `backend/src/features/estimador_costos/tarifas.py` (research R3):
  - `tarifa(idContratista, rubroLabor, hasta)`: última factura del contratista con un renglón de ese rubro (Compras + Det_Compras + Rubros), devuelve `{precioHa, moneda, comprobante:"<Razón social> <Nro Documento>", fecha, otraTarifa:bool}`.
  - Si el contratista no tiene, usar la de cualquier contratista para ese rubro, con `otraTarifa=True`. Si no hay ninguna, devolver `None`.
- [X] T008 Implementar la siembra y el antecesor en `backend/src/features/estimador_costos/siembra.py`:
  - `fecha_siembra(idCultivo, idCampania)`: la orden de labor Siembra ejecutada; si no hay, la factura de rubro Siembra imputada al cultivo y campaña (orden cumplida parcialmente); si no hay, `None` con `fuente`.
  - `antecesor_por_lote(idCultivo, idCampania)`: cultivo de la campaña anterior por lote, según `PlanAgricola` (research R12).
- [X] T009 Verificar con un SELECT el mapeo de `Ordenes_Trabajo_Distrib.IdCampania` contra `Campañas` (research R12, aviso del agente agrícola). Documentar el resultado en `specs/054-estimador-costos-cultivo/research.md` y, si hay desvíos, implementar `campania_de_orden()` en `siembra.py`, que ubica la campaña por la fecha de la orden.
- [X] T010 [P] Tests foundational con datos simulados (monkeypatch de `fetch_all`) en `backend/tests/test_estimador_costos_base.py`: validación de plantillas (código duplicado y momento inválido fallan), tarifa con fallback y sin tarifa, cotización sin dato del día y siembra desde la factura cuando la orden está Planificada.

## Phase 3: User Story 0 — Avance contra la plantilla (P1)

**Goal**: cada etapa de la plantilla con su estado (cumplida, parcial, pendiente, condicional o no aplica) y su evidencia.
**Independent test**: `GET /avance?idCultivo=3&idCampania=32&fechaCorte=2026-12-10` da presiembra cumplida (órdenes 150/153/162), siembra cumplida (factura Santos 00001-00000085), post-emergente cumplido (167), protección condicional y seguimiento parcial 4/12.

- [X] T011 [US0] Implementar el contraste en `backend/src/features/estimador_costos/avance.py` (research R11):
  - Leer las órdenes ejecutadas hasta el corte del cultivo y campaña: `Ordenes_Trabajo`, `Ordenes_Trabajo_Insumos`, `Ordenes_Trabajo_Distrib`, `vw_ProductosBase.TipoProducto` para las familias y `[Tipo Labores]`.
  - La superficie por orden es el máximo por insumo, no la suma (gotcha R2).
  - Clasificar cada orden por momento según los días respecto de `fecha_siembra`. El fungicida en una orden de Siembra es curasemilla.
  - Asignar cada orden a una sola etapa por cultivo, la de ventana más cercana.
  - Estados: cumplida con 95% o más de la superficie del cultivo; parcial por debajo; pendiente si es obligatoria sin evidencia; condicional si es condicional, sin evidencia y con la ventana abierta; no_aplica si es condicional y la ventana cerró.
  - La etapa de rolo (SJ1-04 y equivalentes) pasa a esperada solo en los lotes con antecesor girasol (`antecesor_por_lote`).
  - Las órdenes sin etapa van a `fueraDePlantilla`.
- [X] T012 [US0] Implementar el seguimiento en `backend/src/features/estimador_costos/seguimiento.py` (research R6):
  - Ciclo septiembre–agosto según la campaña ("AAAA/AAAA+1" → sep AAAA a ago AAAA+1; "AAAA" → sep AAAA-1 a ago AAAA).
  - Facturas de Fideicomiso La Esperanza del rubro "Seguimiento cultivos" imputadas al cultivo: `{facturadas, total:12, ultimaCuotaUsd, pendientesUsd}`.
  - En doble cultivo, la cuota de esas hectáreas se reparte 50% Trigo / 50% Soja segunda.
- [X] T013 [US0] Agregar `GET /avance` en `backend/src/features/estimador_costos/router.py` según el contrato: 404 si el cultivo no tiene plantilla, 422 si la fecha de corte es futura.
- [X] T014 [P] [US0] Tests en `backend/tests/test_estimador_costos_avance.py`:
  - Simulados: cumplida, parcial, condicional dentro y fuera de ventana, curasemilla, orden que cumple una sola etapa, fuera de plantilla y rolo con o sin antecesor girasol.
  - Lectura WC (marcada `@pytest.mark.wc`): el caso de referencia de SC-006.

## Phase 4: User Story 1 — Foto A + B + C (P1) 🎯 MVP con US0 y US2

**Goal**: costo total en US$ y US$/ha a una fecha de corte, con el origen de cada renglón.
**Independent test**: `GET /foto?idCultivo=3&idCampania=32&fechaCorte=2026-12-10` → A ≈ 27.211, B ≈ 711, C ≈ 4.567; total 32.489 ± 1%.

- [X] T015 [US1] Implementar el bloque A en `backend/src/features/estimador_costos/foto.py` (research R1):
  - `resultado_cultivo.costos.lineas_clasificadas` filtrado con `formularios_access._es_implantacion`, agrupado por rubro en `montoDolares`.
  - Excluir el rubro Seguros Agrícolas del total y mostrarlo aparte como informativo (R9).
  - Filtrar por fecha de corte con la fecha de la orden (`Ordenes_Trabajo.FechaEjecucion`) o de la factura (`Compras.Fecha`).
  - Origen: "Factura <proveedor> <nro>" u "Orden <n> del <fecha>".
- [X] T016 [US1] Implementar el bloque B en `foto.py`:
  - Etapas cumplidas o parciales de `avance` cuya orden no tiene línea de labor en A ni vínculo en `Ordenes_Trabajo_Contratista_Factura`.
  - Importe: superficie del cultivo × `tarifa()` en pesos ÷ `bna(corte)`.
  - Origen: "Orden 167 del 04/12/2026 · tarifa Pérez, Claudio 0002-00000740 $13.000/ha".
  - Sin tarifa: renglón "sin valuar", importe `null` y aviso (edge case). Nunca cero en silencio.
  - Insumo aplicado sin precio (FR-003): sin factura vinculada a la capa, se valúa al último precio en US$ del mismo producto (Det_Compras, al TC del comprobante), marcado "precio de referencia: <proveedor> <nro> <fecha>". Si el producto nunca tuvo precio, queda "sin valuar".
- [X] T017 [US1] Implementar la superficie en `foto.py` (FR-010): `superficies(idCultivo, idCampania)["sembrada"]`; si es 0, la planificada (`PlanAgricola`), con `baseSuperficie` y aviso.
- [X] T018 [US1] Agregar `GET /foto` en `router.py` con `idCultivo`, `idCampania`, `fechaCorte` (por defecto hoy), `referencias` e `incluirCondicionales`. Respuesta según el contrato, incluido el bloque `avance` y los `avisos`.
- [X] T019 [P] [US1] Tests en `backend/tests/test_estimador_costos_foto.py`:
  - Simulados: B con tarifa, B sin tarifa (queda sin valuar), insumo sin precio a último precio y sin precio nunca, superficie planificada, fecha de corte pasada y exclusión de Seguros Agrícolas.
  - Lectura WC (`@pytest.mark.wc`): SC-001 = 32.489 ± 1%.

## Phase 5: User Story 2 — Pendiente estimado por campañas (P1)

**Goal**: valuar en US$/ha cada etapa pendiente, parcial o condicional con las campañas de referencia.
**Independent test**: en el caso de referencia, la protección de soja da (28,9 + 20,7 + 36,2) / 3 + 8,02 = 36,6 US$/ha y no se propone post-emergente.

- [X] T020 [US2] Implementar en `backend/src/features/estimador_costos/pasadas.py` (research R4/R5):
  - `campanias_referencia(idCultivo, idCampania)`: las 3 últimas anteriores con superficie sembrada mayor que 0.
  - `costo_etapa(idCultivo, campania, etapa)`: con la misma clasificación de `avance`, suma `montoDolares` de los insumos de las órdenes de esa etapa ÷ superficie sembrada de esa campaña. Sin la labor histórica.
  - Mapeo de orden heredada a OT por `Observaciones` "Migrado de Orden heredada #N".
- [X] T021 [US2] Implementar el bloque C en `foto.py`:
  - Por etapa pendiente o parcial: promedio de productos de las referencias + labor a `tarifa()` vigente ÷ `bna`, × hectáreas faltantes. Incluir `detalleReferencia`.
  - Las etapas condicionales **suman por defecto** (`incluirCondicionales=true`, FR-019 opción a). Se marcan como condicionales y, si el usuario las excluye, pasan a una sección aparte sin sumar.
  - Etapa sin antecedentes: renglón "sin referencia", sin importe y editable.
  - Seguimiento: `pendientesUsd` de T012.
- [X] T022 [P] [US2] Tests en `backend/tests/test_estimador_costos_pasadas.py` con datos simulados: promedio de 3 campañas, exclusión de una campaña no sembrada (Trigo 25/26), etapa sin referencia, etapa ya cumplida no propuesta, condicional incluida por defecto y excluida con `incluirCondicionales=false`.

## Phase 6: User Story 4 — Informe en pestaña + PDF y Excel (P1)

**Goal**: informe profesional en una pestaña propia, con descarga de PDF (servidor) y Excel, todo desde el mismo objeto `Informe`.
**Independent test**: los totales y los estados son iguales en la pestaña, el PDF y el Excel (SC-007).

- [X] T023 [US4] Implementar `backend/src/features/estimador_costos/informe.py`: `armar_informe(foto) -> Informe` con:
  - `encabezado`: "Establecimiento La Herencia" (Sergio, 10/12), cultivo, campaña, superficie con su base, fecha de corte, cotización con su fecha, versión de plantilla y si es asegurable.
  - `resumen`: total, US$/ha, A/B/C y si incluye condicionales.
  - `avance`, `costos` (por bloque y rubro), `pendiente` (con referencias) y `notas` (avisos, supuestos y fuentes).
  - Sin identificadores internos (FR-015).
- [X] T024 [P] [US4] Implementar el PDF en `backend/src/features/estimador_costos/informe_pdf.py` con reportlab, siguiendo el estilo de `ordenes/retiro_pdf.py`:
  - A4 vertical; encabezado con título y datos, y pie con fecha de emisión y "Página n de m".
  - Secciones del `Informe` en tablas con colores del sistema (verde 1F3D2B) y estados con color (cumplida verde, parcial ámbar, pendiente rojo, condicional gris).
  - Números en formato es-AR (miles '.', decimales ',', prefijo "us$").
- [X] T025 [P] [US4] Implementar el Excel en `backend/src/features/estimador_costos/exportacion.py` con openpyxl (estilo de `resultado_cultivo/exportacion.py`): hojas Resumen, Avance, Costos y Pendiente, con valores numéricos y formato `_DOLARES`.
- [X] T026 [US4] Agregar en `router.py` los endpoints `GET /informe`, `GET /informe.pdf` y `GET /informe.xlsx`, que aceptan `idFoto` o los parámetros de `/foto`. Las descargas llevan `Content-Disposition: attachment; filename="Costo implantación – <Cultivo> <Campaña con '-'> – <fechaCorte>.pdf|xlsx"` (RFC 5987 por los acentos).
- [X] T027 [US4] Crear la página `frontend/src/app/informes/estimador-costos/page.tsx`:
  - Lee `idCultivo`, `idCampania`, `fechaCorte`, `incluirCondicionales` o `idFoto` de la query y consume `/informe` con TanStack Query.
  - Layout sin el NavHeader de la app (revisar `frontend/src/app/layout.tsx`; si hace falta, un layout propio en `frontend/src/app/informes/layout.tsx`).
  - Estilo A4 con `@media print` y `@page`, y botones "Descargar PDF" y "Descargar Excel" que apuntan a los endpoints.
  - Formato de números con los helpers globales (nunca `toLocaleString`, memoria de formato).
- [X] T028 [P] [US4] Test en `backend/tests/test_estimador_costos_informe.py`: con una foto simulada, el PDF empieza con `%PDF` y contiene el total (extraído con pdfplumber), el Excel tiene las 4 hojas con el mismo total y no aparece ningún "Id" en las salidas.

## Phase 7: User Story 3 — Ajustar y guardar (P2)

**Goal**: elegir referencias, editar, agregar o quitar pasadas pendientes y guardar fotos inmutables.
**Independent test**: quitar una referencia, agregar una pasada manual de 20 US$/ha, guardar y reabrir: el total es igual.

- [X] T029 [US3] Crear `backend/scripts/crear_tablas_estimador_054.py`:
  - Hacer primero el backup verificado (patrón de los scripts DDL existentes). El DDL no se simula: se confirma aunque haya rollback.
  - `EstimadorCostoFoto` (IdFoto identity PK, IdCultivo int not null, IdCampania int not null, FechaCorte date not null, Superficie decimal(10,2), BaseSuperficie varchar(12), Cotizacion decimal(12,4), FechaCotizacion date, CampaniasReferencia varchar(100), VersionPlantilla varchar(20), IncluyeCondicionales bit, TotalDolares decimal(14,2), Comentario nvarchar(500), Usuario nvarchar(100), FechaGuardado datetime2 default sysdatetime()) con índice (IdCultivo, IdCampania, FechaGuardado).
  - `EstimadorCostoFotoRenglon` (IdRenglon identity PK, IdFoto FK ON DELETE CASCADE, Bloque char(1), Rubro nvarchar(100), Descripcion nvarchar(300), Momento varchar(20) null, Superficie decimal(10,2), Dolares decimal(14,2), OrigenTipo varchar(12), OrigenTexto nvarchar(300), Manual bit default 0).
  - Correrlo en WC: Sergio dio el OK el 10/12/2026, con backup previo verificado. Registrar el backup en el avance.
- [X] T030 [US3] Implementar `backend/src/features/estimador_costos/repository.py`: `guardar(foto, comentario, usuario)` en una transacción; `listar(idCultivo?, idCampania?)`; `obtener(idFoto)`, que reconstruye la foto sin recalcular; y `borrar(idFoto)`.
- [X] T031 [US3] Agregar en `router.py` los endpoints `POST /fotos` (bloqueado para SoloLectura por el middleware 016; usuario tomado de la sesión), `GET /fotos`, `GET /fotos/{idFoto}` y `DELETE /fotos/{idFoto}`.
- [X] T032 [US3] Crear la pantalla `frontend/src/app/produccion/estimador-costos/page.tsx` con componentes en `frontend/src/components/estimador-costos/`:
  - Selector de cultivo (solo los que tienen plantilla), campaña y fecha de corte.
  - Tarjetas A/B/C y total, con US$/ha.
  - Tabla de avance por etapa con el estado en color y la evidencia.
  - Tabla de pendientes editable (quitar, agregar, editar US$/ha; los cambios se marcan "manual").
  - Selector de campañas de referencia y casilla "Incluir condicionales".
  - Botón "Guardar foto" con comentario y lista de fotos guardadas.
  - Botón "Ver informe", que abre `/informes/estimador-costos?...` en una pestaña nueva.
  - Sin identificadores internos y sin `type=number` (formato global).
- [X] T033 [US3] Agregar "Estimador de costos" al menú de Producción en `frontend/src/components/layout/NavHeader.tsx` y a `frontend/src/components/layout/BusquedaGlobal.tsx`.
- [X] T034 [P] [US3] Test en `backend/tests/test_estimador_costos_fotos.py`: guardar y reabrir con la DB simulada (sin escribir en WC) da igual total, igual versión de plantilla y renglones manuales marcados.

## Phase 8: User Story 5 — Resumen de la campaña (P3)

**Goal**: una fila por cultivo con plantilla y el total general.
**Independent test**: la suma de las filas es igual al total y cada fila abre su foto.

- [X] T035 [US5] Agregar `GET /resumen-campania?idCampania&fechaCorte` en `router.py`: calcula la foto de cada cultivo con plantilla y superficie en la campaña, y marca los no asegurables (sorgo).
- [X] T036 (NO SE HACE: Sergio 10/12, no es necesaria) [US5] Agregar la pestaña "Toda la campaña" en `frontend/src/app/produccion/estimador-costos/page.tsx`, con la tabla de cultivos, el total y un enlace a la foto de cada uno.

## Phase 9: Polish & cross-cutting

- [X] T037 Correr `cd backend && python -m pytest tests/test_estimador_costos_*.py -q` y `npm run build` en `frontend/`. Reiniciar con `launcher/LaHerencia.ps1 -Reiniciar -NoBrowser`.
- [X] T038 Recorrer [quickstart.md](quickstart.md) en la aplicación (secciones 1, 3, 3b, 3c y 4) y registrar los resultados en `specs/054-estimador-costos-cultivo/validation.md`. Medir y registrar los tiempos (SC-002, plan): foto de un cultivo en menos de 3 s y resumen de la campaña en menos de 15 s.
- [X] T039 [P] Pedir revisión a los agentes `agricultural-production-specialist` (05: estados del avance en 2 cultivos más) y `agricultural-insurance-specialist` (11: contenido del informe para la aseguradora). Registrar sus observaciones en `validation.md`.
- [ ] T040 [P] Actualizar la tabla de costos de referencia de `.github/agents/05-agricultural-production-specialist.agent.md` con el resultado del estimador y dejar anotado que la futura spec de flujo de caja y requerimientos financieros va a consumir `/foto` y `/resumen-campania`.

## Dependencies

- Setup (T001–T003) → Foundational (T004–T010) → US0 (T011–T014) → US1 (T015–T019) → US2 (T020–T022) → US4 (T023–T028).
- US3 (T029–T034) depende de US1 y US2. Su pantalla T032 depende de T027 para el botón del informe.
- US5 (T035–T036) depende de US1 y US2.
- T029 (DDL) necesita el OK de Sergio y el backup verificado, y bloquea T030–T031 y T034.

## Parallel examples

- Foundational: T006, T007 y T010 en paralelo, después de T004–T005.
- US4: T024 (PDF) y T025 (Excel) en paralelo una vez que esté T023.
- Tests marcados [P] en paralelo con la historia siguiente.

## Implementation strategy

1. **MVP** = US0 + US1 + US2 + US4: avance, foto A+B+C, pendiente e informe con PDF y Excel. Alcanza para pedir la cotización del seguro de soja, maíz, girasol y trigo, sin guardar fotos.
2. Después, US3 (guardar y ajustar; requiere DDL con OK).
3. Por último, US5 (toda la campaña) y la parte de polish.
