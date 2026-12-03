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
