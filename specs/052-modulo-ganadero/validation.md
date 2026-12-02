# Validación del módulo 052

## Reverificación de TEC-013 a TEC-015 · 27/11/2026

En el incremento de correcciones sobre `37f7ec6`, Codex verificó 10 pruebas en LocalDB privada y 141 controles focalizados sin red ni ODBC con el usuario simulado. El control HTTP independiente confirmó lectura con mapeo real, alta con adjunto y rechazo sin respaldo o por tamaño, respuesta original al repetir una lectura y conservación del precio vigente en A→B→A. Verificó también el 409 sin escrituras si cambia el peso durante la descarga. Chromium comprobó los recorridos de administrador y lectura con API interceptada. [Control HTTP](../../auditoria/052-precios-reverificacion.py) · [Pantalla](../../auditoria/052-cierre-pantalla.cjs).

`npm run build` aprobó en una copia aislada del frontend y generó 63 páginas. Se observó un aviso de dependencias de React en `CuentaCorriente.tsx`, ajeno al recorrido. Se cierra T063 para valuación. T090 abarca los próximos incrementos y T088 queda pendiente de aplicación autorizada en producción.

## Verificación independiente · `37f7ec6` · 27/11/2026

Codex ejecutó 8 pruebas en LocalDB privada, 136 controles focalizados sin ODBC ni red con usuario simulado, dos confirmaciones HTTP concurrentes y el recorrido de pantalla con API interceptada. El cierre histórico, reversión y reconfirmación se comprobaron con datos sintéticos. T063 y T090 permanecen abiertas por la lectura HTTP de precios, el respaldo manual y la relectura idempotente. [Evidencia y cobertura FR-024–FR-027](../../auditoria/052-e2-37f7ec6.md).

## Etapa 2 · Base (T043–T049) · 27/11/2026 · Claude Code, pendiente de verificación de Codex (T090)

**Versión:** `main` sobre `25d50b8` (commit de este tramo: ver `git log`). Solo datos sintéticos en la instancia LocalDB privada `LaHerencia052E2`, con archivos en `%TEMP%\laherencia-localdb-052-LaHerencia052E2`. No se aplicó nada en WC: el DDL y los roles se aplican en T088, con backup.

**Comandos** (desde `backend/`):

```
python -m pytest -q tests/test_db_connection.py tests/test_auth_roles_campo.py tests/ganaderia
$env:LA_HERENCIA_LOCALDB_052 = "LaHerencia052E2"; python -m pytest -q tests/localdb/test_ganaderia_e2_localdb.py
python -m pytest -q --ignore=tests/localdb
```

**Resultados:**
- La suite completa da 1.723 aprobadas, 2 saltadas y 1 fallida.
- La falla es previa y ajena al tramo: `test_aplicaciones_pago_sugerencia::test_sugerir_sin_contacto_conocido_devuelve_vacio` consulta WC real y a la base le falta la columna `Fundamento` (migración de `70f8731` sin aplicar). Falla igual sin estos cambios.
- La prueba de LocalDB da 2 aprobadas.

| Requisito / tarea | Verificación | Estado |
|---|---|---|
| T045 DDL E2 | Dos corridas seguidas sin error ni duplicados; restricciones de estado, una valuación vigente por ejercicio y huella única de la fuente (LocalDB) | Verificado |
| T046 / FR-024 bloqueo | Recursos permitidos y rechazados (ejercicio como entero; texto, booleano y fuera de rango rechazados) | Verificado (unitario) |
| T046 · reutilización de la conexión | Es el mismo mecanismo que `bank_statement_import_transaction`, probado con dos sesiones reales en la 013 (`tests/localdb/test_carga_resumenes_013_localdb.py`) | Indirecto: se repite con datos de Ganadería en T062 y T075 |
| T047 / FR-025 fechas | Día calendario, fecha inválida → None, rango `<` día siguiente, 31/12/9999 sin límite | Verificado |
| T048 / FR-026 importaciones | Huella por contenido, emparejamiento uno a uno, fundamento por fila, respuesta original con `reprocesado` | Verificado (unitario); con SQL real en T072 |
| T049 / FR-017 roles | Campo y Veterinario solo en su área; Campo recibe 403 en Compras; Lectura sigue sin escribir; Administrador sin cambios (14 casos más 2 por API) | Verificado |

**Cobertura del tramo:** 6 de 6 tareas con verificación propia; 1 (la reutilización de la conexión) verificada en forma indirecta.

**Limitaciones:**
- El middleware corta a Campo y Veterinario por prefijo de ruta. Los endpoints de Ganadería que hoy exigen administrador (`exigir_admin`, p. ej. `POST /recuentos`) se habilitan para Campo en T073 y T083.

## Etapa 2 · Valuación, primer tramo (T052–T056) · 27/11/2026 · Claude Code, pendiente de verificación de Codex

**Pruebas:** `python -m pytest -q tests/ganaderia/test_precios_cierre.py tests/ganaderia/test_valuacion_cierre.py` da 16 aprobadas.

**Contra el mail al Estudio del 10/08/2023:**
- Con las páginas de marzo de 2023 (fixtures), el lector reproduce los precios: vacas 290, vaquillonas 490, toritos 445, toros 450 × 500 kg = $ 225.000, terneras 190–210 kg $ 87.831 y terneros 200–230 kg $ 101.132 por cabeza.
- Sin gastos de venta, el cálculo da $ 62.332.620 contra los $ 62.332.500 informados. La diferencia de $ 120 es redondeo de Sergio: toritos 445 × 367 kg = $ 163.315 por cabeza, informado como $ 163.300.
- Los 367 kg de toritos son el promedio que publica Cañuelas para "MEJ EyB". En el mail dice 350 kg.
- **Decisión de Sergio (27/11):** los cierres históricos también descuentan el % de gastos de venta.

**Invariante:** producción + tenencia = diferencia de inventario en US$ (prueba con altas y bajas de categorías).

**Confirmación (unitario):** con la huella vieja da `CierreDesactualizado` (409) y no graba nada; si falta un precio tampoco graba; con todo correcto graba la cabecera y un renglón por categoría.

**Limitaciones:**
- El % de gastos de venta es el total del ejercicio (confirmado por Sergio el 27/11/2026; FR-008 actualizada).

### Toritos reproductores (27/11/2026)
- Las pruebas de `test_precios_cierre.py` dan 10 aprobadas.
- Con la ventana del ejercicio y la raza configurada, el precio es por cabeza.
- Sin ventas de reproductores (03/2023), cae a MEJ EyB × 350 kg = $ 155.750, con el aviso en el detalle.
- Sin ninguna fuente, va a carga manual.
- Raza confirmada por Sergio: Aberdeen Angus general, negro o colorado, promediados por cabezas vendidas (prueba propia). Pedigrí y PC. no entran.

## Etapa 2 · Valuación, segundo tramo (T054, T056–T059, T062) · 27/11/2026 · Claude Code, pendiente de verificación de Codex

**Comandos** (desde `backend/`):

```
python -m pytest -q tests/ganaderia
$env:LA_HERENCIA_LOCALDB_052 = "LaHerencia052E2"; python -m pytest -q tests/localdb/test_ganaderia_e2_localdb.py
```

**Resultados:** las pruebas de Ganadería dan 98 aprobadas; LocalDB, 7 aprobadas, repetido 5 veces con el mismo resultado.

| Caso (SQL real, instancia privada) | Resultado |
|---|---|
| Guardar lectura de marzo 2023 (Cañuelas + ESyC) | 2 respaldos, 2 precios vigentes |
| Releer la misma página | No duplica el respaldo; sigue un solo precio vigente por categoría |
| Corregir un precio leído sin motivo | Rechazado. Con motivo se graba, y una relectura no lo pisa |
| Carga manual sin lectura ni respaldo | Rechazada. Con respaldo (PDF) se graba como fuente "Manual" |
| Dos confirmaciones simultáneas (barrera antes del bloqueo, dos sesiones) | 1 confirmada y la otra "ya confirmada" (409); 1 cabecera y 1 renglón |
| Control negativo sin bloqueo | Nunca da el 409: reemplazo silencioso de la primera o error crudo del índice único, según cómo se crucen las sesiones |
| Fallo en un renglón (FK inválida) | No queda nada grabado; el bloqueo queda libre |
| Leer la valuación confirmada | Coincide con lo confirmado |
| Cambian las cabezas al cierre | Pasa a "a reconfirmar" sin borrarse; se puede volver a confirmar y la anterior queda como historia |

**Contrato:** `{ejercicio}` es el año de inicio (2025 = 2025/26), porque la barra de la etiqueta daba 404. `GET /resultado` agrega `valuacion: "confirmada" | "estimada"` por período.

**Limitación:** el resultado por campo (San Pedro / La Herencia) sigue con la valuación estimada; la confirmada es del total de los campos.

## Etapa 2 · Valuación, tercer tramo (T060, T061) · 27/11/2026 · Claude Code, pendiente de verificación de Codex

**Cierres históricos (T060):**
- **Mails al Estudio** (Outlook, solo lectura):
  - 10/08/2023: precios por cabeza al 31/03/2023, con el PDF de precios.
  - 28/07/2021: solo cabezas al 31/03/2021 (La Herencia 369 + San Pedro 58 = 427), sin precios. Ese cierre queda "estimado".
- **Simulación en WC** (solo lectura): % de gastos 2022/23 = 3,93 %, TC 208,19. Bruto informado $ 62.332.500 y neto de gastos **$ 59.884.063,89**. Por decisión de Sergio, los períodos quedan comparables.
- **LocalDB:** graba como Confirmada/InformadoEstudio con el respaldo; la lectura devuelve el neto; un segundo `grabar` se rechaza ("no se pisa"); el cierre informado no entra en "a reconfirmar".
- **No aplicado en WC:** depende de T088 (DDL E2 con backup).

**Pantalla (T061):**
- `/ganaderia/cierre` muestra las categorías con precio, fuente, fecha y si fue corregido; leer precios (con aviso de no leídos), corrección con motivo, confirmar, estado y producción/tenencia.
- `npx tsc --noEmit` sin errores.
- **Sin recorrido en el navegador:** las tablas E2 no están en WC.

**LocalDB:** 8 aprobadas.

## Etapa 2 · Sanidad, primer tramo (T064, T065, T067 + rutas mínimas + casos de T075) · 27/11/2026 · Claude Code, pendiente de verificación de Codex

**Alcance de este tramo** (encargo autorizado): solo T064, T065 y T067 con sus rutas mínimas y los casos de T075 que les corresponden (aplicación con baja en centro 2, fallo inducido que revierte, concurrencia que agota el frasco + control negativo sin bloqueo). T066, T068–T074, T076, T077 y los demás casos de T075 (anular, actas) quedan fuera.

**Backend:**
- `backend/src/features/ganaderia/sanidad.py` (nuevo):
  - **T064** `productos()`, `guardar_producto()` (upsert por `IdProducto`, valida tipo/dosis/unidad y que el producto exista en Compras), y el control `productos_sin_carencia()` ("producto sin carencia cargada").
  - **T065** `crear_frasco()` y `frascos()`: las dosis disponibles = iniciales − aplicadas (de aplicaciones no anuladas, solo dosis que salieron del frasco), **calculadas, no guardadas**.
  - **T067** `registrar_aplicacion()` dentro de `ganaderia_transaction("sanidad")` (bloqueo tomado antes de leer el frasco y las dosis aplicadas): valida frasco y vencimiento (vencido sin `motivoVencido` → 422), controla dosis del frasco y stock (falta → 409 sin `confirmar`), crea la baja de stock en la **misma** transacción (motivo "Aplicación sanitaria", `IdCentro` 2) y graba cabecera + detalle por categoría/dueño. Terceros con su propio producto → sin baja; dosis propia aplicada a terceros → `recuperoAFacturar`. Invariante: Σ dosis propias = cantidad de la baja.
