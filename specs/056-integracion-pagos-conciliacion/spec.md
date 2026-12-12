# Feature Specification: Integración de pagos, conciliación bancaria, tarjetas y cuentas corrientes

**Feature Branch**: `main` (sin rama propia; carpeta `specs/056-integracion-pagos-conciliacion`)

**Created**: 2026-12-11

**Status**: Draft

**Input**: User description: "Integración automática de conciliaciones bancarias, órdenes de pago, pagos de tarjetas y cuentas corrientes. Hoy son módulos independientes: un movimiento en uno no impacta en los otros. Se quiere que queden integrados y más automatizados: un movimiento registrado en cualquiera de ellos se refleje automáticamente en los demás, sin cargas duplicadas ni vínculos manuales repetidos. Respetar reglas acordadas: no romper saldos, el resumen del proveedor manda, pago a vencidas primero, US$ al TC del comprobante, cierre al centavo, nada se cuadra sin documento."

## Contexto

Hoy cada pieza se trabaja por separado y el mismo hecho económico (un pago) se registra o se vincula varias veces:

- **Conciliación de Tesorería** (023/026): se vincula cada renglón del extracto con un documento o pago.
- **Órdenes de pago** (046): se emite la orden, se carga el recibo, y el pago se marca aparte.
- **Tarjetas** (008/009/034): se carga el resumen, se concilian sus líneas con comprobantes, y el débito del pago del resumen se concilia de nuevo en el banco.
- **Cuentas corrientes** (004/019/032): las aplicaciones de pagos a facturas se hacen en otra pantalla y a veces quedan distintas de lo conciliado en el banco.

El resultado son vínculos repetidos, diferencias entre módulos que aparecen recién en las auditorías (031, 035, 036) y trabajo manual que se repite todos los meses.

## Clarifications

### Session 2026-12-11

- Q: ¿Automático o propuesto? → A: Se aplica directo y se revisa después en la lista.
- Q: ¿Qué hacer con lo histórico? → A: Se reprocesa también lo histórico, con backup y de forma sistemática.
- Q: ¿Qué pasa al desconciliar o borrar algo que ya propagó? → A: Se revierte automáticamente en todos los módulos.
- Revisión de especialistas (13 agentes) y OK de Sergio, mismo día:
  - Deshacer: automático salvo que toque una cuenta cerrada o un documento modificado después; ahí frena y muestra qué tocaría para confirmar.
  - Histórico: no se tocan las imputaciones vigentes ni se reactivan anuladas; solo se agregan los vínculos faltantes (orden↔movimiento, comprobante↔orden, medio↔renglón); se excluyen cuentas cerradas y de proveedores con resumen propio; control de saldo por factura antes = después.
  - Se proponen (no se aplican solos): ND/NC por diferencia de cambio, retenciones sin certificado y pagos de proveedores con resumen propio.
  - ND/NC por diferencia de cambio: impactan el costo por cultivo **en pesos** (siguen la imputación de la factura original) y **no** el costo en US$.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Conciliar el banco cierra el pago en todos lados (Priority: P1)

Sergio concilia en el extracto un débito por transferencia a un proveedor. Si existe la orden de pago de ese proveedor por ese importe, la orden queda pagada con fecha del débito, y el pago queda aplicado en la cuenta corriente del proveedor a las facturas que la orden cancelaba. No hace falta abrir la orden ni la cuenta corriente.

**Why this priority**: es el movimiento más frecuente y hoy el que más se repite a mano (tres pantallas para un solo pago).

**Independent Test**: con una orden de pago emitida e impaga y su débito en el extracto, conciliar el débito y verificar que la orden figura pagada y la cuenta corriente aplicada, sin otra acción.

**Acceptance Scenarios**:

1. **Given** una orden de pago emitida por $X a un proveedor, impaga, **When** se concilia un débito del extracto por $X con ese proveedor, **Then** la orden queda pagada con la fecha y el medio del débito y sus facturas quedan canceladas en la cuenta corriente, al centavo.
2. **Given** un débito a un proveedor sin orden de pago, **When** se concilia, **Then** el pago se aplica en la cuenta corriente siguiendo las reglas acordadas (resumen del proveedor si existe; si no, facturas vencidas más viejas primero) y queda en la lista de revisión.
3. **Given** dos órdenes impagas del mismo proveedor por el mismo importe, **When** se concilia el débito, **Then** el sistema no elige solo: pide indicar cuál orden se pagó.

