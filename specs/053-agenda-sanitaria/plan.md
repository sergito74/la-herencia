# Implementation Plan: Agenda Sanitaria 2027 (053)

**Branch**: `feat/053-agenda-sanitaria` | **Date**: 2026-12-01 | **Spec**: [spec.md](spec.md)

**Input**: especificación de `specs/053-agenda-sanitaria/spec.md` (fase specify cerrada, checklist en verde) y los insumos de negocio del 052 (`revision-plan-sanitario-20261201.md`, `plan-sanitario-visual.html`, `flujo-plan-sanitario.html`). Extiende el módulo Sanidad del 052 (US4, FR-010).

## Summary

Capa de **agenda y planificación** sobre el módulo Sanidad ya construido en el 052. El 052 registra lo **hecho** (trabajos veterinarios `GanTrabajoVeterinario`, aplicaciones con baja de stock `GanAplicacionSanitaria`, actas `GanActaVacunacion`, observados `GanObservado`, campañas oficiales `GanCampaniaOficial`). Esta feature agrega el **antes**: una **tarea sanitaria prevista** con alcance (lote/animales, propia o de terceros), ventana oficial o fecha programada, responsable, estado, recordatorio visible y seguimiento/reprogramación con motivo. Al cerrarse, la tarea **enlaza** al registro de ejecución existente del 052, sin duplicarlo.

Entrega por recorridos (el orden de implementación es el de prioridad de la spec):

1. **P1 — Revisación de toros (vertical completa):** recorrido "trabajo veterinario sin producto". Crear → prevista → validada por veterinario → aprobada por Sergio → hecha. Cierre con resultado agregado (aptos/observados) enlazado a un `GanTrabajoVeterinario` tipo `RevisiónToros`; los observados a `GanObservado`. Reprogramación con motivo e historial. Verificable con **evidencia sintética** (lote de toros propios de prueba) de modo aislado. Es el único tramo que se implementa ahora.
2. **P2 — Destete + identificación electrónica/SIGSA y tacto:** mismo ciclo; el destete agrega el recordatorio de identificación electrónica y la constancia de registro SIGSA como **atributos de la tarea** (no integración externa); el tacto reutiliza el tipo `Tacto`.
3. **P3 — Aplicación con stock y campaña con acta:** la tarea de aplicación, al cerrarse, descuenta dosis por la baja FIFO existente (`sanidad.registrar_aplicacion`); la campaña distingue ventana oficial / fecha programada / fecha efectiva del acta y enlaza a `GanActaVacunacion`. Depende de datos oficiales 2027 no confirmados.

Principio rector: **reutilizar, no duplicar.** La capa de agenda nunca recrea un trabajo, aplicación, acta ni observado; solo guarda el vínculo al registro existente del 052 y el estado/recordatorio propios de la planificación.

## Technical Context

**Language/Version**: Python 3.13 (FastAPI), TypeScript (Next.js App Router) — igual que el 052.

**Primary Dependencies**: FastAPI, pyodbc, pydantic; Next.js, TanStack Query, Tailwind.

**Storage**: SQL Server `WC` (producción). Tablas nuevas con prefijo `GanTarea*`. Se **reusan** `GanTrabajoVeterinario`, `GanObservado`, `GanAplicacionSanitaria`, `GanActaVacunacion`, `GanCampaniaOficial`, `GanCategoria`, `Establecimientos` y la baja de stock vía `sanidad.registrar_aplicacion` / `stock_repo`. No se crea persistencia paralela.

**Testing**: pytest (`backend/tests/ganaderia/test_agenda.py`) con datos simulados; contrato de API; `npm run build`/typecheck del frontend. El recorrido P1 se verifica de modo aislado con un lote de toros sintético, sin escribir datos reales de producción.

**Target Platform**: aplicación web local (launcher), usable desde el celular para ver la agenda y cerrar tareas de campo (mismo criterio del 052 E2).

**Project Type**: web (backend + frontend).

**Performance Goals**: la agenda de un ejercicio (decenas de tareas) carga en < 1 s.

**Constraints**: nada interno en pantalla (FR-015); respaldo verificado antes del DDL `GanTarea*`; no se habilitan compras ni avisos externos (FR-012); no se crean roles ni permisos nuevos (FR-013); no se escribe en `LaHerencia` ni se tocan archivos Access.

