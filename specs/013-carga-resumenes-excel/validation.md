# Validación del módulo 013

## Correcciones TEC-004/005/006 — 26/11/2026 (Claude Code, pendiente de verificación independiente)

Base: `main` en `f3a5bcc`. Solo datos sintéticos en una instancia LocalDB privada (`LaHerenciaClaude013`, archivos en `%TEMP%\laherencia-localdb-013-LaHerenciaClaude013`); no se consultó ni modificó `WC` de producción y no hubo migración de datos.

Comandos (desde `backend/`, PowerShell):

```
sqllocaldb create LaHerenciaClaude013; sqllocaldb start LaHerenciaClaude013
$env:LA_HERENCIA_LOCALDB_013 = "LaHerenciaClaude013"
python -m pytest -q tests/localdb/test_carga_resumenes_013_localdb.py   # 9 passed
python -m pytest -q tests/test_tesoreria_confirmacion_carga.py           # 14 passed
python -m pytest -q --ignore=tests/localdb                               # 1668 passed, 2 skipped
```

Sin la variable, la prueba de LocalDB se salta.

| Caso | Resultado |
|---|---|
| TEC-004: mismo archivo BNA, dos hilos con dos sesiones SQL, sincronizados con una barrera **antes** del bloqueo y 1 s de espera entre lectura y escritura | 1 movimiento, 1 vínculo, 2 cargas: (1 insertado, 0 omitidos) y (0 insertados, 1 omitido duplicado) |
| Control negativo: mismo caso con el bloqueo anulado | 2 movimientos (reproduce TEC-004: la prueba es sensible al orden) |
| Archivos parcialmente superpuestos, simultáneos | 3 movimientos, 3 vínculos; cargas (2,0) y (1,1) |
| Bancos distintos (BNA + Galicia), simultáneos | ambos insertan; las ventanas de 1 s se solapan (no se serializan) |
| Repetición secuencial (incluye dos movimientos iguales el mismo día) | 3 insertados, luego 3 omitidos; el segundo plano corre con el bloqueo libre y las filas visibles desde otra sesión |
| Fallo real al registrar el 2.º vínculo (violación de PK) | `IntegrityError`; 0 movimientos y 0 cargas; sin segundo plano; bloqueo liberado |
| TEC-006: BNA existente 29/11 15:20, archivo con 28/11 y 29/11 | 1 insertado, 1 omitido; no se agrega fila ni vínculo para el existente |
| TEC-006: 30/11 00:00 no cuenta para el 29/11; 31/12/9999 23:59:59 se omite | ok |
| TEC-005: Galicia `.xlsx` por la API con celda fecha/hora, texto ISO `2026-11-28T17:42:13` y `31/02/2026` | validar 200; vista previa 2 nuevos / 1 incompleto sin escribir; confirmar 2 insertados / 1 incompleto; guardados a medianoche; listado del 28/11 con una fila histórica 17:42:13 → HTTP 200, 3 filas con fecha 2026-11-28; reconfirmar → 2 duplicados |
| Contra el código auditado (`f3a5bcc`, archivos de `src` restaurados temporalmente) | fallan TEC-005 y TEC-006 |

Pantalla: `CargaExcel.tsx` ya muestra los conteos de vista previa (nuevos / ya existentes / incompletos) y de confirmación (insertados / omitidos); no se modificó ni se verificó visualmente en este tramo (queda para Codex, T031).

Limitaciones: BNA sin `.xls` real (falta `xlwt`): en LocalDB se reemplaza solo el lector; el resto corre contra SQL real. Si el bloqueo no se obtiene en 10 s, la confirmación falla con `ValueError` (HTTP 400 por el manejador global) sin escrituras. La carga por PDF no toma el bloqueo (Excel contra Excel; ver TEC-007). `test_compras_concurrencia.py::test_concurrent_detail_requests_do_not_serialize` falló una vez por tiempos y pasó al repetir; ajeno a este cambio.

## Validación original — 2026-09-22

T025 se ejecutó contra `WC` real (Galicia; BNA no se pudo probar con un
archivo `.xls` real porque `xlwt` no está instalado en el entorno — mismo
límite ya documentado en `specs/003-tesoreria/tasks.md` T022 — pero comparte
exactamente el mismo código de deduplicación/persistencia, ya cubierto por
`test_tesoreria_confirmacion_carga.py`).

## Completado

