# Validación del módulo 013

## Verificación independiente de TEC-007 · 27/11/2026

Codex ejecutó 44 pruebas focalizadas con datos sintéticos en la instancia privada `LaHerenciaCodexTEC007c`. Tras reforzar la muestra de reintento PDF con dos canjes simulados, repitió las regresiones FR-015 y FR-020 y ambas aprobaron. Chromium, con API interceptada, comprobó ambas vías de carga, conteos, formato de origen visible, observación antes y después de confirmar y aviso de reintento. El historial se comprobó vía API. Quedan por comprobar los escenarios de integración aún sin prueba específica y la ejecución de la migración fuera del esquema sintético de la suite. Producción no se consultó ni modificó.

## Diseño TEC-007 (emparejamiento automático Excel/PDF) — 26/11/2026

Entrega de **diseño, tareas y criterios verificables** para la regla automática de TEC-007 (`auditoria/ESTADO_AUDITORIA.md` → "Regla automática para TEC-007"; decisión de Sergio del 26/11/2026). **No se modificó código de aplicación**, no se tocó `WC` ni producción, no hubo commit ni push; se preservaron los cambios locales.

Se contrastaron los dos lectores existentes (`backend/src/features/tesoreria/confirmacion_carga.py::detectar_duplicados` y `backend/src/features/tesoreria/extractos_pdf.py::nuevos_bna`/`nuevos_galicia`) y el historial de cargas (`CargasResumenBancario`). Hallazgos y diseño en `research.md §6`:

- Excel descarta el comprobante; PDF BNA lo incluye → duplica según el orden de carga. Galicia Excel empareja por descripción, PDF por saldo. BNA no persiste saldo. La vía PDF no toma el bloqueo por banco ni registra historial.
- Regla unificada: banco+cuenta, mismo formato con comprobante solo si ambos lo traen, entre formatos sin comprobante (saldo en Galicia; fecha+importe+concepto en BNA), uno a uno, evidencia insuficiente → importar con fundamento, idempotencia, ambos órdenes, transacción serializada por banco en ambas vías, historial unificado con `origen`.

Artefactos actualizados: `spec.md` (Clarifications Q4, FR-014..FR-022, Edge Cases, SC-006..SC-009, Assumptions), `research.md §6`, `contracts/carga-resumenes-api.md`, `data-model.md` (`Origen`, `Fundamento`, migración idempotente), `plan.md` (alcance TEC-007), `tasks.md` (Phase 8, T032 diseño hecho; T033..T040 implementación y pruebas pendientes de autorización).

**Pendiente**: implementación (T033..T037) y pruebas de aceptación en LocalDB (T038..T040) cuando Sergio lo autorice; verificación independiente de Codex sobre el commit.

## Corrección de los 5 casos de T038/T039 — 27/11/2026 (Claude Code)

Base: `main` tras `dd81082`, con los cambios locales de TEC-007 preservados (`AGENTS.md`, specs, artefactos). Solo código de aplicación y fixtures de prueba; **no se tocó `WC` ni producción**, no hubo migración de datos, commit ni push. Autorizado por Sergio ("continuar TEC-007"). Retoma los 5 fallos de la primera corrida integrada de Codex (`ESTADO_AUDITORIA.md` → "Interrupción y estado actual").

**Los 5 casos y su corrección:**

