# Implementation Plan: Módulo Ganadero

**Branch**: `052-modulo-ganadero` (se trabaja en main; push autorizado) | **Date**: 2026-11-25 | **Spec**: [spec.md](spec.md)
**Input**: especificación de `specs/052-modulo-ganadero/spec.md`, revisada por los agentes 01–12, más las respuestas de Sergio del 24 y 25/11/2026.

## Summary
Módulo de gestión ganadera con menú propio. La **etapa 1** (esta entrega de tareas) tiene tres partes:
0. **Dólar de gestión unificado** (FR-016): una función común que usan todos los centros de costos, y la auditoría de los lugares que hoy dolarizan con otra regla.
1. **Resultado ganadero por ejercicio**, igual a la planilla histórica de Sergio:
   - ventas (A/B), comercialización, costos imputados (fuente 050 por fracción) y forrajes a costo de producción;
   - ha ganaderas efectivas por meses, MB/ha y EV/ha;
   - los forrajes salen del Resultado de cultivos.
2. **Stock de hacienda por eventos:**
   - importación del stock histórico;
   - movimientos (las ventas generan el suyo solas) y recuentos;
   - existencia por categoría, dueño y campo.
3. **Controles base** con marca "revisado y aceptado": ventas, consignatario, stock, imputación y pastaje.

**Agregados a la etapa 1** por la revisión de método (FR-020/012/004/005/022):
- ingreso neto con valuación simple estimada;
- estructura separada debajo del MB;
- kg producidos y costo por kg;
- desfase de forrajes, baja de pastura, doble propósito;
- personal permanente asignado por %.

Quedan para la **etapa 2**: la valuación confirmada al cierre (NRV, producción/tenencia en US$) y sanidad (plan, aplicaciones con baja de stock, trabajos veterinarios, observados). Los indicadores de cría van a la **etapa 3**.

## Technical Context
**Language/Version**: Python 3.13 (FastAPI), TypeScript (Next.js App Router)
**Primary Dependencies**: FastAPI, pyodbc, pydantic; Next.js, TanStack Query, Tailwind
**Storage**: SQL Server `WC` (producción). Las tablas nuevas llevan el prefijo `Gan`. Se reusan `[Venta Hacienda]`, `[Det_Ventas Hacienda]`, `[Tipo Hacienda]`, `Establecimientos`, `ImputacionPropuestas`, `TamizRenglones`, `PlanAgricola`, `Ordenes_*`, `Datos Cosecha`, `Lotes`, `[Dolar BNA]`, `Map_CultivoResultado`, `Stock_Bajas`, `ContratosPastaje` y `PastajeLiquidaciones`.
**Testing**: pytest (`backend/tests/ganaderia/`) con datos simulados; contrato de API; `npm run build`/typecheck del frontend.
**Target Platform**: aplicación web local (launcher LaHerencia.ps1); en la etapa 2 también desde el celular (recuento, aplicación).
**Project Type**: web (backend + frontend)
**Performance Goals**: el resultado de 10 ejercicios en < 3 s.
**Constraints**: nada interno en pantalla; formato de números local; respaldo verificado antes del DDL y de la importación; el saldo de las cuentas no cambia.
**Scale/Scope**: unas 150 ventas, unos 500 movimientos por año, 40 lotes y 20 ejercicios.

## Constitution Check
| Principio | Cumplimiento |
|---|---|
| I. WC es la fuente | Todo se lee y escribe en WC. No se toca LaHerencia ni Access. |
| II. Protección de datos | Respaldo antes del DDL `Gan*`, del cambio en `Map_CultivoResultado` y de la importación del stock histórico. Scripts re-corribles que simulan antes de aplicar. Las pruebas no escriben en WC. |
| III. Proceso antes que tablas | Las pantallas siguen el recorrido resultado → rubro → comprobante y stock → movimiento → documento. |
| IV. Trazabilidad | Cada cifra del resultado se abre hasta la fracción o el comprobante. Cada movimiento guarda su fuente (venta, acta, recuento, planilla). Moneda y TC explícitos. |
| V. Contrato primero | Primero `contracts/api-ganaderia.md`, después la UI. Pruebas de contrato y de las reglas (ha efectivas, kg por unidad de medida, fracciones). |
| VI. Especialistas | La spec revisada por 01–12 está en spec.md y propuesta-especialistas. |
| VII. Simplicidad | Se reusan `VIGENTE_050`, `Stock_Bajas`, el FIFO, el componente de la marca, el flujo de caja con filtro, `PlanAgricola`. No hay motores paralelos. |
| VIII. Stack | FastAPI + Next.js + TanStack Query. |

