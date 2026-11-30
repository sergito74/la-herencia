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
- **GET /api/ganaderia/establecimientos** (admin, campo, veterinario o lectura): catálogo `{items: [{id, nombre}]}` de establecimientos para selección por nombre en aplicaciones y actas (mismo formato que `GET /api/ganaderia/categorias`).
- **GET /api/ganaderia/sanidad/productos** (admin, campo, veterinario o lectura): lista con la carencia (requerida también para el alta de frascos por Campo); **PUT /api/ganaderia/sanidad/productos/{idProducto}** (admin) crea o actualiza uno.
- **GET|POST /api/ganaderia/sanidad/frascos** (admin o campo): devuelve las dosis disponibles.
- **GET|PUT /api/ganaderia/sanidad/plan/{ejercicio}** (admin) y **GET /api/ganaderia/sanidad/requerimiento?campania=**: dosis necesarias = stock × plan − dosis vigentes.
  - `{ejercicio}` es el año de inicio (2025 = 2025/26).
  - **GET** → `{ejercicio, renglones: [{idPlan, idCategoria, categoria, mes, idProducto, producto, dosisPorCabeza, obligatoria}], campanias: [{idCampaniaOficial, periodo, desde, hasta}], periodos: ["otoño","primavera"]}`. El plan va por categoría, mes y producto, con `Obligatoria`; las fechas de campaña oficial se cargan del acta (no son fijas).
  - **PUT** (admin) reemplaza el plan y las campañas del ejercicio en una sola transacción con bloqueo. **Body:** `{renglones: [{idCategoria, mes (1-12), idProducto, dosisPorCabeza (> 0), obligatoria?}], campanias: [{periodo ∈ otoño|primavera, desde, hasta}]}`. 422 si el mes está fuera de rango, la dosis no es positiva, falta la categoría/producto, el período no es válido o `desde > hasta`.
  - **GET /api/ganaderia/sanidad/requerimiento?ejercicio=&campania=** → `{ejercicio, campania, desde, hasta, fecha, renglones: [{idProducto, producto, unidadDosis, dosisNecesarias, dosisDisponibles, faltante, detalle: [...]}]}`. `fecha` es el corte (hoy por defecto): la fecha a la que se cuenta el stock y desde la que se mide la vigencia de los frascos. `campania` es opcional; sin indicarla se usa la campaña vigente al corte o la próxima a empezar. Sin ninguna campaña configurada con fechas devuelve `{campania: null, aviso, renglones: []}`. **TEC-020:** un frasco solo suma si su vencimiento ≥ max(corte, inicio de la campaña) —se excluye lo que vence antes de abrir— y solo su saldo **positivo** (un frasco sobreaplicado no descuenta del inventario de los demás, pero conserva su trazabilidad). `faltante` nunca es negativo. Para una campaña cuyo período ya terminó se agrega un `aviso` que pide revisar el registro, sin afirmar que no se cerró.
- **POST /api/ganaderia/sanidad/plan/{ejercicio}/importar** (admin): importa el **Plan Sanitario Valorizado** (Excel), con el helper de importaciones (T048). Multipart `archivo` y `confirmar` (bool). Sin `confirmar` es la vista previa y no escribe; devuelve `{ejercicio, conteos: {nuevos, existentes, incompletos, total}, filas: [{fila, estado, fundamento, ...}]}`. Con `confirmar=true` inserta las filas nuevas (las ya cargadas, por categoría+mes+producto, se saltan) y registra la importación por huella SHA-256; reimportar el mismo archivo devuelve la respuesta original con `reprocesado: true`.

### GET /api/ganaderia/sanidad/aplicaciones?incluirAnuladas=&soloSinCarencia=
- Devuelve `{items: [{idAplicacion, fecha, establecimiento, idFrasco, idProducto, producto, carenciaDias, fuenteCarencia, sinCarencia, nota, anulado, usuario}]}`.
- **TEC-030 (Sergio, 30/11/2026):** cada aplicación conserva el plazo (`carenciaDias`) y su fuente (`fuenteCarencia`) vigentes al momento de registrarla. Los registros históricos sin plazo verificable conservan `carenciaDias: null` (`sinCarencia: true`) y pueden filtrarse con `soloSinCarencia=true` para revisión; jamás se imputa el catálogo retroactivamente.

### POST /api/ganaderia/sanidad/aplicaciones (admin, campo)
- **Body:** `{fecha, establecimiento, idFrasco, detalle: [{categoria, dueno, cabezas}], motivoVencido?, confirmar?}`.

| Respuesta | Cuándo |
|---|---|
| 201 | `{idAplicacion, dosis, bajaStock: true/false, recuperoAFacturar, carenciaDias, fuenteCarencia}` |
| 409 | stock o dosis del frasco negativos sin `confirmar` |
| 409 | falta el rubro exacto «Sanidad animal» o está duplicado (configuración inválida): `{mensaje}` en lenguaje de negocio; no se registra ni la aplicación ni la baja |
| 422 | frasco vencido sin motivo |