**Scale/Scope**: piloto hacienda propia; primer tramo abril–junio 2027 (3 tareas); decenas de tareas por ejercicio.

## Constitution Check

| Principio | Cumplimiento |
|---|---|
| I. WC es la fuente | Todo se lee y escribe en WC. No se toca LaHerencia ni Access. |
| II. Protección de datos | Respaldo verificado antes del DDL `GanTarea*` (script que simula por defecto y `--aplicar` con `BACKUP DATABASE`, patrón del 052). Las pruebas usan datos simulados; no escriben datos reales. |
| III. Proceso antes que tablas | La pantalla sigue el recorrido agenda → tarea → recordatorio → cierre → registro del 052. No expone tablas. |
| IV. Trazabilidad | Cada tarea guarda alcance, fechas (ventana oficial / programada / efectiva), responsable, estado y el enlace al registro de ejecución (trabajo/aplicación/acta/observado) con su identificador real. Los cambios de estado y la reprogramación guardan quién y cuándo. |
| V. Contrato primero | `contracts/api-agenda.md` antes de la UI. Pruebas de contrato y de las transiciones de estado. |
| VI. Especialistas | La spec recoge roles (Miguel veterinario, Sierra coordina, Sergio aprueba) y el flujo de los insumos 052; no inventa permisos. |
| VII. Simplicidad | Se reusa `ganaderia_transaction`, el CRUD de veterinaria/sanidad y los registros del 052. No hay motor de agenda paralelo ni duplicación de registros. |
| VIII. Stack | FastAPI + Next.js + TanStack Query. |

**Gate: PASS.** No hay excepciones que justificar. Única extensión de algo existente: una operación de bloqueo `"agenda"` en `ganaderia_transaction` (o reuso de `"sanidad"` al cerrar) — ver research R2; no cambia el comportamiento existente.

**Re-check post-diseño: PASS.** El diseño no modifica ninguna tabla del 052; solo agrega `GanTarea*` con FKs opcionales hacia los registros existentes.

## Project Structure

### Documentation (this feature)

```text
specs/053-agenda-sanitaria/
├── plan.md              # este archivo
├── research.md          # decisiones de diseño (R1–R6)
├── data-model.md        # GanTarea* y enlaces al 052
├── quickstart.md        # verificación del recorrido P1 con evidencia sintética
├── contracts/
│   └── api-agenda.md     # endpoints /api/ganaderia/agenda/*
├── checklists/requirements.md   # (de specify)
└── tasks.md             # salida de /speckit-tasks
```

### Source Code (repository root)

```text
backend/src/features/ganaderia/
├── agenda.py            # NUEVO: tareas, estados, reprogramación, cierre→enlace (P1/P2/P3)
├── veterinaria.py       # (existe) se reutiliza crear_trabajo / crear_observado al cerrar P1/P2
├── sanidad.py           # (existe) se reutiliza registrar_aplicacion al cerrar P3
├── router.py            # agrega /api/ganaderia/agenda/*
└── ...
backend/src/db/connection.py        # agrega la operación de bloqueo "agenda" (R2)
backend/scripts/ganaderia_agenda_20261201.py   # DDL GanTarea* (simula / --aplicar con backup)
backend/tests/ganaderia/test_agenda.py          # recorrido P1 con datos simulados
frontend/src/app/ganaderia/sanidad/agenda/page.tsx   # agenda + alta/edición de tarea
frontend/src/components/ganaderia/agenda/*           # tarjeta de tarea, estados, recordatorio
```

**Structure Decision:** feature dentro del módulo `ganaderia` existente (la agenda es parte de Sanidad, no un módulo nuevo), igual criterio que `veterinaria.py`/`sanidad.py`. Código existente que se toca, acotado:

- `ganaderia/router.py`: nuevas rutas bajo `/api/ganaderia/agenda`.
- `db/connection.py`: suma `"agenda"` a `_OPERACIONES_GANADERIA` (o se reutiliza `"sanidad"` en el cierre, ver R2).
- `frontend` NavHeader/Sanidad: entrada "Agenda" dentro de Sanidad (si no existe ya).

No se modifican las tablas ni funciones del 052.

## Complexity Tracking

No hay violaciones que justificar.