- `backend/src/features/remitos/stock_repo.py`: `crear_baja(..., sanitario=True)` acepta el motivo reservado `MOTIVO_SANITARIO = "Aplicación sanitaria"` y confía en el rubro/centro resueltos por Ganadería; **no** se tocan las validaciones de las bajas ordinarias (`opciones_bajas()` sigue ofreciendo solo `MOTIVOS_BAJA`). El rubro se resuelve en `sanidad._rubro_baja_sanitaria()` (Sanidad si existe en `dbo.Rubros`, si no Pérdidas) — decisión pragmática a confirmar con Sergio contra `GanRubroMapa`.
- `backend/src/features/ganaderia/router.py`: rutas mínimas `GET /sanidad/productos`, `PUT /sanidad/productos/{id}` (admin), `GET|POST /sanidad/frascos`, `POST /sanidad/aplicaciones`. El rol `Campo`/`Veterinario` queda gobernado por el middleware T049 (prefijo `/api/ganaderia/sanidad/*`).

**Pruebas (T075) en `backend/tests/localdb/test_ganaderia_e2_localdb.py`** (LocalDB privada; la existencia FIFO, la conversión de unidad y el rubro se simulan, lo transaccional es SQL real):
| Caso | Esperado |
|---|---|
| Aplicación con baja en centro 2 | 1 aplicación con `IdBaja`, baja con motivo "Aplicación sanitaria" e `IdCentro` 2; Σ dosis propias = cantidad de la baja = 10 |
| Fallo inducido en la baja (categoría FK inválida) | No queda nada: 0 aplicaciones, 0 detalle, 0 bajas; el bloqueo queda libre |
| Dos aplicaciones simultáneas que agotan el frasco (barrera antes del bloqueo) | Una aplica; la otra relee dosis agotadas y pide confirmación (409); 1 aplicación grabada |
| Control negativo sin bloqueo | Ninguna pide confirmación; el frasco queda sobreaplicado (2 aplicaciones, 20 dosis) |

**TEC-017 (Sergio, 28/11/2026): rubro exacto «Sanidad animal» o configuración inválida.** El resolvedor real de rubro se prueba contra una `dbo.Rubros` sintética (el fixture ya no lo simula en estos casos):
| Caso | Esperado |
|---|---|
| Rubro exacto «Sanidad animal» presente | La baja se imputa a ese `IdRubro` y a `IdCentro` 2 (Ganadería) |
| Falta el exacto (solo hay un parcial «Sanidad animal vacunas» y «Pérdidas…») | `ConfiguracionSanitariaInvalida` (HTTP 409 de negocio); 0 aplicaciones, 0 detalle, 0 bajas; bloqueo libre |
| Dos filas «Sanidad animal» (ambiguo) | `ConfiguracionSanitariaInvalida`; nada escrito |
| Tercero con producto externo, sin `dbo.Rubros` | Registra la aplicación sin baja (`bajaStock: false`, `dosis` 0); no requiere rubro ni da error |

**No ejecutado.** La política del entorno deniega la ejecución de Python/pytest (incluso `python -m py_compile` con el sandbox desactivado quedó bloqueado por aprobación). Las pruebas **no se corrieron** y no hay instancia LocalDB levantada en este tramo. Por eso **T064/T065/T067 quedan sin marcar** en `tasks.md`. Revisión estática de sintaxis y de las rutas de llamada hecha a mano.

## Etapa 2 · Sanidad, T070 (aviso de carencia en ventas de hacienda) · 29/11/2026 · Claude Code, pendiente de verificación de Codex

**Alcance** (encargo autorizado): solo T070. Integrar el aviso de carencia en el alta (POST) y la edición (PUT) normales de ventas de hacienda, con el motivo registrado de forma atómica con la venta, sin sobrebloquear ventas fuera del retiro.

**Backend:**
- `backend/src/features/ventas_hacienda/repository.py`:
  - `avisos_carencia(fecha_venta, lineas)`: una categoría está en carencia si tiene una aplicación sanitaria **propia** (`Dueno='propio'`), **no anulada** (`Anulado=0`), de un producto con `CarenciaDias` cargada, con `Fecha ≤ fecha_venta` y `DATEADD(DAY, CarenciaDias, Fecha) > fecha_venta`. La categoría vendida se deriva del tipo de hacienda del renglón con el mismo mapeo del stock (`stock.categoria_de_tipo_hacienda`). Devuelve avisos `{tipo:"carencia", categoria, producto, fechaAplicacion, carenciaDias, finCarencia, texto}`.
  - `_resolver_motivo_carencia(...)`: si hay avisos y no hay `motivoCarencia` → `CarenciaRequiereMotivo` (con los avisos); si hay avisos y motivo → lo normaliza (recorta a 500) para guardarlo; sin avisos → `None` (no guarda nada, no sobrebloquea).
  - `create_venta`/`update_venta` reciben `motivo_carencia`; el motivo se inserta/reemplaza en `GanVentaCarenciaMotivo` **dentro de la misma `execute_write_transaction`** que la venta. `delete_venta` limpia también esa tabla. `get_motivo_carencia(id_venta)` lo lee para el detalle.
- `backend/src/features/ventas_hacienda/schemas.py`: `motivoCarencia` (opcional, ≤500) en el request de alta/edición y en la respuesta de detalle.
- `backend/src/features/ventas_hacienda/router.py`: POST/PUT atrapan `CarenciaRequiereMotivo` → **HTTP 409** con `{error:"carencia", requiereMotivoCarencia:true, avisos:[...]}`; el GET de detalle y las respuestas de alta/edición devuelven el motivo guardado.
- DDL de `GanVentaCarenciaMotivo` agregado a `backend/scripts/ganaderia_tablas_e2_20261127.py` (idempotente, simulado; se aplica recién en T088 con backup verificado).

**Supuestos documentados** (no acordados puntualmente con Sergio, explicitados en el docstring de `avisos_carencia`): cruce por categoría y fecha (no por establecimiento ni por caravana individual, porque el modelo registra cabezas por categoría, no animales identificados); solo aplicaciones a hacienda propia; un producto sin carencia cargada no bloquea acá (lo avisa el control de sanidad T064). **Brecha del modelo:** `[Tipo Hacienda]` (ventas) y `GanCategoria` (sanidad) son taxonomías distintas; el aviso depende de la calidad del mapeo `categoria_de_tipo_hacienda` (alias). Un tipo sin mapeo no genera aviso (no se inventa categoría).

**Pruebas sintéticas** `backend/tests/ventas_hacienda/test_carencia_070.py` (sin base ni red; se mockean el mapeo del stock, `fetch_all` y `execute_write_transaction`): arma el aviso con fecha/categoría y `finCarencia` correctos; vacío si el tipo no mapea; bloqueo sin motivo; motivo ignorado sin carencia; motivo normalizado con carencia; integración en `create_venta` (bloquea sin motivo, guarda el motivo con el `IdVenta` de la cabecera, no guarda si no hay carencia) y en `update_venta` (borra y reinserta el motivo).

**No ejecutado.** Igual que el tramo anterior: la política del entorno bloquea ejecutar Python/pytest. Las pruebas **no se corrieron**; las corre Codex. Por eso **T070 queda sin marcar** en `tasks.md`.

**Encargo a Codex (T090).** Contrastar el diff, crear una instancia LocalDB **nueva** verificada vacía, correr `tests/localdb/test_ganaderia_e2_localdb.py` (nuevos casos de sanidad) más `tests/ganaderia` y la regresión del backend, y verificar la baja en centro 2 con la conversión de unidad real. Producción, commit y push fuera de alcance.

## Etapa 2 · T070 — TEC-021 (ajuste en pesos + formulario de carencia) · 29/11/2026 · Claude Code, pendiente de verificación de Codex

**Alcance** (encargo autorizado): corregir TEC-021 dentro del mismo recorrido de T070; completar el flujo mínimo en el formulario `VentaHaciendaForm` (no la pantalla de Sanidad T074). Sin producción, commit, push ni otros tramos; no se ejecutaron comandos ni pytest (Codex verifica).

**Backend — `avisos_carencia` (`repository.py`):** solo dispara el retiro un renglón que es una **salida real de animales** de la categoría. Antes, cualquier renglón cuyo tipo mapeaba a una categoría en carencia generaba el 409, incluso un renglón exclusivamente en pesos sin movimiento de hacienda. Ahora cada renglón se evalúa con `categorias.cabezas_y_kg(cantidad, unidadMedida, pesoTotal, pesoTipico)` (peso típico por categoría leído de `GanCategoria.PesoTipicoKg`) y solo aporta su categoría si `esHacienda` **y** `cabezas > 0`. Esto excluye: renglones en `Pesos` (`esHacienda = false`), los que no mueven cabezas (`cabezas = 0`) y las devoluciones/ajustes con `cabezas < 0`. Una venta que mezcla una salida real con un ajuste en pesos de la misma categoría conserva el aviso por la salida. El resto del control (motivo atómico, 409) no cambia.

**Frontend — `frontend/src/components/ventas-hacienda/VentaHaciendaForm.tsx` + `services/ventasHaciendaApi.ts`:** `VentaHaciendaAltaInput` suma `motivoCarencia?: string | null`. El formulario:
- Envía `motivoCarencia` (recortado, o `null`) en alta y edición.
- Reconoce **solo** el 409 de carencia (`err.status === 409 && err.detalle.requiereMotivoCarencia`): muestra los `avisos` y un campo de motivo, conservando datos y lock (no navega ni libera el bloqueo). Los demás 409 (bloqueo de edición) mantienen su tratamiento genérico.
- Permite el **reintento explícito**: con el motivo cargado, «Guardar» (rotulado «Confirmar venta en retiro») reenvía con el motivo; si el motivo está vacío se avisa sin llamar al backend.
- **Limpia la confirmación** cuando cambian los datos relevantes (renglones o fecha), porque de ellos depende el control; así un cambio obliga a recalcular la carencia en el próximo guardado.
Se reutilizan los componentes existentes (toasts, `inputCompacto`, clases `status-warning`); no se tocó la pantalla de Sanidad T074.

**Regresiones sintéticas** agregadas en `backend/tests/ventas_hacienda/test_carencia_070.py` (sin base ni red): un renglón en `Pesos` no consulta ni avisa carencia; un renglón en cero tampoco; una devolución con cabezas negativas tampoco; y una venta real mezclada con un ajuste en pesos de la misma categoría **sí** conserva el aviso. Los casos previos se actualizaron para usar renglones que mueven cabezas y para despachar las dos lecturas de `fetch_all` (peso típico + carencia).

**No ejecutado.** La política del entorno bloquea ejecutar Python/pytest y el build del frontend. Las pruebas **no se corrieron**; las corre Codex.

## Etapa 2 · Sanidad · anulación de aplicación (T068 + casos de T075) · 28/11/2026 · Claude Code, pendiente de verificación de Codex

**Alcance** (encargo autorizado): solo T068 y sus casos de T075 (anular revierte la aplicación y su baja). El resto de T066, T069–T077 y los demás casos de T075 (actas) siguen fuera.

**Backend:**
- `backend/src/features/ganaderia/sanidad.py`: `anular_aplicacion(id_aplicacion, motivo)` dentro de `ganaderia_transaction("sanidad")`:
  - exige `motivo` (ValueError si falta/espacios); aplicación inexistente → `LookupError`; aplicación ya anulada → ValueError (reintento rechazado).
  - **motivo acotado:** ValueError si supera 255 caracteres (la columna más corta es `Stock_Bajas.MotivoAnulacion` nvarchar(255); `GanAplicacionSanitaria.MotivoAnulacion` es 300). Así el mismo motivo entra en ambos registros.
  - se quitó el parámetro `usuario`: no había columna donde guardar al autor de la anulación, así que no se pasaba a ninguna escritura (el router ya no lo calcula).
  - **conserva el historial:** marca `Anulado = 1` y `MotivoAnulacion`; no borra la cabecera ni el detalle.
  - cuando hay `IdBaja`, reutiliza `stock_repo.anular_baja(..., sanitario=True)` en la **misma** transacción/conexión (bloqueo ya tomado): el stock descontado y el saldo de dosis del frasco vuelven solos (ambos se recalculan ignorando lo anulado, `Anulada = 0` / `Anulado = 0`).
  - terceros con producto propio del dueño (sin `IdBaja`): solo se marca la aplicación; `bajaAnulada: false`.
  - fallo en cualquiera de las dos escrituras → rollback de las dos (atomicidad del bloqueo).
  - **TEC-018 (corrección acotada):** la baja de motivo reservado «Aplicación sanitaria» **no** puede anularse desde el flujo ordinario de Stock: `stock_repo.anular_baja` ahora exige `sanitario=True` para ese motivo y, sin él, corta con 400 avisando de anular desde Sanidad (las bajas ordinarias conservan su recorrido y su motivo original). Si la baja ya estaba anulada **de antes** (estado previo inconsistente), `anular_aplicacion` **no repara el dato** ni vuelve a tocar el stock: solo marca la aplicación e informa `bajaYaAnulada: true` (`bajaAnulada: false`). El resultado pasó a `{idAplicacion, bajaAnulada, bajaYaAnulada}`.
