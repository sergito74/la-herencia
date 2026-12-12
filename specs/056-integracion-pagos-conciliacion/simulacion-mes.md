# 056 T036 — Simulación solo-mostrar (11/12/2026)

Script: `backend/scripts/simular_mes_056.py 2026-10 2026-12 salida.json` (no escribe). Evalúa cada débito de Galicia,
Banco Nación y Mercado Libre en orden cronológico; lo que una imputación simulada consume de una factura no queda
disponible para los débitos siguientes.

## Tiempo

| Banco | Débitos (oct–dic) | Segundos |
|---|---|---|
| Galicia | 123 | 13,6 (≈4,5 s por mes) |
| Banco Nación | 20 | 4,2 |
| Mercado Libre | 0 | — |

Objetivo < 30 s por extracto: cumple.

## Resultado

- Sin efecto (no hay nada que hacer ni decidir): 117 — sin proveedor (58, impuestos Ley 25.413 y gastos), ya imputado
  (32), sin facturas pendientes (23, ej. AFIP que se imputa en Impuestos), cuentas de socio (4).
- Imputaría facturas: 17 — comisiones de Galicia y Nación a la factura del banco del mes, Movistar, Perez, Estudio
  Criado, Ricardo Criado, Rivas, Buira, Federación Patronal, Mendoza.
- Propuestas (no se aplican): 5 — Sancor (2), Jáuregui, Cooperativa (portal manda) y Allianz (factura en dólares).
- Para decidir: 4 — Silva Rossi, Fideicomiso La Esperanza, Agrovet y Alvarez: el pago tocaría facturas anteriores al
  cierre de la cuenta.

## Errores encontrados por la simulación y corregidos

1. Contacto 0 (débito reconocido sin proveedor, ej. Ley 25.413) se tomaba como proveedor → ahora es "sin proveedor".
2. Pago sin ninguna factura pendiente quedaba "para decidir" como posible anticipo → ahora no genera nada (el pago ya
   figura en la cuenta).
3. Proveedores con estado de cuenta en su portal (Sancor, Cooperativa, Jáuregui…) se imputaban por vencimiento en
   cuotas de centavos → ahora se proponen (el resumen del proveedor manda).
4. La primera versión evaluaba cada débito contra el estado de hoy: tres meses de comisiones caían en la misma
   factura. Ahora es cronológica.

## Pendiente con Sergio

Los débitos de oct–dic ya están conciliados: las 17 imputaciones solo se aplicarían en el reproceso histórico
(T037–T039), por lotes y con backup.

## Decisión (11/12/2026)

Sergio: "no tengo elementos… es lógica que tenés que aplicar vos". Se resuelve con las reglas ya acordadas (R6 y
ajustes de la spec), sin preguntar caso por caso:

- Los 4 "para decidir" tocan facturas anteriores al cierre de su cuenta: el histórico excluye cuentas cerradas → no
  se tocan. En la operación diaria quedan en el renglón del extracto como hasta ahora.
- Las 5 propuestas (Sancor, Jáuregui, Cooperativa: manda el portal; Allianz: dólares) → el histórico excluye
  proveedores con resumen propio y cuentas en dólares → no se aplican.
- Las 17 imputaciones → entran al histórico, por lotes, con backup y control de saldo antes = después.
