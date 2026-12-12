# Data Model: 056

Se reusan las tablas existentes; se agregan dos tablas y dos columnas. DDL en
`backend/scripts/crear_tablas_integracion_pagos.py`, con backup verificado antes (el DDL no se simula).

## Tablas nuevas

### `IntegracionPropagaciones`
Una por evento que propagó.

| Campo | Tipo | Notas |
| --- | --- | --- |
| IdPropagacion | int identity PK | |
| Evento | varchar(40) | `conciliar-renglon`, `desconciliar-renglon`, `pagar-resumen`, `emitir-orden`, `anular-orden`, `echeq-acreditado`, `historico` |
| MedioOrigen, IdMovimientoOrigen | varchar(30), int | movimiento que la disparó (nullable para eventos de orden) |
| IdOrdenPago, IdResumen | int null | |
| IdLote | int null | lote histórico (031) si vino del reproceso |
| Estado | varchar(20) CHECK | `Aplicada`, `Revertida`, `Pendiente`, `Propuesta` (espera confirmación de Sergio) |
| Revisado | bit | marca "revisado" de la lista |
| Motivo | nvarchar(300) null | por qué quedó pendiente (sin documento, varias opciones, no cierra al centavo, cuenta cerrada) |
| RequiereRevision | bit | p. ej. tocó una cuenta cerrada |
| Usuario, Fecha, UsuarioReversion, FechaReversion | | |

### `IntegracionPropagacionesEfectos`
Lo que hizo en cada módulo; permite revertir exacto.

| Campo | Tipo | Notas |
| --- | --- | --- |
| IdEfecto | int identity PK | |
| IdPropagacion | int FK | |
| Modulo | varchar(30) | `cuenta-corriente`, `orden-pago`, `resumen-tarjeta`, `conciliacion` |
| Accion | varchar(20) CHECK | `crear`, `anular`, `reactivar`, `cambiar-estado` |
| Tabla, IdRegistro | varchar(60), int | registro afectado (p. ej. `AplicacionesPago`, IdAplicacion) |
| ValorAnterior | nvarchar(max) null | estado completo antes; al revertir se compara con el actual |
| IdContacto, Importe decimal(18,2), Moneda, TC decimal(18,6), ImportePesos decimal(18,2) | | para la lista y el control |

### `OrdenesPago_MediosMovimientos` (N:M)
Un medio puede acreditarse en varios renglones y un renglón pagar varias órdenes.

| Campo | Tipo |
| --- | --- |
| IdMedio | int FK `OrdenesPago_Medios` |
| OrigenMovimiento, IdMovimiento | varchar(30), int (índice) |
| Importe | decimal(18,2) |
| IdPropagacion | int FK |

### Cuentas cerradas: `dbo.RevisionFichas` (existente, 036)
No se crea tabla nueva. Una cuenta está cerrada **hasta su `Corte`** si `Estado IN ('cerrada','cerrada-con-excepcion')`
(500 de 501 fichas al 11/12/2026). Un efecto toca el período cerrado si el documento o movimiento afectado tiene fecha
≤ `Corte`; ahí la propagación queda `Pendiente` y el deshacer pide confirmación (`423`). Después del corte es
operación normal.

## Columnas e índices nuevos

- `OrdenesPago_Medios.NumeroValor varchar(30) NULL` (índice) — número de eCheq/cheque para reconocerlo en el extracto.
- `AplicacionesPago.IdPropagacion int NULL` — qué propagación la creó.
- **Sin** índice único en `AplicacionesPago`: hay 19 pares vigentes repetidos que pueden ser imputaciones partidas legítimas (ver `duplicados-vigentes.md`); la doble aplicación se impide en el código ("ya aplicado") dentro de la transacción con bloqueo.
- Índice único filtrado `IntegracionPropagaciones (Evento, MedioOrigen, IdMovimientoOrigen) WHERE Estado = 'Aplicada'` — idempotencia.
- Índices `IntegracionPropagaciones (Estado, Fecha)` y `(IdOrdenPago)`. DDL idempotente (`IF NOT EXISTS`).

## Estados

**Orden de pago**: `Emitida` → (todos los medios acreditados) `Pagada`; con medios diferidos sin acreditar `PendienteAcreditar`; `Anulada` revierte su propagación.

**Resumen de tarjeta**: pago total → pagado; parcial → saldo pendiente visible (pasa como saldo anterior), nunca cuadrado.

**Propagación**: `Aplicada` ↔ `Revertida` (deshacer en cascada); `Pendiente` si no se pudo aplicar (con `Motivo`).

## Reglas de validación

- Coincidencia única y al centavo para aplicar sin confirmación (FR-007, FR-015).
- Suma de efectos de `AplicacionesPago` de una propagación = importe del movimiento (o queda `Pendiente`).
- Ningún efecto crea movimientos sin documento (FR-009).
- Histórico: por cuenta y por factura, saldo $ y US$ antes = después, con `refrescar=True`; costo por cultivo/campaña igual (FR-014, FR-017).
- ND/NC por TC: copian la imputación de la factura (pesos sí, US$ no) (FR-020).
