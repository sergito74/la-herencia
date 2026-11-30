# Research: Módulo Ganadero (052)

Decisiones verificadas contra el código y la base WC por los agentes del 25/11/2026 y por Sergio.

## R1. Fuente de los costos ganaderos (FR-003)
- **Decision:** la vista `vw_Gan_Costos` arma los costos ganaderos con tres fuentes:
  - fracciones vigentes de 050 (`VIGENTE_050`, `resultado_cultivo/costos.py:68-73`) marcadas como ganadería o imputadas a un cultivo con `EsGanaderia=1`;
  - el tamiz vigente con destino Ganadería;
  - los renglones con centro 2 fuera del alcance de 050, con las mismas exclusiones `_NO_EN_ALCANCE`/`_PASO_POR_STOCK`.

  Los importes van netos de IVA y de la parte particular (`factor_particular`, `imputacion/progresivo.py:199`).
- **Rationale:** hay 317 renglones con centro 2 imputados a cultivos agrícolas ($6,4 M) y 59 con centro y destino contradictorios. Usar `Det_Compras.IdCentroCostos` daría doble conteo.
- **Alternatives:** centro o destino del renglón (descartada por el doble conteo); un motor de imputación propio (descartado: duplicaría 050).

## R2. Forrajes fuera del Resultado de cultivos (FR-004, FR-005)
- **Decision:** se agrega la columna `EsGanaderia bit` a `Map_CultivoResultado`, en 1 para Avena, Pastura, Maíz diferido, Sorgo, Rye grass y Verdeos. `_cultivos_con_datos` (`resultado.py:207-235`) y la constante VERDEOS de `formularios_access.py` dejan afuera esos cultivos. El costo de producción del forraje pasa entero a Ganadería: verdeos al ejercicio de consumo y pastura amortizada en 4 años por lote, desde `ImputacionPropuestas.IdLote`. El silo o grano propio consumido va a costo de producción (Sergio: no se comercializa fácilmente). `_costo_silo` deja de restarse en cultivos y pasa como costo de alimentación en Ganadería.
- **Rationale:** hoy el resultado agrícola sí incluye los forrajes (2023/24: maíz diferido US$ 9.221, sorgo US$ 12.391).
- **Test:** con una campaña real, el costo agrícola antes menos el costo agrícola después es igual al costo forrajero en Ganadería, al centavo (SC-005).

## R3. Ha ganaderas efectivas (FR-013)
- **Decision:** se replica el método de Sergio (`Estructura/Superficie Campo.xlsx`, "Sup Ganadera 2011/2012"). Por lote y mes del ejercicio, el lote es agrícola si `PlanAgricola` (o una orden) le asigna un cultivo de cosecha y el mes está entre la siembra y la cosecha. En cualquier otro caso es ganadero. Ha efectivas = Σ superficie del lote × meses ganaderos / 12.
- **Fechas:** la siembra sale de la orden de siembra de `Ordenes_Lotes`/`Ordenes_Trabajo` y la cosecha, de `Datos Cosecha`. Si faltan, se usa el calendario típico del cultivo (tabla `GanCalendarioCultivo`, configurable). Valores iniciales tomados de las planillas 2011/12:

  | Cultivo | Fuera del pastoreo |
  |---|---|
  | Soja 1.ª | nov–abr |
  | Soja 2.ª | ene–abr |
  | Maíz | oct–abr |
  | Girasol | oct–mar |
  | Trigo | jun–dic |

- **Rationale:** Sergio (25/11): "los lotes ganaderos están en el plano y en el plan". `PlanAgricola` ya tiene forrajes y agricultura por lote y campaña (2021/22 a 2026/27).
- **Alternative:** el parámetro "415 − agrícolas" que la planilla escribía a mano (descartado: es manual).

## R4. Cabezas y kg de las ventas (FR-009)
- **Decision:** la regla depende de `[Unidad de medida]`:

  | Unidad | Cantidad | Peso Total |
  |---|---|---|
  | Kilos | kg | cabezas |
  | Unidades/Cabezas/toros | cabezas | kg (si > 0) |
  | Pesos | gasto o ajuste, sin hacienda | — |

  Si falta uno de los dos datos, se usa el peso típico de la categoría, con la marca `KgEstimado`. Los pares de anulación y refactura (negativo con su documento par) se netean.