---

### User Story 2 - Pagar el resumen de tarjeta cierra la deuda de la tarjeta (Priority: P1)

Llega al extracto el débito del pago de un resumen de tarjeta (Visa Galicia, Corporativa Nación, AgroNación). Al conciliarlo, el resumen queda pagado y la deuda de la tarjeta en su cuenta corriente se cancela; los consumos del resumen ya vinculados a facturas dejan esas facturas pagadas en la cuenta corriente de cada proveedor.

**Why this priority**: hoy el pago del resumen, la deuda de la tarjeta y las facturas de los comercios se trabajan en tres lugares distintos y es donde más diferencias aparecieron (034, 025).

**Independent Test**: con un resumen cargado y sus consumos vinculados, conciliar el débito del pago y verificar el resumen pagado, la cuenta de la tarjeta en cero para ese resumen y las facturas de los comercios canceladas.

**Acceptance Scenarios**:

1. **Given** un resumen cargado con total $X, **When** se concilia en el banco un débito "pago tarjeta" por $X, **Then** el resumen queda pagado y la deuda de la tarjeta por ese resumen queda en cero.
2. **Given** un pago parcial o el pago mínimo, **When** se concilia, **Then** el resumen queda con saldo pendiente visible (no se cuadra) y pasa al resumen siguiente como saldo anterior.
3. **Given** una línea del resumen vinculada a una factura, **When** el resumen se paga, **Then** esa factura queda cancelada en la cuenta corriente del comercio con fecha de pago del resumen.

---

### User Story 3 - eCheqs y pagos en camino quedan pendientes hasta el extracto (Priority: P2)

Se emite una orden de pago con eCheq o transferencia diferida. La orden queda "pagada, pendiente de acreditar" y la factura figura cancelada en la cuenta corriente del proveedor, pero el movimiento bancario queda esperando. Cuando el débito aparece en el extracto, se concilia solo con la orden.

**Why this priority**: elimina el seguimiento manual de los pagos en camino (hoy en la carpeta Cuentas a pagar y en Facturas a pagar).

**Independent Test**: emitir una orden con eCheq, verificar que figura como pendiente de acreditar; importar un extracto con ese débito y verificar que se concilia solo.

**Acceptance Scenarios**:

1. **Given** una orden con eCheq n.º N por $X y fecha de pago F, **When** se importa un extracto con el débito del eCheq N, **Then** el débito queda conciliado con la orden sin intervención.
2. **Given** un eCheq que no aparece en el extracto 15 días después de su fecha de pago, **When** se abre Tesorería, **Then** figura en la lista de pagos en camino demorados.

---

### User Story 4 - Una sola lista de lo que el sistema hizo solo y lo que falta (Priority: P2)

Después de importar un extracto o un resumen, Sergio ve en una pantalla todo lo que se propagó automáticamente (qué orden se pagó, qué facturas se aplicaron, qué resumen se canceló) y todo lo que quedó pendiente con el motivo, para revisarlo y deshacer si algo no corresponde.

**Why this priority**: regla acordada: toda carga automática se muestra para revisión; sin esto la automatización no se puede controlar.

**Independent Test**: importar un extracto con movimientos que propagan y otros que no, y verificar que la lista muestra los dos grupos con su motivo.

**Acceptance Scenarios**:

1. **Given** un extracto importado, **When** se abre la revisión, **Then** cada movimiento figura como "aplicado" (con sus efectos en cada módulo) o "pendiente" (con el motivo: sin documento, varias opciones, no cierra al centavo).
2. **Given** un movimiento aplicado, **When** Sergio lo deshace, **Then** se revierten juntos sus efectos en todos los módulos y los saldos quedan como antes.

---

### User Story 5 - Coherencia entre módulos verificable (Priority: P3)

Un control muestra, por proveedor, tarjeta y cuenta bancaria, si lo conciliado en el banco, lo pagado en órdenes y lo aplicado en la cuenta corriente coinciden, y lista las diferencias.

**Why this priority**: reemplaza las auditorías puntuales (031, 035) por un control permanente.

**Independent Test**: provocar una diferencia (un pago aplicado en la cuenta corriente sin débito conciliado) y verificar que el control la muestra.