1. **Fixture XLS renombrado** (`test_tec007_repeticion_secuencial_reprocesa`). El lector simulado de BNA (`lector_bna`) resuelve por nombre de archivo, así que `s-renombrado.xls` (mismos bytes `b"SSS"`) caía al lector real y fallaba el parseo, de modo que la vista previa no llegaba a la identidad por huella. En producción el lector real parsea igual el archivo renombrado; se corrigió el **fixture** registrando `ARCHIVOS_BNA["s-renombrado.xls"]` con el mismo contenido (la identidad es la huella, no el nombre — FR-020).
2. **Fixture SQL `IdContacto`** (`test_t039_bna_pdf_sin_saldo_importa_con_fundamento`, `test_t039_pdf_rollback_revierte_todo`). La tabla `[Movimientos BNA]` del DDL mínimo de LocalDB no tenía `IdContacto`, y la vía PDF inserta esa columna (`extractos_pdf._confirmar_pdf_en_transaccion`), por lo que los INSERT no alcanzaban las escrituras ni el punto de fallo del vínculo. Se agregó `IdContacto int` al DDL del fixture (Galicia ya lo tenía).
3. **Compatibilidad histórica BNA** (`test_tec006_bna_existente_1520_del_ultimo_dia_se_omite`, `test_tec006_cambio_de_dia_y_limite_9999`). `emparejar` trataba cualquier fila existente sin `Origen` conocido (`formato=None`, histórica/manual) como un cruce entre formatos, así que reconfirmar el mismo **Excel** la importaba con fundamento en vez de omitirla (regresión de TEC-006). Corregido en `confirmacion_carga.emparejar` (`_mismo_formato`): una fila sin formato se trata como del **mismo mundo que el Excel** (las cargas previas a la vía PDF venían del importador de Excel o de altas manuales), de modo que reconfirmar ese Excel deduplica contra ella; frente a un **PDF** sigue siendo un cruce (FR-017/FR-019, Q100 del spec).
4. **Galicia con múltiples candidatos cruzados** (FR-017). Entre formatos, `emparejar` confirmaba una omisión con el **primer** existente que coincidía por saldo, aun habiendo varios candidatos idénticos (correspondencia no única). Ahora solo omite cuando hay **una sola** correspondencia por saldo (`len(con_saldo) == 1`); con cero, varias o sin saldo utilizable, y habiendo existentes parecidos (misma fecha+importe), queda como candidato y se importa con fundamento (FR-019: no perder el movimiento).
5. **Respuesta original en reintentos PDF** (FR-020). El reintento del mismo PDF (misma huella) devolvía `grabados: 0`, a diferencia de la vía Excel, que devuelve el conteo original. Se alineó `extractos_pdf._confirmar_pdf_en_transaccion` para devolver `grabados = cargados` y `yaCargados = omitidosDuplicado` de la carga previa, con `reprocesado: True` y 0 inserciones reales.

**Archivos:** `backend/src/features/tesoreria/confirmacion_carga.py` (`emparejar`), `backend/src/features/tesoreria/extractos_pdf.py` (rama de reintento), `backend/tests/localdb/test_carga_resumenes_013_localdb.py` (DDL `IdContacto` + registro del renombrado).

**Limitación (igual que en los tramos previos de Claude Code):** la política de permisos del entorno **deniega la ejecución de Python/pytest** (hasta `python --version`), aun con el sandbox desactivado. Las correcciones quedan **escritas y trazadas estáticamente contra cada caso de T038/T039 y contra los tests que ya pasaban (TEC-004/005/006, `detectar_duplicados`, vía PDF)**, pero **no se ejecutaron en esta sesión**. T038 y T039 quedan **sin marcar** (no se marca ninguna tarea con pruebas sin verde). Comandos para Codex (desde `backend/`):

```
python -m pytest -q tests/test_tesoreria_confirmacion_carga.py
sqllocaldb create LaHerenciaCodexTEC007b; sqllocaldb start LaHerenciaCodexTEC007b
$env:LA_HERENCIA_LOCALDB_013 = "LaHerenciaCodexTEC007b"   # instancia NUEVA, verificada vacía
python -m pytest -q tests/localdb/test_carga_resumenes_013_localdb.py
python -m pytest -q --ignore=tests/localdb   # regresión del resto del backend
```

T040 (pantalla) queda a cargo de Codex.

## Corrección de FR-015 y FR-020 — 27/11/2026 (Claude Code)

Base: `main` tras `dd81082` con los cambios locales de TEC-007 preservados. Solo código de aplicación, migración aditiva y fixtures/pruebas; **no se tocó `WC` ni producción**, no hubo commit ni push. Autorizado por Sergio ("continuar TEC-007"). Retoma los dos defectos que Codex dejó abiertos el 27/11/2026 (`ESTADO_AUDITORIA.md` → "Verificación del 27/11/2026").