- **Verificado:** PDF de la liquidación 0003-00010318 (2 vacas de 440 kg, una por renglón).

## R5. Conversión a US$ (FR-016): un solo dólar para todos los centros
- **Decision:** una sola regla para Agricultura, Ganadería y Administración. Es la que ya usa `resultado_cultivo/costos.py` (`_USD_SQL`):
  - US$ → su TC;
  - pesos → `[Dolar BNA].Comp_Divisa` (BNA comprador divisa) de la fecha;
  - "Ajusta TC" → 0.

  Se centraliza en `src/features/cotizaciones/dolar_gestion.py`: una función SQL/Python que usan resultado_cultivo, ganaderia y cualquier tablero, en lugar de repetir la fórmula. Las ventas de granos ya usan BNA comprador divisa (día hábil anterior para la LPG sin TC), así que quedan alineadas.
- **Rationale:** Sergio (25/11/2026) pidió unificar para que todos los centros queden alineados.
- **Alternativas:** el Prom_billete de la planilla histórica (descartado: desalinea con Agricultura; la diferencia se muestra como TC en SC-001); vw_CnsComprasDolarBNA (se revisa que use la misma regla, y si no, se alinea o se deja de usar).
- **Auditoría previa:** hay que listar todos los lugares que dolarizan (`grep` de Comp_Divisa / TC_CompDivisa / Prom_billete / Vend_Divisa / [Tipo de Cambio]) y clasificarlos así:
  - **costo o resultado:** se unifican;
  - **cuenta corriente o deuda en US$:** se mantiene la regla del TC del comprobante, que es la misma;
  - **flujo de caja proyectado:** usa vendedor divisa para proyectar y se deja así, documentado.

## R6. Ejercicio abril–marzo vs campañas
- **Decision:** las fracciones se asignan al ejercicio por la fecha de consumo de la orden; si no hay, por la fecha de la factura. La vista por campaña va rotulada "sin variación de inventario".

## R7. Stock histórico (FR-007)
- **Decision:** un script re-corrible importa, con `Fuente`:
  - la solapa "Stock Hacienda" de la planilla (23 recuentos 2016–2023; La Herencia = establecimiento 1, San Pedro = 2) como `GanRecuento` de origen "Planilla";
  - los stocks al 31/03 de 2021 y 2023 de los mails al Estudio, de origen "Cierre";
  - la planilla Req Vacunas Oct 26, de origen "Acta", con las 70 "terneras Miguel" como hacienda de terceros de San Justo.

  Los nombres de categoría pasan por `GanCategoriaAlias`. Se simula y se revisa antes de `--aplicar`.
- **Existencia a una fecha:** último recuento ± movimientos posteriores. Si no hay movimientos de nacimiento o muerte, la diferencia entre dos recuentos se muestra como "sin explicar", sin ajustarla.

## R8. Marca "revisado y aceptado"
- **Decision:** tabla `GanControlAceptado` con la misma forma que `ControlRemitosAceptados`, y un componente UI común `MarcaRevisado` (panel lateral con motivo, sin `window.prompt`).

## R9. Seguros
- **Decision:** fuera del alcance (Sergio, 25/11/2026: no).


---

# Etapa 2: research (27/11/2026)

## R10. Precios de Cañuelas (FR-008)
- **Decision:** se reusa el patrón de `pastaje/inmag.py` (lectura HTTP de `mercadoagroganadero.com.ar/dll/hacienda2.dll/haciinfo…` y parseo del HTML).
  - Se lee el precio promedio por categoría del día de cierre o, si no hubo remate, del último día hábil anterior.
  - Se toma la página de precios por categoría (vacas, vaquillonas, novillos). Con el novillo se valúa el toro usado (500 kg de novillo).
  - Se guarda la página leída como respaldo en `GanPrecioCierreFuente` (bytes + SHA-256 + URL + fecha y hora de lectura).
