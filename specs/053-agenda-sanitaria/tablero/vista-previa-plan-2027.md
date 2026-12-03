# Vista previa revisable · Plan Sanitario 2027 (TB06 · borrador aislado)

Documento preparado el 03/12/2026 desde `origin/main` (`dd8e366`) sobre la rama `feat/053-plan-2027-vista-previa`. **No publica la plantilla ni importa datos en `WC`.**

> **Criterio de validación (decisión de Sergio, 03/12/2026):** la validación del Plan Sanitario 2027 es **interna** entre Sergio y el agente **Veterinario**, sin intervención de Miguel por el momento. Todas las dosis, marcas y fechas clínicas sin respaldo definitivo permanecen en **«A confirmar»**.

---

## 1. Verificación técnica de la plantilla TB06 en entorno aislado

- **Entorno:** LocalDB privada desechable (`LaHerencia053Plan2027Preview`, eliminada al cerrar; cero escrituras en `WC`).
- **Plantilla simulada:** 15 actividades base para el año calendario 2027 (`01/01/2027`–`31/12/2027`) cargadas con `plantilla.crear_version` y `plantilla.generar_mes` (meses 1 a 12).
- **Resultado comprobado:**
  - Generación mensual idempotente en los 12 meses: **0 duplicados** al repetir `generar_mes` en cada mes.
  - Proyección en `tablero.tablero(2027, "calendario")`: **11 filas fechadas tentativas** en la banda anual + **4 campañas oficiales sin fecha** en **«Por ubicar»** (Aftosa 1ª, Brucelosis Cepa 19, Aftosa 2ª y Carbunclo anual), hasta que se confirme el calendario oficial 2027 de Bolívar.
  - Nota técnica detectada al validar TB06: el subtipo válido para IATF en `veterinaria.TIPOS_TRABAJO` es `IATF`, y `GanPlantillaItem.FechaClinicaEstado` admite hasta 40 caracteres (los comentarios largos van en `Nota`).

---

## 2. Vista previa por mes calendario (Enero–Diciembre 2027)

> **Fuentes contrastadas:** Excel histórico `Plan Sanitario Valorizado 2026.xlsx` (76 filas totales: 53 cargables de productos/insumos + 23 de servicios/aranceles), decisiones registradas de Sergio (01–03/12/2026), Acta FUNDEBO 00094112 (9/4/2026) y referencia técnica vigente de Argentina (SENASA Res. 711/2025, Disp. 27/2026, Res. 936/2025; MDA PBA; INTA cría Bs. As.).

### Enero, Febrero y Marzo 2027
- Sin actividades programadas en la plantilla base (en **marzo** conviene preparar el recuento/recategorización previa a la 1ª campaña oficial).

### Abril 2027 *(mes pico de otoño)*
- **Aftosa 1ª campaña** *(en «Por ubicar» hasta calendario oficial)*
  - **Categorías:** cobertura general (todas las categorías bovinas; 10 filas en Excel 2026).
  - **Fuente:** Res. SENASA 711/2025 + Acta FUNDEBO 00094112 (9/4/2026, 258 bovinos) + Excel 2026.
  - **Confirmado:** cobertura general en 1ª campaña.
  - **Pendiente / A confirmar:** calendario oficial 2027 de Bolívar (no publicado), designación de vacunador (plazo 15/12/2026 si se designa privado), producto/dosis (`Bioaftogen` en Excel 2026).
- **Brucelosis (Cepa 19)** *(en «Por ubicar» hasta fecha oficial)*
  - **Categorías:** **terneras de 3 a 8 meses** (Acta FUNDEBO 9/4/2026: 50 terneras).
  - **Fuente:** Programa SENASA + Res. 936/2025 + Acta FUNDEBO 9/4/2026 vs. Excel 2026.
  - **Discrepancia detectada:** el Excel 2026 ubicaba Brucelosis en noviembre para `Terneras +8 meses`, lo cual contradice el rango obligatorio SENASA (**3 a 8 meses**).
  - **Pendiente / A confirmar:** cohorte elegible 2027 (abril y/o primavera según parición jul–oct), y si se evalúa vacunación voluntaria estratégica RB51/DELTAPGM en adultas (Res. 936/2025).
