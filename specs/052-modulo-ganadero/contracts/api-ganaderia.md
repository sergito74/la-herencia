# Contrato API: /api/ganaderia (etapa 1)

Todas las respuestas usan camelCase. Los importes son números con 2 decimales; la moneda va explícita en la respuesta. Las escrituras exigen el rol admin.

## GET /api/ganaderia/resultado
**Parámetros:**

| Parámetro | Valores | Default |
|---|---|---|
| `vista` | `ejercicio` \| `campania` | `ejercicio` |
| `moneda` | `ARS` \| `USD` | `USD` |
| `desde`, `hasta` | etiquetas de ejercicio ("2025/26") o de campaña | — |
| `establecimiento` | id | todos |

**Respuesta:**
```json
{ "vista": "ejercicio", "moneda": "USD", "conversion": "TC del comprobante",
  "periodos": [{"clave": "2025/26", "desde": "2025-04-01", "hasta": "2026-03-31", "sinInventario": true}],
  "filas": [{"rubro": "Terneros", "grupo": "Ventas", "valores": {"2025/26": 12345.67}, "abreDetalle": true}],
  "indicadores": {"2025/26": {"haGanaderas": 230.4, "margenBruto": 0, "mbHa": 0, "ev": 0, "evHa": 0, "kgVendidos": 0}},
  "avisos": [{"periodo": "2025/26", "texto": "Falta el stock al cierre"}] }
```
- **Grupos (orden de la planilla):** Ventas (por categoría, con A/B/total), Comercialización, Pastaje, Directos, Sanidad, Alimentación (incluye forrajes y amortización de pasturas), Margen bruto.
- **Sin dato:** cuando no hay datos el valor es `null` y la UI muestra "—".

## GET /api/ganaderia/resultado/detalle
**Parámetros reales:** `grupo`, `rubro`, `periodo` (etiqueta) y `vista`; opcional `establecimiento`.

**Respuesta:** `{items: [{fecha, documento, contacto, importe, enlace}]}` (corregido 27/11/2026 al código y a la pantalla; prueba en `test_api_resultado.py`). Un rubro sin datos devuelve `items: []`. El campo `enlace` lleva a `/compras/{id}/editar`, `/ventas/hacienda/{id}` o la orden.

## GET /api/ganaderia/superficie?periodo=
Respuesta: `[{lote, superficie, mesesGanaderos, haEfectivas, origen: "plan"|"orden"|"calendario"|"ajuste"}]` y el total.

## GET /api/ganaderia/stock?fecha=&establecimiento=&dueno=propia|terceros|todos
Respuesta: `{fecha, base: {fecha, origen}, categorias: [{categoria, cabezas, kg, dueno, establecimiento}], sinExplicar: [{categoria, diferencia}]}`

## GET /api/ganaderia/movimientos?desde=&hasta=&tipo=&categoria=&establecimiento=
**Respuesta:** filas paginadas (máx. 500) con fecha, tipo, categoría, cabezas, kg, kgEstimado, dueño, establecimiento, fuente y enlace.

## POST /api/ganaderia/movimientos (admin)
**Body:** `{fecha, tipo, categoria, categoriaDestino?, cabezas, kg?, dueno?, establecimiento, causa?, motivo?}`

| Respuesta | Cuándo |
|---|---|
| 201 | movimiento guardado |
| 409 | la existencia quedaría negativa y no viene `confirmar: true` |
| 422 | `AjusteRecuento` sin motivo |

Las ventas no se cargan por acá: el movimiento de una venta lo crea Ventas de hacienda.

## POST /api/ganaderia/movimientos/{id}/anular (admin)
**Body:** `{motivo}`. Los movimientos de venta no se anulan acá: se corrigen editando la venta.

## GET /api/ganaderia/recuentos · POST /api/ganaderia/recuentos (admin)
- **Body:** `{fecha, establecimiento, origen, detalle: [{categoria, dueno?, cabezas, kgPromedio?}]}`
- **Respuesta:** la diferencia contra la existencia teórica.

## GET /api/ganaderia/controles · POST /api/ganaderia/controles/correr
- **Respuesta:** `{corrido, grupos: [{grupo, items: [{tipo, clave, texto, enlace}]}], aceptados: [...]}`
- **Grupos:** Ventas, Consignatarios, Stock, Pastaje, Imputación.

## POST /api/ganaderia/controles/aceptar (admin) · POST /api/ganaderia/controles/aceptados/{id}/quitar (admin)
Body de aceptar: `{tipo, clave, motivo}`.

## GET|PUT /api/ganaderia/configuracion/{categorias|alias|rubros|forrajes|calendario|superficie}
Hacen CRUD acotado. El PUT exige admin.

## Cambios en contratos existentes
- `GET /api/flujo-caja/por-rubro`: agrega el parámetro opcional `centroCosto`.
- `GET /api/resultado-cultivo/*`: deja de devolver los cultivos con `EsGanaderia=1`.


---

# Etapa 2 (27/11/2026)
Las escrituras van en una transacción con bloqueo (FR-024). Los mensajes de error están en palabras de negocio, sin ids ni términos internos.
- **409:** el dato cambió o falta confirmar.
- **422:** falta un dato.