- `backend/src/features/remitos/stock_repo.py`: `anular_baja(id_baja, motivo, *, sanitario=False)` — guarda el motivo de la baja en el SELECT y rechaza la vía ordinaria para `MOTIVO_SANITARIO`.
- `backend/src/features/ganaderia/router.py`: `POST /api/ganaderia/sanidad/aplicaciones/{id}/anular` (admin), body `{motivo}`; `LookupError` → 404, `ValueError` → 422; corre controles tras anular.

**Pruebas (casos de T075 + regresión TEC-018) en `backend/tests/localdb/test_ganaderia_e2_localdb.py`:**
| Caso | Esperado |
|---|---|
| Anular revierte aplicación y baja | `Anulado = 1` + motivo en la aplicación (detalle intacto); baja `Anulada = 1` + motivo; dosis del frasco vuelven a 0 aplicadas; `{bajaAnulada: true, bajaYaAnulada: false}` |
| Anular aplicación de terceros sin baja | Solo marca la aplicación; `{bajaAnulada: false, bajaYaAnulada: false}`; 0 bajas en `Stock_Bajas` |
| Motivo vacío, inexistente y doble anulación | ValueError por motivo; `LookupError` si no existe; segunda anulación → ValueError "ya está anulada"; una sola baja anulada |
| Fallo inducido al marcar la aplicación | RuntimeError; ni la baja ni la aplicación quedan anuladas (rollback); bloqueo liberado |
| TEC-018 · Stock no puede anular baja sanitaria | `stock_repo.anular_baja` sin `sanitario` → ValueError "…Sanidad"; aplicación/baja siguen activas, dosis consumidas; la vía sanitaria sí las anula juntas |
| TEC-018 · baja anulada de antes | `{bajaAnulada: false, bajaYaAnulada: true}`; aplicación `Anulado = 1`; el `MotivoAnulacion` de la baja previa **no** se pisa (sin reparación automática) |
| TEC-018 · motivo demasiado largo (256) | ValueError "demasiado largo"; la aplicación sigue activa (rechazo antes de tocar nada) |

**No ejecutado.** La política del entorno sigue denegando correr Python/pytest/`py_compile` en esta sesión. Las pruebas **no se corrieron**; revisión estática de sintaxis y de las rutas de llamada hecha a mano. Codex (T090) verifica en LocalDB privada. Producción, commit y push fuera de alcance.

## Etapa 2 · Sanidad · plan sanitario y campañas oficiales (T066) · 28/11/2026 · Claude Code, pendiente de verificación de Codex

**Alcance** (encargo autorizado): solo T066 — el plan sanitario por ejercicio, categoría, mes, producto y obligatoriedad; las campañas oficiales con fechas cargadas del acta (no fijas); la importación del Plan Sanitario Valorizado con el helper de T048; y las rutas mínimas de plan del contrato. **Fuera:** T069 (requerimiento de dosis), la pantalla (T074), las actas (T072) y los demás tramos. No se tocaron datos reales ni se activó ningún plan real.

**Backend (`backend/src/features/ganaderia/sanidad.py`):**
- `plan(ejercicio)` y `campanias(ejercicio)`: lectura por nombre (categoría/producto), nunca ids internos en pantalla; las fechas de campaña se devuelven en ISO.
- `guardar_plan(ejercicio, datos, usuario)` (PUT): **reemplaza** el plan y las campañas del ejercicio en una sola `ganaderia_transaction("sanidad")` (DELETE + INSERT). Valida mes 1-12, dosis > 0, categoría y producto presentes, período ∈ otoño/primavera y `desde ≤ hasta`.
- `leer_plan_valorizado(contenido: bytes)` **(TEC-019, 28/11/2026):** lee el Excel real desde bytes (openpyxl, `read_only`). El «Plan Sanitario Valorizado 2026» **no** es una planilla plana: son tres solapas relacionadas por el `IdProducto` interno del libro — `PlanAplicacionSanitario` (Producto, IdProducto, MesNum, Categoria, AplicacionesMes, Referencia; 76 filas), `DosisPorCategoria` (Producto, IdProducto, Categoria, DosisPorAnimal) y `ProductosSanitarios` (IdProducto, Producto, NombreComercial, Unidad, PrincipioActivo, UsoSanitario, TipoConcepto, PrecioUSD). Decisiones: la dosis sale de cruzar `(IdProducto, Categoria)` contra `DosisPorCategoria` (75/76 cruzan; la que no queda `incompleta`, no se inventa); la **frecuencia** `AplicacionesMes` se conserva y la dosis mensual total `DosisPorAnimal × AplicacionesMes` va en el campo existente `DosisPorCabeza` (semántica documentada; dosis por animal y frecuencia quedan a la vista en la fila cruda); `TipoConcepto` decide qué se carga — solo **Producto** e **Insumo** (47+6=53); **Servicio** y **Arancel** (10+13=23) **no** se cargan como dosis, con fundamento por fila; la columna `Referencia` **no** prueba obligatoriedad, así que las filas importadas quedan `Obligatoria = False` (sin regla acordada no se deduce); el `IdProducto` del libro es **interno** (solo para cruces entre solapas) — contra el catálogo se resuelve **por nombre y solo si la coincidencia es inequívoca** (`_resolver_plan`). **No escribe.** Un libro con otra estructura se **rechaza** con `PlanValorizadoIncompatible` (subclase de `ValueError` → 422): nunca un «éxito» con 0 filas. Helper `_mes` (número o nombre de mes es).
- `importar_plan(ejercicio, contenido, nombre, usuario, confirmar)`: usa el helper T048 (`huella`, `buscar_original`, `emparejar`, `conteos`, `statement_registro`). Vista previa (sin `confirmar`): empareja contra el plan cargado y da conteos + estado/fundamento por fila, **sin escribir**. Confirmación: dentro de `ganaderia_transaction("sanidad")`; si la huella ya existe devuelve la respuesta original **completa (con las filas)** y `reprocesado: true`; si no, inserta solo las filas `nueva` y registra la importación. **Identidad ≠ validez (TEC-019):** la clave de unicidad del plan es (IdCategoria, Mes, IdProducto) — las filas del plan vigente solo traen la identidad y siempre valen; las del archivo además deben ser cargables y traer dosis > 0, si no quedan `incompleta`. Se controlan las **claves repetidas dentro del archivo**: misma identidad con los mismos datos se carga una sola vez (las copias pasan a `existente`), misma identidad con dosis distinta es **conflicto** (todas `incompleta`, no se decide cuál vale) — así no se duplica ni se pisa el plan vigente. La **huella lleva el ejercicio adelante**, para no confundir el mismo archivo entre ejercicios (sí se reconoce al reimportarlo en el mismo).

**Rutas (`router.py`, contrato "Sanidad"):**
- `GET /api/ganaderia/sanidad/plan/{ejercicio}` (admin) → `{ejercicio, renglones, campanias, periodos}`.
- `PUT /api/ganaderia/sanidad/plan/{ejercicio}` (admin) → reemplaza plan + campañas; `ValueError` → 422.
- `POST /api/ganaderia/sanidad/plan/{ejercicio}/importar` (admin, multipart `archivo` + `confirmar`) → vista previa o confirmación del Plan Sanitario Valorizado.

**Pruebas sintéticas aisladas (`backend/tests/ganaderia/test_plan_sanitario.py`, sin base ni red):**
| Caso | Esperado |
|---|---|
| `_mes` | número y nombre de mes, fuera de rango → None |
| Lectura del Excel real (3 solapas sintéticas) | cruza la dosis por `(IdProducto, Categoria)`, conserva la frecuencia (`AplicacionesMes=2` → dosis mensual = 1.5×2 = 3.0), marca `cargable` por `TipoConcepto`, deja `obligatoria=False`; producto sin cruce queda sin dosis |
| Libro incompatible | sin la solapa del plan, o con columnas faltantes → `PlanValorizadoIncompatible` (no 0 filas) |
| Vista previa | nueva / existente / incompleta (servicio no cargable; sin dosis) con sus conteos y fundamento por fila; `reprocesado: false` |
| Vista previa no escribe | `execute_write_transaction` instrumentado para fallar si se llama |
| Confirmar inserta solo las nuevas | un único INSERT de `GanPlanSanitario` con `(2025, 1, 4, 50, 2.0, 0, "sergio")` (Obligatoria 0: la Referencia no la prueba); registra la importación |
| Reproceso (misma huella) | devuelve la respuesta original **con filas** y `reprocesado: true`, sin escribir |
| Huella por ejercicio | el mismo archivo en 2025 y 2026 consulta huellas distintas (no se confunde entre ejercicios) |
| Claves repetidas en el archivo | mismos datos → una `nueva` + una `existente` (se carga una vez); dosis distinta → ambas `incompleta` (conflicto) |
| `guardar_plan` validaciones | ValueError por mes, dosis, categoría, producto, período inválido y `desde > hasta` |
| `guardar_plan` reemplaza | DELETE plan + DELETE campañas + INSERTs, todo en la transacción |

**Limitación (a confirmar antes de T088):** el layout de las tres solapas y los nombres de columnas (TEC-019) los cotejó Codex contra el `Plan Sanitario Valorizado 2026.xlsx` real (solo lectura, sin importar): 76 filas, 75 con cruce de dosis, 47 Producto + 6 Insumo + 10 Servicio + 13 Arancel. El lector de esta sesión se validó con workbooks sintéticos fieles a ese layout (sin datos reales). Antes de aplicar en WC hay que cotejar los nombres de categorías/productos del archivo real contra los alias de `GanCategoriaAlias` y el catálogo de `GanProductoSanitario`; las filas sin coincidencia inequívoca quedan `incompleta` y no se insertan. **Pendiente de regla con Sergio:** la obligatoriedad (hoy `False` para todo lo importado) y si la columna `Referencia` debe mapearse a algún dato del plan.

**No ejecutado.** Igual que los tramos anteriores: la política del entorno deniega correr Python/pytest en esta sesión, así que las pruebas **no se corrieron** (quedan listas en el archivo). Revisión estática de sintaxis y de las rutas de llamada hecha a mano. Codex (T090) verifica en LocalDB privada. Producción, commit y push fuera de alcance.

## Etapa 2 · Sanidad · requerimiento de dosis — corrección TEC-020 (T069) · 29/11/2026 · Claude Code, pendiente de verificación de Codex

**Alcance** (encargo autorizado): corregir el cómputo del requerimiento de campaña (TEC-020) y la selección de campaña por defecto dentro de T069. No se tocó el resto de Sanidad ni datos reales. Sin commit, push ni despliegue.

**Problema (TEC-020).** Con demanda de 25, 14 utilizables en la apertura de campaña, 7 que vencen antes de su inicio y un frasco sobreaplicado (saldo −3), la API devolvía 18 disponibles y 7 faltantes: contaba los 7 que vencían antes (filtraba por «vencido hoy», no por el inicio de la campaña) y restaba 3 por el saldo negativo del frasco deficitario.

