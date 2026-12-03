# Revisión operativa · Plan Sanitario 2027 (03/12/2026)

**Base:** `origin/main` en `319d8e0` · **Rama:** `feat/053-revision-operativa-plan-2027`
**Restricciones cumplidas:** solo lectura puntual en `WC` (0 escrituras), pruebas de escritura únicamente en LocalDB desechable con datos sintéticos, 0 avisos push reales, sin merge ni despliegue.

---

## 1. Recorrido Tablero → Agenda 2027 (escritorio 1280×800 y móvil 390×900)

Verificado en Chrome (Playwright, 100 % solo lectura sobre los 36 borradores reales de `WC`, en roles `Administrador`, `Campo` y `Veterinario`):

- **Tablero (`/ganaderia/sanidad/tablero`):** sin desborde horizontal en 1280 px ni en 390 px.
  - **13 filas** en la banda anual (abr–dic) y **4 campañas oficiales visibles en «Por ubicar»** (*Brucelosis Cepa 19*, *Aftosa 1ª campaña*, *Aftosa 2ª campaña*, *Carbunclo anual*).
  - Navegación directa desde *Marzo* (*Brucelosis Cepa 19*, `?tarea=2`) y *Abril* (*Cobre inyectable · Vacas*, `?tarea=9`) hasta el detalle de Agenda.
- **Agenda (`/ganaderia/sanidad/agenda`):** sin desborde horizontal en 1280 px ni en 390 px.
  - **Permisos comprobados en estado `prevista`:** `Administrador` ve *Validar / Reprogramar / Editar / Anular*; `Veterinario` ve *Validar / Reprogramar / Editar*; `Campo` ve *Reprogramar / Editar*.
- **Hallazgo UX reproducido y corregido:** en `319d8e0`, ni el panel lateral del Tablero ni el detalle de Agenda mostraban el campo `nota` (donde viven dosis clínica, elegibilidad, vacunador y marcas «A confirmar» / «Por ubicar») ni un resumen claro de los pasos previos a ejecutar. Se agregó un bloque visible de **detalle clínico y notas** (limpiando menciones internas de `Id=...` sin tocar `WC`) y un bloque **Antes de ejecutar** en ambas pantallas.

---

## 2. Visibilidad de los datos «A confirmar» (4 insumos pendientes)

| Insumo | Dónde aparece «A confirmar» tras la corrección | Qué falta confirmar | Cuándo se necesita |
|---|---|---|---|
| **Sales Minerales invernales** | Tablero y Agenda (borradores jun–ago), Sanidad → Avisos y Sanidad → Productos | Marca, formulación magnesiada, carencia y rubro de Compras | Antes de **junio 2027** (compra y suplementación invernal) |
| **Ricobendazol inyectable (por peso)** | Tablero y Agenda (borradores nov), Sanidad → Avisos y Sanidad → Productos | Concentración del frasco (15 % vs. 10 %) y carencia en marbete | Antes de **noviembre 2027** (dosificación recría primavera) |
| **Carbunclo (Bio-Carbogen 2)** | Tablero y Agenda («Por ubicar» nov), Sanidad → Avisos y Sanidad → Productos | Carencia en el marbete del frasco (biológico vivo Sterne) | Al dar de alta el frasco / antes de **noviembre 2027** |
| **Kit inseminación (Pack Dispocel)** | Tablero y Agenda (borrador oct), Sanidad → Avisos y Sanidad → Productos | Carencia de inyectables hormonales del pack ante eventual descarte a faena | Antes de **octubre 2027** (IATF) |

No se completaron marcas, concentraciones, carencias ni fechas oficiales sin fuente verificable.

---

## 3. Ensayo completo en LocalDB desechable (`LaHerencia053RevOp2027`)

Borrador probado de punta a punta: **Cobre inyectable · Vacas** (20/04/2027, `Cobrexilin Plus`, `IdProducto = 1008` del catálogo sanitario propio).

