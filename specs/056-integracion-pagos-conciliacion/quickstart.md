# Quickstart / validación: 056

Prerrequisitos: sistema reiniciado (`launcher/LaHerencia.ps1 -Reiniciar -NoBrowser`), DDL aplicado con backup verificado.

1. **Tests**: `cd backend && python -m pytest -q tests/test_integracion_pagos_*.py` — reglas (orden > resumen proveedor > vencidas), US$ al TC del comprobante, coincidencia única, deshacer en cascada.
2. **US1**: tomar una orden `Emitida` con transferencia y su débito en el extracto; conciliar el renglón en Tesorería → la orden figura `Pagada`, la cuenta corriente del proveedor muestra las facturas canceladas, y la propagación aparece en Finanzas › Tesorería › Pagos aplicados automáticamente.
3. **US2**: conciliar el débito de pago de un resumen (p. ej. Corporativa Nación 12/2026, $124.717,36) → resumen pagado, deuda de la tarjeta en cero.
4. **US3**: orden con eCheq → `GET /pagos-en-camino` lo lista; importar el extracto con el débito → se concilia solo.
5. **US4**: deshacer la propagación del paso 2 → vista previa, luego orden vuelve a `Emitida`, aplicaciones anuladas, saldos como antes (`get_saldo(refrescar=True)`, $ y US$ por separado, al centavo). Repetir sobre una cuenta cerrada → `423`.
6. **US5**: `GET /coherencia/proveedor/{id}` en un proveedor cerrado → `coherente: true`.
7. **Solo-mostrar**: correr un mes completo sin grabar y revisar con Sergio.
8. **Histórico**: tanda chica → saldo por cuenta y por factura antes = después, costo por cultivo igual; revertir y verificar de nuevo.
9. **Casos borde**: pago mínimo de AgroNación (no cancela facturas de comercios), ND por TC (costo en pesos cambia, en US$ no), consignatario (no se aplica), línea veterinaria sin factura (sin alarma), Sancor (pide cuenta), pago agrupado (solo suma exacta única).

Contratos: [contracts/integracion-pagos-api.md](contracts/integracion-pagos-api.md). Modelo: [data-model.md](data-model.md).