- **Rationale:** el lector y su página ya funcionan en el sistema (039, `IndiceNovillo`).
- **Alternatives considered:** usar el coeficiente sobre INMAG de la etapa 1. Queda como sugerencia visible al revisar, no como precio confirmado.
- **Relevamiento T051 (27/11/2026, hecho):**
  - **Página:** `https://www.mercadoagroganadero.com.ar/dll/hacienda1.dll/haciinfo000002`, "Precios por Categoría (Clasificación Ruca)". POST `txtFechaIni`/`txtFechaFin` (dd/mm/aaaa), HTML en latin-1. Por fila: categoría, mínimo, máximo, promedio, **mediana**, cabezas, importe, kg y kg/cab.
  - **Método de Sergio:** su PDF "Precios Hacienda Marzo 2023.pdf", adjunto al mail al Estudio del 10/08/2023, es esta página para **todo el mes de marzo**. Se reproduce número por número.
  - **Regla:** la **mediana del mes de cierre**, con estas categorías:
    - Vacas = "VACAS Buenas" (290 en 03/2023);
    - Vaquillonas = "VAQUILLONAS EyB M.270/390" (490);
    - Toritos = "MEJ EyB" (445);
    - Toros = 500 kg × "NOVILLOS Mest.EyB 491/520" (450 → $ 225.000).

    El mapeo es configurable por categoría.
  - **Vigencia:** la página sigue publicando (03/2025 y 11/2026 leídos).
  - **Descartadas:** la página `haciinfo000502` (categorías RESOL-2018-32) no es la que usó Sergio, y la `haciinfo000015`/`000013` es el índice de arrendamiento.
  - **Fixtures:** `backend/tests/ganaderia/fixtures/canuelas_ruca_202303.html` y `canuelas_ruca_202503.html`.
- **Valores informados al Estudio (31/03/2023):** son por cabeza y **sin descontar gastos de venta**: vacas 260 × $ 139.200, vaquillonas 57 × $ 161.700, terneras 69 × $ 87.800, terneros 59 × $ 101.000, toritos 8 × $ 163.300 y toros 16 × $ 225.000; total $ 62.332.500. **Decisión de Sergio (27/11/2026):** el cierre histórico usa esos precios por cabeza, pero **descuenta el % de gastos de venta del ejercicio**, igual que los cierres nuevos (FR-008), para que los períodos sean comparables. El total informado ($ 62.332.500) queda solo como referencia.

## R10b. Toritos reproductores (FR-008, Sergio 27/11/2026)
- **Fuente:** ESyC publica "Precios toros" (`ajax-modulo-precio-toros.php?desde&hasta`, fechas ISO). El precio es **por cabeza y por raza** (A.ANGUS PP./PC./GRAL. NEGRO, P.HEREFORD, BRAFORD, BRANGUS…), con columnas a venta, vendidos, promedio, máximo y mínimo.
- **Ventana:** las ventas son de temporada, sin datos en marzo solo (03/2023 y 03/2025 vacíos; de 09/2024 a 03/2025 sí hay). Se toma el **ejercicio completo** (abril a marzo).
- **Regla:** precio por cabeza del promedio de la raza configurada en `GanPrecioFuenteMapa` (Fuente `ESyC-Toros`). Si no hay ventas de esa raza en el ejercicio, se usa la fuente alternativa: la **mediana del mes de "MEJ EyB" × el kg de la categoría**. Con 03/2023 da 445 × 350 = $ 155.750.
- **Raza (Sergio, 27/11/2026):** el campo solo cría Aberdeen Angus. Toritos = "A.ANGUS GRAL." negro o colorado. El mapeo usa `A.ANGUS GRAL.*` (todas las filas que empiezan así), promediadas por cabezas vendidas. Pedigrí (PP.), puro controlado (PC.) y Breed Plan quedan afuera. En 09/2024–03/2025 ESyC no publicó colorados: el precio fue el de los negros, $ 3.510.700.
- **Fixtures:** `esyc_toros_202409_202503.html` y `esyc_toros_202303_vacio.html`.

## R11. Precios de ESyC para terneros y terneras (FR-008)
- **Decision:**
  - Lector de la publicación pública de resultados de los remates feria de Entre Surcos y Corrales, para el remate más cercano anterior al cierre, con precio por rango de peso.
  - Si el formato es PDF, se lee con pdfplumber, que ya se usa en el proyecto. Se guarda el respaldo como en R10.
  - Si no hay publicación o el formato cambia, la pantalla lo dice en palabras de negocio ("No se pudo leer el precio de ESyC: cargalo a mano") y pide precio + fecha + respaldo adjunto.
