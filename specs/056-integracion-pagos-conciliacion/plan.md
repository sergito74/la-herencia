# Implementation Plan: Integración de pagos, conciliación bancaria, tarjetas y cuentas corrientes

**Branch**: `main` (carpeta `056-integracion-pagos-conciliacion`) | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/056-integracion-pagos-conciliacion/spec.md`

## Summary

El "pago único" que pide la spec ya existe: es el **movimiento de origen** (renglón de banco, cheque/eCheq, pago en
efectivo, línea de tarjeta, retención) y su aplicación a documentos en `AplicacionesPago` (`OrigenMovimiento`,
`IdMovimientoOrigen` → `TipoDocumento`, `IdDocumentoAplicado`), que es lo que lee la vista de cuentas corrientes
`vw_MovimientosCuenta_Base`. Lo que está desconectado son las piezas alrededor:

| Pieza | Hoy | Desconexión |
| --- | --- | --- |
| Órdenes de pago (046) | `OrdenesPago` + `OrdenesPago_Medios` (11 órdenes, 18 medios) | Los medios no apuntan a un movimiento; "Pagada" se marca a mano con el recibo; 10 órdenes siguen "Emitida" |
| Comprobantes de pago (Cuentas a pagar) | `PagosEmitidosComprobantes` con `IdMovimiento` | No se vinculan con la orden |
| Pago de resúmenes (034) | `Tarjetas_Resumenes_Pagos` (346, todos con movimiento) | Se arma aparte de la conciliación del banco |
| Líneas de tarjeta → facturas (009) | `Tarjetas_Resumenes_Lineas_Compras` (2.035) + `AplicacionesPago` origen `tarjetas` | Dos registros del mismo vínculo |
| Conciliación de banco (023/026) | `ConciliacionesTesoreria` (40) + `ConciliacionesTesoreriaEstado` (6.097) | Vincula el renglón pero no propaga a la orden ni al resumen |

El plan agrega un **orquestador de propagación** (`backend/src/features/integracion_pagos/`) que, ante un evento en
cualquier módulo, calcula los efectos en los demás, los aplica en **una transacción** y los registra como una
**propagación** reversible. Lo histórico se reprocesa con la infraestructura de lotes de 031 (`vinculos/lotes.py`,
`backup.py`: backup verificado, aplicar, revertir), con control de saldo por cuenta antes/después al centavo.

## Technical Context

**Language/Version**: Python 3.13 (backend FastAPI), TypeScript / Next.js (frontend)

**Primary Dependencies**: FastAPI, pyodbc, pydantic; Next.js, Tailwind, TanStack Query (constitución VIII)

**Storage**: SQL Server `WC` (producción). Nunca `LaHerencia`.

**Testing**: pytest con mocks (sin escribir en `WC`), tests localdb existentes para SQL, `tsc` + e2e `.cjs` de la UI

**Target Platform**: servidor local Windows (launcher), acceso por navegador y celular (Tailscale)

**Project Type**: web application (backend + frontend)

**Performance Goals**: propagar un extracto mensual (~300 renglones) en menos de 30 s; reproceso histórico por lotes de una cuenta en minutos

**Constraints**: cierre al centavo; no romper saldos (saldo por cuenta antes = después); nada sin documento; cuentas cerradas no se tocan sin aviso; DDL con backup previo (no se simula: ver memoria `feedback_ddl_no_simulable`)

**Scale/Scope**: ~29.500 aplicaciones (≈ 9.300 vigentes), ~6.000 renglones de banco con estado, 350 pagos de resúmenes, ~1.470 comprobantes de pago, 4 bancos + Mercado Libre + cajas

## Constitution Check

| Principio | Cumplimiento |
| --- | --- |
| I. `WC` es la fuente | Todo escribe en `WC`; `LaHerencia` no se toca |
| II. Protección de datos | Backup verificado (`vinculos/backup.py`) antes del DDL y de cada lote histórico; tests con mocks |
| III. Procesos antes que tablas | La UI es la lista de revisión de propagaciones y el control de coherencia, dentro de Tesorería; no se exponen tablas |
| IV. Trazabilidad | Cada efecto guarda origen (medio + movimiento), documento, importe, moneda, TC y la propagación que lo creó |
| V. Contrato primero | Contratos en `contracts/` antes de la UI; tests de contrato y de las reglas |
| VI. Especialistas | Revisión del plan por los agentes de `.github/agents/` antes de implementar (pedido de Sergio 11/12) |
| VII. Simple y reversible | Reusa `AplicacionesPago`, lotes 031 y conciliación 023/026; sin tabla de "pagos" nueva; todo efecto se revierte por propagación |
| VIII. Stack | Python + SQL Server + Next.js/TanStack Query |

**Gate**: pasa. Única excepción a registrar: el reproceso histórico (P2-B) reescribe vínculos existentes; se cubre con lotes, backup y control de saldos (ver Complexity Tracking).

## Project Structure

### Documentation (this feature)

```text
specs/056-integracion-pagos-conciliacion/
├── spec.md
├── plan.md              # este archivo
├── research.md          # Fase 0
├── data-model.md        # Fase 1
├── quickstart.md        # Fase 1
├── contracts/
│   └── integracion-pagos-api.md
└── checklists/requirements.md
```

### Source Code

```text
backend/src/features/integracion_pagos/      # nuevo
├── eventos.py        # entradas: conciliar/desconciliar renglón, pagar resumen, emitir/anular orden, eCheq acreditado
├── reglas.py         # elección de documentos: orden > resumen proveedor > vencidas primero; US$ al TC del comprobante
├── propagacion.py    # calcula efectos, aplica en una transacción, registra y revierte
├── coherencia.py     # control banco ↔ órdenes ↔ tarjetas ↔ cuentas corrientes
├── historico.py      # generador de lotes (reusa vinculos/lotes.py + backup.py)
├── repository.py
├── router.py
└── schemas.py
backend/scripts/crear_tablas_integracion_pagos.py   # DDL con backup previo
backend/tests/test_integracion_pagos_*.py

