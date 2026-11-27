# Implementation Plan: Confirmar la carga de resúmenes bancarios (BNA/Galicia) desde Excel

**Branch**: `013-carga-resumenes-excel` | **Date**: 2026-09-22 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/013-carga-resumenes-excel/spec.md`

## Summary

Completa la Historia 3 de 003-tesoreria (hoy solo preview de Excel BNA/Galicia, sin persistir) agregando la confirmación real: reprocesar el archivo subido, detectar movimientos duplicados contra lo ya cargado del mismo banco, y persistir solo los nuevos en `WC`, dejando trazabilidad de qué archivo/carga originó cada movimiento vía dos tablas nuevas de infraestructura (`CargasResumenBancario`, `CargasResumenBancario_Movimientos`). Reusa el parseo existente de `excel_import.py` y el componente `CargaExcel.tsx`.

## Technical Context

**Language/Version**: Python 3.13 (backend), TypeScript/Next.js 14 (frontend) — mismo stack que 003/012.

**Primary Dependencies**: FastAPI, `openpyxl` (Galicia), `xlrd` (BNA) — ya presentes, sin dependencias nuevas. Frontend: TanStack Query, componente `CargaExcel.tsx` existente.

**Storage**: SQL Server, base `WC` (única, per constitución). Tablas existentes `Movimientos BNA`/`Movimientos Galicia` (solo `INSERT`, sin cambio de esquema) + 2 tablas nuevas.

**Testing**: `pytest` (backend, mock de `pyodbc`/`connection.py` igual que el resto del proyecto) + `tsc --noEmit` (frontend).

**Target Platform**: Web local (Windows), mismo entorno que el resto del sistema.

**Project Type**: Web application (backend FastAPI + frontend Next.js), extendiendo el feature existente `backend/src/features/tesoreria/`.

**Performance Goals**: confirmar un resumen mensual (cientos de filas) en menos de 5 segundos — no hay requisito de alto volumen (research.md, Assumptions).

**Constraints**: escritura exclusiva contra `WC` (constitución I/II); nunca contra `LaHerencia` ni `.accdb`.

**Scale/Scope**: 2 endpoints nuevos + 1 extensión de endpoint existente + 2 tablas nuevas + extensión de un componente frontend existente.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

- **I/II (WC como working copy)**: ✅ toda escritura nueva es contra `WC`; `LaHerencia`/`.accdb` no se tocan. Las tablas reales `Movimientos BNA`/`Movimientos Galicia` sólo reciben `INSERT`, sin `ALTER`.
- **III (proceso de negocio)**: ✅ completa un proceso ya existente (tesorería, 003) en vez de exponer una tabla nueva aislada.
- **IV (trazabilidad)**: ✅ es el objetivo central de la spec (Historia 4, FR-007/008/009) — cada movimiento importado queda vinculado a su carga y archivo de origen.
- **V (contract-first)**: ✅ contrato en `contracts/carga-resumenes-api.md` antes de implementar; tests de contrato + unitarios de deduplicación antes/junto con el código.
- **VII (simplicidad)**: ✅ reusa `excel_import.py`, `execute_write_transaction` y el patrón de tabla nueva ya usado en 009 (`Tarjetas_Resumenes_Lineas_Estado`) — no se introduce ningún mecanismo nuevo de locking/infraestructura.
- **VIII (stack aprobado)**: ✅ Python/FastAPI + SQL Server + Next.js/TypeScript/TanStack Query, sin nuevas dependencias.

Sin violaciones — no hace falta Complexity Tracking.

## Project Structure

### Documentation (this feature)

```text
specs/013-carga-resumenes-excel/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── carga-resumenes-api.md
└── tasks.md              # generado por /speckit-tasks
```

### Source Code (repository root)

```text
backend/
├── scripts/
│   └── crear_tablas_carga_resumenes.py   # nuevo, idempotente (patrón de 009)
├── src/features/tesoreria/
│   ├── excel_import.py        # existente, sin cambios en el parseo
│   ├── confirmacion_carga.py  # nuevo: deduplicación + persistencia transaccional
│   ├── repository.py          # extendido: cargas, vínculo movimiento↔carga, idCarga en listados
│   ├── router.py              # extendido: POST /excel/confirmar, POST /excel/previsualizar-confirmacion, GET /{medio}/cargas
│   └── schemas.py             # extendido: schemas de confirmación/resumen/carga
└── tests/
    ├── test_tesoreria_confirmacion_carga.py   # nuevo: deduplicación, conteos, transacción
    └── test_tesoreria_cargas_endpoints.py     # nuevo: contrato de los 3 endpoints