- **Relevamiento T050 (27/11/2026):**
  - **Lo que usó Sergio:** en el PDF de 03/2023, ESyC publica "Precio Terneras", "Precio Terneros" y "Precio Vientres" por rango de peso, con promedio por kilo y **promedio por bulto (cabeza)**. Sergio tomó el **promedio por bulto redondeado a la centena**: terneras 190–210 kg $ 87.831 → $ 87.800; terneros 200–230 kg $ 101.132 → $ 101.000.
  - **Página (dato de Sergio, 27/11/2026):** `https://www.entresurcosycorralesya.com/` (con "ya").
    - Las pantallas `precio-ternera.php` y `precio-ternero.php` (también hay vientres, vacas, vaquillonas y toros) piden los datos a `ajax-modulo-ternera.php?desde=AAAA-MM-DD&hasta=AAAA-MM-DD` y `ajax-modulo-ternero.php`, por GET y en HTML.
    - **Las fechas deben ir en ISO.** Con dd/mm/aaaa la página devuelve otros datos, sin error: el lector valida el formato y que haya filas.
    - Columnas: Categoría, Cantidad, Prom. Kilo, Kilo+, Kilo−, **Prom. Bulto**, Bulto+, Bulto−.
  - **Reproducción:** con 2023-03-01 a 2023-03-31, terneras 190–210 kg dan un promedio por bulto de $ 87.831 y terneros 200–230 kg, $ 101.132, igual que el PDF de Sergio.
  - **Regla:**
    - Promedio por bulto (precio por cabeza) del **mes de cierre**, en el **rango de peso que contiene el kg/cab de la categoría**. Los rangos cambian con los años: en 03/2025 hay "100–130", "130–150", etc., así que se leen de la página y no se fijan.
    - El redondeo a la centena que hizo Sergio no se aplica: se guarda el valor publicado, y si quiere, lo corrige a mano con motivo.
    - Para la valuación, $/kg = bulto ÷ kg/cab.
  - **Fixtures:** `backend/tests/ganaderia/fixtures/esyc_{ternera,ternero}_{202303,202503}.html`.
- **Riesgo (resuelto):** formato desconocido. La primera tarea de la parte de valuación es un relevamiento acotado de la página pública. Si no es legible de forma estable, se informa a Sergio y queda la carga manual, que la spec ya prevé.
- **Alternatives considered:** solo manual. Descartado por la decisión de Sergio (opción B).

## R12. Valuación confirmada, producción y tenencia (FR-008, FR-012)
- **VNR por categoría** = cabezas propias al 31/03 × kg/cab (configuración o kg reales) × precio $/kg × (1 − % gastos).
  - El % de gastos sale de las ventas reales del ejercicio, por categoría si hay al menos 5 ventas y, si no, el total. Es el mismo cálculo que `valuacion.py` en la etapa 1.
- **Tenencia (US$)** = stock inicial kg × (precio US$/kg de cierre − precio US$/kg de apertura).
- **Producción (US$)** = kg producidos (FR-012) × precio US$/kg de cierre.
- **Conversión:** la de FR-016, con el BNA del 31/03. La diferencia de inventario confirmada es igual a producción + tenencia; se prueba como invariante.
- **Confirmación:**
  - En una transacción con `sp_getapplock` sobre `LaHerencia:ganaderia:valuacion:<ejercicio>` (recurso de una lista permitida de ejercicios numéricos, no texto libre). Se relee el stock, se compara la huella de cabezas mostrada, se guarda y se bloquea.
  - Si las cabezas cambiaron desde la vista previa, se responde 409 con las diferencias.
  - Un movimiento de stock posterior con fecha ≤ 31/03 marca la valuación "a reconfirmar" (control nuevo), sin borrarla.
- **Cierres históricos:** script que simula y luego `--aplicar`. Toma los valores informados al Estudio (mails por COM de Outlook, solo lectura; p. ej. el del 10/08/2023) con `Origen = InformadoEstudio` y el respaldo (mail o adjunto). No se recalculan los precios, pero sí se descuenta el % de gastos de venta del ejercicio, como en cualquier cierre (decisión de Sergio del 27/11/2026). Los cierres sin informe quedan "estimada".

## R13. Aplicación sanitaria con baja de stock (FR-010, FR-024)
- **Decision:** `sanidad.registrar_aplicacion` abre `_applock_transaction("LaHerencia:ganaderia:sanidad")` y adentro:
  - valida frasco, vencimiento y dosis disponibles del frasco;
  - crea la baja con `stock_repo` (motivo "Aplicación sanitaria", IdCentro 2 Ganadería, rubro exacto "Sanidad animal");
  - inserta `GanAplicacionSanitaria` + detalle por categoría.