# módulos existentes que pasan a emitir eventos (sin lógica propia de propagación)
backend/src/features/conciliacion_tesoreria/   # conciliar / desconciliar
backend/src/features/tesoreria/auto_conciliacion.py
backend/src/features/ordenes_pago/              # emitir, anular, recibo
backend/src/features/tarjetas_resumenes/, tarjetas_cuenta/   # pago de resumen, vínculo línea→factura
backend/src/features/aplicaciones_pago/         # escritura de AplicacionesPago; también escriben cajas_efectivo, cuentas_socios,
                                                # conciliacion_historico y vinculos/lotes.py (inventario en research R8)
backend/src/db/connection.py                    # nueva transacción con cursor (leer + escribir con UPDLOCK/HOLDLOCK)

frontend/src/app/finanzas/tesoreria/pagos-automaticos/  # "Pagos aplicados automáticamente" (US4): pestañas Pendientes / Aplicados / Revertidos
frontend/src/app/finanzas/tesoreria/coherencia/         # control (US5), búsqueda por nombre
frontend/src/components/integracion/AvisoImpacto.tsx    # aviso común en orden, resumen y cuenta corriente
# pagos en camino: dentro de Facturas a pagar (no pantalla nueva); histórico: script + informe, reusa conciliacion-historico
```

**Structure Decision**: web application existente; un módulo backend nuevo que orquesta, y los módulos actuales lo
llaman en lugar de escribir por su cuenta en otros módulos.

## Decisiones de la revisión de especialistas (11/12/2026, OK de Sergio)

- Deshacer en cascada salvo cuenta cerrada o documento modificado después: vista previa y confirmación (`409`/`423`).
- Histórico: solo agrega vínculos; no toca imputaciones vigentes ni reactiva anuladas; excluye cerradas y proveedores con resumen propio; control por factura y por costo de cultivo.
- Se proponen (no se aplican): ND/NC por TC, retenciones sin certificado, proveedores con resumen propio.
- ND/NC por TC siguen la imputación de la factura: costo en pesos sí, en US$ no.
- Fuera de lo automático: consignatarios, pastaje, Complemento B, canjes de granos, socios, aseguradoras con dos cuentas, eCheq sin número.
- Tarjetas: la línea cancela la factura del comercio; el pago del resumen solo la deuda con la tarjeta.
- Idempotencia e integridad: índice único filtrado en `AplicacionesPago` (vigentes) y en propagaciones aplicadas; bloqueo de candidatas; importes `decimal(18,2)`, TC `decimal(18,6)`, cálculo en `Decimal`.
- Cuenta cerrada = `RevisionFichas` (036) hasta su `Corte`; después del corte es operación normal.
- Corrida de un mes en solo-mostrar antes de grabar; prueba de velocidad con un extracto real sin escribir.
- Pantallas en Finanzas con textos de negocio (el backend manda `eventoTexto`/`efectoTexto`), sin ids; celular 390 px.

## Fases de entrega

0. **Transición**: decidir con Sergio qué pasa con las 10 órdenes de pago hoy "Emitida".
1. **Fundación**: listar duplicados vigentes; DDL idempotente con backup; transacción con cursor; marca de cuenta cerrada; `reglas.py` con tests de las reglas acordadas.
2. **US1** banco → orden → cuenta corriente (incluye vínculo `PagosEmitidosComprobantes` ↔ orden).
3. **US2** pago de resumen → deuda de tarjeta → facturas de comercios.
4. **US3** eCheq / pagos en camino.
5. **US4** lista de revisión y deshacer en cascada (P3-A).
6. **US5** control de coherencia.
7. **Solo-mostrar**: un mes completo sin grabar, revisado con Sergio.
8. **Histórico** (P2-B ajustado): agregar vínculos faltantes por tandas de cuentas (backup por tanda, una transacción por cuenta), control por factura y costo de cultivo; excepciones rotuladas "a verificar".

## Complexity Tracking

| Excepción | Por qué | Alternativa descartada |
| --- | --- | --- |
| Reescribir vínculos históricos (P2-B) | Sergio pidió unificar lo histórico (11/12) | Solo movimientos nuevos (P2-A): deja dos criterios conviviendo |
| Deshacer en cascada (P3-A) | Pedido de Sergio | Bloquear y avisar (P3-B) |
| Aplicación automática sin confirmar (P1-A) | Pedido de Sergio; se compensa con la lista de revisión y el deshacer | Proponer y confirmar cada una |
