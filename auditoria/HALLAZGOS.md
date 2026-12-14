# Hallazgos de auditoría técnica

Versión original de TEC-001 y TEC-002: `main`, `acaef003e77b70f9f3202cd1fa6c1129e98eeb3f`. Entorno de prueba: API en memoria, sin arranque de servicios, SQL bloqueado a nivel de controlador ODBC.

## TEC-001 · El filtro de fecha final excluye movimientos de ese día

- **Módulo, severidad y estado.** Tesorería · P2 · Cerrado en verificación del repositorio. Defecto original confirmado en la consulta generada para Banco Nación. Galicia usa el mismo límite y el efecto depende de que sus fechas tengan hora.
- **Evidencia.** [FR-003 y escenario 5](../specs/003-tesoreria/spec.md), [columna de fecha y hora de BNA](../specs/003-tesoreria/data-model.md:13), [consulta de movimientos](../backend/src/features/tesoreria/repository.py:222) y [conversión de fecha a medianoche](../backend/src/db/params.py:17).
- **Reproducción.** Con `fetch_one` y `fetch_all` simulados, invocar `get_movimientos("bna", date(2026, 8, 5), date(2026, 8, 5), 2, 25)`. Capturar el predicado y sus parámetros. Comparar con un movimiento sintético del 5/8 a las 14:00.
- **Esperado y obtenido.** El intervalo debería incluir el día final completo. La consulta usa `<= 2026-08-05 00:00:00` y excluye el movimiento de las 14:00. La consulta de recuento recibe el mismo límite.
- **Impacto.** El listado y el total pueden omitir movimientos del último día del período, lo que afecta la revisión de extractos.
- **Aceptación.** Para BNA y Galicia, verificar inclusión de movimientos a medianoche y durante el último día, exclusión desde la medianoche siguiente y concordancia entre total y listado paginado.

- **Verificación independiente.** En `f313223dc7e0055dccff810d3b7388c568687170`, pasaron los cuatro casos de regresión para el listado, el recuento y «Solo pendientes» de ambos bancos. Se verificaron además seis combinaciones de banco y cierre de mes, año y día bisiesto. La consulta se comprobó con datos sintéticos y SQL simulado. La validación integrada con SQL sigue pendiente.

## TEC-002 · Las pruebas de movimientos bancarios intentan conectarse a SQL

- **Módulo, severidad y estado.** Tesorería · P2 · Cerrado. Defecto original confirmado de aislamiento de pruebas.
- **Evidencia.** [Pruebas de movimientos](../backend/tests/contract/test_tesoreria_movimientos.py:52), [enriquecimiento del listado](../backend/src/features/tesoreria/router.py:96) y [consulta del estado](../backend/src/features/tesoreria/estado_resolucion.py:37).
- **Reproducción.** Bloquear `pyodbc.connect` antes de importar la aplicación. Ejecutar las pruebas de contrato de medios, movimientos y referencia con `ASGITransport`, sin ejecutar el arranque de la aplicación. El resultado estable fue 10 aprobadas y 2 fallidas, una por cada intento bloqueado, en los listados de BNA y Galicia. Al simular también `estado_resolucion.esta_resuelto`, las 12 aprobaron con cero intentos bloqueados.
- **Esperado y obtenido.** Las pruebas con movimientos simulados deberían ser autocontenidas. Simulan el listado, pero consultan el estado de conciliación en SQL por cada movimiento.
- **Impacto.** El resultado puede depender de la conectividad y de datos externos a las pruebas. La ejecución sin el bloqueo podría consultar la base configurada.
- **Aceptación.** Las pruebas de BNA y Galicia deben aprobar con SQL bloqueado y cero intentos de conexión, con estados de conciliación simulados y controlados por las pruebas.

- **Verificación independiente.** En `f313223dc7e0055dccff810d3b7388c568687170`, pasaron las 12 pruebas de contrato de medios, movimientos y referencias y las 4 de regresión de fechas. El controlador ODBC estuvo bloqueado desde antes de la importación y registró cero intentos. Las pruebas incorporan su propia simulación de la conciliación.

## TEC-003 · La fecha final 31/12/9999 devuelve un error del servidor

- **Módulo, severidad, estado y versión.** Tesorería · P3 · Cerrado en `f3a5bcc58f7a539eadccd5f476cf734400edf0e7` (`main`). Defecto original confirmado en `f313223dc7e0055dccff810d3b7388c568687170`.
- **Evidencia.** [Cálculo del límite exclusivo](../backend/src/features/tesoreria/repository.py:222). La suma de un día sobre la fecha máxima produjo `OverflowError` con SQL bloqueado.
- **Reproducción.** En la API en memoria y con sesión de prueba, consultar `GET /api/tesoreria/bna/movimientos?fechaHasta=9999-12-31`, con y sin `estado=pendientes`.
- **Esperado y obtenido.** Una fecha aceptada debe procesarse o rechazarse con un error de validación claro. Ambas consultas devolvieron HTTP 500.
- **Impacto.** Una fecha extrema interrumpe la consulta del listado.
- **Aceptación.** La API procesa esa fecha de forma consistente o devuelve un error de validación explícito en ambos recorridos, y conserva la inclusión del último día para fechas ordinarias.
- **Verificación independiente (26/11/2026).** En copias temporales de `backend/` extraídas con `git archive`, con ODBC bloqueado antes de importar la API y cero intentos de conexión en ambas versiones, los dos casos de [la prueba de límite máximo](../backend/tests/contract/test_tesoreria_movimientos.py:135) reprodujeron `OverflowError` al copiar ese archivo de prueba a la versión anterior. En la versión corregida, Banco Nación devolvió HTTP 200 con y sin «Solo pendientes» y las consultas capturadas omitieron el límite superior. El diff conserva el límite inferior y mantiene el límite exclusivo de la medianoche siguiente para fechas ordinarias. Pasaron 18 pruebas focalizadas ejecutando desde `backend/`: `pytest -q tests/contract/test_tesoreria_movimientos.py tests/contract/test_tesoreria_medios.py tests/contract/test_tesoreria_referencia.py tests/tesoreria/test_filtro_fecha_hasta.py`. Incluyen listado, recuento y pendientes en fechas ordinarias para Banco Nación y Galicia. Quedan pendientes SQL integrado y la versión desplegada.

