# Plan de carga reproducible · Catálogo Sanitario y Plantilla 2027 (TB06)

Documento preparado el 03/12/2026 en la rama `feat/053-plan-2027-vista-previa` (base `0bd87e7`), listo para revisión y aprobación de Sergio. **No se ejecutaron escrituras en `WC`, no se publicó la plantilla ni se generaron tareas reales.**

---

## 1. Identificadores, cardinalidad y separación con `vw_ProductosBase`

Verificado en solo lectura contra `WC` el 03/12/2026:

- **Rubros de Compras (`dbo.Rubros`, PK `Rubros$PrimaryKey` sobre `IdRubro int`):**
  - `2047893466` → `Vacunas` (7 productos)
  - `2047893453` → `Productos Veterinarios` (5 productos)
  - `639489777` → `Inseminacion` (3 productos)
  - *Sin rubro asignado aún:* `Sales Minerales invernales` (queda `a_confirmar` hasta definir marca y rubro).
- **Separación estricta de `dbo.vw_ProductosBase`:** el catálogo agrícola tiene `26.523` filas con `IdProducto` en `10004..999999009`. Los 16 productos sanitarios propios usan el rango disjunto **`1001..1016`** (0 colisiones verificadas) y **no escriben ni consultan `vw_ProductosBase`**.
- **Esquema 100 % aditivo (`backend/scripts/ganaderia_catalogo_sanitario_20261203.py`):** cero `ALTER TABLE` sobre `dbo.GanProductoSanitario` ni tablas del 052/053/TB06.
  - `dbo.GanProductoSanitarioCatalogo` (**1:1** con `GanProductoSanitario`): `ClaveSanitaria` única (`UX_GanProdSanCat_Clave`), `Nombre`, `MarcaReferencia`, `FuenteVerificable`, `EstadoDefinicion` (`aprobado`/`a_confirmar`), `NotaClinica` y `AjustadoManual` (preserva ediciones manuales ante recargas).
  - `dbo.GanProductoSanitarioRubro` (**N:M** con `dbo.Rubros` sin duplicados vía `UX_GanProdSanRub_Unico (IdProducto, IdRubro)`, y **N:1** para el rubro principal vía índice único filtrado `UX_GanProdSanRub_Principal (IdProducto) WHERE EsPrincipal = 1 AND Anulado = 0`).

---

## 2. Resultado de la simulación solo lectura contra `WC`

Comando ejecutado (sin `--aplicar`, cero escrituras):
`python -m scripts.ganaderia_cargar_plan_2027`

| Concepto | A crear | A reutilizar | Conflictos |
|---|---:|---:|---:|
| Productos sanitarios (`GanProductoSanitario` + `Catalogo`) | 16 | 0 | 0 |
| Vínculos con rubros de Compras (`GanProductoSanitarioRubro`) | 15 | 0 | 0 |
| Plantilla versionada 2027 (`GanPlantillaSanitaria`, estado `borrador`, 29 ítems) | 1 | 0 | 0 |

**Pendientes informados por la simulación (9):**
1. **DDL previo (1):** aplicar `ganaderia_catalogo_sanitario_20261203 --aplicar` (con respaldo verificado).
2. **Productos con puntos «A confirmar» (4):**
   - `Sales Minerales invernales` (`Id=1009`): marca, formulación magnesiada, carencia y rubro de Compras.
   - `Kit inseminación (Pack Dispocel Monouso 0,6 g)` (`Id=1014`): carencia de inyectables hormonales del pack.
   - `Carbunclo (Bio-Carbogen 2)` (`Id=1002`): confirmar carencia en marbete del frasco al ingresar stock.
   - `Ricobendazol inyectable (por peso)` (`Id=1011`): confirmar concentración y carencia en marbete del frasco al ingresar stock.
3. **Campañas oficiales Bolívar 2027 «Por ubicar» (4):** `Brucelosis Cepa 19 (marzo)`, `Aftosa 1ª campaña`, `Aftosa 2ª campaña` y `Carbunclo anual` (sin fechas oficiales 2027 publicadas; ambas opciones de vacunador `FUNDEBO / Vacunador privado acreditado` seleccionables).

---

## 3. Verificación aislada en LocalDB y comparación de los 12 meses