**FR-015 — una fila BNA histórica de cuenta desconocida no absorbe una entrante de cuenta conocida.** `emparejar` filtraba los existentes del BNA conservando también los de `IdCuentaBancaria` NULL (`e["idCuenta"] is None or ...`), de modo que una fila histórica sin cuenta podía deduplicar (omitir) una entrante de la cuenta 7. Corregido en `confirmacion_carga.emparejar`: ahora solo quedan disponibles los existentes de la **misma cuenta comprobada** (`e["idCuenta"] is not None and str(e["idCuenta"]) == str(cuenta)`). Así se conservan las omisiones históricas con cuenta verificada y las regresiones de TEC-006 (las filas que insertó la vía Excel/PDF llevan su `IdCuentaBancaria`).

**FR-020 — el reintento PDF devuelve exactamente el resultado original.** El reintento reconstruía `nuevos` como lista vacía y `canjesVinculados` como 0, y llamaba a `_salida` → `nombres()` (consulta de contactos). Corregido persistiendo el resultado original completo en la nueva columna `ResultadoJson` (migración aditiva) al final de la primera carga PDF, dentro del mismo bloqueo/transacción por banco; el reintento lo deserializa y lo devuelve con `reprocesado: True`, **sin reconstruir `nuevos` ni consultar contactos y sin escribir nada**. La vía Excel no usa `ResultadoJson` (reconstruye sus conteos).

**Archivos:**
- `backend/src/features/tesoreria/confirmacion_carga.py` — filtro de cuenta en `emparejar` (FR-015); `ResultadoJson` en `_carga_existente`.
- `backend/src/features/tesoreria/extractos_pdf.py` — reintento devuelve `ResultadoJson`; la primera carga lo persiste (`import json`).
- `backend/scripts/crear_tablas_carga_resumenes.py` — `ALTER TABLE ... ADD ResultadoJson nvarchar(max) NULL` idempotente.
- `backend/tests/test_tesoreria_confirmacion_carga.py` — 4 regresiones FR-015 (histórica sin cuenta, misma cuenta comprobada, otra cuenta, reconfirmar Excel/TEC-006); helpers `_bna(idCuenta=...)` y `_emparejar(..., cuenta=...)`.
- `backend/tests/localdb/test_carga_resumenes_013_localdb.py` — DDL `ResultadoJson`; regresión FR-015 integración (PDF no absorbe histórica sin cuenta) y FR-020 (reintento = resultado original, `nombres()` monkeypatcheado para fallar, sin escrituras).

**Compatibilidad con las 38 pruebas previas:** no se eliminó ni cambió el comportamiento de ninguna; los fixtures que usan filas BNA históricas con cuenta verificada (`test_t039_bna_pdf_sin_saldo_importa_con_fundamento`, `IdCuentaBancaria 7`) siguen pasando porque esa cuenta coincide con la entrante.

**Limitación (igual que en los tramos previos):** la política del entorno **deniega la ejecución de Python/pytest** (hasta `python --version`). Las correcciones y regresiones quedan **escritas y trazadas estáticamente**; **no se ejecutaron en esta sesión**. T038/T039 quedan **sin marcar** y T040 a cargo de Codex. Comandos de verificación: los mismos del tramo anterior (crear instancia LocalDB NUEVA verificada vacía).

## Implementación TEC-007 (T033–T039) — 26/11/2026 (Claude Code)

Base: `main` tras `dd81082`. Solo cambios de código y pruebas; **no se tocó `WC` ni producción**, no hubo SQL de producción, migración de datos, commit ni push. Se preservaron los cambios locales (`AGENTS.md`, specs, artefactos de auditoría). Autorizado por Sergio ("avanzar con TEC-007").

**Qué se implementó** (tareas T033–T039, FR-014..FR-022):