**Acceptance Scenarios**:

1. **Given** un proveedor sin diferencias, **When** se corre el control, **Then** figura coherente.
2. **Given** un pago aplicado en la cuenta corriente sin movimiento de banco, caja o tarjeta, **When** se corre el control, **Then** figura como diferencia con el documento involucrado.

### Edge Cases

- Un débito que paga varias órdenes o varias facturas de distintos proveedores (pago agrupado).
- Una orden pagada con varios medios (parte transferencia, parte eCheq, parte retenciones).
- Pagos en US$ o facturas en US$ pagadas en pesos: aplicar al TC del comprobante y generar la diferencia de cambio como ND/NC, nunca al TC del día.
- Retenciones de Ganancias o IIBB que forman parte del pago pero no pasan por el banco.
- El débito llega por un importe distinto al de la orden (comisión, redondeo): no se cuadra; queda pendiente con la diferencia a la vista.
- Movimientos en cuentas ya cerradas (036): la propagación no puede modificar una cuenta cerrada sin avisar.
- Proveedor con resumen propio (Bayá Casal, Cargill, Lartirigoyen): la aplicación sigue el resumen del proveedor, no un orden automático.
- Desconciliar o borrar en un módulo un movimiento que ya propagó a otros.
- Débitos de tarjeta de un socio pagados por la empresa (cuenta de socio).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Un pago debe registrarse una sola vez; extracto, orden de pago, resumen de tarjeta y cuenta corriente deben mostrar ese mismo pago, no copias que puedan diferir.
- **FR-002**: Al conciliar un movimiento bancario con una orden de pago, el sistema debe marcar la orden como pagada (fecha, medio, importe) y aplicar el pago en la cuenta corriente del proveedor a las facturas de la orden.
- **FR-003**: Al conciliar un débito de pago de resumen de tarjeta, el sistema debe marcar el resumen como pagado (total o parcial) y cancelar esa deuda en la cuenta corriente de la tarjeta.
- **FR-004**: Al pagarse un resumen, las facturas vinculadas a sus líneas deben quedar canceladas en la cuenta corriente de cada comercio.
- **FR-005**: Una orden pagada con medio diferido (eCheq, transferencia programada) debe quedar pendiente de acreditar y conciliarse sola cuando el débito aparezca en el extracto, identificándolo por número de eCheq o referencia.
- **FR-006**: La aplicación a facturas debe seguir, en este orden: las facturas indicadas en la orden; si no hay orden, el resumen del proveedor cuando existe; si no, las facturas vencidas más viejas primero.
- **FR-007**: Nada se aplica por aproximación: el sistema propaga solo con coincidencia única y al centavo; cualquier otro caso queda pendiente con el motivo visible.
- **FR-008**: Documentos o pagos en US$ deben aplicarse al TC del comprobante, con la diferencia como ND/NC documentada.
- **FR-009**: Ningún movimiento puede cuadrarse con un ajuste sin documento sin aprobación explícita de Sergio.
- **FR-010**: Cada propagación automática debe quedar en una lista de revisión con sus efectos en cada módulo, y poder deshacerse como una unidad.
- **FR-011**: Deshacer o desconciliar en cualquier módulo debe revertir los efectos en los otros de forma consistente, salvo que toque una cuenta cerrada o un documento modificado después de la propagación (ahí frena, muestra qué tocaría y pide confirmación); en el caso normal: se revierte automáticamente en todos los módulos afectados, como una unidad, y la reversión queda registrada en la lista de revisión.
- **FR-012**: La propagación no debe modificar una cuenta cerrada (036) sin avisar; esos casos van a pendientes.
- **FR-013**: Un control permanente debe mostrar, por proveedor, tarjeta y cuenta bancaria, las diferencias entre banco, órdenes, tarjetas y cuentas corrientes.
- **FR-014**: Los saldos de cada cuenta deben ser iguales antes y después de activar la integración, al centavo, para todo lo ya conciliado.
- **FR-018**: Quedan fuera de la aplicación automática (van a pendientes con motivo): consignatarios, pastaje y Complemento B (compensaciones sin banco), canjes y liquidaciones de granos, débitos de socios, aseguradoras con más de una cuenta (Sancor) y eCheqs sin número en el extracto.
- **FR-019**: ND/NC por diferencia de cambio, retenciones sin certificado y pagos a proveedores con resumen propio se proponen y Sergio los confirma; nunca se crean solos.
- **FR-020**: Una ND/NC por diferencia de cambio sigue la imputación (cultivo, campaña, rubro) de la factura que ajusta: cambia el costo en pesos y no el costo en US$.
- **FR-021**: En tarjetas, la factura del comercio se cancela por su línea del resumen; el pago del resumen solo cancela la deuda con la tarjeta; un pago mínimo o parcial nunca cancela facturas de comercios.
- **FR-022**: Un mismo pago no puede aplicarse dos veces al mismo documento, y un mismo evento no puede propagar dos veces.
- **FR-023**: Antes de grabar automáticamente, una corrida de un mes completo en modo solo-mostrar.
- **FR-017**: Lo histórico también se reprocesa para unificar los vínculos existentes con el mismo criterio, de forma sistemática (por reglas, no cuenta por cuenta a mano), con backup previo de los datos y sin modificar imputaciones vigentes ni reactivar anuladas (solo agrega vínculos faltantes), excluyendo cuentas cerradas y de proveedores con resumen propio, y comparando antes/después al centavo el saldo de cada factura y el costo por cultivo y campaña; cualquier cuenta que cambiaría queda sin aplicar y se lista como excepción.
- **FR-015**: Las propagaciones automáticas se aplican directamente, sin confirmación, cuando la coincidencia es única y al centavo; Sergio las revisa después en la lista (FR-010).
- **FR-016**: Las pantallas no deben mostrar datos internos (identificadores, códigos de vínculo); solo proveedor, documento, fecha, importe y estado.

