# Implementation Plan: Estimador de costos de implantación por cultivo

**Branch**: `054-estimador-costos-cultivo` (se trabaja en `main`) | **Date**: 2026-12-10 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/054-estimador-costos-cultivo/spec.md`

## Summary

Calcular en dólares la "foto" del costo de implantación de un cultivo y campaña a una fecha de corte, con tres bloques:

- **A. Hecho y valuado:** reutiliza `resultado_cultivo.costos.lineas_clasificadas`, el mismo cálculo de la pantalla Costo por cultivo/campaña.
- **B. Hecho sin valuar:** órdenes ejecutadas sin factura de contratista, a la última tarifa facturada.
- **C. Pendiente estimado:** pasadas típicas de las campañas anteriores, clasificadas por momento del ciclo respecto de la siembra, más las cuotas faltantes del seguimiento agrícola.

Es un servicio Python nuevo de solo lectura, con dos tablas para guardar fotos y una pantalla en Producción.

**Ampliación 10/12:**
- Una **plantilla teórica por cultivo**, redactada por el agente agrícola y aprobada por Sergio, se guarda como JSON versionado.
- Un **contraste del avance** de la campaña contra la plantilla determina qué etapas están hechas y cuáles pendientes; el bloque C sale de las etapas pendientes.
- La salida es un **informe profesional** en una pestaña propia del navegador, con **PDF generado en el servidor** (reportlab, ya en uso) y **Excel** (openpyxl) a pedido. Los tres salen del mismo objeto `Informe`.

## Technical Context

**Language/Version**: Python 3.13 (backend FastAPI existente); TypeScript / Next.js (frontend existente)

**Primary Dependencies**: FastAPI, pyodbc (`src.db.connection`), openpyxl (Excel, ya usado en `resultado_cultivo/exportacion.py`), reportlab (PDF, ya usado en `ordenes/retiro_pdf.py`; falta agregarlo a requirements.txt), TanStack Query, Tailwind

**Storage**: SQL Server `WC`. Lee Ordenes_Trabajo*, Compras/Det_Compras, Ordenes_Trabajo_Contratista_Factura y la serie BNA (`flujo_caja.cotizacion`). Escribe solo las tablas nuevas `EstimadorCostoFoto` y `EstimadorCostoFotoRenglon`.

**Testing**: pytest con datos simulados (sin escribir datos reales); prueba de lectura contra WC del caso de referencia (Soja primera 2026/27 al 10/12/2026 = US$ 32.489 ± 1%); compilación del frontend (`npm run build`).

**Target Platform**: aplicación local (launcher LaHerencia.ps1, 127.0.0.1)

**Project Type**: web application (backend + frontend)

**Performance Goals**: foto de un cultivo en menos de 3 s; resumen de una campaña (7 cultivos) en menos de 15 s

**Constraints**: solo lectura sobre los datos de negocio (FR-016); sin identificadores internos en pantalla; formato de números del sistema (miles con '.', decimales con ',', us$)

**Scale/Scope**: 7 cultivos, unas 5 campañas de referencia, decenas de órdenes por campaña

## Constitution Check

| Principio | Cumplimiento |
|---|---|
| I. SQL Server, sistema de registro | Lee y escribe solo en `WC`; nada en `LaHerencia` ni en Access. ✅ |
| II. Protección de datos | El DDL de las 2 tablas nuevas se hace con backup previo y sin simular (los DDL se confirman). Los tests usan datos simulados. ✅ |
| III. Procesos antes que tablas | Pantalla de proceso: cultivo → campaña → foto → ajuste → exportar. ✅ |
| IV. Trazabilidad | Cada renglón lleva su origen (factura, orden, tarifa o campañas) y el TC usado con su fecha. ✅ |
| V. Contrato primero | [contracts/api-estimador.md](contracts/api-estimador.md) antes de la UI; test de contrato y caso de referencia. ✅ |
| VI. Especialistas | El agente 05 define pasadas y momentos del ciclo; el 11 define qué entra en la suma asegurable. ✅ |
| VII. Simplicidad | Reusa el cálculo de costos y la serie BNA; las tarifas se derivan de las facturas, sin tarifario nuevo. ✅ |
| VIII. Stack aprobado | Python + SQL Server + Next.js/TS/Tailwind/TanStack Query. ✅ |

Sin violaciones. La re-evaluación posterior al diseño se mantiene igual.

## Project Structure

### Documentation (this feature)

```text
specs/054-estimador-costos-cultivo/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/api-estimador.md
└── checklists/requirements.md
```

### Source Code (repository root)

```text
backend/
├── scripts/crear_tablas_estimador_054.py        # DDL con backup previo
├── src/features/estimador_costos/
│   ├── __init__.py
│   ├── plantillas/*.json  # plantilla teórica por cultivo (versionada)
│   ├── plantillas.py    # carga y validación
│   ├── avance.py        # contraste campaña vs plantilla (estados, evidencia)
│   ├── informe.py       # objeto Informe único
│   ├── informe_pdf.py   # PDF en servidor (reportlab)
│   ├── foto.py          # A + B + C
│   ├── pasadas.py       # momentos del ciclo y costo por etapa en campañas pasadas
│   ├── tarifas.py       # última tarifa por contratista/labor
│   ├── cotizacion.py    # BNA del día o última disponible
│   ├── siembra.py       # fecha de siembra (orden o factura) y antecesor por lote
│   ├── seguimiento.py   # cuotas La Esperanza
│   ├── repository.py    # fotos guardadas
│   ├── exportacion.py   # Excel
│   └── router.py        # /api/estimador-costos
└── tests/test_estimador_costos_*.py

frontend/src/
├── app/produccion/estimador-costos/page.tsx          # foto + ajustes
├── app/informes/estimador-costos/page.tsx            # informe en pestaña propia (sin menú, A4) + botones PDF/Excel
├── components/estimador-costos/*.tsx
└── services/estimadorCostosApi.ts
```

**Structure Decision**: web application existente; feature nueva `estimador_costos` al lado de `resultado_cultivo`, que se importa sin modificarla.

## Complexity Tracking

Sin desvíos que justificar.