- **T033** `backend/scripts/crear_tablas_carga_resumenes.py`: migración idempotente (`IF COL_LENGTH(...) IS NULL ALTER TABLE ...`) que agrega `Origen varchar(10)`, `Cuenta varchar(50)`, `HuellaSha256 char(64)` a `CargasResumenBancario` y `Fundamento nvarchar(400)` a `CargasResumenBancario_Movimientos`; backfill `Origen='excel'` para las cargas previas; índice único filtrado `UX_CargasResumenBancario_Identidad (Banco, Cuenta, Origen, HuellaSha256) WHERE HuellaSha256 IS NOT NULL` (identidad del archivo, FR-020). **No se ejecutó contra `WC`**; queda para cuando Sergio autorice la migración (se probó solo en LocalDB privada vía el DDL equivalente de la suite).
- **T034** `confirmacion_carga.py`: `emparejar(banco, movimientos, formato, cuenta)` unifica la detección. Mismo formato = fecha + importe/(débito,crédito) + concepto/descripción + comprobante solo si ambos lo traen (FR-016); entre formatos = saldo como ancla (fecha+importes+saldo), nunca comprobante (FR-017); BNA sin saldo → fecha+importe+concepto solo da candidato → se importa con `fundamento` (FR-019); uno a uno por disponibilidad (FR-018); acotado a banco+cuenta (FR-015, filtro de cuenta en BNA). `_existentes_del_rango` ahora trae el formato (`Origen` de la carga) y el saldo. `detectar_duplicados` quedó como envoltorio de compatibilidad para la vista previa de Excel.
- **T034/identidad** `confirmar_carga`/`_confirmar_en_transaccion`: huella SHA-256 de los bytes, cuenta resuelta (`_id_cuenta_bna_vigente()` para BNA, `CC79883834` para Galicia) y formato `'excel'`; lookup de identidad bajo el bloqueo → reintento devuelve el `idCarga` y el resultado original (`reprocesado: True`), 0 inserciones; el segundo plano solo corre en carga nueva (FR-021).
- **T035** `extractos_pdf.py`: la vía PDF (`confirmar`) pasa a `bank_statement_import_transaction(banco)` con lectura + inserción + carga (`Origen='pdf'`) + vínculos (+`Fundamento`) + canjes en la misma transacción; `_parsear` ya no deduplica (lo hace `emparejar`); idempotencia por huella; `previsualizar` muestra nuevos vs. ya cargados con el mismo emparejamiento. No se cambió el parseo del PDF ni la asignación de contacto.
- **T036** `repository.py`/`schemas.py`/`router.py`: `origen` en `GET /{medio}/cargas`; `fundamento` por movimiento en el listado (`LEFT JOIN ... Fundamento`); `reprocesado` en la respuesta de confirmación de Excel; `idCarga`/`fundamento`/`reprocesado` en la respuesta de `POST /extractos-pdf/confirmar`.
- **T037** Frontend: `tesoreriaApi.ts` (tipos `fundamento`, `origen`, `reprocesado`), `CargaExcel.tsx` (mensaje de reprocesado) y `CargaExtractoPdf.tsx` (columna "Observación" con el fundamento en palabras de negocio y mensaje de reprocesado). Sin términos internos.
- **T038** `backend/tests/test_tesoreria_confirmacion_carga.py`: 8 pruebas de `emparejar` (mismo formato comprobante igual/distinto, Excel↔PDF BNA con y sin saldo en ambos órdenes, Galicia por saldo en ambos órdenes, repetidos legítimos uno a uno, coincidencias múltiples, evidencia insuficiente → fundamento). Se actualizaron 5 pruebas previas de `detectar_duplicados` para la semántica por formato (se agregó `"formato": "excel"` a los existentes simulados).
- **T039** `backend/tests/localdb/test_carga_resumenes_013_localdb.py`: DDL ampliado (columnas nuevas + índice de identidad); se adaptaron las pruebas TEC-004 a la idempotencia por huella (mismo archivo → reprocesado, un solo historial; control sin bloqueo → el índice único evita el duplicado); nuevas pruebas de la vía PDF (saldo omite y registra `origen='pdf'`; idempotencia; BNA sin saldo importa con fundamento; rollback revierte todo; Excel+PDF en paralelo del mismo movimiento → un solo movimiento).