**TEC-017 (Sergio, 28/11/2026):** la baja de stock por aplicación sanitaria se imputa SIEMPRE al rubro exacto «Sanidad animal» y al centro Ganadería. No hay coincidencia parcial ni alternativa «Pérdidas». Si el rubro falta o es ambiguo, se trata como configuración inválida: aviso de negocio y ninguna escritura de aplicación ni de stock. La hacienda de terceros con producto del propio dueño no necesita rubro ni genera baja.

### PUT /api/ganaderia/sanidad/aplicaciones/{id}/carencia (admin, TEC-030)
- **Body:** `{carenciaDias (>= 0), fuenteCarencia, motivo}` (todos obligatorios; `motivo` ≤ 300, `fuenteCarencia` ≤ 200).
- Corre bajo el mismo bloqueo sanitario (`ganaderia_transaction("sanidad")`). Actualiza el plazo/fuente de esa aplicación puntual y registra trazabilidad inmutable en `GanAplicacionCarenciaHistorial` (valor anterior, valor nuevo, fuente anterior/nueva, motivo, actor y fecha).
- **Respuesta (200):** `{idAplicacion, idHistorial, carenciaDiasAnterior, fuenteCarenciaAnterior, carenciaDias, fuenteCarencia, motivo, usuario, fechaCorreccion}`. 404 si no existe; 422 si está anulada o faltan datos; 403 fuera de admin.

### GET /api/ganaderia/sanidad/aplicaciones/{id}/carencia/historial
- Devuelve `{items: [{idHistorial, idAplicacion, carenciaDiasAnterior, fuenteCarenciaAnterior, carenciaDiasNueva, fuenteCarenciaNueva, motivo, usuario, fechaCorreccion}]}`.

### POST /api/ganaderia/sanidad/aplicaciones/{id}/anular (admin)
- **Body:** `{motivo}` (obligatorio, máx. 255 caracteres: debe entrar en la aplicación y en la baja de stock).
- **Respuesta:** `{idAplicacion, bajaAnulada, bajaYaAnulada}`. Anula también la baja de stock asociada en la misma transacción.
- **TEC-018:** esta es la única vía para anular la baja de motivo reservado «Aplicación sanitaria». El flujo ordinario `POST /api/stock/bajas/{id}/anular` la rechaza con 400 y avisa de anularla desde Sanidad. Si la baja ya estaba anulada de antes (estado previo inconsistente), solo se marca la aplicación y se informa `bajaYaAnulada: true` sin reparar el dato ni volver a tocar el stock.

### Trabajos veterinarios, observados y actas
- **GET|POST /api/ganaderia/sanidad/trabajos** (admin, campo): `idCompra` se elige de `GET /api/ganaderia/sanidad/facturas-veterinario` (lista tildable).
- **GET|POST /api/ganaderia/sanidad/observados** (admin, campo).
- **GET /api/ganaderia/sanidad/trabajos** expone `tipos` (IATF / Tacto / Ecografía / Sangrado / RevisiónToros). Un resultado positivo o negativo no puede superar, por sí solo ni sumados, las cabezas trabajadas (422).
- **POST /api/ganaderia/sanidad/actas/previsualizar** · **/confirmar** (admin): importación de un Excel (columnas Categoría/Cabezas) con huella (FR-026). El encabezado «Categoría» se acepta con o sin tilde.
  - **Respuesta:** `{fecha, establecimiento, tipoArchivo, conteos:{nuevos, existentes, incompletos, total}, filas: [{fila, estado, fundamento, categoria, cabezas}], reprocesado, idImportacion, idActa}`.
  - Reintentar el mismo archivo devuelve la carga original con `reprocesado: true`, **incluida la referencia `idActa`** (TEC-024). No se registra un acta sin ninguna categoría con cabezas válidas.
- **POST /api/ganaderia/sanidad/actas/manual/previsualizar** · **/confirmar** (admin, TEC-024): para el acta real escaneada (PDF o JPEG, casi siempre sin texto). Form `archivo` (PDF/JPEG) + `fecha` + `establecimiento` + `renglones` (JSON `[{categoria, cabezas}]` tipeados y verificados por la persona). Conserva los bytes originales con el acta. Misma huella/idempotencia y misma respuesta que el acta en Excel. Archivo que no sea PDF ni JPEG → 422.
- **GET /api/ganaderia/sanidad/actas** (admin): `{items: [{idActa, fecha, tipoArchivo, renglones, cabezas, anulado}], contraste}` (contraste contra la existencia teórica propia a la fecha del acta).
- **GET /api/ganaderia/sanidad/actas/{id}/archivo** (admin): descarga el archivo original conservado (PDF/JPEG/XLSX). 404 si el acta no tiene archivo guardado.

