# Contrato API: integración de pagos (056)

Prefijo `/api/integracion-pagos`. Respuestas sin datos internos en lo que se muestra (FR-016): los ids viajan para
navegar, la UI muestra proveedor, documento, fecha, importe y estado.

## Uso interno (llamado por los módulos, no desde el navegador)

`propagacion.al_evento(evento, **datos) -> Propagacion` dentro de la transacción del módulo que llama.
Eventos: `conciliar-renglon(medio, idMovimiento)`, `desconciliar-renglon(medio, idMovimiento)`,
`pagar-resumen(idResumen, medio, idMovimiento)`, `emitir-orden(idOrdenPago)`, `anular-orden(idOrdenPago)`,
`echeq-acreditado(medio, idMovimiento, numero)`.

## Endpoints

### `GET /propagaciones?desde&hasta&estado&medio&pagina`
Lista de revisión (US4), también `?documento=&tipo=` para los avisos en orden, resumen y cuenta corriente. Respuesta: `{items, total, porEstado}`, orden: pendientes, propuestas, aplicadas sin revisar. Item: `{idPropagacion, fecha, eventoTexto, origen: {banco, fecha, importe, detalle}, estado, motivo, revisado, efectos: [{efectoTexto, proveedor, documento, importe, moneda, tc, importePesos}]}`. Los ids sirven solo para navegar; la UI no los muestra.

### `GET /propagaciones/{id}/deshacer/vista-previa`
Qué se revertiría en cada módulo, cuentas cerradas afectadas y registros modificados después.

### `POST /propagaciones/{id}/revisado` y `POST /propagaciones/{id}/confirmar` (para `Propuesta`)

### `POST /propagaciones/{id}/deshacer`
Revierte la propagación entera (P3-A). `409` si ya está revertida o algún efecto fue modificado después; `423` si toca una cuenta cerrada y no viene `confirmarCuentaCerrada: true`. Respuesta: la propagación con `estado: "Revertida"`.

### `POST /propagaciones/{id}/reintentar`
Para `Pendiente` después de corregir el dato faltante; vuelve a evaluar las reglas.

### `GET /coherencia?buscar=&desde&hasta`
Búsqueda por nombre de proveedor, tarjeta o banco.

### `GET /coherencia/{tipo}/{id}`
Control (US5): `{coherente: bool, diferencias: [{tipo, documento, fecha, importe, detalle}]}`.

### `GET /pagos-en-camino?demorados=true`
Se muestra dentro de Facturas a pagar; única fuente para deuda a vencer y valores propios. Medios de órdenes sin acreditar; `demorados` = más de 15 días desde la fecha de pago (US3-2).

### Histórico
Sin pantalla nueva: script que reusa los lotes 031 y genera un informe por cuenta (saldo y facturas antes/después, excepciones "a verificar"), revisable en `conciliacion-historico`.

## Errores
`422` regla no cumplida (con motivo legible), `409` conflicto de estado/versión, `423` cuenta cerrada sin confirmación.
