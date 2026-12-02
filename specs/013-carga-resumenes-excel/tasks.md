---

description: "Task list for Confirmar la carga de resúmenes bancarios (BNA/Galicia) desde Excel"
---

# Tasks: Confirmar la carga de resúmenes bancarios (BNA/Galicia) desde Excel

**Input**: Design documents from `/specs/013-carga-resumenes-excel/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/carga-resumenes-api.md, quickstart.md

**Tests**: se incluyen tests focalizados (constitución, Principio V) para la lógica de mayor riesgo de error silencioso: deduplicación (US2) y la transacción atómica de persistencia (US1/US2), siguiendo el estándar del proyecto (mock de `connection.py`, sin tocar `WC` en tests automatizados).

**Organization**: agrupadas por historia de usuario de `spec.md`, en orden de dependencia real: US1 (confirmar) y US2 (no duplicar) son inseparables en la práctica — no tiene sentido persistir sin deduplicar primero — así que se implementan juntas en la Fase 3, seguidas por US3 (ver el resumen antes de confirmar, que solo expone lo que US1/US2 ya calculan) y US4 (trazabilidad, extensión aditiva).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede ejecutarse en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: A qué historia de usuario pertenece (US1-US4, spec.md)

## Path Conventions

Web app existente: `backend/src/`, `frontend/src/` — mismo layout que 003-tesoreria (ver `plan.md` → Project Structure).

---

## Phase 1: Setup

**Purpose**: Tablas nuevas de infraestructura, sin lógica todavía

- [X] T001 Implementar `backend/scripts/crear_tablas_carga_resumenes.py`: script idempotente (`IF OBJECT_ID(...) IS NULL CREATE TABLE ...`, mismo patrón que `backend/scripts/crear_tabla_estado_lineas.py` de 009) que crea `dbo.CargasResumenBancario` (`IdCarga` int identity PK, `Banco` varchar(20) NOT NULL, `NombreArchivo` nvarchar(260) NOT NULL, `FechaHoraCarga` datetime2 NOT NULL default `SYSUTCDATETIME()`, `CantidadInsertados` int NOT NULL, `CantidadOmitidosDuplicado` int NOT NULL, `CantidadOmitidosIncompletos` int NOT NULL) y `dbo.CargasResumenBancario_Movimientos` (`IdCarga` int NOT NULL FK → `CargasResumenBancario.IdCarga`, `Banco` varchar(20) NOT NULL, `IdMovimiento` int NOT NULL, PK compuesta `(Banco, IdMovimiento)`) contra `WC` (data-model.md)
- [X] T002 Ejecutar `crear_tablas_carga_resumenes.py` contra `WC` y verificar con `INFORMATION_SCHEMA.TABLES` que ambas tablas existen con las columnas esperadas

**Checkpoint**: tablas de infraestructura listas en `WC`, sin funcionalidad todavía.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Lógica de deduplicación reutilizada por US1/US2/US3 — nada puede persistir hasta que esto exista

**⚠️ CRITICAL**: Ninguna historia puede completarse hasta que esta fase esté completa

- [X] T003 Implementar `backend/src/features/tesoreria/confirmacion_carga.py::_normalizar_concepto(texto) -> str` (mayúsculas, `strip`, espacios colapsados a uno) y `_clave_movimiento(banco, fila) -> tuple`: fecha + importe (BNA) o débito/crédito (Galicia) + concepto/descripción normalizado + comprobante si existe (research.md §2)
- [X] T004 Implementar `confirmacion_carga.py::detectar_duplicados(banco, movimientos_preview) -> dict[int, bool]`: consulta `Movimientos BNA`/`Movimientos Galicia` acotada al rango `[MIN(fecha), MAX(fecha)]` de los movimientos del preview, calcula `_clave_movimiento` de cada fila existente y de cada fila del preview, y devuelve qué índices del preview son duplicados (depende de T003)
- [X] T005 [P] Test `backend/tests/test_tesoreria_confirmacion_carga.py`: `_normalizar_concepto` colapsa espacios/mayúsculas; `detectar_duplicados` marca coincidencia exacta (fecha+importe+concepto+comprobante) y no marca falsos positivos (mismo importe, concepto distinto; mismo concepto, fecha distinta) — mock de `fetch_all` (depende de T003, T004)

**Checkpoint**: la lógica de "qué es nuevo y qué es duplicado" está probada y lista para usarse desde persistencia (US1/US2) y desde previsualización (US3).

---

## Phase 3: User Story 1 + User Story 2 — Confirmar una carga sin duplicar (Priority: P1)

**Goal**: El usuario confirma un Excel ya validado y los movimientos nuevos quedan en `WC`; si el archivo (o parte de él) ya estaba cargado, esos movimientos se omiten sin duplicarse (spec.md Historias 1 y 2).

**Independent Test**: Confirmar un Excel real y verificar que sus movimientos aparecen en el listado de tesorería (003 US1) con los mismos valores de la vista previa; volver a confirmar el mismo archivo y verificar que no se inserta nada nuevo (SC-001, SC-002).

### Implementation for User Story 1 + 2

- [X] T006 [US1] Implementar `confirmacion_carga.py::confirmar_carga(banco, filename, contenido) -> dict`: reprocesa el archivo con `excel_import.validar_y_previsualizar` (FR-002, nunca reusa un preview cacheado), rechaza si `valido=False` (FR-010), corre `detectar_duplicados` (T004), y arma las filas a insertar (depende de T004)
- [X] T007 [US1] Extender `backend/src/features/tesoreria/repository.py` con `insertar_movimientos_bna(filas) -> list[int]` e `insertar_movimientos_galicia(filas) -> list[int]`: `INSERT` con `IdContacto`/`Contacto` `NULL` (FR-006, Clarifications Q1), devolviendo los `IdMovimientoBNA`/`IdMovimiento` generados
- [X] T008 [US2] Extender `repository.py` con `registrar_carga(banco, filename, insertados, omitidos_duplicado, omitidos_incompletos, ids_movimiento) -> int`: `INSERT` en `CargasResumenBancario` + `CargasResumenBancario_Movimientos` (uno por `IdMovimiento` insertado) dentro de la misma transacción que T007, usando `execute_write_transaction` con el rango de fechas del archivo bloqueado (`WITH (UPDLOCK, SERIALIZABLE)`, FR-005, research.md §4) — depende de T007
- [X] T009 [US1] Completar `confirmacion_carga.py::confirmar_carga` para que, tras T006, llame a T007+T008 dentro de una única transacción y devuelva `{banco, idCarga, insertados, omitidosDuplicado, omitidosIncompletos, total}` (depende de T006, T007, T008)
- [X] T010 [US1] Agregar endpoint `POST /api/tesoreria/excel/confirmar` en `backend/src/features/tesoreria/router.py` (multipart, mismo patrón que `/excel/validar`), devolviendo 422 con los mismos `errores` si `confirmar_carga` rechaza el archivo (depende de T009)
- [X] T011 [P] [US1] Test `backend/tests/test_tesoreria_cargas_endpoints.py`: `POST /excel/confirmar` con archivo válido inserta y devuelve conteos correctos; archivo inválido devuelve 422 sin llamar a ninguna función de escritura (mock); confirmar el mismo archivo dos veces (mock de `detectar_duplicados` devolviendo todo duplicado en la segunda llamada) inserta 0 la segunda vez (depende de T010)
- [X] T012 [US1] Extender `frontend/src/services/tesoreriaApi.ts` con `confirmarCargaExcel(banco, archivo)` tipado según `contracts/carga-resumenes-api.md`
- [X] T013 [US1] Extender `frontend/src/components/tesoreria/CargaExcel.tsx`: tras la vista previa existente (003), agregar botón "Confirmar carga" que llama a T012, muestra el resultado (insertados/omitidos) y refresca el listado de movimientos del banco (depende de T012)

**Checkpoint**: US1 + US2 funcionan de punta a punta — confirmar inserta, repetir no duplica.

---

## Phase 4: User Story 3 — Ver nuevos vs. omitidos antes de confirmar (Priority: P1)

**Goal**: Antes de escribir nada, el usuario ve cuántos movimientos son nuevos y cuántos se van a omitir (spec.md Historia 3).

**Independent Test**: Subir un archivo con superposición parcial conocida y verificar que el conteo mostrado antes de confirmar coincide exactamente con el resultado real después de confirmar (FR-004).

### Implementation for User Story 3

- [X] T014 [US3] Implementar `confirmacion_carga.py::previsualizar_confirmacion(filename, contenido) -> dict`: reusa `excel_import.validar_y_previsualizar` + `detectar_duplicados` (T004, sin persistir nada) y devuelve cada movimiento con `estado: "nuevo" | "omitidoDuplicado"` más el resumen de conteos (depende de T004)
- [X] T015 [US3] Agregar endpoint `POST /api/tesoreria/excel/previsualizar-confirmacion` en `router.py` según `contracts/carga-resumenes-api.md` (depende de T014)
- [X] T016 [P] [US3] Test en `backend/tests/test_tesoreria_cargas_endpoints.py`: `previsualizar_confirmacion` no llama a ninguna función de escritura (mock) y el conteo `nuevos`/`omitidosDuplicado` coincide con lo que luego confirma `confirmar_carga` sobre el mismo archivo (depende de T014)
- [X] T017 [US3] Extender `tesoreriaApi.ts` con `previsualizarConfirmacion(banco, archivo)` (depende de T012)
- [X] T018 [US3] Extender `CargaExcel.tsx` para mostrar el conteo "N nuevos / M ya existentes" (T017) antes de habilitar el botón "Confirmar carga" (T013) — depende de T013, T017

**Checkpoint**: el usuario nunca confirma a ciegas — el conteo previo y el resultado final siempre coinciden.

---

## Phase 5: User Story 4 — Trazabilidad de la carga (Priority: P2)

**Goal**: Cada movimiento importado por esta vía es identificable hasta el archivo/carga que lo originó (spec.md Historia 4).

**Independent Test**: Confirmar una carga, consultar su historial y verificar que un movimiento de esa carga expone `idCarga`; un movimiento histórico (no importado por Excel) expone `idCarga: null` (SC-004).

### Implementation for User Story 4

- [X] T019 [US4] Extender `repository.py::listar_movimientos` (BNA/Galicia, usado por `GET /{medio}/movimientos` de 003) con un `LEFT JOIN` contra `CargasResumenBancario_Movimientos` para exponer `idCarga: number | null` en cada fila (depende de T008)
- [X] T020 [US4] Agregar `repository.py::listar_cargas(banco) -> list[dict]`: `SELECT` de `CargasResumenBancario` filtrado por banco, ordenado por `FechaHoraCarga DESC`
- [X] T021 [US4] Agregar endpoint `GET /api/tesoreria/{medio}/cargas` en `router.py` según `contracts/carga-resumenes-api.md` (depende de T020)
- [X] T022 [P] [US4] Test en `backend/tests/test_tesoreria_cargas_endpoints.py`: `GET /{medio}/cargas` devuelve las cargas ordenadas; un movimiento con carga asociada trae `idCarga` correcto, uno sin carga trae `null` (depende de T019, T021)
- [X] T023 [US4] Extender `tesoreriaApi.ts` con `fetchCargas(banco)`, y mostrar `idCarga`/origen en el listado de movimientos de tesorería donde ya se muestra la referencia de origen (003 US2) cuando corresponda (depende de T019)

**Checkpoint**: todas las historias completas — cualquier movimiento importado es auditable hasta su archivo de origen.

---

## Phase 6: Polish & Cross-Cutting Concerns

**Purpose**: Verificación final, después de que las 4 historias funcionan de punta a punta

- [X] T024 Aplicar formato numérico y monetario del sistema (miles `.`, decimales `,`, `$`) en los conteos/importes mostrados por `CargaExcel.tsx`, usando los helpers ya existentes (nunca `type=number` ni `toLocaleString`, regla de memoria del proyecto)
- [x] T025 Verificar los seis escenarios de `quickstart.md` y SC-001 a SC-005. Cierre del 01/12/2026 sobre `feb48d5`: API integrada y SQL Server en LocalDB privada con archivos sintéticos de ambos bancos, superposición parcial, referencia sin coincidencia y concurrencia. La validación original de Galicia en WC consta en [validation.md](validation.md).

---

## Phase 7: Correcciones de auditoría TEC-004/005/006 (26/11/2026)

**Origen**: `auditoria/HALLAZGOS.md` (commit auditado `f3a5bcc`). TEC-007 (comprobante Excel vs PDF, espera decisión de Sergio) y TEC-008 (forma del HTTP 422) quedan fuera de este tramo; se preserva la regla vigente de comparar sin comprobante.

- [X] T026 [TEC-005] `excel_import.normalizar_fecha`: normalización común (celda fecha/hora, texto ISO con hora, dd/mm/aaaa) usada por Galicia y BNA; fecha inválida → `None` → fila incompleta
- [X] T027 [TEC-005] `schemas.MovimientoGalicia.fecha` tolera filas históricas con hora (día original, HTTP 200), sin migrar datos
- [X] T028 [TEC-006] `confirmacion_carga._rango_existentes`: `>=` primer día y `<` medianoche siguiente al último; 31/12/9999 sin límite superior
- [X] T029 [TEC-004] `connection.bank_statement_import_transaction(banco)` (applock por banco, generaliza el patrón 026) y `confirmar_carga` con lectura + inserción + carga + vínculos en la misma transacción; segundo plano después del `COMMIT`
- [X] T030 Tests unitarios (`backend/tests/test_tesoreria_confirmacion_carga.py`) y de integración con dos sesiones SQL reales en LocalDB privada (`backend/tests/localdb/test_carga_resumenes_013_localdb.py`); evidencia en `validation.md`
- [x] T031 Verificación independiente de Codex sobre `feb48d5` el 01/12/2026: datos frescos en LocalDB y conteos de vista previa y confirmación comprobados en Chromium. [Evidencia](validation.md#cierre-de-t025-y-t031--01122026).
  - Verificación ejecutada el 26/11/2026. Pendiente corregir y volver a verificar el conteo de filas de Galicia con fecha vacía. [Evidencia](../../auditoria/T031-283f852.md).
  - 26/11/2026 (Claude Code): corregido el defecto FR-006 en `excel_import.py` (Galicia y BNA): una fila con datos y fecha vacía ya cuenta como incompleta, igual que una fecha inválida; se preserva el salto de la fila separadora vacía. Tests agregados en `test_tesoreria_confirmacion_carga.py` (`test_t031_galicia_fila_con_importe_y_fecha_vacia_es_incompleta`, `test_t031_galicia_fila_separadora_vacia_se_sigue_salteando`). Registro y limitaciones en `validation.md`. **Queda abierta** para que Codex repita la verificación independiente (LocalDB + pantalla) sobre el commit corregido.

---

## Phase 8: Correcciones de auditoría TEC-007 (26/11/2026) — emparejamiento automático unificado Excel/PDF

**Origen**: `auditoria/ESTADO_AUDITORIA.md` → "Regla automática para TEC-007"; decisión de Sergio del 26/11/2026 (toda fila se resuelve automáticamente, sin pendientes ni intervención). Diseño en `research.md §6`, requisitos FR-014..FR-022, criterios SC-006..SC-009. TEC-008 queda fuera de este tramo.

**Estado de este tramo**: T032 (diseño) y T033–T037 (implementación) hechos por Claude Code el 26/11/2026. Las pruebas T038/T039 quedaron escritas pero la primera corrida integrada de Codex dio 5 fallos; el 27/11/2026 Claude Code corrigió los 5 casos (fixture del XLS renombrado, `IdContacto` en el DDL del fixture BNA, compatibilidad histórica de BNA en `emparejar`, correspondencia única por saldo para Galicia entre formatos, y respuesta original en el reintento PDF). Registro en `validation.md` → "Corrección de los 5 casos de T038/T039". **Las pruebas siguen sin ejecutar** (la política de permisos del entorno deniega correr Python/pytest, igual que en los tramos previos); por eso **T038 y T039 quedan sin marcar**. La migración T033 **no se aplicó a `WC`** (espera autorización + respaldo). T038–T040 quedan para verificación independiente de Codex.

### Diseño (esta fase, sin código)

- [X] T032 [TEC-007] Registrar la regla automática en la spec (Clarifications Q4, FR-014..FR-022, Edge Cases, SC-006..SC-009), el contrato (`contracts/carga-resumenes-api.md`: vía PDF con `idCarga`/`fundamento`, reglas comunes, `origen` en historial), el modelo de datos (`data-model.md`: `Origen`, `Fundamento`, migración idempotente) y el plan (alcance TEC-007). Contrastados ambos lectores (`confirmacion_carga.detectar_duplicados` y `extractos_pdf.nuevos_bna`/`nuevos_galicia`) y el historial existente.

### Implementación (pendiente de autorización)

- [X] T033 [TEC-007] Migración idempotente en `crear_tablas_carga_resumenes.py`: agrega `Origen varchar(10)`, `Cuenta varchar(50)`, `HuellaSha256 char(64)` y `Fundamento nvarchar(400) NULL` con `IF COL_LENGTH(...) IS NULL ALTER TABLE ...`; backfill `Origen='excel'`; índice único de identidad `(Banco, Cuenta, Origen, HuellaSha256)` filtrado. **No ejecutada contra `WC`** (espera autorización + respaldo). (data-model.md)
- [X] T034 [TEC-007] `confirmacion_carga.emparejar(banco, movimientos, formato, cuenta)`: banco + cuenta (FR-015); mismo formato = fecha + importe/(débito,crédito) + concepto/descripción + comprobante solo si ambos lo traen (FR-016); entre formatos = saldo como ancla, nunca comprobante (FR-017); BNA sin saldo → candidato → importa con `fundamento` (FR-019); uno a uno (FR-018). Identidad SHA-256 + reintento `reprocesado` en `confirmar_carga` (FR-020).
- [X] T035 [TEC-007] Vía PDF (`extractos_pdf.confirmar`/`_confirmar_pdf_en_transaccion`) al mismo patrón que Excel: `bank_statement_import_transaction(banco)` con lectura + inserción + carga (`Origen='pdf'`) + vínculos (+`Fundamento`) + canjes en la misma transacción; segundo plano tras el `COMMIT`; idempotencia por huella (FR-021, FR-022). Deduplicación unificada de T034. No se cambió el parseo del PDF ni la asignación de contacto.
- [X] T036 [TEC-007] `repository.py`/`schemas.py`/`router.py`: `origen` en `GET /{medio}/cargas`; `fundamento` por movimiento en el listado; `reprocesado` en Excel; `idCarga`/`fundamento`/`reprocesado` en `POST /extractos-pdf/confirmar`.
- [X] T037 [TEC-007] Frontend: `tesoreriaApi.ts` (tipos), `CargaExcel.tsx` (reprocesado) y `CargaExtractoPdf.tsx` (columna "Observación" con el fundamento en palabras de negocio; reprocesado), sin términos internos.

### Pruebas de aceptación (criterios verificables, datos sintéticos LocalDB)

T033 debe persistir la identidad única y el resultado original según el modelo de datos. T035 debe aplicar la consulta y el registro transaccional en ambos formatos. T036 y T037 deben distinguir el reintento del resultado original al mostrar los conteos.

- [X] T038 [TEC-007] Tests unitarios de emparejamiento (`backend/tests/test_tesoreria_confirmacion_carga.py`, `fetch_all` simulado, sin SQL):
  - Mismo formato, **comprobantes iguales** → 1 omitido duplicado; **comprobantes distintos pero resto igual, mismo formato** → según FR-016 (si ambos traen comprobante, son distintos ⇒ 2 movimientos; documentar el caso real).
  - **Equivalencia Excel↔PDF del BNA** con comprobantes distintos ("1699" vs "26103001"), con evidencia sintética adicional, en ambos órdenes → 1 movimiento. Con solo fecha, importe y concepto → importar y registrar fundamento, aun si hay un único candidato (FR-017/FR-019).
  - **Galicia Excel↔PDF** emparejados por fecha+débito/crédito+saldo en ambos órdenes → 1 movimiento (SC-006).
  - **Movimientos repetidos legítimos** (dos débitos idénticos el mismo día) → emparejamiento uno a uno, no se pierde ninguno (FR-018).
  - **Coincidencias múltiples** (dos entrantes iguales contra un existente) → 1 omitida, 1 insertada (FR-018).
  - **Evidencia insuficiente** (histórico sin saldo ni comprobante común) → importado con `fundamento` no nulo (FR-019, SC-008); ninguna fila pendiente (FR-014, SC-007).
  - **FR-015 (27/11/2026)**: fila histórica del BNA con `IdCuentaBancaria` NULL (cuenta desconocida) NO absorbe una entrante de la cuenta 7 → insertada; con la misma cuenta comprobada (7) sí omite; de otra cuenta (9) no omite; reconfirmar el Excel de la cuenta 7 (fila ya insertada con `IdCuentaBancaria` 7) sigue omitiendo (regresión TEC-006).
- [X] T039 [TEC-007] Tests de integración con dos sesiones SQL reales en LocalDB privada (`backend/tests/localdb/`). Verificación independiente en `70f8731` con [controles de auditoría](../../auditoria/t039-cierre.py):
  - **Confirmación en paralelo Excel + PDF del mismo banco con evidencia de identidad**, sincronizadas con barrera antes del bloqueo → 1 movimiento, 1 vínculo, 2 cargas con conteos (1 insertado)/(0 insertados, 1 omitido); control negativo con el bloqueo anulado reproduce el duplicado (FR-021, SC-005/SC-006).
  - **Repetición y confirmación simultánea del mismo archivo**, con nombre igual y distinto, para Excel y PDF por separado, aun con filas FR-019 → mismo `idCarga` y resultado original, 0 inserciones nuevas y un único historial de confirmación. Probar fallo y reintento, y que los mismos bytes para otra cuenta no reutilicen el resultado (FR-020).
  - **Historial unificado**: una carga PDF aparece en `GET /{medio}/cargas` con `origen='pdf'`; sus movimientos exponen `idCarga`; una fila importada con fundamento lo expone (FR-022, SC-008).
  - **Rollback**: un fallo al registrar un vínculo revierte toda la carga (0 movimientos, 0 cargas, 0 vínculos) en ambas vías (FR-021, SC-009).
  - **Históricos**: muestra sin `Origen`/`Saldo` (datos previos) sin evidencia de identidad se importa con fundamento (FR-017, FR-019).
  - **FR-015 (integración, 27/11/2026)**: una fila BNA histórica con `IdCuentaBancaria` NULL no absorbe una entrante de la cuenta 7 por la vía PDF (aun con saldo entrante) → se importa; quedan 2 movimientos.
  - **FR-020 (27/11/2026)**: el reintento del mismo PDF devuelve **exactamente** el resultado original (`nuevos` con `fundamento`, `yaCargados`, `grabados`, `canjesVinculados`, `idCarga`) salvo `reprocesado: true`, sin consultar contactos (`nombres()` monkeypatcheado para fallar) ni escribir (conteos de movimientos y cargas sin cambios). El resultado original se persiste en `ResultadoJson`.
- [X] T040 [TEC-007] Verificación en pantalla (Chromium local, API aislada): una carga por Excel y una por PDF del mismo banco muestran los conteos de vista previa y confirmación, el origen en palabras de negocio y el fundamento cuando corresponde; ninguna fila queda pendiente (FR-014). Evidencia en `validation.md`.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias — arranca de inmediato
- **Foundational (Phase 2)**: depende de Setup — BLOQUEA todas las historias (la deduplicación es prerequisito de persistir y de previsualizar)
- **US1+US2 (Phase 3)**: depende de Foundational; es la base de escritura (`confirmacion_carga.py::confirmar_carga`) que reutiliza US3
- **US3 (Phase 4)**: depende de Foundational (T004) y comparte servicio con US1/US2 (T014 llama a la misma `detectar_duplicados`), pero no depende de que US1/US2 estén ya expuestas por endpoint — puede implementarse en paralelo a partir de T004
- **US4 (Phase 5)**: depende de que existan cargas persistidas (T008 de US1/US2) para tener datos que rastrear
- **Polish (Phase 6)**: depende de que las 4 historias estén completas

### Parallel Opportunities

- T001 y T002 son secuenciales (crear tabla, luego verificar) — no paralelas
- T005 en paralelo con el resto una vez completo T003/T004
- T011, T016, T022 (tests) en paralelo entre sí una vez completos sus endpoints respectivos
- US3 (T014 en adelante) puede desarrollarse en paralelo a US1/US2 (T006 en adelante) una vez cerrada la Fase 2, ya que ambas parten de `detectar_duplicados` sin depender una de la otra

## Implementation Strategy

### MVP First (User Story 1 + 2)

1. Completar Phase 1 (Setup) y Phase 2 (Foundational)
2. Completar Phase 3 (US1+US2) — confirmar sin duplicar
3. **Parar y validar**: Escenarios 1 y 2 de `quickstart.md`
4. Demostrar si está listo

### Entrega incremental

1. Setup + Foundational → deduplicación lista y probada
2. US1+US2 → confirmar carga sin duplicar (MVP)
3. US3 → ver el conteo antes de confirmar
4. US4 → trazabilidad completa
5. Polish → formato numérico, validación final end-to-end