Ensayo ejecutado en instancia privada desechable `LaHerencia053Carga2027` (eliminada al cerrar; cero escrituras en `WC`, `LaHerencia` ni Access):

- **Suite aislada LocalDB:** `RUN_LOCALDB_CARGA2027=1 pytest tests/ganaderia/test_carga_plan_2027_localdb.py -v` → **3/3 aprobadas** (`4.76 s`).
  - DDL aditivo idempotente, `GanProductoSanitario` intacta (8 columnas), reversión limpia vacío y bloqueada con datos cargados.
  - Rollback atómico ante fallo inyectado a mitad de carga → **0 filas** en las 4 tablas (cero carga parcial).
  - Repetición idempotente → **0 productos, 0 vínculos y 0 versiones duplicados**, preservando el ajuste manual sobre `Ivermectina 1%` (`4,5 ml`) y sobre el ítem `tacto_vacas`.
  - Separación estricta comprobada: `vw_ProductosBase` permaneció intacta.
- **Regresión aislada Ganadería (sin ODBC):** `pytest tests/ganaderia/test_api_sanidad.py test_plan_sanitario.py test_plantilla.py test_tablero.py test_agenda.py test_api_agenda.py test_carga_plan_2027_localdb.py -q` → **103 aprobadas, 3 omitidas, 0 fallos**.

### Comparación mes a mes: LocalDB vs. vista previa aprobada (`vista-previa-plan-2027.md`)

| Mes 2027 | Vista previa aprobada | LocalDB generados | Diferencia | Detalle |
|---|---:|---:|---:|---|
| Ene | 0 | 0 | 0 | Sin aplicaciones base |
| Feb | 0 | 0 | 0 | Sin aplicaciones base |
| Mar | 1 | 1 | 0 | Brucelosis Cepa 19 («Por ubicar») |
| Abr | 8 | 8 | 0 | Aftosa 1ª («Por ubicar»), Destete M/H, Tacto V/Vaq, Sangrado, Cobre V/Vaq |
| May | 1 | 1 | 0 | Diarrea neonatal 1ª dosis Vaq. preñadas |
| Jun | 8 | 8 | 0 | Diarrea 2ª Vaq + Vacas, Rev. Toros/Toritos, Antiparasit. M/H, Sales V/Vaq |
| Jul | 2 | 2 | 0 | Sales V/Vaq |
| Ago | 3 | 3 | 0 | Sales V/Vaq + Reproductivas 1ª Vaq |
| Sep | 3 | 3 | 0 | Reproductivas 2ª Vaq + Vacas + Toros |
| Oct | 1 | 1 | 0 | IATF Vaq (configurable: +1 con `--con-iatf-vacas`) |
| Nov | 7 | 7 | 0 | Aftosa 2ª («Por ubicar»), Carbunclo («Por ubicar»), Castración, Antiparasit. Nov/Ter15m, Clostrid/Resp M/H 1ª |
| Dic | 2 | 2 | 0 | Clostrid/Resp M/H 2ª |
| **Total** | **36** | **36** | **0** | **Coincidencia exacta (0 duplicados al regenerar los 12 meses; 4 campañas en «Por ubicar»)** |

---

## 4. Orden de carga, respaldo y reversión (para aprobación de Sergio)

1. **Paso 1 — DDL aditivo con respaldo verificado:**
   - Comando: `python -m scripts.ganaderia_catalogo_sanitario_20261203 --aplicar`
   - Toma automáticamente `BACKUP DATABASE [WC] ... WITH CHECKSUM` + `RESTORE VERIFYONLY` fuera de Git antes de crear las 2 tablas aditivas en una transacción única.
2. **Paso 2 — Carga atómica del catálogo y plantilla 2027 en `borrador`:**
   - Comando: `python -m scripts.ganaderia_cargar_plan_2027 --aplicar` *(agregar `--con-iatf-vacas` solo si en 2027 también se inseminan vacas)*.
   - Toma respaldo verificado, inserta los 16 productos + 15 vínculos + plantilla v1 en estado **`borrador`** (no la publica ni genera tareas reales).
3. **Paso 3 — Publicación y generación mensual (tramo posterior separado):**
   - Solo cuando Sergio lo autorice, publicar v1 desde TB06 (`plantilla.publicar_version`) y habilitar la generación mensual.

