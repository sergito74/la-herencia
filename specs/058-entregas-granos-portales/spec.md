# Especificación: Entregas de granos desde los portales de los acopiadores

> Acopiadores: Cargill, Guazzaroni, Bayá Casal y Lartirigoyen. Campaña y cultivo: por grano y fecha.

**Carpeta**: `specs/058-entregas-granos-portales`  
**Creada**: 22/12/2026  
**Estado**: Lista para planificar  
**Origen**: pedido de Sergio del 22/12/2026. Las entregas se graban en `[Datos Cosecha]` y el alcance empieza en la campaña 2026/27.

## Escenarios de usuario y pruebas

### Historia 1: Traer las entregas de Cargill y Guazzaroni a Datos Cosecha (Prioridad: P1)

Sergio pide leer las entregas de los portales, o la lectura corre con la rutina de documentos nuevos. El sistema trae cada descarga hecha en Cargill y en Guazzaroni desde la campaña 2026/27. Por cada descarga que no esté cargada, agrega un renglón de cosecha con estos datos:
- fecha;
- carta de porte / CTG como recibo;
- kilos brutos;
- descarga y merma;
- kilos a liquidar;
- destino o planta;
- comprador.

**Por qué esta prioridad**: hoy la cosecha se carga a mano y la última carga es de mayo de 2026. Sin estas entregas, Resultado de cultivo queda incompleto.

**Prueba independiente**: leer los dos portales. Cada entrega 2026/27 del portal aparece una sola vez en Datos Cosecha, con los mismos kilos que el portal.

**Escenarios de aceptación**:
1. **Dado** una descarga en el portal que no está en el sistema, **cuando** se leen las entregas, **entonces** se agrega un renglón con sus kilos, fecha, carta de porte, destino y comprador.
2. **Dado** una descarga que ya se leyó antes, **cuando** se vuelven a leer las entregas, **entonces** no se duplica.
3. **Dado** una descarga que ya estaba cargada a mano (misma fecha, comprador y kilos, sin carta de porte), **cuando** se leen las entregas, **entonces** no se agrega otra. Se completa la carta de porte en el renglón existente.
4. **Dado** una descarga de una campaña anterior a 2026/27, **entonces** no se trae.

---

### Historia 2: Revisar las entregas nuevas antes de darlas por buenas (Prioridad: P1)

Después de cada lectura, una pantalla muestra las entregas agregadas, con la campaña y el cultivo asignados. Sergio puede:
- corregir la campaña o el cultivo;
- quitar una entrega mal asignada.

**Por qué esta prioridad**: lo pide la regla de revisión de cargas automáticas.

**Prueba independiente**: después de una lectura con entregas nuevas, la lista muestra exactamente esas entregas, y cada corrección queda grabada.

**Escenarios de aceptación**:
1. **Dado** que una lectura agregó entregas, **entonces** aparecen en la lista para revisar, con los datos del portal y la imputación propuesta.
2. **Dado** que Sergio cambia la campaña o el cultivo de una entrega, **entonces** Resultado de cultivo refleja el cambio.

---

### Historia 3: Ver cuánto grano queda en cada acopio (Prioridad: P2)

Una pantalla, por campaña, grano y acopiador, muestra:
- los kilos entregados;
- los kilos liquidados en LPG;
- la diferencia, es decir, el grano sin vender que sigue en el acopio.

**Por qué esta prioridad**: sirve para decidir ventas y controlar al acopiador, pero no es necesaria para registrar la cosecha.

**Prueba independiente**: para un grano y un acopiador, la diferencia coincide con la suma de entregas menos la suma de kilos liquidados.

**Escenarios de aceptación**:
1. **Dado** entregas y liquidaciones de soja en Cargill, **entonces** el saldo es entregado menos liquidado y se puede abrir hasta cada carta de porte y cada LPG.
2. **Dado** que una liquidación supera lo entregado, **entonces** se marca la diferencia para revisarla. No se corrige sola.

---

### Casos límite

- La carta de porte se anula o se corrige en el portal después de leída: se actualiza el renglón y se avisa en la lista de revisión.
- El portal no responde o la sesión vence: no se graba nada parcial y se informa que la lectura no se completó.
- Una entrega va a una planta de un tercero, pero la factura o liquidación la emite el acopiador: el comprador es el acopiador.
- Un grano que no tiene cultivo sembrado en la campaña: queda sin imputar y se marca en la revisión.
- Lo que va a silo no está en ningún portal y sigue cargándose a mano.

## Requisitos

### Requisitos funcionales

- **FR-001**: El sistema DEBE leer las entregas de los portales de Cargill, Guazzaroni, Bayá Casal y Lartirigoyen en modo solo lectura, con la autorización que ya existe para esos portales.
- **FR-002**: DEBE traer solo las entregas de la campaña 2026/27 en adelante.
- **FR-003**: Cada entrega DEBE grabarse como renglón de Datos Cosecha, con los mismos campos que usa la carga manual. Así Resultado de cultivo y Forrajes la toman sin cambios.
- **FR-004**: DEBE evitar duplicados:
  - por carta de porte / CTG;
  - contra cargas manuales que coincidan en fecha, comprador y kilos.
- **FR-005**: DEBE asignar la campaña y el cultivo de cada entrega por grano y fecha: la entrega va a la campaña en curso de ese grano (decisión de Sergio, 22/12/2026).
- **FR-006**: Los kilos del portal son el dato correcto: la entrega queda confirmada sola. Solo van a revisión las que el portal no deja imputar con certeza (soja primera/segunda, grano sin cultivo o campaña, neto sin mermas informado). Toda entrega se puede corregir o quitar desde «Todas» (decisión de Sergio, 22/12/2026).
- **FR-007**: DEBE mostrar, por campaña, grano y acopiador, los kilos entregados, los liquidados en LPG y el saldo en el acopio.
- **FR-008**: Las pantallas NO DEBEN mostrar nada interno (procesos, avisos técnicos ni identificadores de sistema).
- **FR-009**: Los acopiadores alcanzados son Cargill, Guazzaroni, Bayá Casal y Lartirigoyen (decisión de Sergio, 22/12/2026).
- **FR-010**: Toda escritura DEBE ir a la base de trabajo WC.

### Entidades clave

- **Entrega (renglón de Datos Cosecha)**: una descarga en un acopio. Tiene fecha, carta de porte, kilos brutos, descarga, kilos a liquidar, destino, comprador, campaña y cultivo.
- **Acopiador**: el comprador o depositario del grano, con su portal.
- **Liquidación (LPG)**: la venta que consume kilos entregados, y que ya se lee en Ventas de granos.

## Criterios de éxito

- **SC-001**: El 100% de las entregas 2026/27 que muestran los portales de los cuatro acopiadores está en Datos Cosecha, sin duplicados.
- **SC-002**: Los kilos por grano y acopiador coinciden con el portal al kilo.
- **SC-003**: Sergio revisa las entregas nuevas de una lectura en menos de 5 minutos.
- **SC-004**: El saldo en acopio por grano coincide con el que informa cada acopiador.

## Supuestos

- Los dos portales muestran las entregas con su carta de porte y sus kilos. Si alguno no lo hace, se usa el comprobante de descarga que publique.
- "Descarga" es el neto descargado y "Cantidad a liquidar" es el neto después de mermas, igual que en la carga manual.
- La lectura se suma a la rutina de documentos nuevos de la bóveda y también se puede pedir a mano.
- Las entregas cargadas a mano antes de 2026/27 no se tocan.