frontend/
├── src/components/tesoreria/
│   └── CargaExcel.tsx         # extendido: paso de confirmación con conteo nuevo/omitido
└── src/services/
    └── tesoreriaApi.ts        # extendido: confirmarCarga, previsualizarConfirmacion, fetchCargas
```

**Structure Decision**: extiende el feature existente `backend/src/features/tesoreria/` (mismo patrón que 003) en vez de crear un feature nuevo — es la continuación directa de esa spec, comparte router, schemas y el parseo de Excel. Un módulo nuevo (`confirmacion_carga.py`) separa la lógica de deduplicación/persistencia del parseo puro (`excel_import.py`), manteniendo cada archivo con una sola responsabilidad.

## Alcance TEC-007 (26/11/2026) — emparejamiento automático unificado Excel/PDF

Tramo de corrección posterior a la entrega original, derivado de la auditoría (`auditoria/ESTADO_AUDITORIA.md` → "Regla automática para TEC-007") y la decisión de Sergio del 26/11/2026. Diseño registrado en `research.md §6`, requisitos FR-014..FR-022, criterios SC-006..SC-009. **Esta fase entrega diseño, tareas y criterios verificables; no modifica código de aplicación.**

Archivos que tocará la implementación (cuando se autorice):

- `backend/src/features/tesoreria/confirmacion_carga.py` — clave de emparejamiento unificada (banco+cuenta, uno a uno, sin comprobante entre formatos) y marca de `fundamento` cuando se importa sin coincidencia confirmable.
- `backend/src/features/tesoreria/extractos_pdf.py` — la vía PDF (`confirmar`/`grabar`) pasa a tomar `bank_statement_import_transaction(banco)`, registrar `CargasResumenBancario`/`_Movimientos` (origen `pdf`) y usar la deduplicación unificada; **sin cambiar** el parseo del PDF ni la asignación automática de contacto.
- `backend/src/db/connection.py` — reusa `bank_statement_import_transaction` ya existente (TEC-004); sin primitiva nueva.
- `backend/scripts/crear_tablas_carga_resumenes.py` — migración idempotente para origen, cuenta, huella, fundamento y `ResultadoJson` (resultado original de la confirmación PDF; data-model.md).

Correcciones de la auditoría (27/11/2026): **FR-015** — en BNA, `emparejar` deduplica solo contra existentes de la **misma cuenta comprobada**; una fila histórica de `IdCuentaBancaria` NULL (cuenta desconocida) no absorbe una entrante de cuenta conocida (preserva omisiones históricas con cuenta verificada y las regresiones de TEC-006). **FR-020** — el reintento de un PDF devuelve **exactamente** el resultado original (persistido en `ResultadoJson` en la primera carga), sin reconstruir `nuevos` ni consultar contactos y sin escribir.
- `backend/src/features/tesoreria/repository.py` + `schemas.py` + `router.py` — `origen`/`fundamento` en historial y en la respuesta de la vía PDF; `idCarga` para movimientos PDF.
- `frontend/src/components/tesoreria/CargaExcel.tsx` / historial de cargas — mostrar origen (en palabras de negocio) y, cuando exista, el fundamento de las filas importadas sin coincidencia. Sin términos internos (premisa 27/10/2026).

Constitución: sin cambios de principio. Toda escritura sigue contra `WC`; la migración de columnas es idempotente y aditiva (I/II, VII). Trazabilidad reforzada (IV). Las pruebas usan datos sintéticos en LocalDB privada, nunca `WC` de producción (II).

Fuera de alcance de TEC-007: persistir el saldo del BNA (habilitaría el ancla de secuencia para BNA; mejora futura), TEC-008 (forma del HTTP 422), y cualquier cambio al parseo o a la asignación de contacto de la vía PDF.

## Complexity Tracking

*Sin violaciones — sección no aplica.*