**Plan de reversión:**
- **Si falla durante Paso 1 o Paso 2:** `ROLLBACK` automático de SQL Server (cero carga parcial).
- **Si se revierte antes de operar con frascos/tareas reales:** anular o eliminar en orden inverso de FKs (`GanPlantillaItem` → `GanPlantillaSanitaria`, `GanProductoSanitarioRubro` → `GanProductoSanitarioCatalogo` → `GanProductoSanitario`) y ejecutar `ganaderia_catalogo_sanitario_20261203 --revertir`.
- **Si ya hubiera operaciones cargadas:** restaurar el respaldo verificado `.bak` tomado antes de `--aplicar`, con autorización explícita de Sergio.

---

## 5. Registro de ejecución autorizada en `WC` (03/12/2026)

- **Paso 1 aplicado (`ganaderia_catalogo_sanitario_20261203 --aplicar`):**
  - Respaldo verificado: `C:\Program Files\Microsoft SQL Server\MSSQL17.SQLEXPRESS\MSSQL\Backup\WC_pre_ganaderia_052_20261203_144408.bak`
  - Tablas `dbo.GanProductoSanitarioCatalogo` y `dbo.GanProductoSanitarioRubro` creadas (`OK`).
- **Paso 2 aplicado (`ganaderia_cargar_plan_2027 --aplicar`):**
  - Respaldo verificado: `C:\Program Files\Microsoft SQL Server\MSSQL17.SQLEXPRESS\MSSQL\Backup\WC_pre_ganaderia_052_20261203_144434.bak`
  - Resultado: `16` productos creados, `15` vínculos creados, `IdPlantilla = 1` (`Version = 1`, `Estado = 'borrador'`, `29` ítems).
- **Verificación posterior (solo lectura):** re-simulación devolvió `0` a crear, `16` productos / `15` vínculos / `1` plantilla a reutilizar y `0` conflictos; `GanPlantillaGeneracion = 0` y `GanTarea activas = 0`. Paso 3 (publicación) sigue pendiente de autorización posterior.

---

## 6. Verificación previa y preparación del Paso 3 (03/12/2026 · desde `37cec32`)

**Sin escrituras en `WC`, sin merge a `main`, sin despliegue, sin publicar plantilla y sin generar tareas reales.**

### 6.1 Comprobación solo lectura en `WC`

- **Plantilla v1 (`IdPlantilla = 1`):** sigue en `Estado = 'borrador'` (`Version = 1`, `Nombre = 'Plan Sanitario 2027 · La Herencia'`, `IdEstablecimiento = 1`, `FechaAlta = 2026-12-03 14:44:36`).
- **Coincidencia exacta contra lo aprobado:**
  - **29 ítems** en `GanPlantillaItem`: `0` faltantes, `0` sobrantes, `0` diferencias campo por campo.
  - **16 productos** (`IdProducto 1001..1016`) en `GanProductoSanitario` + `GanProductoSanitarioCatalogo` (`sanidad.productos() = 16`): `0` diferencias campo por campo.
  - **15 vínculos** en `GanProductoSanitarioRubro` (`Vacunas` 7, `Productos Veterinarios` 5, `Inseminacion` 3): `0` diferencias campo por campo.
- **Ajustes manuales posteriores a la carga:** `0` productos con `AjustadoManual = 1` y `0` cambios manuales detectados en ítems/productos al momento de la verificación. Cualquier ajuste manual posterior se preserva automáticamente (ni `publicar_version` ni `generar_mes` ni una recarga sobreescriben cambios manuales).
- **Estado operativo:** `GanPlantillaGeneracion = 0`, `GanTarea activas = 0` (1 histórica anulada del piloto Web Push TB09), `GanJornada activas = 0`, `GanFrasco activos = 0`, `GanCampaniaOficial = 0`, `conflictos = 0`.
- **Nota operativa previa a ejecutar aplicaciones con stock (fuera de los 8 pendientes del plan):** en `WC.dbo.Rubros` aún no existe el rubro exacto `Sanidad animal` (TEC-017). No impide publicar la plantilla ni generar borradores; será requerido recién al registrar una aplicación que descuente stock propio.

### 6.2 Clasificación de los 8 pendientes registrados