- **Permisos verificados vía API (`TestClient`):**
  - `Lectura`: `403` en validación y ejecución.
  - `Campo`: `403` en validación y aprobación; `201` en alta de frasco y ejecución.
  - `Veterinario`: `200` en validación (`prevista → validada`); `403` en aprobación y ejecución.
  - `Administrador`: `200` en aprobación (`validada → aprobada`).
- **Ejecución, stock FIFO, rubro «Sanidad animal» y reintento:**
  - Con stock inicial sintético de `500 ml` y frasco de `500 ml`, la ejecución de `40` vacas (`200 ml`) creó **1** aplicación (`Cobre inyectable (Cobrexilin Plus)`), **1** baja en `Stock_Bajas` (`Motivo = 'Aplicación sanitaria'`, `IdRubro = 2047896509` *Sanidad animal*, `IdCentro = 2` *Ganadería*, `Cantidad = 200 ml`), dejó `300 ml` disponibles en frasco y kárdex, y conservó el rechazo (`ValueError`) en bajas agrícolas ordinarias (`sanitario=False`) sobre `IdProducto = 1008`.
  - **Reintento con la misma `ClaveIdempotencia`:** devolvió `reprocesado = True` con el mismo `idEjecucion` e `idAplicacion`, **0 duplicados** en ejecución, aplicación y baja de stock.

---

## 4. Defectos reproducibles encontrados y corregidos en la rama

1. **Bloqueante P0 · Baja de stock de los 16 productos del catálogo sanitario propio (`backend/src/features/remitos/stock_repo.py` y `stock_datos.py`):**
   - *Antes (`319d8e0`):* al ejecutar una aplicación con cualquier producto del catálogo propio (`1001..1016`, disjunto de `vw_ProductosBase`), `stock_repo._validar_baja` devolvía **HTTP 422 (`el producto 1008 no existe`)**; además `factor_a_base` fallaba si `Producto_Unidad.UnidadBase` estaba en minúscula (`ml` vs `ML`), y `kardex`/`existencias` no resolvían el nombre del producto.
   - *Corrección:* `_validar_baja(..., sanitario=True)` admite productos activos de `GanProductoSanitarioCatalogo` sin relajar bajas agrícolas (`sanitario=False`); `_productos_por_id` resuelve nombres del catálogo propio; `factor_a_base` normaliza la unidad base a mayúsculas.
2. **Nombres de producto en frascos, aplicaciones y plan (`backend/src/features/ganaderia/sanidad.py`):**
   - *Antes:* `frascos()`, `aplicaciones()`, `plan()` y `_productos_sanitarios_por_nombre()` consultaban solo `vw_ProductosBase` y devolvían `producto = None` (*«Producto sin nombre»*) para los 16 productos del Plan 2027; `productos()` no devolvía `notaClinica`.
   - *Corrección:* usan `COALESCE(c.Nombre, b.Producto)` cuando existe `GanProductoSanitarioCatalogo` (retrocompatible) y `productos()` expone `notaClinica` y `fuenteVerificable`.
3. **Visibilidad de notas clínicas, «A confirmar» y pasos previos en Tablero y Agenda (`tablero/page.tsx`, `agenda/page.tsx`):**
   - *Antes:* ni el `SideDrawer` del Tablero ni el detalle de Agenda mostraban `nota` ni los pasos requeridos antes de ejecutar.
   - *Corrección:* ambos muestran el bloque de detalle clínico (resaltando «A confirmar» / «Por ubicar» y limpiando referencias internas `Id=...`) y el bloque «Antes de ejecutar».