## TEC-004 · Dos confirmaciones simultáneas duplican un movimiento

- **Módulo, severidad y estado.** Tesorería, spec 013 · P1 · Confirmado y abierto en `main` (`f3a5bcc58f7a539eadccd5f476cf734400edf0e7`).
- **Evidencia.** La [detección de duplicados](../backend/src/features/tesoreria/confirmacion_carga.py:249) termina antes de abrir la [transacción de escritura](../backend/src/features/tesoreria/confirmacion_carga.py:298). FR-005 y SC-005 exigen evitar duplicados concurrentes.
- **Reproducción segura.** En LocalDB con la muestra de auditoría, confirmar dos veces en paralelo el mismo XLS nuevo de Banco Nación. El script sincroniza ambas solicitudes después de la lectura real de duplicados. Ambas devolvieron HTTP 200 con un movimiento insertado y cero duplicados. SQL registró dos movimientos y dos vínculos nuevos.
- **Impacto y aceptación.** Puede duplicar importes en Tesorería. Repetir la prueba y verificar que en total persista un solo movimiento con su vínculo, y que la otra confirmación lo contabilice como omitido. La reversión ante un fallo al guardar el vínculo se verificó por separado.
- **Seguimiento en `283f852`.** Corrección verificada con SQL real. Dos sesiones sincronizadas antes del bloqueo dejaron un movimiento, un vínculo y dos cargas, una con inserción y otra con omisión. Pasaron superposición parcial, bancos distintos, repetición y reversión. Un bloqueo retenido devolvió HTTP 400 en unos 10 s sin escrituras. [Evidencia T031](T031-283f852.md).

## TEC-005 · Galicia puede guardar una hora desde Excel y romper el listado