**Decisiones/semántica que cambió respecto de pre-TEC-007** (documentadas porque afectan pruebas existentes):

- El BNA **entre formatos** sin saldo ni comprobante común ya **no se omite** por fecha+importe+concepto: se **importa con fundamento** (decisión de Sergio: nunca perder un movimiento, se asume el riesgo acotado de un duplicado histórico). El fix del 19/11 (descartar comprobante para omitir) se reemplaza por esto. El reintento del **mismo archivo** (misma huella) sí es idempotente por identidad y por mismo-formato.
- El **mismo archivo** confirmado dos veces ahora devuelve el resultado **original** con `reprocesado: True` (antes informaba "0 insertados / N omitidos" y registraba una segunda carga). Un solo historial por archivo (FR-020).

**Limitaciones (importante).**

- **No se pudieron ejecutar las pruebas en esta sesión.** La política de permisos del entorno deniega la ejecución de binarios (Python/pytest) aun con el sandbox desactivado (igual que en la corrección de T031). Las pruebas quedan **escritas pero sin correr por mí**. Comandos a ejecutar cuando se habilite (desde `backend/`, PowerShell):

  ```
  python -m pytest -q tests/test_tesoreria_confirmacion_carga.py
  sqllocaldb create LaHerenciaClaude013; sqllocaldb start LaHerenciaClaude013
  $env:LA_HERENCIA_LOCALDB_013 = "LaHerenciaClaude013"
  python -m pytest -q tests/localdb/test_carga_resumenes_013_localdb.py
  python -m pytest -q --ignore=tests/localdb   # regresión del resto del backend
  ```

- La migración T033 **no se aplicó a `WC`**; requiere autorización de Sergio y respaldo verificado antes de ejecutarla. Hasta entonces, las columnas nuevas no existen en producción y la vía PDF seguirá fallando contra `WC` real (usa `Origen`/`Cuenta`/`HuellaSha256`/`Fundamento`).
- BNA sigue sin `.xls` real en la suite (falta `xlwt`): en LocalDB se reemplaza solo el lector. El ancla de saldo del BNA entre formatos se prueba con evidencia sintética (el BNA real no persiste saldo, por diseño → importa con fundamento).
- **T040 queda para verificación independiente de Codex** (pantalla con Chromium + API aislada + LocalDB fresca): una carga por Excel y una por PDF del mismo banco, conteos de vista previa y confirmación, origen en palabras de negocio, fundamento cuando corresponde, ninguna fila pendiente.

## Verificación independiente T031 — 26/11/2026

**Ejecutada con una discrepancia abierta.** `main` en `283f85273d34498fe8e34961d66181206f10bd9f`, padre `f3a5bcc58f7a539eadccd5f476cf734400edf0e7`. Se contrastaron T026–T031, el diff y los criterios de TEC-004/005/006. Pasaron 23 pruebas focalizadas, 9 de ellas con datos sintéticos en LocalDB privada. Los conteos de la pantalla real se observaron con API simulada. T031 queda abierta por el conteo de la fila sin fecha.

| Limitación | Verificación independiente |
|---|---|
| BNA sin XLS real en la suite LocalDB | Se generó un XLS BIFF sintético sin `xlwt`. La API lo confirmó con el lector real y SQL aislado. Al repetir, registró un duplicado omitido. |
| Espera de 10 segundos por el bloqueo | Una segunda sesión SQL retuvo el bloqueo. La API devolvió HTTP 400 tras unos 10 s sin cambios en movimientos, historial ni vínculos. |
| Carga PDF | El recorrido PDF inspeccionado escribe sin adquirir el bloqueo de Excel. La aceptación verificada en código se limita a Excel contra Excel. |