4. **Visibilidad de «A confirmar» en Productos y desborde móvil 390 px (`sanidad/page.tsx`, `ganaderiaApi.ts`, `Tabs.tsx`):**
   - *Antes:* la pestaña *Productos* ocultaba `notaClinica`, `estadoDefinicion` y los rubros de Compras, y la barra de pestañas desbordaba horizontalmente a `390 px`.
   - *Corrección:* *Productos* muestra el distintivo «A confirmar», rubro de Compras y nota clínica bajo cada insumo; `Tabs.tsx` incorpora desplazamiento horizontal interno (`overflow-x-auto`) eliminando el desborde a `390 px`.

---

## 5. Verificaciones ejecutadas (todas en aislamiento)

- **LocalDB desechable (`RUN_LOCALDB_REVOP2027=1 RUN_LOCALDB_CARGA2027=1 RUN_LOCALDB_TB05=1`):** `test_plan_2027_ejecucion_localdb.py` + `test_carga_plan_2027_localdb.py` + `test_jornadas_localdb.py` → **10/10 aprobadas** (`14.93 s`).
- **Suite aislada backend (Ganadería + permisos + Stock FIFO, sin ODBC):** **135/135 aprobadas** (`6.08 s`).
- **Frontend:** `npx tsc --noEmit` (salida `0`) y `npm run build` (salida `0`, `68/68` páginas).
- **Chrome (Playwright, 1280×800 y 390×900, 3 roles, servidor temporal aislado):** `0` desbordes horizontales en Tablero, Agenda y Sanidad→Productos; 4 campañas visibles en «Por ubicar»; notas clínicas, «Antes de ejecutar» y los 4 insumos «A confirmar» visibles sin términos internos `Id=`.

---

## 6. Qué puede empezar a usar Sergio y qué requiere su intervención

**Ya usable hoy (en `main` actual `319d8e0`):**
- Consultar el **Tablero 2027** (banda anual de 13 actividades + 4 campañas en «Por ubicar») y la **Agenda 2027** desde PC o celular (Tailscale).
- Revisar, editar fechas/cabezas, reprogramar con motivo, validar (Veterinario/Admin) y aprobar (Sergio) cualquiera de los 36 borradores.
- Consultar los 16 productos y los 4 avisos de productos sin carencia en `/ganaderia/sanidad`.

**Requiere intervención de Sergio:**
1. **Aprobar el merge y despliegue de `feat/053-revision-operativa-plan-2027`** antes de registrar la primera aplicación sanitaria con stock sobre alguno de los 16 productos propios (corrige el bloqueo 422 de stock y mejora la visibilidad de «A confirmar» y móvil).
2. **Cuando se publiquen fechas oficiales 2027 de Bolívar:** cargar las ventanas oficiales de *Brucelosis*, *Aftosa 1ª*, *Aftosa 2ª* y *Carbunclo*, y confirmar vacunador (*FUNDEBO* o privado acreditado).
3. **Al definir o recibir los 4 insumos pendientes:** completar marca/rubro de *Sales Minerales* (antes de junio), concentración/carencia en marbete de *Ricobendazol* (antes de noviembre) y carencia en marbete de *Bio-Carbogen 2* y *Kit Dispocel*.
4. **Antes de la primera aplicación con descuento de stock de un insumo propio:** asegurarse de haber cargado el remito/ingreso de stock y el frasco del producto correspondiente.

---

## 7. Integración y despliegue ejecutados (03/12/2026)

- **Merge en `main`:** `feat/053-revision-operativa-plan-2027` (`4e8ad52`) integrada en `main` en **`34929cb`** y pusheada a `origin/main`.
- **Frontend compilado en `main`:** `npm run build` (`68/68` páginas, salida `0`).
- **Servicios residentes reiniciados y verificados (`200 OK`):** backend (`127.0.0.1:8000`, `PID 32148`), frontend (`127.0.0.1:3000`, `PID 19200`) y Tailscale HTTPS (`https://laptop-6mfrgtc3.taila57542.ts.net/ganaderia/sanidad/tablero`).
- **Estado:** despliegue completo sin tareas técnicas pendientes.