- **Destete + Identificación electrónica + SIGSA**
  - **Categorías:** terneros y terneras destetados (`Terneros +6m`, `Terneras +8m` en Excel 2026).
  - **Fuente:** decisiones Sergio (01/12/2026) + SENASA identificación electrónica + Excel 2026 (`Neumonia` y `Clostridiales` con ref. Destete).
  - **Confirmado:** ventana de abril, identificación electrónica al destete o antes del 1er movimiento (lo que ocurra antes) y constancia SIGSA.
  - **Pendiente / A confirmar:** fecha exacta por lote, dosis y esquema de refuerzo de clostridiales/respiratorias al destete.
- **Tacto y sangrado de mantenimiento** *(ventana Abril–Mayo)*
  - **Categorías:** `Vacas` y `Vaquillonas +15m (servicio)` (tacto); `Vacas` (sangrado y laboratorio en Excel 2026).
  - **Fuente:** decisiones Sergio (ventana abr–may; servicio 1/10–31/12) + Excel 2026 + SENASA estatus libre.
  - **Confirmado:** ventana operativa abril–mayo; sangrados como tarea independiente vinculable a TB07.
  - **Pendiente / A confirmar:** fecha exacta por lote, aplicación de **Cobre** (`Glypondin` 4 cc/3 cc en Excel 2026) y si **Reproductivas** queda en abril o pasa a pre-servicio (ago–sep).

### Mayo 2027
- Continuación de la ventana de **Tacto** si se divide por lotes (ver Abril).

### Junio 2027 *(invierno / preparto / toros)*
- **Revisación de toros**
  - **Categorías:** `Toros` y `Toritos` (Excel 2026: Revisión toros + Análisis laboratorio).
  - **Fuente:** decisiones Sergio (01/12/2026) + piloto P1 (053) + Excel 2026 + pauta INTA.
  - **Confirmado:** ventana en junio; etiqueta visible «Revisación de toros».
  - **Pendiente / A confirmar:** fecha clínica exacta, protocolo de raspaje prepucial (*Campylobacter* / *Tritrichomonas*) y sangrados oficiales.
- **Preparto · Diarrea neonatal**
  - **Categorías:** `Vacas` y `Vaquillonas +15m (servicio)` gestantes (parición jul–oct).
  - **Fuente:** Excel 2026 (`Rotatec J5`: 1 dosis vacas, 2 dosis vaquillonas; mal rotulado `Pre Servicio` en el Excel) + pauta INTA cría Bs. As. (2 dosis a los 60 y 30 días preparto).
  - **Pendiente / A confirmar:** esquema exacto (1 vs. 2 dosis en vacas y vaquillonas), marca y fechas según inicio de parición en julio.
- **Antiparasitario invernal (recría)**
  - **Categorías:** `Terneras +8m` y `Terneros +6m` (Excel 2026: `Ivermectina 1%`, 4 cc / 3 cc).
  - **Fuente:** Excel 2026.
  - **Pendiente / A confirmar:** droga, dosis y categorías de recría.
- **Sales minerales (invierno)** *(Junio, Julio y Agosto)*
  - **Categorías:** `Vacas` y `Vaquillonas +15m (servicio)`.
  - **Fuente:** Excel 2026 (`60 gr/cab` en junio, julio y agosto).
  - **Pendiente / A confirmar:** dosis diaria/mensual y si se mantiene en los tres meses de invierno.

### Julio 2027
- **Sales minerales** (continuación de invierno; inicio de parición jul–oct).

### Agosto y Septiembre 2027
- **Sales minerales** (cierre en agosto).
- **Reproductivas pre-servicio (IBR, BVD, Leptospirosis, Campylobacteriosis)** *(propuesta técnica a definir)*
  - **Categorías:** `Vacas`, `Vaquillonas +15m (servicio)` y `Toros`.
  - **Fuente:** pauta INTA cría Bs. As. (2 dosis separadas 20–30 días finalizando **30–60 días antes del servicio 1/10**, es decir ago–sep) vs. Excel 2026 (1 dosis `Bioabortogen H` en abril junto al tacto).
  - **Pendiente / A confirmar:** definir si se mueve/refuerza en agosto–septiembre o se conserva en abril.

