# T001 — Transición de las 10 órdenes de pago "Emitida" (11/12/2026)

Decisión de Sergio (11/12): pasarlas por el mismo método de la integración. Cada medio se busca en el extracto: si
están todos los medios, la orden queda pagada; los medios todavía no debitados dejan la orden pendiente de acreditar.
Cualquier caso que no cierre al centavo o tenga más de un candidato se le muestra antes de grabar.

Hallazgo del relevamiento: los pagos **ya están en las cuentas corrientes** por la conciliación de Tesorería
(`ConciliacionesTesoreria`, renglón → proveedor) y por las retenciones. Lo que falta es solo el vínculo
medio ↔ renglón y el estado de la orden. La aplicación se graba con la propagación, después del DDL (T005), y
no cambia ningún saldo.

## Resultado por orden (solo lectura sobre WC)

| Orden | Proveedor | Medio | Importe orden | Renglón Galicia | Importe banco | Estado propuesto |
| --- | --- | --- | --- | --- | --- | --- |
| OP4 | Manzo, Juan Francisco | Transferencia | 200.000,00 | 3548 (11/11) conciliado | 200.000,00 | Pagada |
| OP7 | Miguel Basterrechea | Transferencia | 926.917,35 | 3570 (16/11) conciliado | 926.917,35 | Pagada (+ retención 127.465,52 = total) |
| OP1 | Perez, Claudio | Transferencia | 1.266.563,43 | 3547 (11/11) conciliado | 1.266.563,43 | — |
| OP1 | Perez, Claudio | Cheque | 1.312.739,97 | 3659 (10/12) conciliado | 1.312.740,02 | **diferencia +0,05: mostrar a Sergio** |
| OP2 | Fideicomiso La Esperanza | Transferencia | 1.912.280,86 | 3550 (11/11) conciliado | 1.912.280,92 | **diferencia +0,06: mostrar a Sergio** |
| OP3 | Agrovet Integral | Transferencia | 766.892,67 | 3549 (11/11) conciliado | 766.892,56 | **diferencia −0,11: mostrar a Sergio** |
| OP8 | Sudol, Carlos Daniel | Transferencia | 90.749,99 | 3569 (16/11) conciliado | 90.750,00 | **diferencia +0,01: mostrar a Sergio** |
| OP6 | Santos, Agustín | Transferencia | 2.500.000,00 | 3563 (13/11) conciliado | 2.500.000,00 | — |
| OP6 | Santos, Agustín | eCheq 128 | 2.292.468,40 | 3629 (01/12) **sin conciliar** | 2.292.468,40 | acreditado; conciliar el renglón |
| OP6 | Santos, Agustín | eCheq 129 | 2.424.125,00 | — (vence 14/12) | — | Pendiente de acreditar |
| OP9 | Fideicomiso La Esperanza | Transferencia | 1.957.519,90 | 3651 (09/12) **sin conciliar** | 1.957.519,90 | acreditado; conciliar → Pagada |
| OP10 | Santos, Agustín | Transferencia | 2.500.000,00 | 3648 (09/12) **sin conciliar** | 2.500.000,00 | acreditado; conciliar |
| OP10 | Santos, Agustín | eCheqs 130 y 131 | 3.062.463,40 / 3.223.040,00 | — (23/12 y 11/01/2027) | — | Pendiente de acreditar |
| OP11 | Agrovet Integral | Transferencia | 251.091,74 | 3653 (09/12) **sin conciliar** | 251.091,74 | acreditado; conciliar → Pagada |

Resumen: 2 órdenes listas (OP4, OP7); 4 con diferencia de centavos entre la orden y el banco (OP1, OP2, OP3, OP8);
4 renglones de diciembre debitados y todavía sin conciliar (OP6 eCheq 128, OP9, OP10, OP11); 3 eCheqs futuros
(OP6 129, OP10 130 y 131).

## Aplicado 11/12/2026

- Importes de medios corregidos al débito del banco (auditoría 'Medio al debito banco'): OP1 medio 2 $1.312.740,02; OP2 medio 3 $1.912.280,92; OP3 medio 4 $766.892,56; OP8 medio 13 $90.750,00.
- Backup: WC_antes_056_propagar_10_ordenes_20261211_163130_886283.bak.
- Propagaciones 2–9 (renglones Galicia 3547, 3659, 3550, 3549, 3548, 3563, 3570, 3569): los 8 ya estaban imputados a su factura desde la conciliación, así que solo se enlazó el medio con el movimiento, sin imputaciones nuevas (saldos sin cambio).
- OP1, OP2, OP3, OP4, OP7, OP8 → Pagada. OP6 sigue Emitida (eCheqs 128 = renglón 3629 sin conciliar, y 129 al 14/12). OP9, OP10, OP11: renglones de diciembre sin conciliar; se enlazan solos al conciliarlos.
- Una orden emitida después del débito no es candidata (OP10 descartada para el renglón 3563).
