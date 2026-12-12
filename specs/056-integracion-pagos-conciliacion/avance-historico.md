# 056 — Reproceso histórico (11/12/2026)

Plan: `historico.planificar("2021-05", "2026-12")` sobre 4.451 débitos (Galicia 3.295, Nación 1.114, Mercado Libre 42),
en orden cronológico; ≈3 minutos. Aplicación: `historico.aplicar(plan, ...)`, una transacción por cuenta y saldo
antes = después.

## Error detectado antes de aplicar

La primera versión imputaba 22 débitos de comisiones bancarias de 2024–2025 a las facturas del banco de oct/nov 2026
(un pago contra una factura emitida dos años después). Regla nueva en `reglas.decidir`: solo facturas con fecha hasta
31 días posterior al pago (el banco debita la comisión a principio de mes y la factura a fin de mes).

## Tanda 1 — aplicada

Backup: `WC_antes_056_historico_tanda1_20261211_204205_912394.bak`. 17 débitos, $ 3.572.583,10, 10 cuentas, todas con
saldo igual antes y después; ninguna "a verificar".

| Cuenta | Débitos | Importe |
|---|---|---|
| Estudio Criado | 1 | 1.172.619,00 |
| Ricardo Criado | 1 | 884.932,61 |
| Perez, Claudio | 1 | 768.143,40 |
| Alberto Ruben Mendoza | 1 | 180.000,00 |
| Banco Nación | 6 | 171.120,00 |
| Rivas, Angela Maria | 2 | 136.400,00 |
| Banco Galicia | 2 | 114.950,00 |
| Maria Marcela Buira | 1 | 75.000,00 |
| Federación Patronal | 1 | 68.260,49 |
| Municipalidad de Bolívar | 1 | 1.157,60 |

## Lo que el histórico no toca (por reglas)

- Débitos de cuentas cerradas a esa fecha (la mayor parte de los ~900 "pendientes").
- Proveedores con resumen o portal propio y cuentas en dólares (propuestas).
- Débitos sin proveedor, ya imputados, de socios o sin facturas pendientes.

Cada débito aplicado queda como propagación "Reproceso de lo histórico": desconciliar el débito la deshace.

## Revisión 11/12 (agente forense) — 3 imputaciones revertidas

Con backup `WC_antes_056_revertir_historico_20_29_31_20261211_205415_976655.bak` se revirtieron:
- 20 Municipalidad: imputaba a una factura de 2017 (más de un año) → ahora queda como propuesta.
- 29 Perez, Claudio: pago parcial no exacto → propuesta (solo bancos aplican parciales).
- 31 Ricardo Criado: ignoraba una NC sin aplicar → propuesta.
Saldos por cuenta iguales antes y después (0; 387.854,58; −0,60). Quedan 14 imputaciones exactas.
Reglas nuevas: el límite de 31 días solo bloquea facturas emitidas DESPUÉS del pago y solo en bancos;
facturas anteriores se pagan sin límite (vencimientos a cosecha); US$ en órdenes y resumen propio → propuesta;
período cerrado → nada.