### Octubre 2027 *(inicio de servicio 1/10–31/12)*
- **Servicio / IATF**
  - **Categorías:** `Vaquillonas +15m (servicio)` (confirmado con repaso por Sergio) y `Vacas` (figuraba en Excel 2026).
  - **Fuente:** decisiones Sergio (servicio 1/10–31/12, IATF vaquillonas 15m + repaso) + Excel 2026 (Honorarios, Kit inseminación, Semen, Vainas).
  - **Pendiente / A confirmar:** si en 2027 se inseminan solo vaquillonas 15m o también vacas; insumos/semen y fecha exacta.

### Noviembre 2027 *(primavera / 2ª campaña)*
- **Aftosa 2ª campaña** *(en «Por ubicar» hasta calendario oficial)*
  - **Categorías:** **solo refuerzo a terneros/terneras vacunados en 1ª campaña** (sin excepción de tránsito).
  - **Fuente:** Res. SENASA 711/2025 + Disp. 27/2026 vs. Excel 2026.
  - **Discrepancia detectada:** el Excel 2026 incluía además `Vaquillonas +15m`, `Novillos` y `Toritos` en noviembre.
  - **Pendiente / A confirmar:** calendario oficial 2027 de Bolívar (no publicado) y confirmación de recorte a normativa vigente.
- **Carbunclo anual** *(en «Por ubicar» hasta fecha definida)*
  - **Categorías:** **todos los bovinos mayores de 8 meses** (vacas, toros, vaquillonas, novillos y recría > 8m).
  - **Fuente:** MDA Provincia de Buenos Aires (vacunación anual obligatoria con acta digital) vs. Excel 2026 (solo `Vacas` y `Toros`).
  - **Discrepancia detectada:** el Excel 2026 omitía vaquillonas y recría > 8 meses.
  - **Pendiente / A confirmar:** cobertura completa > 8 meses, producto (`Biocarbogen` en Excel 2026) y fecha.
- **Castración** *(ventana fin de octubre / inicio de noviembre)*
  - **Categorías:** machos al pie (`Terneros -6m` en Excel 2026: `Dectomax` 3 cc + `Pomada antiparasitaria Cacique` 10 gr).
  - **Fuente:** decisiones Sergio (01/12/2026) + Excel 2026.
  - **Confirmado:** ventana operativa fin de octubre / inicio de noviembre.
  - **Pendiente / A confirmar:** fecha exacta por lote y productos asociados.
- **Clostridiales y respiratorias (terneros al pie)**
  - **Categorías:** `Terneros -6m` y `Terneras -8m`.
  - **Fuente:** Excel 2026 (`Bioclostrigen J5` 2 dosis + `Biopoligen Air` 2 dosis) + pauta INTA (2 dosis separadas 20–30 días a partir de los 2 meses).
  - **Pendiente / A confirmar:** fechas de 1ª dosis y refuerzo, marcas y dosis.
- **Antiparasitario de primavera (recría)**
  - **Categorías:** `Terneras +8m` y `Terneros +6m` (Excel 2026: `Paraxane / Ricobendazol` 5 cc / 4 cc).
  - **Fuente:** Excel 2026.
  - **Pendiente / A confirmar:** droga, dosis y categorías.

### Diciembre 2027
- Cierre del servicio natural (31/12/2027); sin nuevas vacunaciones previstas en la plantilla base.

---

## 3. Contraste por categoría y equivalencias pendientes (Excel 2026 vs. `WC`)

### Categorías (`GanCategoria` en `WC`)
- **Ya coincidentes por nombre (17 de 53 filas cargables):** `Vacas` (11), `Novillos` (2), `Toros` (2), `Toritos` (2).
- **Sin equivalencia directa (36 de 53 filas cargables — requieren decisión):**
  1. `Terneros +6 meses` (6 filas) y `Terneros -6 meses` (6 filas) → en `WC` existe solo `Terneros`.
  2. `Terneras +8 meses` (7 filas) y `Terneras -8 meses` (4 filas) → en `WC` existe solo `Terneras` y `Terneras 15 meses`.
  3. `Vaquillonas +15 meses (servicio)` (11 filas) y `Vaquillonas +15 meses (venta)` (2 filas) → en `WC` existen `Vaquillonas 1-2`, `Vaquillonas 2 dientes`, `Vaquillonas preñadas`.
  - **Alerta técnica:** unificar ambos tramos de edad de Terneros o Terneras bajo una sola categoría sin regla provocaría colisión de 4 pares de filas de Aftosa (abril y noviembre).