**Ninguno de los 8 pendientes impide publicar v1 ni generar borradores mensuales** (`generar_mes` los preserva en estado `prevista` con la marca «A confirmar» o en «Por ubicar» sin inventar fechas).

**Bloquean ejecutar o cerrar la actividad real cuando llegue su mes (6):**
1. **Brucelosis Cepa 19 · Terneras 3-8 meses (`brucelosis_cepa19_terneras`, marzo):** sin calendario oficial 2027 de Bolívar. Puede quedar **«Por ubicar»** al generar; impide programar fecha oficial y cerrar la campaña con acta hasta publicar la ventana oficial y registrar el acta.
2. **Aftosa 1ª campaña (`aftosa_1a_general`, abril):** ídem, queda **«Por ubicar»**; impide cerrar con acta hasta contar con ventana oficial 2027 y acta.
3. **Aftosa 2ª campaña (`aftosa_2a_terneros_as`, noviembre):** ídem, queda **«Por ubicar»**; impide cerrar con acta hasta ventana oficial y acta.
4. **Carbunclo anual obligatorio > 8 meses (`carbunclo_anual_gt8m`, noviembre):** ídem, queda **«Por ubicar»**; impide cerrar con acta hasta ventana oficial / acta digital MDA PBA.
5. **Sales Minerales invernales (`IdProducto = 1009`, junio–agosto):** sin marca identificada, sin compras 2023–2026 y sin rubro de Compras. Puede quedar **«A confirmar»** al generar; impide comprar/cargar stock real y ejecutar la suplementación a partir de junio hasta definir producto y rubro.
6. **Ricobendazol inyectable por peso (`IdProducto = 1011`, noviembre):** falta confirmar concentración (15 % vs. 10 %) y carencia en el marbete del frasco. Puede quedar **«A confirmar»** al generar; impide dosificar y ejecutar con seguridad clínica en noviembre hasta recibir el frasco real.

**Pueden quedar «A confirmar» sin impedir generar ni registrar la actividad (2 — generan alerta TEC-030 hasta confirmar marbete):**
7. **Carbunclo `Bio-Carbogen 2` (`IdProducto = 1002`, noviembre):** confirmar carencia en el marbete del frasco al dar de alta stock (biológico vivo Sterne).
8. **Kit inseminación `Pack Dispocel Monouso 0,6 g` (`IdProducto = 1014`, octubre):** confirmar carencia de inyectables hormonales del pack ante eventual descarte a faena.

### 6.3 Verificación de integración contra `origin/main` (worktree aislado)

- **Ensayo en worktree aislado** (`origin/main` en `dd8e366` + `git merge --no-commit --no-ff feat/053-plan-2027-vista-previa`, eliminado al finalizar): **0 conflictos** (`10` archivos: `backend/` y `specs/053-agenda-sanitaria/`, `0` cambios en `frontend/`).
- **Pruebas focalizadas sin ODBC (catálogo, plan sanitario, plantilla, tablero, agenda y permisos):**
  - `pytest tests/ganaderia/test_api_sanidad.py tests/ganaderia/test_plan_sanitario.py tests/ganaderia/test_plantilla.py tests/ganaderia/test_tablero.py tests/ganaderia/test_agenda.py tests/ganaderia/test_api_agenda.py tests/ganaderia/test_tb10_permisos_y_cierre.py -q` → **118 aprobadas, 0 fallos** (`8.64 s`).
- **Pruebas focalizadas LocalDB (catálogo propio, carga idempotente y TB06 plantilla/generación/arrastre):**
  - `RUN_LOCALDB_CARGA2027=1 RUN_LOCALDB_TB06=1 pytest tests/ganaderia/test_carga_plan_2027_localdb.py tests/ganaderia/test_plantilla_localdb.py -v` → **8/8 aprobadas, 0 fallos** (`14.76 s`).

### 6.4 Ensayo en LocalDB de publicación y mes inicial (`LaHerencia053Paso3Ensayo`, eliminada al cerrar)

