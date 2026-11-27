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