- **TEC-017 (Sergio, 28/11/2026):** el rubro de la baja es el exacto "Sanidad animal", sin coincidencia parcial ni alternativa "Pérdidas". Si falta o es ambiguo (más de una fila), es configuración inválida: se avisa en lenguaje de negocio (`ConfiguracionSanitariaInvalida` → HTTP 409) y no se escribe ni la aplicación ni la baja. Terceros con producto externo siguen sin requerir rubro ni baja.

  Todo va en la misma conexión: `execute_write_transaction` reusa la conexión activa del contextvar.
- **Producto vencido:** se rechaza salvo un motivo (422 sin motivo).
- **Stock negativo:** igual que hoy, `RequiereConfirmacion`, con 409.
- **Hacienda de terceros:** sin baja; se guarda la nota "vacunado por el dueño". Si se usó una dosis propia, se genera la baja y una línea "recupero a facturar" que el control lista.
- **Anular** una aplicación anula su baja en la misma transacción.

- **TEC-019 (Codex, 28/11/2026): layout real del Plan Sanitario Valorizado.** El archivo real (solo leído, sin importar) **no** es una planilla plana categoría/mes/producto/dosis: son tres solapas relacionadas por el `IdProducto` interno del libro — `PlanAplicacionSanitario` (Producto, IdProducto, MesNum, Categoria, AplicacionesMes, Referencia; 76 filas), `DosisPorCategoria` (Producto, IdProducto, Categoria, DosisPorAnimal) y `ProductosSanitarios` (IdProducto, Producto, NombreComercial, Unidad, PrincipioActivo, UsoSanitario, TipoConcepto, PrecioUSD). El parser anterior entregaba 0 filas. Decisiones acordadas:
  - La dosis se obtiene cruzando `(IdProducto del libro, Categoria)` contra `DosisPorCategoria` (75/76 cruzan; la fila que no cruza queda `incompleta`, no se inventa dosis).
  - La **frecuencia** `AplicacionesMes` se conserva (5 filas con valor 2); la dosis mensual total `DosisPorAnimal × AplicacionesMes` se guarda en el campo existente `DosisPorCabeza`, con la dosis por animal y la frecuencia a la vista en la fila cruda (semántica documentada).
  - `TipoConcepto` decide qué se carga como dosis: **Producto** e **Insumo** (47+6=53) sí; **Servicio** y **Arancel** (10+13=23) no, con fundamento por fila.
  - La columna `Referencia` **no** prueba obligatoriedad: sin una regla acordada, lo importado queda `Obligatoria = False`.
  - El `IdProducto` del libro es interno (solo para cruces entre solapas); contra el catálogo real se resuelve **por nombre y solo si la coincidencia es inequívoca**.
  - Un libro con otra estructura se **rechaza** (`PlanValorizadoIncompatible` → 422), nunca un «éxito» con 0 filas.

## R14. Carencia (período de retiro)
- **Hallazgo:** el catálogo SENASA/INASE del sistema (`actualizar_catalogo_senasa_inase.py`) es de fitosanitarios y semillas; no trae tiempos de retiro de productos veterinarios.
- **Decision:** `GanProductoSanitario.CarenciaDias` (carne) se carga a mano desde el prospecto o el marbete, con la fuente anotada. Si falta el dato, el control "producto sin carencia cargada" avisa.
- **TEC-030 (Sergio, 30/11/2026 — plazo histórico inmutable y corrección trazable):** al registrar cada aplicación sanitaria se persisten en `GanAplicacionSanitaria` el plazo (`CarenciaDias`) y su fuente (`FuenteCarencia`) vigentes en ese momento. Editar el catálogo solo afecta aplicaciones posteriores. El aviso en ventas lee siempre el plazo guardado en la aplicación. Una corrección sobre una aplicación existente requiere permiso de administrador, motivo obligatorio y fuente explícita, bajo el mismo bloqueo sanitario (`ganaderia_transaction("sanidad")`), y conserva trazabilidad completa en `GanAplicacionCarenciaHistorial` (valor anterior, valor nuevo, fuentes, motivo, actor y fecha). Los registros históricos sin plazo verificable (`CarenciaDias IS NULL`) quedan visibles y revisables (`aplicacion_sin_carencia` en avisos sanitarios y `carencia_desconocida` con `datoIncompleto: true` en ventas); jamás se imputa retroactivamente el valor del catálogo.
- **Aviso:** al cargar una venta de una categoría con una aplicación cuya fecha + carencia registrada es posterior a la fecha de venta (o sin carencia registrada), se avisa y se puede seguir, con motivo guardado.
- **Alternatives considered:** consultar al SENASA en línea. No hay una fuente pública estructurada verificada, y entrar a portales requiere autorización.