## Valuación al cierre
`{ejercicio}` es el **año de inicio** del ejercicio (2025 = 2025/26), un entero entre 2000 y 2100. Se cambió de la etiqueta "2025/26" porque la barra no viaja bien en la ruta (27/11/2026).

### GET /api/ganaderia/cierre/{ejercicio}
Devuelve la valuación vigente (`estado`, `origen`) o el borrador calculado: `{categorias: [{categoria, cabezas, kgCab, kgEstimado, precioKg, fuente, fechaDato, corregido, valorNeto, valorUSD}], pctGastosVenta, tcBna, produccionUSD, tenenciaUSD, diferenciaInventario, huellaStock, avisos: []}`.

### POST /api/ganaderia/cierre/{ejercicio}/precios/leer (admin)
- Lee Cañuelas y ESyC y guarda el respaldo. La descarga ocurre fuera del bloqueo; los insumos (mapeo y kg/cabeza) se revalidan bajo el bloqueo (FR-024) y si cambiaron devuelve **409** («volvé a leer»), sin tocar la red.
- Releer las mismas páginas es idempotente (FR-026/TEC-015): no duplica el respaldo, no crea filas de precio nuevas si la vigente ya es idéntica y registra la lectura una sola vez por ejercicio y contenido en `GanImportacion`.
- **Respuesta:** `{leidos: [...], noLeidos: [{categoria, mensaje}]}`. Una página que no se pudo leer no es un error HTTP; viene en `noLeidos`.

### PUT /api/ganaderia/cierre/{ejercicio}/precios/{idCategoria} (admin)
- **Body:** `multipart/form-data` con `precioKg`, `fechaDato`, `motivo?` y `respaldo?` (archivo adjunto).
- Exige motivo si corrige un precio leído, y respaldo (adjunto) si no hay lectura previa. Sin respaldo cuando falta la lectura: **422**.

### POST /api/ganaderia/cierre/{ejercicio}/confirmar (admin)
- **Body:** `{huellaStock}`.

| Respuesta | Cuándo |
|---|---|
| 200 | valuación confirmada |
| 409 | las cabezas cambiaron desde la vista previa (vienen las diferencias), o la valuación ya está confirmada (solo se reconfirma si quedó "a reconfirmar") |
| 422 | falta precio con fuente en alguna categoría |

## Sanidad
- **GET|PUT /api/ganaderia/sanidad/productos** (admin): incluye la carencia.
- **GET|POST /api/ganaderia/sanidad/frascos** (admin o campo): devuelve las dosis disponibles.
- **GET|PUT /api/ganaderia/sanidad/plan/{ejercicio}** (admin) y **GET /api/ganaderia/sanidad/requerimiento?campania=**: dosis necesarias = stock × plan − dosis vigentes.

### POST /api/ganaderia/sanidad/aplicaciones (admin, campo)
- **Body:** `{fecha, establecimiento, idFrasco, detalle: [{categoria, dueno, cabezas}], motivoVencido?, confirmar?}`.

| Respuesta | Cuándo |
|---|---|
| 201 | `{idAplicacion, dosis, bajaStock: true/false}` |
| 409 | stock o dosis del frasco negativos sin `confirmar` |
| 422 | frasco vencido sin motivo |

### POST /api/ganaderia/sanidad/aplicaciones/{id}/anular (admin)
- **Body:** `{motivo}`. Anula también la baja de stock.

### Trabajos veterinarios, observados y actas
- **GET|POST /api/ganaderia/sanidad/trabajos** (admin, campo): `idCompra` se elige de `GET /api/ganaderia/sanidad/facturas-veterinario` (lista tildable).
- **GET|POST /api/ganaderia/sanidad/observados** (admin, campo).
- **POST /api/ganaderia/sanidad/actas/previsualizar** · **/confirmar** (admin): importación con huella (FR-026).
  - **Respuesta:** `{nuevos, existentes, incompletos, filas: [{estado, fundamento}]}`.
  - Reintentar el mismo archivo devuelve la carga original con `reprocesado: true`.

### GET /api/ganaderia/sanidad/avisos
Frascos vencidos o por vencer, campaña oficial próxima o atrasada, productos sin carencia y recuperos a facturar.

## Conciliación
### GET /api/ganaderia/conciliacion-flujo?ejercicio=
`{partidas: [{concepto, importe, origen}], flujoEsperado, flujoCentro, diferencia, aproximado: true}`.

## Cambios en contratos existentes
- **POST/PUT de ventas de hacienda:** puede responder `avisos: [{tipo: "carencia", ...}]`. Seguir exige `motivoCarencia`.
- **GET /api/ganaderia/resultado:** `valuacion: "confirmada" | "estimada"` por ejercicio.
- **Autenticación:** el rol `Campo` recibe 403 fuera de `/api/ganaderia/sanidad/*`, `/api/ganaderia/recuentos` y `/api/stock/existencias/recuento/carga/*` (recuento de agroquímicos desde el celular: `POST .../carga/previsualizar` y `.../carga/aplicar`, body `{fecha, motivo, renglones: [{idProducto, cantidad, unidad}]}`).