1. **Resguardo en borrador:** antes de publicar, `plantilla.generar_mes(1, 2027, 3, "sergio")` falló como corresponde (*«No hay una plantilla publicada para ese establecimiento»*).
2. **Publicación v1:** `plantilla.publicar_version(1, "sergio")` pasó a `Estado = 'publicada'`; repetirla resultó idempotente y no generó tareas por sí sola.
3. **Generación de Marzo 2027 (primer mes cronológico con actividad; enero y febrero tienen 0):**
   - **1ª corrida:** creó **1 borrador** (`IdTarea = 1`, `IdJornada = 1`, estado `prevista` / `planificada`): `Brucelosis Cepa 19 · Terneras 3-8 meses (pasada única marzo)` (`Terneras`, sin fecha inventada, proyectado en **«Por ubicar»**).
   - **2ª corrida (repetición inmediata) y 3ª corrida posterior:** `creados = 0`, `omitidos = 1` (**0 duplicados**).
4. **Generación de Abril 2027 (primer mes operativo con fechas tentativas):**
   - **1ª corrida:** creó **8 borradores** (`IdTarea = 2..9`, `IdJornada = 2..9`, todos en `prevista` / `planificada`):
     - `Aftosa 1ª campaña (rodeo general)` (campaña, «Por ubicar», `FUNDEBO / Vacunador privado acreditado`)
     - `Destete + ID electrónica + SIGSA · Terneros` (`Terneros`, `15/04/2027`)
     - `Destete + ID electrónica + SIGSA · Terneras` (`Terneras`, `15/04/2027`)
     - `Tacto diagnóstico · Vacas` (`Vacas`, `20/04/2027`)
     - `Tacto diagnóstico · Vaquillonas servicio` (`Vaquillonas 2 dientes`, `20/04/2027`)
     - `Sangrado mantenimiento estatus libre · Vacas` (`Vacas`, `20/04/2027`)
     - `Cobre inyectable · Vacas` (`Vacas`, `20/04/2027`)
     - `Cobre inyectable · Vaquillonas servicio` (`Vaquillonas preñadas`, `20/04/2027`)
   - **2ª corrida (repetición inmediata):** `creados = 0`, `omitidos = 8` (**0 duplicados**).
   - **Proyección en Tablero (`hoy = 01/04/2027`):** `4` filas en banda anual (`Destete e identificación`, `Sangrado de mantenimiento`, `Suplementación Cobre`, `Tacto`), `7` en «Próximo» y `2` campañas en «Por ubicar» (`Brucelosis Cepa 19`, `Aftosa 1ª campaña`).

### 6.5 Plan de ejecución del Paso 3 en 3 operaciones separadas (pendiente de aprobación explícita de Sergio)

**Mes inicial propuesto:** **Marzo 2027** (1er mes cronológico del calendario 2027 con actividad; crea exactamente **1 borrador** en «Por ubicar», impacto mínimo para validar el circuito real en `WC`). Como paso siguiente (o conjunto si Sergio prefiere ver la banda anual operativa desde el arranque): **Abril 2027** (8 borradores, 7 con fecha tentativa + Aftosa 1ª en «Por ubicar»).

1. **Operación 3A — Integrar el código a `main` y reiniciar el backend (sin tocar `WC`):**
   - *Motivo del orden:* `main` (`dd8e366`) aún no tiene el soporte de catálogo sanitario propio en `sanidad.py`; integrarlo primero garantiza que la aplicación lea correctamente los 16 productos propios y sus rubros. No hay cambios en `frontend/`.
   - *Ejecución:* `git checkout main` → `git merge --no-ff feat/053-plan-2027-vista-previa` → `git push origin main` (si autorizado) → reiniciar el servicio backend en `127.0.0.1:8000`.
   - *Comprobaciones posteriores:* `GET /api/ganaderia/sanidad/productos` devuelve `16` productos con nombres del catálogo propio y rubros; `GET /api/ganaderia/sanidad/plantillas?idEstablecimiento=1` devuelve `IdPlantilla = 1` en `borrador`; `GET /api/ganaderia/sanidad/tablero?ejercicio=2027` responde `200`; `GanTarea activas = 0`.
   - *Reversión:* `git revert -m 1 <hash-merge>` (o `git reset --hard dd8e366` si no se pusheó) y reiniciar el backend. No modifica datos ni tablas en `WC`.