**Backend (`backend/src/features/ganaderia/sanidad.py`):**
- `requerimiento(ejercicio, campania=None, fecha=None)`: `fecha` es el **corte** (hoy por defecto) — la fecha a la que se cuenta el stock y desde la que se mide la vigencia de los frascos. Un frasco solo suma si `vencimiento ≥ max(corte, inicio de la campaña)` y solo con su saldo **positivo** (`dosisDisponibles > 0`). El frasco sobreaplicado conserva su trazabilidad pero no descuenta del inventario de los demás. `faltante` sigue sin poder ser negativo.
- Nueva selección de campaña: si no se indica `campania`, se usa la **vigente al corte** o la **próxima a empezar** (`_campania_vigente_o_proxima`). Sin ninguna campaña configurada con fechas, no se calcula nada y se devuelve `{campania: null, aviso, renglones: []}` pidiendo cargar el período.
- Campaña cuyo período ya terminó (`hasta < corte`): se agrega un `aviso` que pide revisar el registro de aplicaciones, **sin afirmar** que la campaña no se cerró. Mismo criterio aplicado al texto del aviso `campania_atrasada` en `_avisos`.
- El supuesto de aviso de **30 días** (`DIAS_POR_VENCER` / `DIAS_CAMPANIA`) sigue como constante documentada y configurable; el contrato no fija días.

**Contrato:** actualizado `specs/052-modulo-ganadero/contracts/api-ganaderia.md` (respuesta de `GET /sanidad/requerimiento`, reglas TEC-020, autoselección de campaña y aviso de período terminado).

**Pruebas sintéticas aisladas (`backend/tests/ganaderia/test_plan_sanitario.py`, sin base ni red):**

| Caso | Esperado |
|---|---|
| `_campania_vigente_o_proxima` con vigente | gana la vigente al corte aunque haya próxima |
| `_campania_vigente_o_proxima` sin vigente | gana la próxima a empezar (inicio más cercano) |
| Solo campañas terminadas / sin campañas | `None` (no hay con qué calcular) |

El control HTTP/SQL de Codex (`auditoria/052-sanidad-requerimiento.py`) ya cubre el escenario 25/14/11: frasco que vence antes del inicio excluido, frasco deficitario que no descuenta, `>=` que incluye vencimiento el día del inicio (18 al sumar un frasco que vence al comenzar), autoselección igual a la campaña explícita y aviso al borrar las campañas.

**No ejecutado.** La política del entorno sigue denegando correr Python/pytest en esta sesión; las pruebas **no se corrieron**. Revisión estática a mano. Codex (T090) verifica en LocalDB privada. T069 **no se marca cerrada** hasta esa verificación. Producción, commit y push fuera de alcance.

## Etapa 2 · Sanidad · T071–T075 + corrección TEC-024 · 30/11/2026 · Claude Code, pendiente de verificación de Codex

**Alcance** (encargo autorizado): completar Sanidad T071–T075 (veterinaria, actas, endpoints, pantalla, LocalDB) y corregir TEC-024. Solo áreas de veterinaria/actas/router(sanidad)/frontend/DDL de actas; `sanidad.py` y ventas quedan para otro proceso. Sin commit, push ni despliegue; pruebas no ejecutadas (Codex verifica, T090).

**TEC-024 (importador de actas):**
- El reintento del mismo archivo devuelve el payload idéntico **incluida `idActa`**: `importar_acta` persiste la respuesta final (con `idActa`) en `GanImportacion.Respuesta`, y `buscar_original` la devuelve con `reprocesado: true`.
- El lector acepta el encabezado «Categoría» con tilde: `_norm` normaliza diacríticos (NFKD + sin marcas combinantes). Antes `isalnum()` conservaba la «í» y el libro quedaba incompatible.
- Vía manual para el acta escaneada (PDF/JPEG, casi siempre sin texto): `importar_acta(..., renglones=[{categoria,cabezas}], tipo_archivo="pdf"|"jpeg")` conserva los **bytes originales** con el acta y toma las cabezas de renglones tipeados y verificados por la persona. Columnas `TipoArchivo`/`Contenido` en `GanActaVacunacion` (DDL E2 idempotente, con ALTER si la tabla ya existe; aplicación real en T088). Descarga del original con acceso admin (`GET /sanidad/actas/{id}/archivo`).
- No se registra un acta sin ninguna fila válida (todas incompletas → ValueError 422).
- La vista previa y el contraste contra la existencia teórica siguen siendo de solo lectura.

**T071 (veterinaria):** `GanTrabajoVeterinario` y `GanObservado` ya en disco; además un resultado positivo o negativo no puede superar por sí solo las cabezas (antes solo se controlaba la suma con ambos presentes).

**T073 (endpoints):** trabajos, observados, facturas-veterinario, actas Excel y manual, `GET /sanidad/actas` (con contraste) y `GET /sanidad/actas/{id}/archivo`. Tests de contrato en `test_api_sanidad.py` (manual pasa renglones/tipo, rechazo de archivo no PDF/JPEG, solo admin, listado y descarga/404).

**T074 (pantalla):** `frontend/src/app/ganaderia/sanidad/page.tsx` con solapas avisos, plan y requerimiento, aplicaciones (registrar), frascos (alta), productos, trabajos (lista tildable de facturas), observados y actas (Excel + PDF/JPEG manual con vista previa y descarga del original). Menú Ganadería → «Sanidad animal».

**Pruebas (listas, no ejecutadas):**

| Suite | Casos nuevos |
|---|---|
| `tests/ganaderia/test_veterinaria.py` | encabezado con tilde; `idActa` persistido en la respuesta; vía manual usa renglones y no lee el archivo; acta sin filas válidas no registra; resultado pos/neg individual > cabezas |
| `tests/ganaderia/test_api_sanidad.py` | acta manual (renglones/tipo, rechazo no PDF/JPEG, solo admin); listado de actas; descarga del archivo y 404 |
| `tests/localdb/test_ganaderia_e2_localdb.py` | factura del veterinario única bajo concurrencia; acta con tilde previsualiza sin escribir / confirma / reintenta con `idActa` idéntico y contraste vs teórica; acta manual PDF conserva bytes e idempotente por huella; acta sin filas válidas no registra |

**No ejecutado.** La política del entorno deniega correr Python/pytest y `npm run build`; revisión estática a mano. Codex (T090) verifica en LocalDB privada y pantallas. T071–T075 quedan pendientes de esa verificación.

## Verificación independiente de Sanidad · 30/11/2026

En `471b1e1` más el diff local aprobaron 30 pruebas LocalDB, 249 pruebas focalizadas y la compilación aislada de 64 páginas. Se comprobó factura única bajo concurrencia, identificación textual del observado, baja FIFO en centro Ganadería, reversión conjunta, retiro en ventas con motivo, y acta renombrada sin duplicación con PDF original descargable. T071–T073 y T075 quedan verificados. El navegador confirmó las ocho solapas y la selección de factura. La carga para Campo y los recorridos incompletos de T074 quedan abiertos en TEC-025. T077 espera la verificación de pantalla y el commit local.

El agente 06 realizó la revisión técnica de T076. Se corrigieron unidades incompatibles o ausentes (TEC-022), se exigió fuente para la carencia informada y se serializó el control con la venta (TEC-023). Queda por definir con el veterinario y el propietario si un cambio de carencia del catálogo afecta aplicaciones anteriores. La revisión del agente no certifica el plan real ni sustituye la validación de prospectos. [Registro y evidencias](../../auditoria/ESTADO_AUDITORIA.md).


## Etapa 2 · Conciliación resultado ↔ flujo (T078–T081) · 30/11/2026 · Gemini, pendiente de verificación de Codex

**Base Git informada por Codex:** `main 3687e75` (con diff ajeno preservado sin tocar). Sin acceso a WC, producción, Access, secretos ni red externa; sin terminal, sin commit, sin push, sin despliegue y sin subagentes.

**Alcance implementado (T078–T080) y revisión contable/financiera (T081):**
- **T078 · `backend/src/features/ganaderia/conciliacion.py` (nuevo):**
  - Funciones puras: `parsear_ejercicio`, `desglosar_forrajes`, `saldo_cuenta_al`, `saldo_deudas_por_vencimiento`, `construir_conciliacion`.
  - Orquestación solo lectura `conciliacion_flujo(anio, moneda="ARS")`: reutiliza `costos.forrajes` + `resultado.periodo` (con valuación confirmada si existe, T058), saldos bimonetarios (`auditoria_cuentas.bimonetaria`) de consignatarios de `[Venta Hacienda]` y clientes de `ContratosPastaje`, deudas pendientes de compras de Ganadería (universo FR-003, sin arrastrar Agricultura) evaluadas por fecha de vencimiento (`[Vencimiento Compras]`) con límites FR-025 (`< medianoche siguiente`), y el flujo neto real del centro `"Ganaderia"` (`flujo_caja.repository.flujo_por_rubro(..., "anual", moneda, "Ganaderia")`).
  - Invariantes garantizados: `flujoEsperado == Σ partidas`, `diferencia == flujoEsperado − flujoCentro`, `aproximado == True`, sin línea ni ajuste oculto para cuadrar en cero.
- **T079 · `backend/src/features/ganaderia/router.py` + `backend/tests/ganaderia/test_conciliacion.py` (nuevo):**
  - Ruta `GET /api/ganaderia/conciliacion-flujo?ejercicio=&moneda=` (lectura, acepta año `"2024"` o etiqueta `"2024/25"`, default ejercicio actual; `moneda` `ARS`|`USD`, default `ARS`; parámetros inválidos → 422).
  - 9 pruebas sintéticas aisladas (sin base ni red): escenario cerrado al centavo, signo individual de cada una de las 5 partidas de ajuste, diferencia visible sin ajuste, separación de forrajes/reservas vs amortización/baja de pasturas (excluyendo ventas de forraje), saldos bimonetarios a corte inclusive, deudas por vencimiento (cuotas ponderadas, cuotas sin importe en partes iguales, contado, nota de crédito, fechas fuera de corte), parseo estricto de ejercicio, integración con fuentes simuladas y contrato HTTP (incluye verificación de ausencia de términos internos).
- **T080 · `frontend/src/components/ganaderia/ConciliacionFlujo.tsx` (nuevo) + `frontend/src/services/ganaderiaApi.ts` + `frontend/src/app/ganaderia/resultado/page.tsx`:**
  - Solapa «Conciliación con el flujo» integrada en `PageHeader` de `/ganaderia/resultado` (estándar 2 filas, `TiraIndicadores` con 3 indicadores, formato numérico local con `lib/format.ts`, sin términos internos).
  - Rotulada explícitamente «Reparto aproximado» (etiqueta visible, indicador y fila del flujo del centro), con enlace al flujo de caja filtrado (`/finanzas/flujo-caja-rubro?centro=Ganaderia`), diferencia sin ajuste y avisos explicativos.
  - Actualizados `specs/052-modulo-ganadero/research.md` (R15) y `specs/052-modulo-ganadero/contracts/api-ganaderia.md`.

**T081 · Validación contable y financiera de las partidas (criterios 07/10, realizada sin subagentes por restricción del encargo):**
- **Identidad contable (método indirecto, IAS 7 / RT 8):**
  1. `Resultado ganadero` (`+resultadoOperativo`): punto de partida devengado del ejercicio (con valuación confirmada si existe).
  2. `Diferencia de inventario` (`−ΔInventario`): revierte la ganancia/pérdida por variación de stock de hacienda (partida sin caja).
  3. `Forraje propio y reservas consumidas` (`+forrajeYReservas`): **discrepancia detectada y corregida en `research.md` R15** — el borrador de R15 indicaba `−`, pero en `resultado.py` estos costos se restan dentro de `Alimentacion` sin generar una salida de caja directa en el centro Ganadería del ejercicio (provienen de cultivos propios o consumo de reservas de silos); por método indirecto se revierten **sumando (`+`)** para no duplicar el gasto en sentido contrario. Las ventas de forraje/grano (`grupo == "Ventas"`) quedan excluidas de esta partida.
  4. `Amortización de pasturas` (`+amortizacionPasturas`): suma cuotas anuales y bajas anticipadas (`Baja de pastura`), ambas partidas sin caja ya restadas en `Alimentacion`.
  5. `Variación de créditos (ventas y pastaje)` (`−(créditos_cierre − créditos_inicio)`): aumento de créditos por cobrar resta caja; cobranza de créditos previos suma caja.
  6. `Variación de deudas con proveedores de Ganadería` (`+(deudas_cierre − deudas_inicio)`): aumento de deudas pendientes suma caja (gasto devengado aún no pagado); pago de deudas previas resta caja.