- 384 tests de backend corridos, 383 pasan (la única falla, `test_db_connection.py::test_execute_write_refuses_target_laherencia_case_insensitive`, es preexistente y no relacionada — confirmado con `git stash`).
- `tsc --noEmit` del frontend pasa sin errores.
- Escenario 1 (confirmar carga nueva): 2 movimientos de un Excel de prueba insertados en `Movimientos Galicia`, visibles en `get_movimientos` inmediatamente.
- Escenario 2 (mismo archivo dos veces): segunda confirmación insertó 0 movimientos, ambos correctamente marcados como duplicados.
- Escenario 3 (previsualización vs. confirmación): el conteo de `previsualizar_confirmacion` coincidió exactamente con el resultado real de `confirmar_carga` en las dos corridas.
- Escenario 4 (trazabilidad): `listar_cargas('galicia')` devolvió el historial correcto; `get_movimientos`/`get_movimiento` expusieron `idCarga` correcto en los movimientos importados y `idCarga: null` en movimientos históricos reales.
- Escenario 5 (fila incompleta): un archivo con una fila sin débito/crédito se contó como `omitidosIncompletos: 1` y no se insertó; la fila completa del mismo archivo sí se insertó.
- Escenario 6 (contacto en blanco): confirmado por código — el `INSERT` no incluye `IdContacto`/`Contacto`, quedan `NULL`.
- Todos los datos de prueba (movimientos + cargas) se borraron al terminar — `WC` quedó exactamente como estaba antes de la verificación.

## Bugs reales encontrados y corregidos durante T025

Los primeros tres solo aparecieron corriendo contra `WC` real — los tests unitarios con datos sintéticos (fechas/importes ya como `date`/`float` en ambos lados) no los detectaban, así que se agregaron regresiones específicas después de encontrarlos:

1. **`Decimal` de SQL Server vs. `float` del Excel**: `Movimientos Galicia`/`Movimientos BNA` devuelven `Débitos`/`Créditos`/`Importe` como `Decimal` (columnas `money`); comparar `Decimal == float` en Python nunca lanza error, solo da `False` siempre — ningún duplicado real se detectaba. Corregido normalizando ambos lados a `float` (`confirmacion_carga._norm_monto`).
2. **`datetime` de SQL Server vs. `date` del Excel**: mismo problema con las fechas (`datetime` vs `date`, columnas `datetime`). Corregido con `confirmacion_carga._norm_fecha`.
3. **Comprobante numérico vs. texto**: `Nro# Comprobante`/`Número de Comprobante` son columnas `float` en SQL Server (`999001.0`), mientras el preview de Excel trae el comprobante como texto (`"999001"`) — `str(999001.0) != "999001"`. Corregido con `confirmacion_carga._norm_comprobante`.
4. **Guard de solo-lectura contra el propio nombre de columna**: la columna `CantidadInsertados` (y el alias `AS insertados`) contienen la subcadena `INSERT`, que `_assert_read_only` (`connection.py`) rechaza en cualquier SELECT sin importar el contexto — cualquier consulta a `CargasResumenBancario` quedaba rota. Corregido renombrando la columna real a `CantidadCargados` (con una migración idempotente en `crear_tablas_carga_resumenes.py` para quien ya la haya creado con el nombre viejo) y aliasando `AS cargados` en el SQL, renombrando a `insertados` recién en Python.
5. **`IdMovimiento` ambiguo**: el `LEFT JOIN` a `CargasResumenBancario_Movimientos` (que también tiene una columna `IdMovimiento`) volvió ambiguas las referencias sin calificar a `IdMovimiento` de `Movimientos Galicia` en `ORDER BY`/`SELECT`. Corregido calificando `id_column` y la columna de `idMovimiento` en `repository.py` con el nombre de tabla.

Los 5 se cubrieron con tests de regresión (unitarios para 1-3, y quedan implícitamente cubiertos por los tests de endpoint para 4-5 al usar el código real de `repository.py`).

## Pendiente

- BNA no se verificó con un archivo `.xls` real contra `WC` (limitación de entorno, no del código) — mismo hueco que ya tenía 003. Si aparece un archivo `.xls` real de ejemplo, repetir el Escenario 1-3 con BNA.
- (Resuelto 26/11/2026, ver arriba) No se probó la concurrencia real (SC-005, dos confirmaciones simultáneas) — de baja prioridad real dado el volumen (una persona, cargas mensuales), documentado como límite conocido en `research.md` §4.