2. **Operación 3B — Publicar la plantilla v1 (`IdPlantilla = 1`) en `WC`:**
   - *Respaldo previo:* tomar respaldo verificado `_backup()` (`BACKUP DATABASE [WC] ... WITH CHECKSUM` + `RESTORE VERIFYONLY`) fuera de Git.
   - *Ejecución:* `POST /api/ganaderia/sanidad/plantillas/1/publicar` (o `plantilla.publicar_version(1, "sergio")`). Cambia únicamente `Estado` de `'borrador'` a `'publicada'`, conservando ajustes manuales y sin generar tareas.
   - *Comprobaciones posteriores:* `GanPlantillaSanitaria (IdPlantilla = 1)` muestra `Version = 1, Estado = 'publicada'`; `GanPlantillaItem = 29`; `GanPlantillaGeneracion = 0`; `GanTarea activas = 0`.
   - *Reversión:* antes de generar tareas (o tras revertir 3C), volver `Estado = 'borrador'` en `dbo.GanPlantillaSanitaria WHERE IdPlantilla = 1` (vuelve a bloquear `generar_mes`), o restaurar el `.bak` verificado tomado antes de 3B.

3. **Operación 3C — Generar tareas reales del mes inicial en `WC` (propuesta: Marzo 2027; opcionalmente Marzo + Abril 2027):**
   - *Respaldo previo:* respaldo verificado `.bak` tomado inmediatamente antes de 3C (o reutilizar el de 3B si corren seguidas sin escrituras intermedias).
   - *Ejecución:* `POST /api/ganaderia/sanidad/plantillas/generar-mes` con `{"idEstablecimiento": 1, "anio": 2027, "mes": 3}` (y `mes: 4` solo si Sergio aprueba también abril). Los borradores nacen en `prevista` / `planificada`, sujetos a validación clínica y aprobación; no descuentan stock ni crean compras/actas.
   - *Comprobaciones posteriores:* verificar conteo `creados` (`1` en marzo; `8` en abril) y `omitidos = 0`; ejecutar una **2ª llamada inmediata** al mismo mes confirmando `creados = 0` y `omitidos = 1` (o `8`) (**0 duplicados**); validar proyección en `GET /api/ganaderia/sanidad/tablero?ejercicio=2027` y en la Agenda.
   - *Reversión:*
     - *Sin ejecuciones, trabajos, aplicaciones ni actas cargadas:* **restaurar el respaldo `.bak` verificado tomado antes de 3C** (limpia atómicamente `GanPlantillaGeneracion` —cuyo índice único `UX_GanPGen_Unico` no tiene columna `Anulado`— junto con `GanJornadaTarea`, `GanJornada`, `GanTareaEvento` y `GanTarea`, permitiendo regenerar el mes más adelante sin bloqueos). Anular puntualmente vía `agenda.anular_tarea` oculta el borrador pero mantiene el registro en `GanPlantillaGeneracion` para evitar recreaciones accidentales.
     - *Si ya hubiera operaciones reales registradas:* no restaurar sin autorización explícita de Sergio; anular solo tareas no ejecutadas con motivo auditado.

---

## 7. Registro de ejecución autorizada del Paso 3 (03/12/2026)

**Autorización explícita de Sergio (03/12/2026):** aprobó los 3 puntos (3A, 3B y 3C con mes inicial Marzo 2027).

- **Operación 3A — Integración a `main` y reinicio de backend:**
  - Merge `--no-ff` de `feat/053-plan-2027-vista-previa` (`52b8b0c`) en `main` → commit **`1efe1ee`** pusheado a `origin/main` (0 conflictos; `launcher/LaHerencia.ps1` y archivos locales sin seguimiento preservados).
  - Backend reiniciado sobre `main` (`127.0.0.1:8000`, `PID 8300`, `/health = 200`). Frontend (`127.0.0.1:3000`) sin cambios requeridos.
  - Comprobación posterior: `sanidad.productos() = 16` (16 con nombre propio, 15 con rubro), plantilla `IdPlantilla = 1` en `borrador`, `GanTarea activas = 0`.
- **Operación 3B — Respaldo verificado y publicación de plantilla v1 en `WC`:**
  - Respaldo verificado (`WITH CHECKSUM` + `RESTORE VERIFYONLY`): `C:\Program Files\Microsoft SQL Server\MSSQL17.SQLEXPRESS\MSSQL\Backup\WC_pre_ganaderia_052_20261203_153451.bak`
  - `plantilla.publicar_version(1, "sergio")` → `IdPlantilla = 1`, `Version = 1`, `Estado = 'publicada'`, `29` ítems conservados, `0` generaciones y `0` tareas creadas al publicar.
