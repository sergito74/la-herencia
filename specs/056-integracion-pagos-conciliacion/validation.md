# 056 — Validación (11/12/2026)

Sistema reiniciado con `launcher/LaHerencia.ps1 -Reiniciar -NoBrowser`. Pantallas Tesorería, Órdenes de pago y
Cuentas corrientes responden; la pantalla "Pagos aplicados automáticamente" ya no existe (404, retirada a pedido de
Sergio). Los endpoints nuevos responden y exigen sesión.

| Paso | Resultado |
|---|---|
| 1. Tests | 64 pasan (integración); la única falla de la suite es `test_tesoreria_concurrencia`, previa a 056 |
| 2. US1 | OP del Fideicomiso La Esperanza pagada por su débito; OP de Santos emitidas con medios acreditados parcialmente |
| 3. US2 | Pagos de resumen y débitos coherentes (0 diferencias); borrar un pago libera el débito |
| 4. US3 | Pagos en camino: 3 eCheqs de Santos ($ 8.709.628,40), sin demorados; Valores propios desde la carpeta |
| 5. US4 | Casos para decidir en el extracto: 0 hoy. Vista previa de deshacer OK en las 29 propagaciones aplicadas |
| 6. US5 | Medición: 0 diferencias entre órdenes, medios, banco, tarjetas y cheques (sin pantalla, ver tasks T033–T035) |
| 7. Solo-mostrar | simulacion-mes.md (decidido por reglas) |
| 8. Histórico | avance-historico.md: 17 débitos, saldos iguales antes y después |
| 9. Bordes | test_integracion_pagos_bordes.py: pago agrupado único, canje, socio, consignatario, Sancor |

## Errores encontrados en la validación

- Vista previa / deshacer fallaba con cuentas cerradas: la fecha de cierre llegaba como texto. Corregido
  (`propagacion._corte`) con test; también afectaba desconciliar un débito propagado de una cuenta cerrada.
- Casos borde: facturas de canje podían recibir pagos en plata; un débito que paga varias órdenes no las vinculaba.
  Corregidos con tests.

## Revisión de agentes especialistas (T042, 11/12)
- Python: cabecera Aplicada sin efectos si fallaba (savepoint), doble confirmación, deshacer dejaba orden Pagada,
  órdenes agrupadas no se deshacían al anular, errores de eCheq silenciosos/no atómicos, carrera en confirmar. Todo corregido con tests.
- Forense: NC ignorada, factura vieja, parciales, regla 31 días, US$ en órdenes, resumen propio salteado. Reglas ajustadas; props 20/29/31 revertidas.
- Tests: 260 passed, 5 skipped.
- Riesgos pendientes del forense, resueltos 11/12: pastaje (clientes de ContratosPastaje) excluido de la imputación
  automática; pago neto de retención: si pago + certificado (±10 días) cierra al centavo una única factura, se propone esa.
  Ninguna imputación previa tocó la cuenta de pastaje. Tests: 144 passed, 1 skipped.