- **Motivos estructurales documentados para la diferencia visible (sin ajuste):**
  1. Reparto aproximado del flujo de caja por centro (T040: egresos por centro de `Det_Compras` o proximidad ±7 días, ingresos por rubro).
  2. Resultado ganadero neto de IVA frente a cobros/pagos bancarios con IVA y retenciones.
  3. Personal permanente del campo imputado 70 %/20 % en Resultado ganadero pero agrupado en el centro «Personal» en el flujo de caja.
  4. Deudas con proveedores medidas por fecha de vencimiento (`[Vencimiento Compras]`): facturas contado pagadas al inicio del ejercicio siguiente o pagos adelantados/atrasados respecto del vencimiento quedan reflejados en la diferencia.
  5. Cuentas corrientes de consignatarios y pastaje incluyen IVA/retenciones en sus saldos.
  6. En vista `USD`, el resultado usa BNA comprador divisa del día hábil anterior (FR-016) y el flujo de caja usa BNA vendedor divisa del día.

**Cobertura del tramo (pendiente ejecución por Codex):**

| Tarea / requisito | Implementado / revisado | Estado de verificación |
|---|---|---|
| T078 / FR-023 lógica `conciliacion.py` | 1 de 1 módulo (6 partidas + invariantes) | Revisión estática manual; **no ejecutado** |
| T079 / FR-023 API + tests sintéticos | 1 de 1 endpoint + 9 pruebas en `test_conciliacion.py` | Revisión estática manual; **no ejecutado** |
| T080 / FR-015/023 UI Conciliación | 1 de 1 pantalla/solapa rotulada «reparto aproximado» | Revisión estática manual; **no ejecutado** |
| T081 / Constitución VI validación 07/10 + commit | Revisión contable/financiera registrada (sin subagentes) | Pendiente conformidad independiente si se pide y commit `"052 E2 conciliación"` |

**Cobertura verificada por ejecución:** 0 de 4 tareas ejecutadas en esta sesión (terminal prohibida por el encargo; las tareas T078–T081 quedan sin tildar `[ ]` en `tasks.md` hasta que Codex ejecute las comprobaciones y el commit).

**Comandos pendientes para Codex:**
```powershell
# 1. Prerrequisitos Spec Kit (paso 1 de speckit-implement)
.specify/scripts/powershell/check-prerequisites.ps1 -Json -RequireTasks -IncludeTasks

# 2. Pruebas sintéticas de conciliación y regresión del módulo ganadero (sin WC)
cd backend
python -m pytest -q tests/ganaderia/test_conciliacion.py
python -m pytest -q tests/ganaderia

# 3. Verificación de tipos y compilación del frontend (en copia aislada si corresponde)
cd ../frontend
npx tsc --noEmit
npm run build
```


### Corrección TEC-026 (créditos ganaderos en cuentas mixtas) · 30/11/2026 · Gemini, pendiente verificación de Codex