### Productos e insumos (16 nombres comerciales del Excel 2026)
- `GanProductoSanitario` en `WC` está vacío hoy: los 16 conceptos del Excel (`Bioaftogen`, `Biocarbogen`, `Brucelosis`, `Rotatec J5`, `Biopoligen Air`, `Bioclostrigen J5`, `Bioabortogen H`, `Glypondin`, `Sales Minerales`, `Ivermectina 1%`, `Paraxane`, `Dectomax`, `Cacique`, `Kit inseminacion`, `Semen`, `Vainas`) quedan **pendientes de alta/equivalencia** y confirmación de unidades antes de cualquier importación real.

---

## 4. Decisiones aprobadas por Sergio (03/12/2026)

1. **Aftosa 2ª campaña (noviembre) — Aprobada:** se recorta a **solo refuerzo de terneros/terneras vacunados en 1ª campaña** (Res. SENASA 711/2025 y Disp. 27/2026), retirando vaquillonas +15m, novillos y toritos del Excel 2026.
2. **Brucelosis Cepa 19 — Aprobada:** se aplica a **terneras de 3 a 8 meses** (corrigiendo el `+8 meses` del Excel 2026) junto a 1ª campaña / cohorte elegible; se descarta por ahora vacunación voluntaria RB51/DELTAPGM en adultas.
3. **Carbunclo anual — Aprobada:** cobertura completa a **todos los bovinos mayores de 8 meses** (exigencia MDA PBA) en lugar de solo vacas y toros.
4. **Reproductivas — Aprobada:** **pasan a agosto–septiembre** (30–60 días pre-servicio 1/10, según pauta INTA cría Bs. As.).
5. **IATF de octubre — Aprobada (configurable año a año):** la plantilla mantiene IATF en octubre y el alcance (solo vaquillonas de 15 meses o también vacas) **se define año a año** al confirmar la campaña.
6. **Equivalencia de categorías — Aprobada:** las 6 categorías del Excel sin coincidencia literal **se mapean a categorías existentes en `GanCategoria` (`WC`) validadas por el agente Veterinario**, consolidando claves repetidas (p. ej. Aftosa en abril/noviembre por sexo) para que cada clave `(categoría, mes, producto)` sea única:
   - `Terneros +6 meses` y `Terneros -6 meses` → `Terneros` (`IdCategoria = 2`, diferenciando actividad por etapa/mes: destete/recría vs. al pie/castración).
   - `Terneras +8 meses` y `Terneras -8 meses` → `Terneras` (`IdCategoria = 1`, con la misma diferenciación por etapa/mes; y `Terneras 15 meses`, `IdCategoria = 3`, si aplica a recría mayor).
   - `Vaquillonas +15 meses (servicio)` → `Vaquillonas 1-2` (`IdCategoria = 5`, o `Terneras 15 meses` según criterio clínico del agente Veterinario).
   - `Vaquillonas +15 meses (venta)` → `Vaquillonas 1-2` / `Vaquillonas 2 dientes` (`IdCategoria = 5` / `6`, con nota de destino venta; sin duplicar Aftosa).
7. **Validación clínica y catálogo — Aprobada:** el próximo tramo cierra con el agente **Veterinario** (sin intervención de Miguel) las dosis/esquemas clínicos (preparto, clostridiales, respiratorias, antiparasitarios, cobre, sales) y la propuesta de alta del catálogo sanitario (`GanProductoSanitario`).
8. **Vacunador 2027 — Resuelto como opción seleccionable (sin pendiente):** la tarea de campaña mantiene **ambas opciones disponibles** (**Ente local FUNDEBO** / **Vacunador privado acreditado**) para seleccionarlo directamente cuando se tome la decisión. No queda como pendiente abierto.

---

## 5. Único pendiente externo real

- **Calendario oficial 2027 de Bolívar (Aftosa 1ª y 2ª):** se completará en «Por ubicar» apenas SENASA/FUNDEBO publiquen las ventanas oficiales 2027.
- **Próximo tramo interno:** cierre técnico con el agente **Veterinario** de dosis, esquemas clínicos, equivalencias finales de categorías y catálogo `GanProductoSanitario` (en aislamiento, antes de publicar la plantilla en `WC`).