**Discrepancia de conteo.** En un XLSX de Galicia con tres movimientos (fecha ISO válida, fecha imposible y celda de fecha vacía con descripción e importe), la vista previa respondió HTTP 200 con 1 nuevo, 1 incompleto y 2 filas. La fecha imposible se informa. El lector salta la celda vacía antes de contabilizarla, aunque el caso de borde de la spec requiere informar la fila sin fecha como incompleta. Se reprodujo con lectura SQL simulada.

**Pantalla.** En Tesorería → Cargar extracto, Chromium mostró 2 nuevos, 1 existente y 1 incompleto antes de confirmar. Después mostró 2 insertados y 1 omitido por ya existir. La confirmación no desglosa los incompletos en su mensaje. Con el servidor de desarrollo se observaron dos solicitudes de vista previa por una selección y una sola de confirmación.

La [evidencia reproducible](../../auditoria/T031-283f852.md) detalla los comandos y el alcance de cada control. La prueba intermitente de Compras mencionada abajo quedó fuera de este tramo focalizado.

## Corrección T031 (FR-006: fecha vacía con datos = incompleta) — 26/11/2026 (Claude Code)

Base: `main` tras `283f852`. Solo cambios de código y tests; no se tocó `WC`, no hubo SQL de producción ni migración de datos. Se preservaron los cambios locales (`AGENTS.md`, etc.) y los artefactos de auditoría.

**Causa raíz.** Los dos lectores de `backend/src/features/tesoreria/excel_import.py` descartaban *cualquier* fila con la fecha vacía **antes** de contabilizarla (`_procesar_galicia`: `if row[index["Fecha"]] is None: continue`; `_procesar_bna`: `if fecha_cell.ctype == XL_CELL_EMPTY: continue`). Así, una fila con importe/descripción pero sin fecha nunca llegaba a `_es_completa` (que ya la trata como incompleta, igual que una fecha inválida), y no se contaba en `omitidosIncompletos`. La lógica de `confirmacion_carga` ya era correcta; el defecto estaba solo en la lectura.

**Cambio.** Ambos lectores ahora saltan únicamente la fila separadora *realmente vacía* (sin fecha y sin ningún dato: descripción/débitos/créditos en Galicia; comprobante/concepto/importe en BNA). Una fila con datos y fecha vacía entra con `fecha=None` y se contabiliza como incompleta (FR-006), igual que una fecha inválida. Se preserva el tratamiento de separadores.

**Resultado esperado del caso de borde** (XLSX Galicia: fecha ISO válida + fecha imposible `31/02/2026` + celda de fecha vacía con descripción e importe): vista previa `1 nuevo, 2 incompletos, 3 filas`; confirmación inserta solo el movimiento válido y contabiliza 2 incompletos, sin movimientos ni vínculos para los incompletos.

**Tests** (`backend/tests/test_tesoreria_confirmacion_carga.py`, datos sintéticos, `fetch_all` simulado — sin SQL):
- `test_t031_galicia_fila_con_importe_y_fecha_vacia_es_incompleta`: vista previa con el caso de borde → `{"nuevos": 1, "omitidosDuplicado": 0, "omitidosIncompletos": 2, "total": 3}`, estados `["nuevo", "omitidoIncompleto", "omitidoIncompleto"]`.
- `test_t031_galicia_fila_separadora_vacia_se_sigue_salteando`: una fila 100% vacía se sigue descartando; la fila real se conserva.

**Limitaciones.**
- No se pudo ejecutar la suite focalizada en esta sesión: la política de permisos deniega automáticamente la ejecución de código Python (`python -m pytest`, `python -c`) aun con el sandbox desactivado; solo pasan comandos triviales (`python --version`). Los tests quedan escritos siguiendo el patrón de los que ya pasan (p. ej. `test_tec005_galicia_...`, que usa el mismo helper `_xlsx_galicia`). Comando a correr cuando se habilite: `cd backend; python -m pytest tests/test_tesoreria_confirmacion_carga.py tests/test_excel_bna_formato_nuevo.py -q`.
- BNA no tiene `.xls` real en la suite (falta `xlwt`), misma limitación histórica de 003/013; el fix de BNA es simétrico al de Galicia y queda cubierto por lectura de código. Verificación en LocalDB/pantalla y repetición del caso de borde quedan para la verificación independiente de Codex (T031 sigue abierta).

