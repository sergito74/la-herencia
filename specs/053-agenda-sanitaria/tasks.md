---
description: "Task list — Agenda Sanitaria 2027 (053)"
---

# Tasks: Agenda Sanitaria 2027 (053)

**Input**: Design documents from `specs/053-agenda-sanitaria/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, contracts/api-agenda.md, quickstart.md

**Tests**: SÍ se incluyen (la spec exige verificación aislada del recorrido P1 con evidencia sintética — FR-006, SC-001; patrón del 052: pytest con datos simulados). No escriben en `WC` ni `LaHerencia`.

**Organization**: tareas agrupadas por user story. Esta entrega implementa **solo US1 (P1)**; US2 y US3 quedan definidas para los tramos siguientes (US3 depende de datos oficiales 2027 no confirmados).

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede correr en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: US1 / US2 / US3
- Rutas exactas en cada tarea.

## Path Conventions

Web app: backend en `backend/src/features/ganaderia/`, scripts en `backend/scripts/`, tests en `backend/tests/ganaderia/`, frontend en `frontend/src/app/ganaderia/` y `frontend/src/components/ganaderia/`.

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: esquema de datos de la agenda y bloqueo de concurrencia. Reutiliza todo el 052.

- [x] T001 Crear `backend/scripts/ganaderia_agenda_20261201.py` siguiendo el patrón de `ganaderia_tablas_e2_20261127.py` (idempotente, **simula por defecto**, `--aplicar` hace `BACKUP DATABASE` verificado y aplica en transacción; reusa los helpers `_aud`/`_anula` y `_backup`). Debe crear `GanTarea`, `GanTareaEvento`, `GanTareaNecesidad` y `GanTareaSeguimiento` según data-model.md.
- [x] T002 En `GanTarea` (dentro de T001) definir las columnas y constraints verbatim de data-model.md: `TipoRecorrido nvarchar(12) CHECK IN ('trabajo','aplicacion','campania')`, `SubtipoTrabajo nvarchar(20) NULL`, `Titulo nvarchar(120)`, `Alcance nvarchar(8) CHECK IN ('propia','terceros')`, `Estado nvarchar(12) CHECK IN ('prevista','validada','aprobada','hecha','reprogramada','pendiente')`, FKs opcionales `IdTrabajo`→`GanTrabajoVeterinario`, `IdAplicacion`→`GanAplicacionSanitaria`, `IdActa`→`GanActaVacunacion` (cada una **UNIQUE si no es NULL**, para no duplicar), `IdCampaniaOficial`→`GanCampaniaOficial`, `IdCategoria`→`GanCategoria`, `IdEstablecimiento`→`Establecimientos`, más `IdentificacionElectronica bit DEFAULT 0`, `ConstanciaSigsa nvarchar(200) NULL`, `IdentificacionAdelantada bit DEFAULT 0`, `FechaIdentificacion date NULL`.
- [x] T003 En `GanTareaEvento` (T001): `Tipo nvarchar(16) CHECK IN ('estado','reprograma','cierre','nota')`, `EstadoAnterior`/`EstadoNuevo nvarchar(12) NULL`, `FechaAnterior`/`FechaNueva date NULL`, `Motivo nvarchar(300) NULL`, `Usuario nvarchar(60)`, `FechaAlta datetime2`. En `GanTareaNecesidad`: `Concepto nvarchar(120)`, `CantidadEstimada decimal(12,2) NULL`, `Unidad nvarchar(20) NULL`, `Nota nvarchar(300) NULL`. En `GanTareaSeguimiento`: `IdObservado int FK GanObservado`, `Responsable nvarchar(60)`, `FechaObjetivo date NULL`, `Cerrado bit DEFAULT 0`, `Nota nvarchar(300) NULL`.
- [x] T004 Correr `python -m scripts.ganaderia_agenda_20261201` (simulación) desde `backend/` y revisar el DDL propuesto; dejar constancia. No aplicar en producción sin respaldo verificado.

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: bloqueo de concurrencia y módulo backend base. BLOQUEA todas las user stories.

**⚠️ CRITICAL**: ninguna user story empieza hasta completar esta fase.

- [x] T005 Agregar `"agenda"` a `_OPERACIONES_GANADERIA` en `backend/src/db/connection.py:80` y al bloque `elif` de `ganaderia_transaction` el recurso `LaHerencia:ganaderia:agenda` (R2). No cambiar el comportamiento de `"sanidad"`/`"valuacion"`/`"recuento-stock"`.
- [x] T006 Crear `backend/src/features/ganaderia/agenda.py` con el encabezado de módulo (docstring explicando que es la capa de agenda sobre Sanidad, regla de oro FR-024, lenguaje de negocio en errores) y el helper `_d` para fechas (igual que `veterinaria.py`). Definir constantes: `TIPOS_RECORRIDO`, `ESTADOS`, transiciones permitidas, `RECORDATORIO_DEFAULT_DIAS`.

**Checkpoint**: base lista; US1 puede comenzar.

---

## Phase 3: User Story 1 - Revisación de toros (Priority: P1) 🎯 MVP

**Goal**: recorrido vertical completo "trabajo veterinario sin producto": crear tarea → validar → aprobar → cerrar con resultado agregado (aptos/observados) enlazado a `GanTrabajoVeterinario`, con observados en seguimiento y reprogramación con motivo. Sin stock ni acta oficial.

**Independent Test**: con un lote de toros propios sintético, crear la tarea, hacerla avanzar por los estados, verificar el recordatorio, cerrarla con resultado agregado confirmando que se crea **un solo** `GanTrabajoVeterinario` (no duplicado), que los observados quedan como `GanTareaSeguimiento` sobre `GanObservado`, y que una reprogramación exige motivo y conserva el historial.

### Tests for User Story 1 ⚠️ (escribir primero, deben fallar)

- [x] T007 [P] [US1] Test de funciones puras y reglas de estado en `backend/tests/ganaderia/test_agenda.py`: transiciones válidas/ inválidas (`prevista→validada→aprobada`, rechazo de saltos), reprogramación sin motivo → error, derivación de `atrasada`. Datos simulados, sin tocar `WC`.
- [x] T008 [P] [US1] Test de contrato/recorrido P1 en `backend/tests/ganaderia/test_api_agenda.py`: los 5 Acceptance Scenarios de US1 (crear → estados → cerrar con observados → seguimiento → reprogramar) con fakes de conexión, verificando que el cierre llama a `veterinaria.crear_trabajo`/`crear_observado` una sola vez y no inserta trabajos por fuera.

### Implementation for User Story 1

- [x] T009 [US1] En `agenda.py`: `crear_tarea(datos, usuario)` dentro de `ganaderia_transaction("agenda")`. Valida `tipoRecorrido`, exige `subtipoTrabajo` de `veterinaria.TIPOS_TRABAJO` cuando es `trabajo`, `alcance` ∈ {propia,terceros}, `idContactoDueno` si terceros; **no** exige ventana oficial (FR-010). Inserta `GanTarea` en estado `prevista` y un `GanTareaEvento` tipo `estado` (EstadoNuevo='prevista'). Devuelve `IdTarea`.
- [x] T010 [US1] En `agenda.py`: `tareas(filtros)` y `tarea(id)` — listado ordenado por `FechaProgramada` con `atrasada` derivada (FechaProgramada < hoy y Estado≠'hecha'), resolviendo nombres (categoría, dueño, establecimiento) y el `enlace`; el detalle incluye `eventos`, `seguimientos` y `necesidades`. Solo lectura, nombres de negocio (FR-015).
- [x] T011 [US1] En `agenda.py`: `editar_tarea(id, datos, usuario)` (bloquea edición si `Estado='hecha'` → ValueError de negocio) y `cambiar_estado(id, estado, motivo, usuario)` validando las transiciones permitidas (R3), con `motivo` obligatorio para `pendiente`; cada cambio inserta `GanTareaEvento`. Todo bajo `ganaderia_transaction("agenda")`.
- [x] T012 [US1] En `agenda.py`: `reprogramar(id, fecha_nueva, motivo, usuario)` — `motivo` obligatorio (FR-003), mueve `FechaProgramada`, pasa a `reprogramada` conservando el avance, inserta `GanTareaEvento` tipo `reprograma` con FechaAnterior/FechaNueva. No pierde enlaces ni seguimientos (SC-003).
- [x] T013 [US1] En `agenda.py`: `cerrar_trabajo(id, datos, usuario)` bajo `ganaderia_transaction("sanidad")` (R2): exige `Estado='aprobada'` y `TipoRecorrido='trabajo'`; crea el `GanTrabajoVeterinario` vía `veterinaria.crear_trabajo` (tipo=`SubtipoTrabajo`, factura de Basterrechea opcional) o enlaza `idTrabajo` existente (409 si ya está enlazado a otra tarea); por cada observado crea `GanObservado` (`veterinaria.crear_observado`) + `GanTareaSeguimiento`; setea `IdTrabajo`, `FechaEfectiva`, `Estado='hecha'` e inserta evento `cierre`. Nunca inserta trabajos/observados por fuera del 052 (FR-005).
- [x] T014 [US1] En `agenda.py`: `anular_tarea(id, motivo, usuario)` (marca `Anulado`, conserva historial, **no** anula el registro del 052), y CRUD de `necesidades` (`agregar_necesidad`, `quitar_necesidad`, `listar_necesidades`) que **no** generan compra ni aviso externo (FR-012, SC-005), y `cerrar_seguimiento(idSeguimiento, nota, usuario)`.
- [x] T015 [US1] En `backend/src/features/ganaderia/router.py`: agregar las rutas de `contracts/api-agenda.md` bajo `/api/ganaderia/agenda` (`GET` lista, `GET {id}`, `POST`, `PUT {id}`, `POST {id}/estado`, `POST {id}/reprogramar`, `POST {id}/cerrar`, `POST {id}/anular`, necesidades y seguimiento), con `run_in_threadpool`, dependencias de permisos reutilizadas del 052 (lectura/campo/veterinario/admin; aprobación = admin) y traducción de errores a HTTP (422/404/409) en lenguaje de negocio.
- [x] T016 [US1] Frontend: `frontend/src/app/ganaderia/sanidad/agenda/page.tsx` — agenda con recordatorios (próxima tarea, fecha, responsable, atrasadas marcadas, FR-014), alta/edición de tarea, botones de estado/aprobación/reprogramar/cerrar según el recorrido `trabajo`. TanStack Query con invalidación tras cada mutación. Nada interno en pantalla; recorridos no construidos (aplicación/campaña) como "Próximamente" (SC-006).
- [x] T017 [P] [US1] Frontend: componentes en `frontend/src/components/ganaderia/agenda/` (tarjeta de tarea, badge de estado, diálogo de cierre de trabajo con resultado agregado y observados, diálogo de reprogramación con motivo). Enlace "Agenda" dentro de Sanidad en la navegación.
- [x] T018 [US1] Correr `pytest backend/tests/ganaderia/test_agenda.py backend/tests/ganaderia/test_api_agenda.py -q` y `npm run build` (frontend). Registrar el resultado en `spec.md` (sección de validación) y en `avance-20261201.md`, con rama y commit, distinguiendo propuesto de aplicado.

**Checkpoint**: US1 funcional y verificable de forma aislada (MVP).

---

## Phase 4: User Story 2 - Destete + identificación/SIGSA y tacto (Priority: P2)

**Goal**: extender el recorrido `trabajo` al destete de abril (identificación electrónica + constancia SIGSA como atributos; adelanto de identificación si hay movimiento previo) y al tacto de abril/mayo (preñadas/vacías).

**Independent Test**: agendar destete y tacto con sus ventanas, verificar recordatorios, cerrar con resultado agregado y confirmar el enlace al `GanTrabajoVeterinario` sin duplicar.

- [x] T019 [P] [US2] Test en `test_agenda.py`: destete con `IdentificacionElectronica`/`ConstanciaSigsa`/adelanto; tacto que reutiliza tipo `Tacto` con resultado preñadas/vacías.
- [x] T020 [US2] En `agenda.py`/`cerrar_trabajo`: soportar los atributos de destete (identificación electrónica, constancia SIGSA, `IdentificacionAdelantada`+`FechaIdentificacion`) y el aviso de adelanto de identificación cuando hay movimiento previo al destete (FR-007).
- [x] T021 [US2] Frontend: en la pantalla de agenda, campos de destete (identificación/SIGSA) y soporte del subtipo `Tacto`; recordatorio de identificación electrónica antes de la fecha de destete.

**Checkpoint**: US1 + US2 funcionan de forma independiente.

---

## Phase 5: User Story 3 - Aplicación con stock y campaña con acta (Priority: P3)

**Goal**: recorridos `aplicacion` (baja de stock FIFO al cerrar, reglas de vencido/carencia del 052) y `campania` (tres fechas diferenciadas + enlace al acta). Depende de datos oficiales 2027 no confirmados.

**Independent Test**: con evidencia sintética, cerrar una aplicación que descuenta stock reutilizando la baja existente (una sola baja, SC-004) y una campaña con los tres campos de fecha enlazada a un acta de prueba; verificar que no hay registros duplicados ni compras automáticas.

- [x] T022 [P] [US3] Test en `test_agenda.py`/`test_api_agenda.py`: cierre de `aplicacion` que llama a `sanidad.registrar_aplicacion` (una baja; 422 vencido sin motivo, 409 sin stock, aviso carencia; terceros sin stock propio) y cierre de `campania` con `GanActaVacunacion` y las tres fechas.
- [x] T023 [US3] En `agenda.py`: `cerrar_aplicacion(id, datos, usuario)` bajo `ganaderia_transaction("sanidad")` delegando en `sanidad.registrar_aplicacion` y guardando `IdAplicacion`; respetar `alcance='terceros'` (sin baja propia, FR-011).
- [x] T024 [US3] En `agenda.py`: `cerrar_campania(id, datos, usuario)` — enlaza `idActa` existente o importa vía `veterinaria.importar_acta`; registra `VentanaOficialDesde/Hasta`, `FechaProgramada`, `FechaEfectiva` (= fecha del acta) e `IdCampaniaOficial` al confirmarse (FR-010).
- [x] T025 [US3] En `router.py`: ampliar `POST {id}/cerrar` para los recorridos `aplicacion` y `campania` con sus bodies; heredar los códigos de error del 052.
- [x] T026 [US3] Frontend: diálogos de cierre de aplicación (frasco, detalle, motivo vencido, confirmar) y de campaña (tres fechas, acta); quitar los "Próximamente" de esos recorridos.

**Checkpoint**: los tres recorridos funcionan de forma independiente.

---

## Phase 6: Polish & Cross-Cutting Concerns

- [x] T027 Verificación de no-duplicación (SC-001/SC-004): prueba que la agenda nunca inserta en `GanTrabajoVeterinario`/`GanObservado`/`GanAplicacionSanitaria`/`GanActaVacunacion` por fuera de las funciones del 052.
- [x] T028 [P] Repasar lenguaje de negocio en toda la agenda (SC-006): sin ids, tablas, estados internos; lo no construido como "Próximamente".
- [x] T029 Correr `quickstart.md` de punta a punta con evidencia sintética y dejar el resultado en `spec.md` y `avance-20261201.md`.

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: sin dependencias.
- **Foundational (Phase 2)**: depende de Setup. BLOQUEA todas las user stories.
- **User Stories (Phase 3+)**: dependen de Foundational. US1 es el MVP y la única de esta entrega; US2/US3 reutilizan `agenda.py` y la pantalla de US1.
- **Polish (Phase 6)**: depende de las user stories implementadas.

### User Story Dependencies

- **US1 (P1)**: tras Foundational. Sin dependencia de otras historias.
- **US2 (P2)**: tras Foundational; reutiliza `cerrar_trabajo` y la pantalla de US1, pero es testeable aparte.
- **US3 (P3)**: tras Foundational; depende además de datos oficiales 2027 (fuera de control del equipo) → por eso es P3.

### Within User Story 1

- Tests (T007, T008) primero y fallando.
- `agenda.py` (T009–T014) antes de router (T015) antes de frontend (T016, T017).
- Verificación (T018) al final.

### Parallel Opportunities

- T002/T003 son parte del mismo script (T001) → secuenciales.
- Tests T007 y T008 en paralelo [P].
- T017 (componentes) en paralelo con T016 una vez definido el contrato de datos.
- US2 y US3 podrían encararse en paralelo tras US1 si hubiera capacidad, pero esta entrega se detiene en US1.

---

## Implementation Strategy

### MVP First (solo US1)

1. Phase 1 Setup → 2. Phase 2 Foundational → 3. Phase 3 US1 → 4. **PARAR Y VALIDAR** el recorrido de toros de forma aislada con evidencia sintética → registrar en spec y avance.

### Incremental Delivery

US1 (MVP) → US2 (destete+tacto) → US3 (aplicación/campaña, cuando haya datos oficiales 2027). Cada historia agrega valor sin romper las anteriores.

---

## Notes

- Alcance de esta entrega autorizado: avanzar por el primer recorrido P1 con evidencia sintética, verificación aislada y registro en la spec. No tocar main, no producción, no deploy ni push.
- [P] = archivos distintos, sin dependencias. [Story] mapea a la user story.
- Reutilizar SIEMPRE los registros del 052 al cerrar; no duplicar.
- Respaldo verificado antes de `--aplicar` el DDL. Las pruebas usan datos simulados; no escriben datos reales.

## Incremento · Optimización operativa de Sanidad

Base de auditoría `94ae6d9`. Evidencia en [Optimización operativa](../../auditoria/OPTIMIZACION_OPERATIVA.md) y criterios en [Aceptación](tablero/pruebas-aceptacion.md#optimización-operativa). Conservar TB01–TB10 y los permisos vigentes. Este incremento usa datos sintéticos y LocalDB privada.

- [ ] T030 [P] [US1] Corregir UX-001 en `frontend/src/app/ganaderia/sanidad/agenda/page.tsx`: ofrecer cierre explícito con nota opcional. Cancelar o Escape no envía la solicitud. Preservar el cierre sin nota y devolver el foco al disparador al cancelar.
- [ ] T031 [P] [US3] Corregir UX-002 en `frontend/src/app/ganaderia/sanidad/page.tsx` y reutilizar la distinción que aplica `frontend/src/components/ganaderia/agenda/FormularioAplicacionSanitaria.tsx`. Ofrecer confirmación solo ante faltantes confirmables. Ante configuración inválida, conservar lo ingresado e indicar que la aplicación no se registró.
- [ ] T032 [US3] Corregir UX-003 en `frontend/src/app/ganaderia/sanidad/tablero/page.tsx` y `frontend/src/services/ganaderiaApi.ts`. Desde una jornada, registrar la intervención parcial mediante el contrato existente de ejecuciones, mantener la clave de idempotencia en los reintentos y actualizar saldo, historial y estado del acta. Mantener filtros del Tablero y el recorrido individual de tareas sin jornada.
- [ ] T033 [US3] Ejecutar regresiones de Agenda y Jornadas, el control reproducible de navegador a 390/1280 px y una ejecución parcial con reintento en LocalDB. Entregar el diff, la versión y los resultados para verificación independiente.

**Orden:** T030 y T031 se pueden implementar en paralelo y verificar por separado. Seguir con T032 y cerrar T033 cuando existan evidencias de los tres casos.