- **Módulo, severidad y estado.** Tesorería, specs 003 y 013 · P1 · Confirmado en aislamiento y abierto en `f3a5bcc58f7a539eadccd5f476cf734400edf0e7`. Presencia en producción sin comprobar.
- **Evidencia.** El [lector de Galicia](../backend/src/features/tesoreria/excel_import.py:154) elimina la hora de celdas de tipo fecha/hora y conserva las cadenas. El [modelo de respuesta](../backend/src/features/tesoreria/schemas.py:44) exige una fecha sin hora.
- **Reproducción segura.** Confirmar `audit-galicia-fecha-texto.xlsx` con la celda de fecha en texto ISO `2026-11-28T17:42:13`. Validación, vista previa y confirmación respondieron HTTP 200. SQL conservó las 17:42:13 y el listado de ese día devolvió HTTP 500. La celda de fecha/hora del archivo de control se guardó a medianoche y su listado devolvió 200.
- **Impacto y aceptación.** Un movimiento aceptado puede bloquear una página del listado. Antes de guardar, normalizar a fecha los formatos aceptados y rechazar o contabilizar como incompletos los restantes. La vista previa, la confirmación y el listado deben coincidir. Cubrir ambos tipos de celda en la regresión.
- **Seguimiento en `283f852`.** Con SQL real, una celda con fecha y hora y un texto ISO se guardaron a medianoche, la fecha imposible contó como incompleta y el listado conservó el día de una fila histórica con hora. Queda abierta la discrepancia de la celda de fecha vacía con importe, que se salta del conteo de incompletos exigido por la spec. [Evidencia T031](T031-283f852.md).
- **Cierre en `dd81082`.** Vista previa, confirmación e historial cuentan la fila con importe y fecha vacía como incompleta para Galicia XLSX y Banco Nación XLS. Con archivos sintéticos y LocalDB, cada banco registró un movimiento válido, dos incompletos y un vínculo. El commit conserva el mismo archivo funcional verificado. [Control y cierre](ESTADO_AUDITORIA.md#verificación-de-la-corrección-local-de-fr-006--26112026).

## TEC-006 · El control de duplicados omite movimientos con hora en el último día

- **Módulo, severidad y estado.** Tesorería, spec 013 · P1 · Confirmado en Banco Nación y abierto en `f3a5bcc58f7a539eadccd5f476cf734400edf0e7`.
- **Evidencia.** La [consulta de movimientos existentes](../backend/src/features/tesoreria/confirmacion_carga.py:100) usa `BETWEEN` hasta medianoche del día final para fechas sin hora.
- **Reproducción segura.** En LocalDB, preparar un movimiento a las 15:20 del 29/11 y confirmar un XLS del mismo día con igual importe, concepto y comprobante. La API informó un movimiento insertado y cero duplicados.
- **Impacto y aceptación.** Una fila ya registrada puede duplicarse al importar un resumen. Verificar que la búsqueda abarque toda la última fecha y que el movimiento existente se omita sin sumar una fila ni un vínculo.
- **Seguimiento en `283f852`.** Corrección verificada con SQL real para el movimiento de las 15:20 del último día, la exclusión de la medianoche siguiente y el 31/12/9999. [Evidencia T031](T031-283f852.md).

## TEC-007 · El criterio vigente omite movimientos con comprobante distinto

- **Módulo, severidad y estado.** Tesorería, spec 013 · P2 · Discrepancia confirmada y abierta en `f3a5bcc58f7a539eadccd5f476cf734400edf0e7`.
- **Evidencia.** [FR-003 y Q2](../specs/013-carga-resumenes-excel/spec.md) incluyen el comprobante cuando existe. [El código lo excluye](../backend/src/features/tesoreria/confirmacion_carga.py:122) para reconocer coincidencias entre PDF y Excel con numeraciones diferentes.
- **Reproducción segura.** Confirmar dos XLS de Banco Nación con igual fecha, importe y concepto, y comprobantes 98765 y 98767. La primera carga insertó una fila y la segunda omitió la suya.
- **Impacto y aceptación.** Puede omitirse un movimiento distinto en una segunda carga. Acordar cómo distinguir los movimientos diferentes de la misma operación con numeración distinta según el formato. Reflejar la decisión en FR-003 y verificar ambos casos.

## TEC-008 · La respuesta de archivo inválido difiere del contrato

- **Módulo, severidad y estado.** Tesorería, spec 013 · P3 · Confirmado y abierto en `f3a5bcc58f7a539eadccd5f476cf734400edf0e7`.
- **Evidencia y reproducción.** Enviar contenido no Excel con extensión XLSX a la [confirmación](../backend/src/features/tesoreria/router.py:161). Devuelve HTTP 422 con `detail` y cero escrituras. El [contrato](../specs/013-carga-resumenes-excel/contracts/carga-resumenes-api.md) especifica `valido` y `errores`.
- **Impacto y aceptación.** Un consumidor que sigue el contrato no encuentra los campos esperados. Alinear la respuesta y el contrato con los consumidores, conservando el HTTP 422 y cero escrituras.

## TEC-009 · El detalle de tarjeta intenta abrir SQL en pruebas de contrato simuladas

- **Cerrado · 03/12/2026 · `94ae6d9`.** El [ejecutor aislado](052-pruebas-aisladas.py) sobre `tests/contract/test_tarjetas_resumenes_api.py -k 'list_resumenes or get_resumen_detalle'` obtuvo 4 aprobadas, 31 deseleccionadas, cero intentos ODBC y cero conexiones externas.

- **Tarjetas, spec 008 · P2 · Confirmado y abierto en `70f8731`.** Bloquear `pyodbc.connect` antes de importar la aplicación y ejecutar `pytest -q --tb=short tests/contract/test_tarjetas_resumenes_api.py -k 'list_resumenes or get_resumen_detalle'`. Los dos casos de listado pasaron y los dos de detalle fallaron porque [la lectura de pagos](../backend/src/features/tarjetas_resumenes/router.py:307) quedó sin simular. Al simular `repository.get_pagos` con lista vacía, los cuatro pasaron con cero intentos SQL. Aceptación: pruebas autocontenidas con pagos explícitos y cero intentos de conexión.

## TEC-010 · Consultar un resumen puede registrar vínculos automáticamente

- **Confirmación integrada en `70f8731`.** Con el router y la persistencia reales en LocalDB privada, una consulta con un candidato sintético registró un pago y asignó el contacto al movimiento de Banco Nación. La consulta sin candidato y la repetición no agregaron pagos. El saldo mostrado pasó de 100 a 0 según el cálculo simulado para esta prueba. Se simularon la búsqueda de candidatos, el cálculo de compensaciones y las líneas de compra. [Reproducción](tarjetas-008-consulta.py).

- **Tarjetas, spec 008 · P2 provisional · Camino confirmado por código en `70f8731`, impacto integrado por verificar.** [El GET de detalle](../backend/src/features/tarjetas_resumenes/router.py:295) llama a las rutinas que vinculan compras o pagos si encuentran candidatos. El comentario documenta que la conducta se introdujo para procesar resúmenes históricos. Probar en LocalDB con y sin candidatos y bajo consultas repetidas antes de recomendar un cambio. El criterio propuesto es preservar la automatización y que consultar no cambie los vínculos ni los saldos. La aceptación deberá comprobar también que los históricos y las nuevas cargas mantienen cobertura de conciliación.

## TEC-011 · La conciliación automática elige un pago entre dos coincidencias exactas

- **Reconfirmado y abierto · 02/12/2026 · `main` en `feb48d5`.** Al invertir el orden de los candidatos, cambió el movimiento imputado. Con dos pares exactos de débitos (60 + 40 y 70 + 30), también cambió el par imputado. En las cuatro consultas ambiguas, la API mostró saldo cero y SQL registró los pagos y asignó el contacto a los movimientos elegidos. Los controles de cero candidatos, coincidencia individual única, repetición y par único conservaron el comportamiento esperado. Se simuló la búsqueda de candidatos y se verificaron las escrituras reales en LocalDB privada. [Reproducción](tarjetas-008-consulta.py).
- **Tarjetas, spec 008 · P1 · Confirmado en LocalDB privada con `70f8731`.** Dos pagos sintéticos del mismo importe y fecha llegaron como candidatos. Al consultar el resumen, el sistema guardó el primero devuelto por el buscador y asignó su contacto bancario. El otro quedó intacto. [Selección en código](../backend/src/features/tarjetas/repository.py:250) · [Control reproducible](tarjetas-008-consulta.py).
- **Impacto y aceptación.** Se puede imputar el pago equivocado y mostrar el resumen como pagado. Exigir correspondencia única antes de registrar automáticamente un pago. Invertir el orden de dos candidatos y comprobar que en ambos órdenes las escrituras queden en cero. Conservar el caso inequívoco y cubrir el mismo criterio para pares de débitos antes de cerrar el hallazgo.

## TEC-012 · La trazabilidad de Compras puede mostrar movimientos ajenos

- **Compras, spec 002 · P2 · Confirmado en LocalDB privada con `70f8731`.** [La consulta](../backend/src/features/compras/repository.py:286) filtra solo por número de origen. Con una factura y un pago Galicia ajeno que comparten el número 81, devolvió ambos. Con número 82 y solo un movimiento Galicia ajeno, devolvió ese movimiento como asociado. Sin fila coincidente, la lista quedó vacía. [Control reproducible](002-compras-trazabilidad.py).
- **Impacto y aceptación.** Se puede mostrar una deuda o un pago de otro proceso como asociado a la compra. Resolver el origen por tipo e identificador y usar vínculos explícitos para los pagos de la compra. Verificar que el caso de identificadores repetidos conserve la factura y los pagos realmente asociados y que se mantenga la lista vacía cuando solo hay coincidencias numéricas ajenas. Frecuencia en producción sin medir.

## TEC-013 · Leer precios falla antes de consultar las fuentes

- **Cerrado en `471b1e1`.** La API con mapeos reales y HTML archivado pasó con el control SQL activo. Las pruebas focalizadas conservaron el rechazo de escrituras. [Reverificación](052-precios-reverificacion.py).

- **Ganadería 052 · P1 · Confirmado y abierto en `37f7ec6`.** El botón dispara HTTP 400 porque el [SELECT de fuentes](../backend/src/features/ganaderia/precios_cierre.py:247) contiene columnas y alias con `Alternativa`, y el control de solo lectura detecta `ALTER` como subcadena. Sin conexión a fuentes ni escrituras. Aceptación: lectura HTTP con mapeo real y HTML sintético, con el control SQL activo, sin relajar el rechazo de sentencias de escritura. [Evidencia](052-e2-independiente.py).

## TEC-014 · El alta manual de precio no admite el respaldo que exige

- **Cerrado en `471b1e1`.** Chromium envió el archivo, la API guardó sus bytes en SQL aislado y rechazó ausencia de respaldo y exceso de tamaño. La corrección de precio leído sigue exigiendo motivo. [Reverificación](052-precios-reverificacion.py).

- **Ganadería 052 · P1 · Confirmado y abierto en `37f7ec6`.** El [contrato de entrada](../backend/src/features/ganaderia/router.py:308) solo recibe precio, fecha y motivo y la ruta entrega respaldo nulo al repositorio. El formulario carece de adjunto. Sin lectura anterior, HTTP 422 incluso con un campo adicional de respaldo. Aceptación: dar de alta desde la pantalla un precio sin lectura con respaldo, conservar su vínculo y rechazar el mismo caso sin respaldo. Mantener motivo obligatorio para corrección de un precio leído. [HTTP](052-e2-independiente.py) · [Pantalla](052-cierre-pantalla.cjs).

## TEC-015 · Releer los mismos precios crea nuevas filas

- **Cerrado en `471b1e1`.** A→A, A→corrección manual→A y A→B→A devuelven la respuesta original sin nuevas escrituras. En el último caso B siguió vigente. [Reverificación](052-precios-reverificacion.py).

- **Ganadería 052 · P2 · Confirmado y abierto en `37f7ec6`.** Con la consulta de mapeos simulada para superar TEC-013, dos lecturas HTTP de los mismos HTML crearon cuatro filas de precio para dos categorías, dos respaldos y cero registros en `GanImportacion`. El guardado conserva los manuales y no duplica respaldos. Contradice FR-026, que exige devolver el resultado original sin escrituras. Aceptación: segunda lectura idéntica con mismo resultado, cero filas nuevas y registro trazable, incluso si cambió el nombre. [Evidencia](052-e2-independiente.py).

## TEC-016 · Dos bajas simultáneas pueden dejar stock negativo sin confirmación

- **Corrección verificada en el diff local sobre `471b1e1`.** Aprobó la regresión en SQL aislado. El contraste independiente dejó una única baja sin confirmación, saldo cero y un pedido de confirmación para la segunda. Al confirmarla explícitamente, se guardó. [Control](052-sanidad-incremento.py).

- **Ganadería 052 · P1 · Confirmado, abierto en `471b1e1` más la entrega local de Sanidad.** Una aplicación sanitaria y una baja ordinaria del mismo insumo leyeron 10 unidades disponibles. Cada una descontó 10 y ambas se confirmaron sin autorización de saldo negativo. La aplicación protege su lectura del frasco, pero la baja ordinaria no toma el mismo bloqueo. La existencia sintética se calculó a partir de las bajas confirmadas en dos sesiones, con lecturas sincronizadas. Las escrituras se ejecutaron en LocalDB privada. Aceptación: con 10 unidades y dos bajas simultáneas de 10, una se guarda y la otra pide confirmación sin dejar escrituras. La confirmación explícita y las reglas de las bajas ordinarias siguen operativas. [Control](052-sanidad-incremento.py).

- **Corrección local (entrega de Sanidad, por verificar en LocalDB privada de Codex).** `stock_repo.crear_baja` pasó a tomar `stock_baja_transaction` ([connection.py](../backend/src/db/connection.py:104)), un bloqueo sobre el mismo recurso `LaHerencia:ganaderia:sanidad` que ya usa `ganaderia_transaction("sanidad")`. Así el control de existencia y la escritura de la baja se serializan entre la vía ordinaria y la sanitaria (y entre dos bajas ordinarias): la segunda sesión relee la existencia ya descontada y pide confirmación en lugar de sobregirar. Cuando la aplicación sanitaria ya tomó el bloqueo, `crear_baja` reutiliza esa transacción y la baja queda atómica con la aplicación (se conserva la reversión conjunta de TEC verificada en `test_t075_fallo_en_la_baja_revierte_la_aplicacion`). La validación de entrada y la conversión de unidades quedan fuera del bloqueo, por lo que un motivo/rubro inválido sigue siendo un error de negocio sin abrir conexión. Regresión aislada determinística para el mismo insumo: [`test_t075_baja_ordinaria_y_sanitaria_del_mismo_insumo_se_serializan`](../backend/tests/localdb/test_ganaderia_e2_localdb.py:549); las pruebas previas de Sanidad se conservan intactas.
- **Límites de la corrección.** (1) El bloqueo es único para todo el stock de bajas: dos bajas ordinarias de productos distintos también se serializan entre sí (no por producto). Es intencional y acotado al flujo de bajas; no toca ajustes, órdenes de trabajo, recuento (bloqueo propio `LaHerencia:stock:recuento`) ni anulaciones. (2) No se tocó la anulación de bajas ni la pantalla. (3) No se cambiaron las reglas de rubros/centros ni se ampliaron a otros flujos de stock. (4) Verificación pendiente en LocalDB privada de Codex: no se corrió aquí (sin SQL Server, sin migración real).

## TEC-017 · Una baja ganadera puede imputarse a Sanidad vegetal

- **Corrección verificada el 28/11/2026 en el diff local sobre `471b1e1`.** La baja se guardó con «Sanidad animal» y centro Ganadería al coexistir con «Sanidad vegetal». Sin rubro exacto o con dos coincidencias exactas, se rechazó la aplicación propia sin guardar cabeceras ni detalles. Terceros con producto externo conservaron su recorrido sin baja. [Control HTTP y SQL](052-sanidad-api.py).

- **Ganadería 052 · P2 · Confirmado y abierto en `471b1e1` más la entrega local.** El selector toma el primer nombre que contiene «Sanidad». Con un catálogo sintético que contiene Sanidad vegetal (7) y Sanidad animal (9), la API registró la baja en Ganadería con rubro 7. Al retirar ambas coincidencias usó Pérdidas y bajas de insumos (11). La escritura del rubro se confirmó en SQL aislado. Aceptación pendiente de la regla contable del propietario. Una vez acordada, probar que la presencia de un rubro homónimo no cambia el destino y que la falta de configuración se trata según la decisión adoptada. [Control](052-sanidad-api.py).

## TEC-018 · Anular desde Stock puede dejar activa la aplicación sanitaria

- **Corrección verificada el 28/11/2026 en el diff local sobre `471b1e1`.** Stock devolvió 400 con indicación de anular desde Sanidad y conservó ambas activas. Sanidad anuló ambas y una falla inducida dejó ambas activas. La baja ordinaria se anuló desde Stock. Un caso sintético con baja anulada de antemano conservó su motivo al anular explícitamente la aplicación. [Control HTTP/SQL](052-sanidad-anulacion.py).

- **Ganadería 052 · P1 · Confirmado en `471b1e1` más la primera entrega local de T068.** La API de Stock devolvió 204 al anular una baja sanitaria y dejó activa su aplicación y consumidas las dosis del frasco. En ese estado, la API de Sanidad tampoco puede completar su anulación, porque el repositorio rechaza la baja ya anulada. Aceptación: la vía Stock debe indicar que la aplicación se anula desde Sanidad y conservar ambas activas; la vía Sanidad debe anularlas juntas. Las bajas ordinarias conservan su recorrido. [Control HTTP/SQL](052-sanidad-anulacion.py).

## TEC-019 · El importador no reconoce las hojas del Plan Sanitario Valorizado 2026

- **Corrección verificada el 28/11/2026 en el diff local sobre `471b1e1`.** El original devolvió 76 filas sin conexión SQL. El control con libro sintético confirmó frecuencia y dosis mensual, exclusión de servicios, aviso para archivo dañado, reintento completo y tratamiento de identidad conflictiva y catálogo ambiguo sin sobrescribir. [Formato](052-plan-sanitario-formato.py) · [API](052-plan-sanitario-api.py).

- **Ganadería 052 · P1 · Confirmado en `471b1e1` más la primera entrega local de T066.** El lector espera Mes y Dosis en una misma hoja. En el libro de referencia, `PlanAplicacionSanitario` usa `MesNum` y `AplicacionesMes`, y la cantidad por aplicación está en `DosisPorCategoria`. El lector devolvió 0 filas para 76 filas programadas. Aceptación: leer ambas hojas, conservar frecuencia, identificar categorías o productos pendientes y señalar conceptos que no consumen stock. Rechazar una planilla sin formato reconocido con un mensaje accionable. No activar el plan real durante la auditoría.

## TEC-020 · El requerimiento de campaña usa dosis que vencen antes y mezcla saldos negativos

- **Corrección verificada el 29/11/2026 sobre `471b1e1` más el diff local.** La API devolvió 14 disponibles y 11 faltantes. Contó un frasco adicional que vence el mismo día del inicio, eligió la próxima campaña sin selección explícita y pidió revisar el registro al finalizar un período. [Control HTTP/SQL](052-sanidad-requerimiento.py).

- **Ganadería 052 · P1 · Confirmado en `471b1e1` más la primera entrega local de T069.** Con demanda de 25 unidades, 14 utilizables durante la apertura de campaña, 7 que vencen antes y un frasco deficitario de −3, la API devolvió 18 disponibles y 7 faltantes. Aceptación: con corte explícito y campaña futura, excluir lo que vence antes de su inicio, sumar solo saldos utilizables de cada frasco y devolver 14 disponibles y 11 faltantes. El stock negativo de un frasco conserva su trazabilidad y no reduce el inventario utilizable de otros. [Control HTTP/SQL](052-sanidad-requerimiento.py).

## TEC-021 · Un ajuste en pesos puede disparar el control de retiro sanitario

- **Corrección verificada el 29/11/2026 sobre `471b1e1` más el diff local.** SQL aislado admitió ajustes en pesos e importe negativo sin motivo. Chromium confirmó que la edición muestra el aviso, no reenvía motivos históricos y exige una confirmación explícita si cambian los datos. [Control SQL](052-venta-carencia.py) · [Pantalla](052-venta-carencia-pantalla.cjs).

- **Ganadería 052 · P2 · Confirmado en `471b1e1` más primera entrega local de T070.** Un renglón exclusivamente en pesos, sin movimiento de hacienda, devolvió 409 por compartir tipo con una categoría en retiro. El formulario de alta y edición tampoco tiene forma de ingresar el motivo que exige ese 409. Aceptación: excluir ajustes que no son salida de animales, conservar el aviso en ventas reales y permitir leerlo y declarar el motivo desde el formulario habitual. [Control de API](052-venta-carencia.py).

## TEC-022 · El plan sanitario acepta cantidades con unidades incompatibles

- **Verificado el 30/11/2026 sobre `471b1e1` más el diff local.** La vista previa clasifica como incompleta la unidad distinta o no declarada, informa la causa por fila y conserva el plan vigente. [Control](052-plan-sanitario-api.py).

- **Ganadería 052 · P1 · Confirmado sobre `471b1e1` más el diff local.** En LocalDB privada la vista previa marcó nueva una fila del libro en «dosis» cuyo producto sanitario estaba configurado en «ml». El importador persiste el número y el requerimiento lo resta del saldo en la unidad del catálogo. Aceptación: la fila queda incompleta con motivo explícito si no se acredita una unidad común o equivalencia, y el plan vigente conserva su significado. [Control independiente](052-plan-sanitario-api.py).

## TEC-023 · Una aplicación puede confirmarse entre el aviso de retiro y la venta

- **Verificado el 30/11/2026 sobre `471b1e1` más el diff local.** Dos sesiones confirmaron que la aplicación espera el control y guardado de la venta. La venta siguiente vuelve a leer y pide el motivo. Alta y edición usan el bloqueo antes de leer. [Control](052-venta-carencia.py).

- **Ganadería 052 · P1 · Confirmado en `471b1e1` más cambios locales.** Dos sesiones SQL sintéticas dejaron confirmar una aplicación entre la lectura de retiro y el guardado de una venta sin motivo. El control debe aplicar el bloqueo sanitario antes de leer y conservarlo hasta guardar la venta y su motivo. La sincronización de stock posterior mantiene su recorrido. [Control](052-venta-carencia.py).

## TEC-024 · El importador de actas pierde la referencia original y no recibe los documentos de origen

- **Backend verificado el 30/11/2026 sobre `471b1e1` más el diff local.** La API leyó el encabezado acentuado, guardó el PDF sintético con su detalle transcripto y devolvió el archivo exacto al administrador. Reintentos XLSX y PDF renombrados conservaron el identificador y las filas. Campo recibió 403 y la vista previa no escribió. Pendiente verificar pantalla. [Control](052-veterinaria-actas.py).

- **Ganadería 052 · P1 · Confirmado en primera entrega local sobre `471b1e1`.** El reporte del reintento pierde `idActa`, el lector rechaza el encabezado «Categoría» con tilde y solo acepta XLSX. Entre los originales locales identificados por nombre hay 35 PDF y 2 JPEG; 31 PDF probados carecen de texto extraíble. La primera entrega guarda solo el nombre del respaldo. Aceptación: ofrecer una vía para registrar el PDF o imagen original junto con renglones comprobados por una persona, guardar el archivo con el acta y devolver la misma referencia al repetirlo. La previsualización y el contraste de stock deben ser de solo lectura. [Control](052-veterinaria-actas.py).

## TEC-025 · La pantalla de Sanidad todavía no completa los recorridos de trabajo

- **Cerrado en la entrega local sobre `3687e75`.** La compilación aislada generó 64 páginas. Con API simulada en Chromium se comprobó el alta de aplicación por Campo con selector de establecimientos por nombre, edición administrativa de producto y campaña, elección de factura y confirmación de actas Excel y PDF. Las vistas previas fallidas, reemplazadas y tardías no habilitaron la confirmación. El PDF también invalidó la vista previa con cambios de fecha, establecimiento y cantidad. Pantalla verificada con huella `df24fb8a347532b6de8dc392bbb7039571962d12d8230b643d3206988c3b02ce`. [Prueba](052-sanidad-pantalla.cjs).

- **Reverificado el 30/11/2026 sobre `3687e75` más cambios locales.** Chromium confirmó los dos defectos. El rol Campo no ve el botón de registro y «Confirmar» se habilita al seleccionar un archivo sintético, antes de previsualizar. Al corregir, la prueba exige el comportamiento esperado con `node auditoria/052-sanidad-pantalla.cjs`. Para reproducir esta primera entrega, usar `AUDIT_052_PANTALLA_LEGADO=1`. `AUDIT_052_UI_PORT` permite indicar el puerto del frontend aislado. El control intercepta la API y no envía actas. [Control de pantalla](052-sanidad-pantalla.cjs).

- **Ganadería 052 · P1 · Confirmado en el diff local sobre `471b1e1`.** Chromium con API interceptada mostró las ocho solapas y permitió elegir y guardar una factura de trabajo como Administrador. Campo pudo abrir Aplicaciones pero no vio «Registrar aplicación», pese a que el contrato le permite hacerlo. La revisión estática también identificó productos y plan sin edición desde pantalla, establecimientos ingresados como números, y confirmación de acta habilitada aun sin una vista previa vigente. Aceptación: respetar los permisos de carga del usuario Campo, resolver catálogos con nombres, completar operaciones del administrador y confirmar la misma carga que se revisó. [Control de pantalla](052-sanidad-pantalla.cjs).
- **Criterios de entrega de T074 · 30/11/2026.** En `main` `3687e75` más el diff local, la pantalla conserva la huella de la reverificación anterior (`37e1030b00bbc6762019bd9c618bf82f47989aab8a9d9fef06ee31733a9ee17`). El contrato de aplicaciones permite Administrador y Campo, y la vista sigue condicionando el botón a Administrador. Propuesta para la implementación: habilitar el registro para ambos roles y conservar las operaciones administrativas según los permisos de cada ruta. Resolver los establecimientos por nombre con un catálogo permitido para el rol que carga. En actas Excel y PDF/JPEG, habilitar «Confirmar» después de una vista previa exitosa e invalidarla al cambiar el archivo o, en la carga manual, la fecha, el establecimiento o los renglones. Una respuesta tardía de una vista previa anterior tampoco debe habilitar la confirmación. Completar la edición de productos y del plan con sus rutas administrativas.
- **Verificación de aceptación.** Con API interceptada, comprobar que Campo registra una aplicación y que el selector muestra nombres y envía el establecimiento elegido. Como Administrador, verificar edición de plan y productos. Para cada formato de acta, comprobar que confirmar queda inhabilitado al inicio, tras una vista previa fallida y después de cambiar los datos, y que la confirmación válida envía la misma carga revisada. T074 sigue abierto hasta que haya una entrega para verificar.

## TEC-026 · La conciliación mezcla créditos de Ganadería con otras actividades

- **Corrección verificada con datos sintéticos.** Gemini restringió el cálculo a documentos ganaderos y aplicaciones identificables. La compra o venta ajena conserva su origen. La cuenta mixta quedó en $100 en ambos cortes al sumar $250 de granos. Un cobro mixto redujo solo los $40 aplicados a hacienda y se informaron $25 sin vínculo entre dos cobros. Aprobaron 36 pruebas de conciliación y permisos con cero intentos ODBC y conexiones externas. El alcance de esta comprobación fueron los datos sintéticos y las rutas con fuentes simuladas. [Control](052-conciliacion-credito.py).

- **Ganadería 052, FR-023/R15 · P1 · Confirmado en el incremento de Gemini sobre `3687e75`.** `_creditos_ganaderia` selecciona contactos asociados a ventas ganaderas o pastaje y toma el saldo acumulado de todas sus actividades. En una cuenta sintética se esperaba un crédito ganadero constante de $100. Una venta de granos por $250 durante el ejercicio elevó ese saldo a $350 y redujo en $250 el flujo ganadero esperado.
- **Aceptación.** Calcular los créditos a cada corte desde los documentos ganaderos y sus cobros o créditos vinculados. Un movimiento ajeno de un contacto compartido no modifica la conciliación. Conservar los orígenes y explicitar el tratamiento de cobros cuya aplicación no es identificable. [Control aislado](052-conciliacion-credito.py).

## TEC-027 · La partida de deudas usa el vencimiento como fecha de pago

- **Corrección verificada con datos sintéticos.** Al corte se conservaron $500 vencidos e impagos, se descartó una compra liquidada antes de vencer y se calculó la porción ganadera de un pago parcial con otro posterior al cierre. Resultado $750 ($600 vencidos y $150 por vencer), y US$7,50 en la muestra. Se preserva la limitación visible de pagos sin vínculo. [Control](052-conciliacion-credito.py).

- **Ganadería 052, FR-023/R15 · P2 · Comportamiento confirmado en el incremento de Gemini sobre `3687e75`.** `saldo_deudas_por_vencimiento` conserva solo cuotas con vencimiento posterior al corte. Con una factura sintética del 01/01/2027 por $500 impaga, vencida el 01/02, devuelve $0 al cierre del 31/03. Tampoco consulta pagos anticipados. La salida identifica la partida como deudas con proveedores. R15 pide saldos a cada corte por vencimiento y la implementación incorpora una estimación por calendario.
- **Criterio pendiente de confirmación.** Para mostrar deuda pendiente, cruzar el vencimiento con los pagos aplicados hasta el corte y conservar vencidas impagas y pagos parciales. Si el propietario aprueba mantener la estimación por calendario, rotularla como cuotas con vencimiento futuro, explicitar el efecto de atrasos y anticipos, y registrar ese criterio en R15.
- **Criterio aprobado por Sergio el 30/11/2026.** Usar el saldo que seguía impago, incluidas las cuotas vencidas. Validar una cuota vencida impaga, otra pagada antes de vencer y una con pago parcial en el ejercicio. El vencimiento sirve para el desglose y la fecha efectiva del pago para el corte.

## TEC-028 · El recuento móvil agrupa hacienda de dueños distintos

- **Corrección verificada.** Se guardaron 12 cabezas propias, 5 del primer tercero y 3 del segundo con sus referencias por separado. Aprobó la cobertura del servicio de stock y el recorrido a 360 px con API simulada. [Control](052-movil.cjs).

- **Ganadería 052, T083 · P1 · Confirmado sobre `3687e75` más el incremento móvil.** Chromium con el rol Campo recibió 12 vacas propias, 5 de un cliente y 3 de otro en el mismo establecimiento. El formulario guardó las 12 propias y atribuyó las 8 de terceros a un solo contacto fijo. El servicio de stock devuelve hoy el nombre del dueño, y el formulario agrupa categorías de terceros con independencia del nombre. Un recuento pasa a ser la referencia para los movimientos posteriores.
- **Aceptación.** Identificar cada dueño con su referencia de stock, mostrar su nombre y preservar por separado la misma categoría de dos terceros en la carga. La API interceptada debe recibir las 5 y 3 cabezas con sus dueños respectivos. Ejecutar `AUDIT_052_DUENOS=1` con [el control a 360 px](052-movil.cjs).

## TEC-029 · Una vista previa tardía permite confirmar otro recuento de insumos

- **Corrección verificada.** Chromium demoró la vista previa de 12,5 L y se editó a 10 L. La respuesta tardía quedó descartada. Se obtuvo una nueva vista previa y se confirmó exactamente la carga revisada, con motivo. [Control](052-movil.cjs).

- **Ganadería 052, T092 · P1 · Confirmado sobre `3687e75` más el incremento móvil.** Chromium inició la vista previa con 12,5 L. Mientras la respuesta estaba demorada, Campo cambió la cantidad a 10 L. La pantalla mostró la vista previa de 12,5 L y envió 10 L al confirmar. La API fue interceptada y el control no escribió stock.
- **Aceptación.** La confirmación envía la misma carga revisada. Bloquear edición mientras se calcula o descartar respuestas obsoletas y pedir una nueva vista previa de los datos actuales. Ejecutar `AUDIT_052_PREVIA_TARDIA=1` con [el control a 360 px](052-movil.cjs).

## TEC-030 · Editar el producto cambia el plazo de retiro de aplicaciones anteriores

- **Corrección verificada en entorno aislado.** LocalDB conservó el plazo de 12 días al cambiar el catálogo a 3. Una aplicación nueva tomó 3 días y una corrección de la aplicación anterior conservó el historial. Chromium verificó la corrección administrativa con fuente y motivo, el historial con fecha y la continuidad de la carga para Campo. Ventas mostró un aviso explícito para una aplicación histórica sin plazo registrado. [Sanidad](052-sanidad-pantalla.cjs) · [Ventas](052-venta-carencia-pantalla.cjs).

- **Ganadería 052, T076 · P1 · Confirmado por código sobre `3687e75` y el diff local.** El cálculo del aviso de venta en `ventas_hacienda/repository.py` usa `p.CarenciaDias` de `GanProductoSanitario`. La cabecera de aplicación guarda el frasco y la fecha. El plazo aplicado es el del catálogo al consultar la venta.
- **Criterio aprobado por Sergio el 30/11/2026.** Guardar el plazo y su fuente al registrar la aplicación. Editar el catálogo afecta a las siguientes aplicaciones. Una corrección sobre una aplicación existente requiere motivo y conserva valor anterior, valor nuevo, fuente, usuario y fecha. Tratar como dato incompleto los registros históricos sin plazo verificable.
- **Aceptación.** Registrar un plazo sintético de 12 días y editar el producto a 3. Una venta al día 8 sigue mostrando el aviso de la primera aplicación. Una aplicación posterior usa 3 días. Una corrección explícita de la primera aplicación a 3 días cambia el aviso y conserva la evidencia de 12 → 3.

## TEC-031 · Dos pruebas del Tablero intentan consultar SQL

- **Sanidad 053 · P2 · Confirmado y abierto en `94ae6d9`.** La prueba de proyección de jornadas alcanza la consulta de necesidades de Presupuesto y la prueba de faltantes alcanza la consulta de Notificaciones. Sus simulaciones no cubren esas dependencias incorporadas en incrementos posteriores. El defecto afecta el aislamiento de las pruebas. No se reprodujo un fallo productivo.
- **Reproducción.** Desde `backend`, con `PYTHONPATH` apuntando a ese directorio, ejecutar `python ../auditoria/052-pruebas-aisladas.py tests/ganaderia tests/test_auth_roles_campo.py tests/test_stock_fifo.py`. Resultado: 303 aprobadas, 2 fallidas, 26 omitidas, 8 intentos ODBC bloqueados y cero conexiones externas. Casos `test_tablero_proyecta_jornadas_con_acta_pendiente_y_no_duplica_tareas` en `test_jornadas.py` y `test_fronteras_10_y_11_dias_monedas_propios_terceros_y_sin_escrituras` en `test_presupuesto.py`.
- **Aceptación.** Aislar las dependencias ajenas a cada escenario, conservar las aserciones y repetir la selección con cero fallos y cero intentos ODBC. Mantener los controles con SQL real en LocalDB privada.