**Gate: PASS.** No hay excepciones.

**Re-check post-diseño: PASS.** El único cambio sobre algo existente es la columna de `Map_CultivoResultado` (FR-004). Se protege con la prueba SC-005 (el costo total no cambia).

## Project Structure
### Documentation
```
specs/052-modulo-ganadero/
├── spec.md, propuesta-especialistas-20261124.md
├── plan.md, research.md, data-model.md, quickstart.md
└── contracts/api-ganaderia.md
```
### Source Code
```
backend/src/features/ganaderia/
├── router.py        # /api/ganaderia/*
├── schemas.py
├── categorias.py    # catálogo, alias, unidad de medida → cabezas/kg (FR-009)
├── resultado.py     # cuadro por ejercicio/campaña (FR-002/003/004/005/012/016)
├── superficie.py    # ha ganaderas efectivas (FR-013)
├── stock.py         # movimientos, existencia, recuentos (FR-006/007)
├── controles.py     # FR-011 + marca aceptada
└── repository.py
backend/scripts/ganaderia_tablas_20261125.py          # DDL Gan* + columna EsGanaderia en Map_CultivoResultado
backend/scripts/ganaderia_stock_historico_20261125.py # importación FR-007 (simula / --aplicar)
backend/tests/ganaderia/
frontend/src/app/ganaderia/{resultado,stock,controles,configuracion}/page.tsx
frontend/src/components/ganaderia/*
frontend/src/components/ui/MarcaRevisado.tsx          # extraído de stock/ControlCierre.tsx
```
**Structure Decision:** feature por módulo, igual que `resultado_cultivo` y `remitos`. Toca código existente en cinco lugares:
- `resultado_cultivo/resultado.py:207-235`: excluye los cultivos con `EsGanaderia`. También `formularios_access.py` (VERDEOS).
- `ventas_hacienda/repository.py`: el alta, la edición y la baja de una venta generan o actualizan el movimiento.
- `flujo_caja/router.py`: agrega el filtro `centroCosto` en `/por-rubro`.
- `NavHeader.tsx`: menú Ganadería.
- `stock/ControlCierre.tsx`: usa `MarcaRevisado`.

## Complexity Tracking
No hay violaciones que justificar.


---

# Etapa 2: plan (27/11/2026)

**Input**: spec.md con las aclaraciones de la sesión 2026-11-27 (estructura sin repartir, precios leídos de páginas públicas, carga por Sergio/Sierra, valuación desde el 31/03/2027 más los cierres históricos informados al Estudio) y FR-024 a FR-027 (reglas de la auditoría de Codex).

## Summary (etapa 2)
Cuatro partes, en este orden de entrega:
1. **Valuación confirmada al cierre** (US3, FR-008):
   - lectura de precios de Cañuelas y ESyC con respaldo y corrección manual;
   - valor neto de realización por categoría, con % de gastos de las ventas reales;
   - apertura en resultado por producción y por tenencia, en US$;
   - confirmación con bloqueo, que reemplaza a la "estimada" de la etapa 1;
   - carga de los cierres históricos informados al Estudio.
2. **Sanidad** (US4, FR-010):
   - productos sanitarios con carencia;
   - frascos (serie, nro. SENASA, vencimiento);
   - plan por categoría y mes;
   - aplicación con baja de stock FIFO en centro Ganadería;
   - trabajos veterinarios vinculados a la factura, observados y actas;
   - requerimiento de dosis y avisos.
3. **Conciliación resultado ↔ flujo** (FR-023): cuadro por ejercicio con las partidas sin caja y la Δ de créditos y deudas. La diferencia queda a la vista; no se cuadra con un ajuste.
4. **Carga desde el celular** (FR-017): pantallas de aplicación y recuento adaptadas al teléfono, y un rol de carga de campo para Sierra.

Fuera de la etapa 2:
- el reparto de estructura (no se hace nunca);
- los indicadores de cría, la amortización de toros, el interés al capital y la apertura cría/recría/invernada (etapa 3);
- el presupuesto sanitario completo.