## R15. Conciliación resultado ↔ flujo (FR-023)
- **Cuadro por ejercicio:**
  - resultado ganadero (etapa 1, con la valuación confirmada si existe);
  - − diferencia de inventario;
  - + consumo de reservas propias y forraje a costo de producción *(corregido 30/11/2026 en revisión contable T081: en el resultado son costos restados en Alimentación sin salida de caja en el centro Ganadería del ejercicio, por lo que al pasar de resultado a flujo por método indirecto se revierten sumando, alineado con FR-023)*;
  - + amortización de pasturas (cuotas y bajas anticipadas);
  - − Δ créditos por ventas de hacienda y pastaje (TEC-026: documentos ganaderos + cobros vinculados, sin mezclar otras actividades);
  - + Δ deudas impagas con proveedores de Ganadería *(TEC-027, decisión de Sergio 30/11/2026: saldo real impago a cada corte, incluidas cuotas vencidas, descontando pagos aplicados por fecha efectiva del movimiento vía `vinculos.fuente` y notas de crédito verificables en `CompraDocumentosRelacionados`, conservando moneda y proporcionalidad por centro; `[Vencimiento Compras]` se usa exclusivamente para el desglose vencido / a vencer / sin vencimiento, nunca como fecha de pago; los pagos sin vínculo y vínculos sin fecha se declaran en `avisos`)*;
  - = flujo neto ganadero esperado.

  Se compara con el flujo neto del filtro `centroCosto = Ganadería` (T040, reparto aproximado).
- **Diferencia:** se muestra con su apertura por partida. Nunca se cierra con un ajuste (regla "sin cuadres escondidos"). Se rotula que el flujo por centro es aproximado.
- **Rationale:** tiene la misma estructura que el estado de flujo indirecto y usa solo datos ya calculados.

## R16. Roles y carga desde el celular (FR-017)
- **Decision:** se agregan dos roles en `AuthRoles`:
  - **Campo:** escribe solo en `/api/ganaderia/sanidad/*`, `/api/ganaderia/recuentos` y `/api/stock/existencias/recuento/carga/*` (recuento de agroquímicos), y lee el resto de Ganadería. Usuario de Sierra.
  - **Veterinario:** escribe solo en Sanidad. Se crea sin usuario activo.

  El middleware de autenticación pasa de un control "Lectura/Administrador" a permisos por prefijo de ruta, con una lista fija en el código. Lectura y Administrador no cambian (pruebas de regresión).
- **Celular:** páginas `sanidad/aplicar` y `stock/recuento` de una columna, botones grandes y selección de frasco por lista. Sin modo sin conexión.

## R17. Importaciones de la etapa 2 (FR-025, FR-026)
- **Alcance:** precios (R10, R11), actas de vacunación y planillas de sangrado o tacto.
- Todas usan un normalizador de fecha propio de cada fuente y la huella SHA-256 para reconocer reintentos.
- Cada fila queda nueva, existente o incompleta, con su fundamento.
- Emparejamiento uno a uno y vista previa sin escritura, con los mismos conteos que la confirmación.
- El patrón es el de la 013 (`confirmacion_carga`, `CargasResumenBancario`).

## R18. Verificación (FR-027)
- LocalDB privada verificada vacía antes de cargar el esquema; sin conexión a WC.
- **Concurrencia:** dos confirmaciones de la misma valuación y dos aplicaciones del mismo frasco que dejarían las dosis en negativo, con una barrera antes del bloqueo y un control negativo sin bloqueo.
- **Reversión:** un fallo en la baja de stock revierte la aplicación.
- Commit local por parte, con tasks y validation actualizados. Codex verifica antes de cerrar.