### Key Entities

- **Pago**: hecho único de cancelación de deuda; tiene fecha, importe, moneda, medio (transferencia, eCheq, cheque, tarjeta, efectivo, retención) y contacto. Se ve desde todos los módulos.
- **Movimiento bancario**: renglón del extracto; se concilia contra uno o varios pagos.
- **Orden de pago**: indica qué facturas se pagan y con qué medios; sus medios generan pagos.
- **Resumen de tarjeta**: deuda de la tarjeta con el banco; su pago es un pago; sus líneas se vinculan a facturas de comercios.
- **Aplicación**: asignación de un pago a una o varias facturas en la cuenta corriente.
- **Propagación**: registro de lo que el sistema hizo solo a partir de un movimiento, con sus efectos en cada módulo, revisable y reversible.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un pago con orden y débito en el extracto se cierra en los tres lugares con una sola acción (la conciliación), contra tres hoy.
- **SC-002**: Al menos el 80% de los débitos de un extracto mensual a proveedores con orden de pago y de los pagos de resúmenes de tarjeta se propagan sin intervención.
- **SC-003**: El control de coherencia muestra cero diferencias nuevas entre banco, órdenes, tarjetas y cuentas corrientes en los meses posteriores a la activación.
- **SC-004**: Ningún saldo de cuenta cambia al activar la integración (comparación antes/después al centavo en todas las cuentas).
- **SC-006**: Lo histórico queda reprocesado con los vínculos unificados en todas las cuentas cuyo saldo no cambia, con las excepciones listadas.
- **SC-007**: El costo por cultivo y campaña en US$ no cambia por la integración; en pesos cambia solo por las ND/NC de diferencia de cambio confirmadas.
- **SC-005**: Todo lo propagado automáticamente se puede revisar y deshacer desde una sola pantalla.

## Assumptions

- Alcance: Giamigli de Bolívar (bancos Galicia, BNA, ICBC, Supervielle; tarjetas Visa Galicia, Corporativa Nación, AgroNación; cajas de efectivo). Las cuentas de socios siguen sus reglas actuales (021, cuenta de socio = oficial).
- Las cobranzas (ventas de granos y hacienda) quedan fuera de la primera etapa; el mismo mecanismo se extiende después.
- Siguen vigentes las reglas de 036: el resumen del proveedor manda, cierre al centavo, no romper saldos, no reabrir cuentas cerradas sin aviso.
- Se reutilizan los módulos existentes (Tesorería, Órdenes de pago, Tarjetas, Cuentas corrientes); no se crea un módulo nuevo para el usuario, sino que los actuales dejan de ser independientes.
- La importación de extractos y resúmenes ya existente (013, lectores de tarjeta) es la entrada de los movimientos.