**Hallazgo corregido:** [TEC-026](../../auditoria/HALLAZGOS.md#tec-026--la-conciliación-mezcla-créditos-de-ganadería-con-otras-actividades). Antes, `_creditos_ganaderia` tomaba el saldo acumulado total (`saldoPesos`/`saldoDolares`) de cada consignatario o cliente de pastaje, por lo que una venta de granos de $ 250 en una cuenta compartida alteraba el crédito ganadero ($ 100 → $ 350).

**Cambio aplicado en `backend/src/features/ganaderia/conciliacion.py` (sin inventar columnas ni tocar otros módulos):**
- Reemplazado `saldo_cuenta_al` por `saldo_creditos_ganaderia_al(filas, fecha_corte, moneda, *, aplicaciones_mov, aplicaciones_conc, desde_exclusivo)`:
  - **Documentos ganaderos incluidos (100 %):** solo `Venta Hacienda`, `Pastaje` y `Ret. Ventas Hacienda` (las retenciones de `dbo.[Retenciones Ventas Hacienda]` no tienen FK a `IdVenta` en el esquema existente, pero son exclusivas de ventas de hacienda — distintas de `Ret. IVA Granos`).
  - **Documentos ajenos excluidos (0 %):** `Venta Granos`, `Ret. IVA Granos`, `Compras`, `Alquileres`, `Impuestos`, `Remuneraciones`, tarjetas, etc. nunca modifican el crédito ganadero.
  - **Cobros/créditos vinculados (relaciones existentes):** `_cargar_aplicaciones_cobros` reutiliza `dbo.AplicacionesPago` (`Anulada = 0`, `TipoDocumento IN ('VentaHacienda', 'Pastaje')`) y `dbo.ConciliacionesTesoreria` (`TipoOrigenDocumento IN ('Venta Hacienda', 'VentaHacienda', 'Pastaje')`), con deduplicación por `(medio, idMovimiento, tipoNormalizado, idDocumento)` y por `IdConciliacion` para evitar doble conteo. En cobros mixtos (p. ej. $ 350 = $ 100 hacienda + $ 250 granos), solo aplica la proporción ganadera (`min(ap_gan / abs(neto_ars), 1.0)`), conservando moneda (en `USD`, los deltas por fila de `saldoDolares` de `bimonetaria`), cortes (`<= fecha_corte`) y trazabilidad.
  - **Cobros sin vínculo demostrable (sin adivinar):** si un cobro (`neto_ars < 0`) en una cuenta con ventas de hacienda o pastaje no tiene aplicación demostrable a ningún comprobante (p. ej. movimientos históricos anteriores al 01/09/2015 o créditos bancarios sin aplicar / `ConciliacionesTesoreria` con `TipoOrigenDocumento IS NULL`), **no se atribuye a Ganadería**. Los ocurridos durante el ejercicio (`corte_inicio < fecha <= corte_cierre`, que son los que inciden en `ΔCréditos`) se contabilizan en `sinVinculo` (cantidad e importe) y se informan explícitamente en `avisos` de la respuesta y pantalla; los anteriores a `corte_inicio` quedan omitidos en ambos cortes por igual y se cancelan en `cierre − inicio`.
  - `_creditos_ganaderia(corte_inicio, corte_cierre, moneda)` conserva su contrato de retorno `(inicio, cierre)` y no realiza consultas extra cuando no existen movimientos de cobro en las cuentas analizadas.

**Evidencia del esquema existente y límites documentados (sin inventar columnas):**
- Vínculos disponibles y reutilizados: `dbo.AplicacionesPago` (`OrigenMovimiento`, `IdMovimientoOrigen`, `TipoDocumento`, `IdDocumentoAplicado`, `ImporteAplicado`, `Anulada`) y `dbo.ConciliacionesTesoreria` (`IdConciliacion`, `Medio`, `IdMovimiento`, `TipoOrigenDocumento`, `IdOrigenDocumento`, `Importe`).
- Límite del esquema existente: `dbo.[Retenciones Ventas Hacienda]` no posee `IdVenta`, por lo que entra a nivel actividad por su origen exclusivo `Ret. Ventas Hacienda`; los cobros sin fila en `AplicacionesPago` ni `ConciliacionesTesoreria` (incluido Complemento B en efectivo sin aplicación explícita) carecen de vínculo demostrable a comprobante y no se adivinan (quedan visibles en `avisos`). Si en el futuro se quisiera vincular esos cobros históricos o en efectivo al saldo ganadero, la decisión requerida es registrarlos en `AplicacionesPago` / `ConciliacionesTesoreria`, no inferirlos en la conciliación.

**Pruebas agregadas en `backend/tests/ganaderia/test_conciliacion.py` (sintéticas, sin base ni red; no ejecutadas en esta sesión):**
- Cuenta mixta sintética ($ 100 `Venta Hacienda` inicial + $ 250 `Venta Granos` en el ejercicio) → `(100.0, 100.0)` tanto en `saldo_creditos_ganaderia_al` como en `_creditos_ganaderia` (mismo contrato que `auditoria/052-conciliacion-credito.py`).
- Cobros vinculados totales y parciales (cobro mixto hacienda + granos), `Conciliación Tesorería` vinculada a `Pastaje`, `Ret. Ventas Hacienda`, cobro 100 % aplicado a `VentaGranos` (excluido y no reportado como sin vínculo), y cobros sin vínculo (excluidos del saldo y contabilizados en `sinVinculo` + aviso en `conciliacion_flujo`).
- Deduplicación entre `AplicacionesPago` y `ConciliacionesTesoreria` para un mismo `(medio, idMovimiento, documento)`.
- Modo `USD` en cuenta mixta (deltas de `saldoDolares`, excluyendo granos y aplicando solo el cobro vinculado).

**Comandos pendientes para Codex (verificación TEC-026):**
```powershell
cd backend
python ..\auditoria\052-conciliacion-credito.py
python -m pytest -q tests/ganaderia/test_conciliacion.py
python -m pytest -q tests/ganaderia
```

## Etapa 2 · Carga desde el celular (T082–T084, T091–T093) · 30/11/2026 · Gemini, pendiente de verificación de Codex

**Base Git informada por Codex:** `main 3687e75` (preservando todos los diffs locales existentes, incluida conciliación T078–T081). Sin acceso a WC, producción, Access, secretos, servicios externos ni usuario real de Sierra; sin terminal, sin commit, sin push, sin despliegue, sin subagentes y sin tocar `auditoria/`.

**Alcance implementado (código local + pruebas listas, sin ejecutar):**
- **T082 · `frontend/src/app/ganaderia/sanidad/aplicar/page.tsx` (nuevo):**
  - Pantalla de una columna pensada para 360 px (`max-w-lg`, botones grandes `min-h-[44px]`/`min-h-[48px]`, sin scroll horizontal ni términos internos).
  - Lista de frascos con producto, serie, SENASA (si existe), dosis disponibles y vencimiento (`formatFecha`/`formatNumero`).
  - Aviso visible y motivo obligatorio cuando `frasco.vencimiento < fecha`; soporte de múltiples categorías/dueños (propia o terceros con marca opcional de dosis propia / recupero).
  - Confirmación explícita ante HTTP 409 con `detalle.faltantes` (`SinStockOConfirmar` → reenvío con `confirmar: true`), sin ofrecer confirmación errónea ante un 409 de configuración inválida sin `faltantes`.
- **T083 · `backend/src/features/ganaderia/router.py` + `frontend/src/app/ganaderia/stock/recuento/page.tsx` + `backend/tests/test_auth_roles_campo.py`:**
  - `POST /api/ganaderia/recuentos` habilitado para `Administrador` y `Campo` mediante `exigir_admin_o_campo` (mantiene 403 para `Lectura` y `Veterinario`, cubierto en `test_post_recuento_hacienda_habilitado_para_campo_y_admin`).
  - Pantalla `/ganaderia/stock/recuento` adaptada a una columna para 360 px: establecimientos desde `GET /api/ganaderia/establecimientos`, resumen Esperado/Contado/Diferencia, bloques separados Propia y De terceros (con nombre del dueño), `NumberInput` sin `type="number"`, motivo obligatorio si hay diferencias y resguardo de solo lectura.
- **T084 · `frontend/src/components/layout/NavHeader.tsx` + `frontend/src/services/authApi.ts` + `frontend/src/app/login/page.tsx`:**
  - `Usuario["rol"]` extendido a `"Administrador" | "Lectura" | "Campo" | "Veterinario"`.
  - Menú reducido para `Campo` (`Aplicar sanidad`, `Recuento hacienda`, `Recuento insumos`, `Sanidad`) y para `Veterinario` (`Aplicar sanidad`, `Sanidad`); se desactivan para estos roles las consultas de badges (`peajes`, `nuevos`, `imputacion`, `boveda`) y el buscador global `Ctrl+K` que devuelven 403, y el login / logo los dirige a `/ganaderia/sanidad/aplicar`.
  - Encabezado adaptable en pantallas angostas (`flex-wrap` por debajo de `lg`, una sola franja en escritorio) para evitar scroll horizontal a 360 px.
  - Enlaces a las 3 pantallas móviles agregados en los submenús de Ganadería y Producción para `Administrador`/`Lectura`.
  - **Límite / pendiente de T084:** el alta del usuario real de Sierra en WC NO se ejecutó por restricción explícita del encargo aislado (corresponde a T088 con respaldo y entrega de contraseña a Sergio por fuera del chat).
- **T091 · `backend/src/features/remitos/recuento.py` + `backend/src/features/remitos/stock_router.py`:**
  - Refactorizado en helpers compartidos (`_normalizar_fecha`, `_evaluar_renglon`, `_armar_previa`, `_construir_stmts`) para que la planilla Excel (`previsualizar`/`aplicar`) y la carga en pantalla (`previsualizar_carga`/`aplicar_carga`) compartan exactamente el mismo cálculo de existencia a fecha y el mismo reparto proporcional entre órdenes del período (sin motor paralelo).
  - Nuevas rutas `POST /api/stock/existencias/recuento/carga/previsualizar` (200, solo lectura) y `POST /api/stock/existencias/recuento/carga/aplicar` (201) con `_exigir_admin_o_campo` (`Administrador` y `Campo`; `Campo` ya estaba permitido en `src/auth/permisos.py` para `/api/stock/existencias/recuento/carga/`).
  - Validaciones → HTTP 422: producto repetido, lista vacía, cantidad negativa/no finita, motivo vacío al aplicar, producto inexistente, unidad sin equivalencia (con soporte de conversiones existentes vía `stock_datos.factor_a_base`).
  - `aplicar_carga` corre dentro de `connection.ganaderia_transaction("recuento-stock")` (`sp_getapplock` sobre recurso fijo `LaHerencia:stock:recuento`), relee existencias y órdenes bajo el bloqueo antes de grabar en la misma transacción, guarda la fecha normalizada a día calendario (FR-025) y ejecuta `progresivo.recalcular_seguro` después del `COMMIT` (FR-024).
- **T092 · `frontend/src/app/produccion/stock/recuento/page.tsx` (nuevo) + `frontend/src/services/remitosApi.ts`:**
  - Pantalla móvil en una columna (360 px) de recuento de insumos: lista de existencias ordenada con agroquímicos primero, filtros por tipo (chip «Agroquímicos», tipos reales y «Contados») y búsqueda por nombre/principio activo, opción de incluir productos sin stock, `NumberInput` con formato numérico local y unidad del producto (nunca `type="number"`), botón rápido «Igual».
  - Paso de vista previa sin escritura mostrando faltantes/sobrantes/iguales, diferencias y las órdenes que reciben cada ajuste (o el saldo sin imputar), más confirmación con motivo obligatorio.
- **T093 · `backend/tests/test_recuento_carga.py` (nuevo) + `backend/tests/localdb/test_ganaderia_e2_localdb.py`:**
  - 6 pruebas unitarias/contrato sin base ni red en `test_recuento_carga.py`: paridad exacta diferencia y reparto contra planilla Excel generada en memoria; vista previa sin escrituras; producto repetido → 422 (previa y aplicar); validaciones 422 (vacío, negativo, motivo vacío, unidad sin equivalencia y conversión TN→KGS); orden bloqueo → escritura → commit → recálculo post-COMMIT + fecha día calendario; permisos por rol (`Campo`/`Administrador` OK, `Lectura`/`Veterinario` 403).
  - 3 pruebas LocalDB con SQL real en `test_ganaderia_e2_localdb.py` (`recuento_stock_fixture` limpia sus 6 tablas sintéticas en `finally`): dos recuentos simultáneos del mismo producto con barrera antes del bloqueo (el segundo espera, relee el saldo actualizado 50 y no duplica el ajuste, total +10 y bloqueo liberado); control negativo sin bloqueo (ambos leen 60 y duplican a +20); fallo por FK en `Ordenes_Trabajo_AjustesRecuento` revierte cabecera, detalles, `Stock_Ajustes` y ajustes de orden con bloqueo liberado.

**Cobertura del tramo (pendiente ejecución por Codex):**

| Tarea / requisito | Implementado / revisado | Estado de verificación |
|---|---|---|
| T082 / FR-017 UI Aplicar sanidad móvil | 1 de 1 pantalla (`/ganaderia/sanidad/aplicar`) | Revisión estática manual; **no ejecutado** |
| T083 / FR-017 UI Recuento hacienda + permiso `Campo` | 1 de 1 pantalla + `POST /recuentos` + test de roles | Revisión estática manual; **no ejecutado** |
| T084 / FR-017 Menú reducido `Campo` (+ usuario Sierra pendiente) | 1 de 1 menú en `NavHeader.tsx` (usuario real Sierra diferido a T088) | Revisión estática manual; **no ejecutado** |
| T091 / FR-017/024/025 Backend recuento insumos carga | 2 de 2 endpoints + motor compartido con bloqueo `LaHerencia:stock:recuento` | Revisión estática manual; **no ejecutado** |
| T092 / FR-015/017 UI Recuento insumos móvil | 1 de 1 pantalla (`/produccion/stock/recuento`) + cliente API | Revisión estática manual; **no ejecutado** |
| T093 / FR-027 Pruebas unitarias y LocalDB | 6 pruebas unitarias/contrato + 3 pruebas LocalDB (concurrencia, control negativo y rollback) | Revisión estática manual; **no ejecutado** |

**Cobertura verificada por ejecución:** 0 de 6 tareas ejecutadas en esta sesión (terminal prohibida por el encargo; las tareas T082–T084 y T091–T093 quedan sin tildar `[ ]` en `tasks.md` hasta que Codex ejecute las pruebas, el build y T085).

**Comandos pendientes para Codex (verificación T082–T084, T091–T093 y T085):**
```powershell
# 1. Pruebas unitarias y de contrato (sin WC ni red)
cd backend
python -m pytest -q tests/test_auth_roles_campo.py tests/test_recuento_carga.py tests/test_db_connection.py
python -m pytest -q tests/ganaderia

# 2. Pruebas LocalDB privada (T093 + regresión E2)
$env:LA_HERENCIA_LOCALDB_052 = "LaHerencia052E2"
python -m pytest -q tests/localdb/test_ganaderia_e2_localdb.py -k "t093"
python -m pytest -q tests/localdb/test_ganaderia_e2_localdb.py

# 3. Verificación de tipos y compilación del frontend (en copia aislada si corresponde)
cd ../frontend
npx tsc --noEmit
npm run build

# 4. T085: recorrido Chromium a 360 px (sin scroll horizontal en /ganaderia/sanidad/aplicar,
#    /ganaderia/stock/recuento y /produccion/stock/recuento, menú reducido Campo y 403 en /api/compras)
```

### Verificación base de Codex y correcciones TEC-028 / TEC-029 · 30/11/2026 · Gemini, pendiente reverificación de Codex

**Evidencia previa verificada por Codex (30/11/2026, `auditoria/ESTADO_AUDITORIA.md`):**
- **T082 (cerrada `[x]`):** Chromium a 360 px con rol `Campo` y API interceptada (`auditoria/052-movil.cjs`) verificó sin desborde horizontal la carga de aplicación con frasco vencido, motivo obligatorio y confirmación explícita de faltante.
- **T091 y T093 (cerradas `[x]`):** aprobaron 35 pruebas focalizadas de carga, planilla y permisos con cero intentos ODBC ni red, más 3 pruebas LocalDB en `LaHerenciaCodex052T093` (serialización y relectura con `LaHerencia:stock:recuento`, control negativo sin bloqueo y reversión integral).
- **Hallazgos detectados por Codex en T083 y T092:** [TEC-028](../../auditoria/HALLAZGOS.md#tec-028--el-recuento-móvil-agrupa-hacienda-de-dueños-distintos) y [TEC-029](../../auditoria/HALLAZGOS.md#tec-029--una-vista-previa-tardía-permite-confirmar-otro-recuento-de-insumos).

**Correcciones aplicadas (sin terminal, sin tocar `auditoria/`, sin WC/producción/Access/usuario real):**
- **TEC-028 (T083 · recuento móvil de hacienda):**
  - `backend/src/features/ganaderia/stock.py`: `stock()` ahora incluye `"idDueno": du` (`None` para propia, `IdContacto` real para cada tercero) y ordena también por dueño.
  - `frontend/src/services/ganaderiaApi.ts`: `FilaStock` agrega `idDueno?: number | null`.
  - `frontend/src/app/ganaderia/stock/recuento/page.tsx`: se eliminó el contacto fijo `5671`; cada fila se identifica por `(idDueno, idCategoria)`, se muestra una sección por dueño de terceros con su `duenoNombre` (sin ids internos en pantalla) y al guardar se envían por separado los renglones con su `dueno` real (p. ej. 12 propias + 5 del dueño 81 + 3 del dueño 82). Si llegara una fila de terceros sin `idDueno`, no se inventa un contacto.
  - `backend/tests/ganaderia/test_stock.py`: agregada `test_stock_y_recuento_preservan_duenos_terceros_distintos_misma_categoria` (sin base ni red).
- **TEC-029 (T092 · recuento móvil de insumos):**
  - `frontend/src/app/produccion/stock/recuento/page.tsx`: replicado el patrón de actas T074 (`versionDatosRef`, `secuenciaPreviewRef`, `solicitudPreviewActivaRef`, `previewEnCurso`, snapshot `VistaPreviaInsumos`). Cualquier edición de fecha o cantidad (`onInput`/`onPaste` + `asignarCantidad`) invalida la vista previa vigente o en curso, las respuestas tardías de solicitudes obsoletas se descartan en `onSuccess`/`onError`, y «Confirmar recuento» solo envía `vistaPrevia.carga` (la misma carga revisada).
  - `frontend/src/services/remitosApi.ts`: `RecuentoCargaResultado.fecha` marcado opcional para compatibilidad con respuestas mínimas.

**Estado actualizado del tramo móvil (6 tareas):**
- **Verificadas y marcadas `[x]` (3 de 6):** T082, T091, T093.
- **Corregidas, pendientes de reverificación por Codex `[ ]` (2 de 6):** T083 (TEC-028) y T092 (TEC-029).
- **Parcial `[ ]` (1 de 6):** T084 (menú reducido listo; alta real del usuario Sierra diferida a T088).

**Comandos pendientes para Codex (reverificación TEC-028 / TEC-029 y cierre T085):**
```powershell
# 1. Regresión backend (incluye test TEC-028 en test_stock.py)
cd backend
python -m pytest -q tests/ganaderia/test_stock.py tests/test_auth_roles_campo.py tests/test_recuento_carga.py

# 2. Compilación aislada del frontend
cd ../frontend
npx tsc --noEmit
npm run build

# 3. Controles Chromium a 360 px (base + TEC-028 + TEC-029)
$env:AUDIT_052_DUENOS = "1"; node auditoria/052-movil.cjs
$env:AUDIT_052_DUENOS = ""; $env:AUDIT_052_PREVIA_TARDIA = "1"; node auditoria/052-movil.cjs
$env:AUDIT_052_PREVIA_TARDIA = ""; $env:AUDIT_052_INSUMOS = "1"; node auditoria/052-movil.cjs
```

### Correcciones TEC-030 y TEC-027 (decisiones de Sergio 30/11/2026) · 30/11/2026 · Gemini, pendiente verificación de Codex

**Alcance y resguardos:** implementación acotada exclusivamente a **TEC-030** (plazo histórico de carencia en aplicaciones sanitarias) y **TEC-027** (deuda real impaga a cada corte en conciliación ganadera), preservando todos los cambios locales previos. Sin terminal, sin subagentes, sin tocar `auditoria/`, WC, producción, Access, secretos, servicios externos, commit, push ni despliegue.

**TEC-030 (T076 · plazo de retiro histórico, ventas y corrección trazable):**
- `backend/scripts/ganaderia_tablas_e2_20261127.py`: DDL idempotente (no aplicado a producción; queda para pruebas LocalDB y T088): columnas `CarenciaDias int NULL` y `FuenteCarencia nvarchar(200) NULL` en `GanAplicacionSanitaria` (definición + lista idempotente `COLUMNAS`) y nueva tabla `GanAplicacionCarenciaHistorial` (con índice `IX_GanACH_Apl`) para trazabilidad de correcciones (`CarenciaDiasAnterior`, `FuenteCarenciaAnterior`, `CarenciaDiasNueva`, `FuenteCarenciaNueva`, `Motivo`, `Usuario`, `FechaCorreccion`).
- `backend/src/features/ganaderia/sanidad.py`:
  - `registrar_aplicacion` persiste `CarenciaDias` y `FuenteCarencia` del producto al momento de aplicar, manteniendo `ganaderia_transaction("sanidad")`. Editar el catálogo solo afecta aplicaciones posteriores.
  - Nuevas funciones `aplicaciones(incluir_anuladas, solo_sin_carencia)`, `aplicaciones_sin_carencia()`, `corregir_carencia_aplicacion(...)` (bajo `ganaderia_transaction("sanidad")`, exige días ≥ 0, fuente y motivo; actualiza `GanAplicacionSanitaria` e inserta en `GanAplicacionCarenciaHistorial` atómicamente) y `historial_carencia_aplicacion(...)`.
  - `_avisos`/`avisos` exponen `aplicacion_sin_carencia` para registros históricos sin plazo verificable (`CarenciaDias IS NULL`).
- `backend/src/features/ventas_hacienda/repository.py`: `avisos_carencia` consulta siempre `a.CarenciaDias` y `a.FuenteCarencia` (jamás `p.CarenciaDias` del catálogo). Los registros con `a.CarenciaDias IS NULL` se informan explícitamente como `tipo: "carencia_desconocida"` (`datoIncompleto: true`) para revisión/motivo sin imputar retroactivamente el catálogo. Se conserva `ganaderia_transaction("sanidad")` en `create_venta` y `update_venta`.
- `backend/src/features/ganaderia/router.py`: nuevas rutas `GET /sanidad/aplicaciones`, `PUT /sanidad/aplicaciones/{id}/carencia` (solo admin) y `GET /sanidad/aplicaciones/{id}/carencia/historial`.
- **Pruebas sintéticas agregadas (sin ejecutar):**
  - `backend/tests/ganaderia/test_api_sanidad.py`: permisos solo admin y trazabilidad de `PUT .../carencia`, listado `soloSinCarencia` e historial, verificación de SQL (`a.CarenciaDias`, sin `p.CarenciaDias`) y `carencia_desconocida` / `aplicacion_sin_carencia`.
  - `backend/tests/localdb/test_ganaderia_e2_localdb.py`: `test_tec030_plazo_historico_edicion_catalogo_y_correccion_trazable` (12 días → edición catálogo a 3 días → venta día 8 sigue avisando por aplicación #1 → aplicación #2 usa 3 días → corrección explícita 12 → 3 limpia el aviso y deja historial → histórico `NULL` queda `carencia_desconocida` sin imputar 3).

**TEC-027 (T078/T081 · deuda real impaga a cada corte en conciliación ganadera):**
- `backend/src/features/ganaderia/conciliacion.py`:
  - Reemplazado `saldo_deudas_por_vencimiento` por `saldo_deudas_impagas_al(...)`: mide el saldo real impago de compras imputadas a Ganadería emitidas `<= fecha_corte` (incluidas cuotas vencidas y compras sin cuotas), descontando solo pagos aplicados por fecha efectiva del movimiento y notas de crédito verificables vinculadas.
  - Conserva moneda (`ARS`/`USD`) y proporcionalidad por centro (`gan_mon * max(0, 1 - (pagos + NC) / totalDocArs)`). Usa `[Vencimiento Compras]` únicamente para el desglose `desgloseDeudas` (`vencido`, `aVencer`, `sinVencimiento`), imputando cancelaciones en orden cronológico de vencimiento.
  - Reutiliza vínculos existentes: `vinculos.fuente.vinculos_de_documentos` (deduplicando `AplicacionesPago` y `ConciliacionesTesoreria`), fechas efectivas en tablas de movimientos (`_fechas_movimientos_pagos`) y `CompraDocumentosRelacionados` para NC verificables (sin doble conteo si la NC también aparece como renglón negativo).
  - Declara en `avisos` tanto egresos bancarios del ejercicio a proveedores de Ganadería sin vínculo (`_pagos_sin_vinculo_proveedores`) como vínculos de pago sin fecha verificable de movimiento (`vinculosSinFecha`).
- **Pruebas sintéticas agregadas (sin ejecutar):** `backend/tests/ganaderia/test_conciliacion.py` (vencida impaga, anticipada pagada antes de vencer, pago parcial en el ejercicio, NC verificable sin doble conteo, pago posterior al corte, factura mixta 60/40 en ARS y USD, deduplicación y vínculos sin fecha en `_cargar_pagos_y_nc_compras`, y avisos + `desgloseDeudas` en `conciliacion_flujo`).
- **Documentación actualizada:** `specs/052-modulo-ganadero/contracts/api-ganaderia.md`, `specs/052-modulo-ganadero/research.md` (R14 y R15) y `specs/052-modulo-ganadero/tasks.md` (T076 y T078 siguen `[ ]` hasta verificación de Codex).

**Comandos pendientes para Codex (verificación TEC-030 y TEC-027):**
```powershell
cd backend
python -m pytest -q tests/ganaderia/test_conciliacion.py tests/ganaderia/test_api_sanidad.py
$env:LA_HERENCIA_LOCALDB_052 = "LaHerencia052E2"
python -m pytest -q tests/localdb/test_ganaderia_e2_localdb.py -k "t045 or tec030"
```

### Cierre UI TEC-030, corrección de fixtures y actualización T086/T089 · 30/11/2026 · Gemini, pendiente verificación de Codex

**Verificaciones previas informadas por Codex (30/11/2026):**
- 34/34 pruebas en LocalDB privada (incluye DDL idempotente y TEC-030), deudas por corte en ARS/USD con control independiente (TEC-027), las tres cargas móviles a 360 px (TEC-028 y TEC-029), 245 pruebas previas y compilación aislada de 66 páginas.
- Marcadas `[x]` en `tasks.md`: **T074** (recorrido base TEC-025), **T079**, **T080**, **T083** y **T092**. Se conservan `[ ]` las tareas que dependen de verificar la nueva UI TEC-030, commits locales o aplicación en producción (T076, T077, T078, T081, T084, T085, T086, T087, T088, T089, T090).

**Cambios aplicados en este tramo (sin terminal, sin WC/producción/commit/push/subagentes):**
- **UI TEC-030 en Sanidad (`frontend/src/app/ganaderia/sanidad/page.tsx` + `frontend/src/services/ganaderiaApi.ts`):**
  - En la solapa **Aplicaciones**, **solo Administrador** ve la sección «Aplicaciones registradas y plazos de retiro» con establecimiento resuelto por nombre (sin ids), plazo de retiro y fuente, resalte «Sin plazo (revisar)» + filtro «Solo sin plazo de retiro», panel lateral «Corregir plazo de retiro» (días ≥ 0, fuente y motivo obligatorios → `PUT /api/ganaderia/sanidad/aplicaciones/{id}/carencia`) y panel lateral «Historial de cambios de plazo» con fecha/hora, usuario, valor anterior → nuevo, fuente y motivo (`GET .../carencia/historial`).
  - **Campo** conserva únicamente su carga de aplicación (no consulta ni ve los controles administrativos).
- **UI Ventas de Hacienda (`frontend/src/components/ventas-hacienda/VentaHaciendaForm.tsx`):**
  - Adaptado el texto del aviso, toast y botón de confirmación cuando el 409 trae exclusivamente `carencia_desconocida` (`datoIncompleto: true`), sin asumir fechas ni días no nulos y manteniendo intacto el texto previo para retiros vigentes.
- **Fixtures de pruebas corregidos (detectados por Codex):**
  - `backend/tests/ventas_hacienda/test_carencia_070.py`: agregados `idAplicacion` y `fuenteCarencia` en las dos filas simuladas del `SELECT`.
  - `backend/tests/contract/test_ventas_hacienda_alta_api.py`: agregado `monkeypatch.setattr(repository, "hay_documento_duplicado", lambda *a, **kw: False)` en `test_post_venta_hacienda_consignatario_tipo_invalido_es_400` para evitar cualquier intento ODBC.
- **Documentación Spec Kit:** actualizados `specs/052-modulo-ganadero/quickstart.md` y `specs/052-modulo-ganadero/contracts/api-ganaderia.md` (T086) y creado el traspaso breve `specs/052-modulo-ganadero/traspaso-20261130.md` (T089).

**Comandos pendientes para Codex:**
```powershell
# 1. Fixtures corregidos (sin ODBC)
cd backend
python -m pytest -q tests/ventas_hacienda/test_carencia_070.py tests/contract/test_ventas_hacienda_alta_api.py

# 2. Tipos y compilación aislada del frontend (Sanidad TEC-030 + VentaHaciendaForm)
cd ../frontend
npx tsc --noEmit
npm run build

# 3. Verificación Chromium de la nueva UI TEC-030 en /ganaderia/sanidad (Admin vs Campo) y aviso carencia_desconocida en /ventas/hacienda
```

## Verificación independiente de cierre E2 · 30/11/2026 · Codex

- **TEC-030 verificado:** Administrador ve listado, filtro sin plazo, corrección e historial en Sanidad; Campo conserva su carga; aviso de venta sin plazo adaptado.
- **TEC-027 verificado:** cálculo de deudas impagas por corte comprobado (500 vencido, 400 anticipado y 300 parcial en muestra, saldo 750).
- **Resultados en entorno aislado:** 34/34 LocalDB privada, 246 pruebas focalizadas más 3 fixtures corregidos y verificados, tres cargas móviles a 360 px, tipos y build final de 66 páginas.
- **Bloqueo de suite general:** colección bloqueada por `test_vista_cuenta_tarjetas.py` que consulta SQL con ODBC bloqueado; T087 permanece abierta.
- **Estado de tareas y commit unificado:** el commit local verificado `94b81f9` ya agrupó Sanidad, conciliación y cargas móviles porque comparten archivos y contratos. Se marcan T077 y T085. T081 conserva pendiente revisión financiera especializada si no consta explícitamente como completada. Permanecen pendientes el alta del usuario de Sierra en WC (T084/T088), la aplicación en producción (T088), la actualización de memoria externa en T089, la suite general bloqueada (T087) y la verificación final en T090.

## Revisión financiera independiente y cierre de trazabilidad

Gemini, con el perfil 07 de Dirección Financiera, emitió dictamen apto para el alcance aislado de `94b81f9`. Verificó signos, fecha efectiva al corte, proporción por centro, moneda y origen de las partidas. La diferencia queda visible. El desfase entre cancelación comercial y débito bancario por cheques y tarjetas, los tipos de cambio y los pagos bancarios sin aplicación se mantienen visibles como límites de la comparación. T081 cerrada.

Codex vinculó las verificaciones independientes con `94b81f9` y confirmó que `8925b97` contiene documentación. T090 cerrada para el incremento local. La suite general sigue abierta en T087 por su dependencia de SQL en la recolección. Una corrida que excluyó esa prueba se interrumpió con fallos antes de terminar. Las acciones de producción y la cuenta real de Sierra siguen pendientes.

## Implementación parcial T084 y T087 · 30/11/2026

- Base `main` en `b63058b`, con cambios de este tramo superpuestos sobre una exportación limpia en `%TEMP%/LaHerencia-T087-implement-397bbda5`.
- T084. Tres pruebas del comando verifican el alta con contraseña sintética, el rechazo de un usuario existente y el rechazo del argumento `--password` para `Campo`. El ensayo adicional en `LaHerencia052Alta397bbda5` comprobó la fila activa, su rol, el hash y el rechazo de una segunda alta. La entrada de terminal se simuló con `getpass` en ambos controles. Registro `alta-campo-localdb.log`.
- T087. Se incorporaron datos sintéticos y sustituciones de acceso a SQL en Planificador y Portales de Bóveda y en los contratos de Compras, Resúmenes y Cuenta de Tarjetas. Los cinco archivos y las pruebas del alta dieron 107 aprobadas y 1 omitida, sin intentos ODBC ni red externa.
- El contrato HTTP de Conciliación de tesorería dio 7 aprobadas sin intentos ODBC ni red externa. Se simuló el usuario autenticado y se conservó la validación real del rechazo de Tarjetas con un contacto sintético.
- Ganadería aprobó 225 casos, incluidos los de LocalDB privada `LaHerencia052Implement397bbda5`. El ejecutor admitió conexiones ODBC solo a esa instancia. Registro `ganaderia-localdb.log`.
- `npm run build` en el frontend exportado de `b63058b` generó 66/66 páginas. Se mantiene la advertencia de dependencia de `useMemo` en Cuentas corrientes. El cambio local de `frontend/tsconfig.json` quedó fuera de la exportación. Registro `build.log`.
- La suite general con ODBC bloqueado se detuvo en la colección de `test_vista_cuenta_tarjetas.py` con 1 intento bloqueado. Registro `suite-general.log`. Quedan pendientes los cuatro casos contra la vista completa en LocalDB y la aceptación de la suite general.
- La corrida diagnóstica que excluyó ese archivo y `tests/localdb` dio 1757 aprobadas, 111 fallidas y 2 omitidas, con 120 intentos ODBC bloqueados y cero de red externa. Se inició antes de aplicar las últimas correcciones focalizadas en Portales de Bóveda y Conciliación de tesorería. Registro `suite-sin-vista.log`.
- T084, T087 y T088 permanecen abiertas. La autorización de producción requiere T087 aprobada y respaldo de WC verificado.

## T087 · Vista completa de Tarjetas y nueva corrida general · 30/11/2026

- Rama main, base b63058ba602d3478dfec0a300d1eedfe911cba72. Se conservaron los cambios locales de T084/T087 y se superpusieron para la corrida aislada junto con el tsconfig local. Artefactos de ejecución en %TEMP%/LaHerencia-T087-entrega-1f6cf820.
- Tarjetas ejecuta sus cuatro invariantes SQL sobre la definición completa versionada en vista_base_anterior_usd_20261021.sql, con datos sintéticos y rollback en el tempdb de una instancia privada. Se verificaron las cinco ramas con nueve filas esperadas, contrapartidas de proveedor por 60 y 40, el pago bancario en su cuenta y el saldo de 45 contra el cálculo del resumen. La colección ya no consulta SQL. Esta verificación usa la definición versionada de octubre y deja pendiente el cotejo con la definición vigente en WC.
- Reproducción desde backend en PowerShell con la instancia privada iniciada: `$env:LA_HERENCIA_LOCALDB_034 = "LaHerencia052T087Vista"` y `python -m pytest -q tests/test_vista_cuenta_tarjetas.py`. Resultado 5 aprobadas y 1 omitida (instantánea histórica). Sin la variable, se omiten los cuatro casos SQL.
- Resultado aislado de la misma versión: 119 aprobadas y 2 omitidas en pruebas focalizadas (t087-focalizadas-localdb.log), 225 aprobadas en Ganadería y LocalDB (ganaderia-version-actual.log), 66/66 páginas en npm run build con la advertencia existente de useMemo (build-version-actual.log).
- Suite completa: 1809 aprobadas, 104 fallidas, 19 omitidas. Los 104 fallos contienen el rechazo de ODBC fuera de LocalDB privada. El ejecutor registró 112 intentos de ODBC rechazados y cero de red externa. Evidencia en suite-completa-localdb.log y ejecutor ejecutar-regresion.py. Queda por reemplazar las dependencias de SQL de otros módulos con casos aislados y repetir la suite. Entre los grupos con más casos están Resultado de cultivo, Aplicaciones de pago, Órdenes, Compras, Cuentas de socios y Flujo de caja.
- T087 queda abierta. T088 y el alta real de T084 siguen pendientes. WC de producción no recibió conexiones desde las corridas.

## T087 · Suite general aprobada y aplicación de T088 · 30/11/2026

- Sergio autorizó continuar con la adaptación de las pruebas de otros módulos y la puesta en producción sujeta a los controles de T087 y al respaldo verificado. Base main b63058ba602d3478dfec0a300d1eedfe911cba72 con los cambios locales superpuestos.
- Se reemplazaron las dependencias de producción por datos sintéticos. Los casos de Compras particulares, cuentas corrientes, reasignación, Mercado Pago, búsqueda de Tarjetas y alcance de imputación ejecutan SQL en LocalDB privada y revierten el esquema y datos de prueba. Los contratos HTTP conservan el router y sus validaciones, con repositorios y servicios auxiliares simulados.
- T087 aprobada: suite completa con 1912 aprobadas, 19 omitidas y cero fallos. El ejecutor aislado registró cero intentos fuera de las instancias privadas y cero conexiones externas. Corrida `suite-t087-final.log` en `%TEMP%/LaHerencia-T087-entrega-1f6cf820`, con `ejecutar-regresion-trazas.py` y las instancias `LaHerencia052T087Vista` y `LaHerencia052Implement397bbda5`. Ganadería y E2 dieron 225 aprobadas y el frontend generó 66 páginas sin cambios al frontend desde ese build.
- T088, preflight: se confirmó WC en SQL Server de producción. La vista vigente contiene las cinco ramas de Tarjetas verificadas en LocalDB. Evidencia `produccion-preflight.log`.
- T088, aplicación: se verificó con checksum el respaldo `C:/Program Files/Microsoft SQL Server/MSSQL17.SQLEXPRESS/MSSQL/Backup/WC_pre_ganaderia_052_20261130_183603.bak` antes del DDL E2. Se crearon 18 tablas, se habilitaron Campo y Veterinario y se guardó como confirmada la valuación del 31/03/2023, origen InformadoEstudio, con bruto $62.332.500,00 y neto $59.884.063,89. Los saldos agrupados de las 530 cuentas coincidieron antes y después (SC-005). Evidencia `produccion-aplicar.log`.
- T084, usuario real: lectura inicial confirmó que sierra aún no existía. Se abrió la terminal interactiva del comando de alta para que Sergio defina y confirme la contraseña con entrada oculta.
- T088, reinicio y comprobación: `launcher/LaHerencia.ps1 -Reiniciar -NoBrowser`. Se verificó HTTP 200 en `http://127.0.0.1:8000/health` y `http://127.0.0.1:3000/login` con los nuevos procesos. T088 cerrada.
- Cotejo de solo lectura del Plan Sanitario Valorizado 2026 con los catálogos de WC usando el resolvedor de la aplicación. De 76 filas, 53 son de productos o insumos y 0 quedaron aptas para cargar. Primer impedimento por fila: 36 sin coincidencia de categoría y 17 sin coincidencia inequívoca de producto. El plan real no se importó.
- T084 cerrada: después del alta interactiva se verificó en WC que sierra existe, está activa y tiene rol Campo. La verificación no consultó ni mostró el hash ni la contraseña.

## Recuento al 01/12/2026 · main en feb48d5

- El listado de la 052 tiene 93 tareas marcadas y ninguna abierta. El commit cierra T084, T087 y T088 con la evidencia registrada arriba. Queda pendiente resolver las 53 filas de productos e insumos del plan real antes de importarlo.
- Codex revisó los cuatro commits con coautoría de Claude posteriores a `b63058b`. Con `auditoria/052-pruebas-aisladas.py` y `PYTHONPATH` apuntando a `backend`, aprobó 16 pruebas de `tests/boveda/test_remitos_baya.py`, `tests/test_adicional_sierra.py` y `tests/test_crear_usuario.py`, con cero intentos ODBC y cero conexiones externas. Esta corrida se limitó a esos archivos. La suite general y la puesta en producción se toman del registro del 30/11.

## Correspondencias del Plan Sanitario 2026 · 01/12/2026

En `main` (`feb48d5`), el lector procesó el Excel original de `Documents/La Herencia/Ganaderia`. Se ejecutó el resolvedor sobre consultas de solo lectura a WC. El libro tiene 53 filas de productos e insumos, con dosis mensual presente en las 53. Hay 17 filas con categoría identificada y 36 con categoría pendiente. El catálogo sanitario de WC está vacío, por lo que las 53 filas también requieren dar de alta o identificar productos. El conteo anterior de 17 fallos de producto registraba el primer impedimento por fila.

| Categoría del libro | Filas | Decisión necesaria |
| --- | ---: | --- |
| Terneros +6 meses | 6 | Definir cómo representar el tramo de edad. |
| Terneros -6 meses | 6 | Definir cómo representar el tramo de edad. |
| Terneras +8 meses | 7 | Definir cómo representar el tramo de edad. |
| Terneras -8 meses | 4 | Definir cómo representar el tramo de edad. |
| Vaquillonas +15 meses (servicio) | 11 | Confirmar la categoría para servicio. |
| Vaquillonas +15 meses (venta) | 2 | Confirmar la categoría para venta. |

Vacas (11), Novillos (2), Toros (2) y Toritos (2) coincidieron por nombre. Unificar ambos tramos de Terneros o de Terneras bajo la categoría general haría coincidir cuatro pares de filas de Aftosa, dos por sexo, en abril y noviembre. La clave del plan es categoría, mes y producto. Antes de elegir una correspondencia hay que definir si se conservan los tramos o se registra deliberadamente una regla común.

| Concepto en el libro | Nombre comercial declarado | Unidad en el libro | Filas |
| --- | --- | --- | ---: |
| Aftosa | Bioaftogen | dosis | 18 |
| Carbunclo | Biocarbogen | dosis | 2 |
| Brucelosis | Brucelosis | dosis | 1 |
| Diarrea neonatal | Rotatec J5 | dosis | 2 |
| Neumonia | Biopoligen Air | dosis | 4 |
| Clostridiales | Bioclostrigen J5 | dosis | 4 |
| Reproductivas | Bioabortogen H | dosis | 2 |
| Cobre | Glypondin | cc | 2 |
| Sales Minerales | Sales Minerales | gr | 6 |
| Ivermectina | Ivermectina 1% | cc | 2 |
| Ricobendazol | Paraxane | cc | 2 |
| Dectomax | Dectomax | cc | 1 |
| Pomada antiparasitaria | Cacique | gr | 1 |
| Insumos inseminación | Kit inseminacion | unidad | 2 |
| Semen inseminación | Semen | dosis | 2 |
| Vainas inseminación | Vainas | unidad | 2 |

Se buscaron los 16 nombres comerciales como texto contenido en el nombre del catálogo de Compras. Las únicas búsquedas que devolvieron resultados fueron Cacique y Semen, sin identificación inequívoca del artículo sanitario. El libro fuente identifica el año calendario 2026. Sergio confirmó el 02/12/2026 que el destino es el año calendario 2027, del 01/01/2027 al 31/12/2027.

El cotejo se reproduce con `leer_plan_valorizado`, `_resolver_plan` y las lecturas de `GanCategoria`, `GanCategoriaAlias`, `GanProductoSanitario` y `vw_ProductosBase`. El plan y los catálogos quedaron sin cambios.

### Preparación de la vista previa 2027 · 02/12/2026

El cotejo previo deja 0 de 53 filas listas para importar. Para la próxima vista previa, conservar por separado los tramos de edad y las vaquillonas de servicio y venta hasta aprobar sus correspondencias. Agrupar la revisión de artículos por los 16 nombres comerciales y sus unidades, y mantener como pendientes los candidatos sin identificación inequívoca. Presentar para decisión solo las equivalencias de categoría o producto que el cotejo no pueda resolver. Una vez confirmadas, comprobar que cada clave de categoría, mes y producto sea única para 2027. La revisión usa el Excel 2026 como fuente y no habilita la importación.