- **Operación 3C — Generación del mes inicial Marzo 2027 en `WC` y verificación de idempotencia:**
  - 1ª corrida (`plantilla.generar_mes(1, 2027, 3, "sergio")`): creó **1 borrador** (`IdTarea = 2`, `IdJornada = 1`, estado `prevista`, categoría `Terneras`, `fechaProgramada = None` — **«Por ubicar»**): *Brucelosis Cepa 19 · Terneras 3-8 meses (pasada única marzo)*.
  - 2ª corrida inmediata (repetición): `creados = 0`, `omitidos = 1` (**0 duplicados**).
  - Estado final en `WC`: `GanTarea activas = 1`, `GanJornada activas = 1`, `GanPlantillaGeneracion = 1`; visible en Agenda 2027 y en «Por ubicar» del Tablero 2027.
- **Pendientes siguientes (sin ejecutar aún):** generar **Abril 2027** (8 borradores operativos) y los meses restantes cuando Sergio lo disponga; crear el rubro exacto `Sanidad animal` (TEC-017) en `WC.dbo.Rubros` antes de registrar la primera aplicación con descuento de stock propio; completar los 8 pendientes del plan a medida que salgan las fechas oficiales 2027 de Bolívar y los marbetes/marca de los insumos.

---

## 8. Alta de rubro «Sanidad animal» y generación completa del calendario 2027 en `WC` (03/12/2026)

**Autorización de Sergio (03/12/2026):** autorizó avanzar con los próximos pasos.

- **Respaldo verificado previo (`CHECKSUM` + `RESTORE VERIFYONLY`):**
  - `C:\Program Files\Microsoft SQL Server\MSSQL17.SQLEXPRESS\MSSQL\Backup\WC_pre_ganaderia_052_20261203_153916.bak`
- **Rubro exacto «Sanidad animal» (TEC-017):**
  - Creado en `WC.dbo.Rubros`: `IdRubro = 2047896509`, `Rubro = 'Sanidad animal'`, `Clasificacion = 'Costos'`, `IdClasifCostoCultivo = 5` (misma clasificación que `Vacunas`, `Productos Veterinarios`, `Inseminacion` y `Aranceles Vacunacion`).
  - Verificado mediante `sanidad._rubro_baja_sanitaria() == 2047896509` (fila única exacta).
- **Generación completa de los meses 1..12 de 2027 en `WC`:**
  - **1ª corrida:** `35` borradores nuevos (Abr=8, May=1, Jun=8, Jul=2, Ago=3, Sep=3, Oct=1, Nov=7, Dic=2) + `1` omitido (Marzo 2027 ya existente) → **36 borradores totales** (coincidencia exacta con `vista-previa-plan-2027.md`).
  - **2ª corrida inmediata (meses 1..12):** `0` creados, `36` omitidos (**0 duplicados**).
  - **Estado final en `WC`:** `GanTarea activas = 36` (`36/36` en `prevista`), `GanJornada activas = 36` (`36/36` en `planificada`), `GanPlantillaGeneracion = 36`, `GanNotificacionEnvio activas = 0` (0 envíos push no solicitados).
  - **Tablero 2027 en vivo:** `13` filas en la banda anual con fechas tentativas (abr–dic) y `4` campañas oficiales en **«Por ubicar»** (`Brucelosis Cepa 19`, `Aftosa 1ª`, `Aftosa 2ª`, `Carbunclo anual`).
- **Pendientes que quedan abiertos (dependen de datos externos / compras reales, no se inventan):**
  - **4 campañas oficiales Bolívar 2027 («Por ubicar»):** cargar ventanas oficiales y actas cuando SENASA / MDA PBA / FUNDEBO publiquen el calendario 2027.
  - **4 insumos con puntos «A confirmar»:** `Sales Minerales invernales` (marca, formulación y rubro antes de junio 2027), `Ricobendazol inyectable` (concentración 15 % vs. 10 % y carencia en marbete antes de noviembre 2027), `Carbunclo Bio-Carbogen 2` (carencia en marbete al ingresar frasco) y `Kit Dispocel` (carencia de inyectables hormonales antes de octubre 2027).