### GET /api/ganaderia/sanidad/avisos
Frascos vencidos o por vencer, campaña oficial próxima o atrasada, productos sin carencia, aplicaciones sin carencia registrada (`aplicacion_sin_carencia`, TEC-030) y recuperos a facturar.

## Conciliación
### GET /api/ganaderia/conciliacion-flujo?ejercicio=&moneda=
- **Parámetros:** `ejercicio` opcional (año de inicio `"2024"` o etiqueta `"2024/25"`; sin indicar toma el ejercicio actual); `moneda` opcional (`ARS` \| `USD`, default `ARS`). Parámetros inválidos → **422**.
- **Respuesta:** `{ejercicio, anio, desde, hasta, moneda, valuacion: "confirmada"|"estimada"|"sin_stock", partidas: [{concepto, importe, origen}], flujoEsperado, flujoCentro, diferencia, aproximado: true, desgloseDeudas?: {inicio: {vencido, aVencer, sinVencimiento}, cierre: {vencido, aVencer, sinVencimiento}}, avisos: [...]}`.
- Invariantes: `flujoEsperado = Σ partidas.importe`, `diferencia = flujoEsperado − flujoCentro` (siempre visible y sin ajuste), `aproximado` siempre `true`.
- **TEC-027 (Sergio, 30/11/2026):** la partida de deudas mide el saldo real impago a cada corte (incluidas cuotas vencidas), descontando únicamente pagos aplicados por fecha efectiva del movimiento y notas de crédito verificables vinculadas (`CompraDocumentosRelacionados`), conservando moneda y proporcionalidad por centro. El vencimiento solo desglosa `desgloseDeudas` (`vencido`/`aVencer`/`sinVencimiento`). Los pagos del ejercicio sin vínculo a comprobantes o vínculos sin fecha verificable se declaran en `avisos`.

## Cambios en contratos existentes
- **POST/PUT de ventas de hacienda:** si una categoría vendida está en carencia (aplicación propia no anulada cuyo plazo registrado en la aplicación `GanAplicacionSanitaria.CarenciaDias` cumple `fecha + CarenciaDias > fecha_venta`, **TEC-030**: nunca toma retroactivamente el catálogo actual) o tiene una aplicación histórica sin plazo registrado (`CarenciaDias IS NULL` → `tipo: "carencia_desconocida"`, `datoIncompleto: true`) y no se envió `motivoCarencia`, responde **409** `{error: "carencia", requiereMotivoCarencia: true, avisos: [{tipo: "carencia"|"carencia_desconocida", idAplicacion, categoria, producto, fechaAplicacion, carenciaDias, fuenteCarencia, finCarencia, texto}]}`. Reenviando con `motivoCarencia` (≤500) la venta se guarda y el motivo queda registrado de forma atómica con ella (se devuelve en el detalle como `motivoCarencia`). Sin carencia ni dato incompleto, `motivoCarencia` se ignora.
  - **TEC-021 (Sergio, 29/11/2026):** solo dispara el 409 un renglón que es una **salida real de animales** de la categoría. Con la semántica de `categorias.cabezas_y_kg`, se excluyen los renglones en `Pesos` (gasto/ajuste, `esHacienda = false`), los que no mueven cabezas (`cabezas = 0`) y las devoluciones/ajustes con `cabezas < 0`: un ajuste en pesos no debe pedir motivo por compartir tipo con una categoría en carencia. Una venta que mezcla una salida real con un ajuste en pesos de la misma categoría conserva el aviso por la salida.
- **GET /api/ganaderia/resultado:** `valuacion: "confirmada" | "estimada"` por ejercicio.
- **GET /api/ganaderia/stock:** incluye `idDueno` (`null` para propia o `IdContacto` real del tercero, TEC-028) para preservar dueños distintos de una misma categoría en recuentos.
- **POST /api/ganaderia/recuentos:** habilitado para `Administrador` y `Campo` (T083; 403 para `Lectura` y `Veterinario`).
- **Autenticación:** el rol `Campo` recibe 403 fuera de `/api/ganaderia/sanidad/*`, `/api/ganaderia/recuentos` y `/api/stock/existencias/recuento/carga/*` (recuento de agroquímicos desde el celular: `POST .../carga/previsualizar` y `.../carga/aplicar`, body `{fecha, motivo, renglones: [{idProducto, cantidad, unidad}]}`). En Sanidad, las rutas administrativas (`PUT /sanidad/productos/{id}`, `GET|PUT /sanidad/plan/{ej}`, `POST /sanidad/plan/{ej}/importar`, `PUT /sanidad/aplicaciones/{id}/carencia`, `POST .../anular` y `/sanidad/actas/*`) siguen restringidas a `Administrador`.