## Technical Context (cambios respecto de la etapa 1)
- **Storage:** tablas nuevas `Gan*` (ver data-model, sección Etapa 2) y un rol nuevo en `AuthRoles`. Se reusan `IndiceINMAG`/`IndiceNovillo`, `Stock_Bajas`/`Stock_Bajas_Detalle` (vía `remitos/stock_repo`), el catálogo SENASA/INASE, `Compras`, `[Dolar BNA]` y `flujo_caja`.
- **Integraciones externas:** páginas públicas de Cañuelas (`mercadoagroganadero.com.ar`, ya leídas por `pastaje/inmag.py`) y de ESyC. Solo lectura y sin login: la autorización de Sergio del 27/11/2026 se limita a esas páginas.
- **Testing (FR-027):**
  - pytest con datos simulados;
  - integración en LocalDB privada (`tests/localdb/test_ganaderia_e2_localdb.py`, que se salta sin `LA_HERENCIA_LOCALDB_052`) con dos sesiones SQL reales y control negativo;
  - lectores de precios probados con HTML/PDF guardados (sin red en los tests);
  - `npm run build`.
- **Target Platform:** web local; aplicación y recuento usables en el celular (ancho de 360 px), con conexión. La carga sin señal queda fuera.
- **Constraints:** FR-024 a FR-027; nada interno en pantalla; formato de números local; respaldo verificado antes de cada DDL (el DDL se confirma aunque haya rollback, así que el backup va antes y la simulación no ejecuta DDL).

## Constitution Check (etapa 2)
| Principio | Cumplimiento |
|---|---|
| I. WC es la fuente | Lee y escribe solo en WC. Los precios externos se copian con su fuente; no hay persistencia paralela. |
| II. Protección de datos | Respaldo antes del DDL E2 y de la carga de cierres históricos (script que simula y luego `--aplicar`). Las pruebas no tocan WC (LocalDB privada). |
| III. Proceso antes que tablas | Cierre → precios → valuación → confirmar. Sanidad: plan → frasco → aplicación → baja de stock → costo. |
| IV. Trazabilidad | Cada precio guarda URL, fecha del dato y copia leída. La aplicación enlaza su baja de stock y su frasco; el trabajo veterinario, su factura. Moneda y TC explícitos (pesos al 31/03, US$ BNA del 31/03). |
| V. Contrato primero | `contracts/api-ganaderia.md`, sección Etapa 2, antes de la UI. |
| VI. Especialistas | Sanidad la valida el agente veterinario (06); valuación y FR-023, el contable/financiero (07/10). |
| VII. Simplicidad | Se reusa el lector INMAG, `stock_repo` y `_applock_transaction`. Sin motor de stock paralelo. |
| VIII. Stack | FastAPI + Next.js + TanStack Query. |

**Gate: PASS.** Única extensión de algo existente: el rol nuevo en `AuthRoles` y los permisos por área en el middleware de autenticación. Tiene pruebas propias, y Lectura y Administrador no cambian.

**Re-check post-diseño: PASS** (ver research R10–R18).

## Source Code (etapa 2)
```
backend/src/features/ganaderia/
├── precios_cierre.py   # lectores Cañuelas/ESyC + respaldo + carga manual (R10, R11)
├── valuacion.py        # (existe) agrega valuación confirmada, producción/tenencia (R12)
├── sanidad.py          # productos, frascos, plan, aplicaciones, requerimiento (R13, R14)
├── veterinaria.py      # trabajos veterinarios, observados, actas
├── conciliacion.py     # FR-023 (R15)
└── router.py           # endpoints E2
backend/src/db/connection.py              # recurso de bloqueo por operación ganadera (FR-024)
backend/src/features/auth/                # rol "Campo" y "Veterinario" (R16)
backend/scripts/ganaderia_tablas_e2_2026112x.py
backend/scripts/ganaderia_valuaciones_historicas_2026112x.py   # simula / --aplicar
backend/tests/ganaderia/ · backend/tests/localdb/test_ganaderia_e2_localdb.py
frontend/src/app/ganaderia/{cierre,sanidad}/page.tsx
frontend/src/app/ganaderia/sanidad/aplicar/page.tsx, frontend/src/app/ganaderia/stock/recuento/page.tsx  # celular
```
**Código existente que se toca:**
- `remitos/stock_repo.py`: la baja se puede crear dentro de la transacción de la aplicación. Ya funciona así porque `execute_write_transaction` reusa la conexión activa; se agrega una prueba.
- `ventas_hacienda`: aviso de carencia al cargar una venta.
- `ganaderia/resultado.py`: usa la valuación confirmada si existe y, si no, la estimada.
- Middleware de autenticación: permisos por área.

## Complexity Tracking (etapa 2)
| Agregado | Por qué | Alternativa descartada |
|---|---|---|
| Rol "Campo" (permisos por área) | Sierra carga en Sanidad y Stock sin poder tocar el resto (FR-017) | Darle Administrador: expone todo el sistema |