## Correcciones TEC-004/005/006 — 26/11/2026 (registro de implementación de Claude Code)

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
## Cierre de T025 y T031 · 01/12/2026

- Rama `main` en `feb48d5`. El código de Tesorería y su pantalla coinciden con `70f8731`. Los cambios locales del tablero y la spec 052 quedaron fuera del alcance.
- T025. El [control independiente](../../auditoria/t031-fr006-localdb.py) ejecutó las rutas reales con un XLS sintético de BNA y un XLSX sintético de Galicia. En ambos confirmó 1 movimiento válido y 2 incompletos, vio el movimiento en el listado en menos de un segundo, comprobó el vínculo al historial y la referencia sin coincidencia, y repitió el archivo sin nuevas filas. La superposición de Galicia confirmó 1 nuevo y 2 duplicados, con un movimiento histórico sin vínculo a una carga.
- T025, concurrencia. En `LaHerencia013CierreDec01`, `python -m pytest -q -p no:cacheprovider tests/localdb/test_carga_resumenes_013_localdb.py tests/test_tesoreria_confirmacion_carga.py` dio 44 aprobadas. Incluye dos sesiones SQL para el mismo archivo y el cruce Excel/PDF. Para repetir, ejecutar desde `backend` con `LA_HERENCIA_LOCALDB_013` apuntando a una instancia nueva y privada y `LA_HERENCIA_DSN=AUDITORIA_013_INEXISTENTE`.
- T031. El control de API se ejecutó desde `backend` con `PYTHONPATH=.` y `LA_HERENCIA_LOCALDB_013=LaHerencia013RecorridoDec01c`, instancia comprobada vacía antes de cargar el esquema. En Chromium, [t031-pantalla.cjs](../../auditoria/t031-pantalla.cjs) confirmó que la pantalla muestra 2 nuevos, 1 duplicado y 1 incompleto antes de confirmar y 2 insertados y 1 duplicado después. La pantalla usó API interceptada. Las instancias se detuvieron al terminar.
- La reverificación integrada usó LocalDB. La sección «Validación original» conserva el recorrido de Galicia en WC. El XLS sintético de BNA pasó por el lector real.

## 04/12/2026 · Vista previa PDF Galicia falla con esquema previo a T033

Los registros locales del servidor muestran HTTP 500 al previsualizar PDF por falta de `CargasResumenBancario.Origen` en la consulta de movimientos existentes. También muestran `Fundamento` ausente en consultas de Tesorería. Los PDF locales de Galicia de septiembre, octubre y noviembre se leyeron en memoria, con 47, 50 y 57 movimientos. El error ocurre después del lector.

El script de T033 se ejecuta ahora en una transacción. En LocalDB privada se reprodujo HTTP 500 con esquema anterior y HTTP 200 después de aplicar dos veces la migración. La vista previa sintética dejó cero movimientos escritos, el historial anterior se conservó con origen Excel y aprobaron 26 pruebas focalizadas de PDF y Excel. Pendiente autorización para aplicar T033 en WC con respaldo verificado según la spec. No se modificó producción.

**Aplicación autorizada en WC.** Sergio autorizó T033 el 04/12/2026. Respaldo `WC_pre_tesoreria_013_20261204_092542.bak`, en el directorio de respaldo de SQLEXPRESS, comprobado con `RESTORE VERIFYONLY ... WITH CHECKSUM`. Se aplicó el script transaccional y se verificaron las cinco columnas requeridas. El historial conservó sus dos cargas. Con el router en proceso conectado a WC, el PDF real de Galicia de noviembre retornó HTTP 200 con 57 movimientos nuevos en vista previa; el XLSX de Galicia retornó HTTP 200 y válido. No se confirmó ninguna carga.
