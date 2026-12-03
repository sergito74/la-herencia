# Vista previa final · Plan Sanitario 2027 (TB06 · borrador aislado)

Documento actualizado el 03/12/2026 sobre la rama `feat/053-plan-2027-vista-previa` (base `34dad33`), con **revisión interna del agente Veterinario (`06-livestock-health-specialist`)**, sin contactar a Miguel. **No da de alta productos en `WC`, no publica la plantilla ni genera tareas reales.**

- **Catálogo sanitario propuesto (`GanProductoSanitario`):** ver [catalogo-sanitario-propuesto-2027.md](catalogo-sanitario-propuesto-2027.md).
- **Verificación aislada reproducible:** `backend/tests/ganaderia/test_plan_2027_preview_localdb.py`.

---

## 1. Base aplicada: 8 decisiones aprobadas por Sergio (03/12/2026)

1. **Aftosa 2ª campaña (noviembre):** recortada a terneros/terneras (Res. SENASA 711/2025 + Disp. 21/2026 y 27/2026), retirando vaquillonas +15m, novillos y toritos del Excel 2026. *(Ver alerta biológica-SIGSA del Veterinario en §2.2.)*
2. **Brucelosis Cepa 19:** terneras de **3 a 8 meses**, única dosis de por vida (corrige el error `+8 meses` del Excel 2026); sin RB51/DELTAPGM en adultas por ahora.
3. **Carbunclo anual:** cobertura obligatoria a **todos los bovinos mayores de 8 meses** (MDA PBA).
4. **Reproductivas:** trasladadas a **agosto–septiembre** (30–60 días pre-servicio 1/10, pauta INTA cría Bs. As.).
5. **IATF de octubre:** configurable año a año (vaquillonas de servicio y/o vacas).
6. **6 categorías del Excel sin coincidencia literal:** mapeadas a categorías existentes en `dbo.GanCategoria` (`WC`) y validadas por el agente Veterinario conservando reglas de elegibilidad.
7. **Dosis, esquemas y catálogo `GanProductoSanitario`:** revisados con el agente Veterinario contra prospectos oficiales y compras reales 2024–2026; queda **«A confirmar»** donde falte identificar producto, haya conflicto de fuentes o haga falta decisión clínica.
8. **Vacunador 2027:** ambas opciones seleccionables en cada campaña oficial (**FUNDEBO** / **Vacunador privado acreditado**, Res. SENASA 201/2026 + Disp. 27/2026). No queda como pendiente abierto.

### Decisiones adicionales aprobadas por Sergio tras la revisión del Veterinario (03/12/2026)

9. **Aftosa 2ª campaña (noviembre) y recategorización SIGSA — Aprobada:** recategorizar destetados (12–15m) a `Novillitos` (`Id=4`) y `Terneras 15 meses` (`Id=3`) antes de noviembre (salen de 2ª campaña) y dejar los terneros/as al pie (1–4m) sujetos al criterio SIGSA / vacunador.
10. **Categorías de vaquillonas — Aprobada:** usar `Vaquillonas 2 dientes` (`Id=6`) para servicio/tacto y pasarlas a `Vaquillonas preñadas` (`Id=7`) post-tacto; dejar `Vaquillonas 1-2` (`Id=5`) exclusivamente para venta.
11. **Los 4 ajustes de calendario clínico — Aprobados:**
    - **Brucelosis Cepa 19:** pasada única en **marzo** (toda la camada jul–oct tiene 5–8 meses).
    - **Diarrea neonatal:** vaquillonas preñadas en **mayo (1ª)** y **junio (2ª)**; vacas preñadas refuerzo en **junio**.
    - **Clostridiales + Respiratorias al pie:** separadas formalmente en **noviembre (1ª)** y **diciembre (2ª)**.
    - **Reproductivas pre-servicio (ago–sep):** **2 dosis** en vaquillonas de 1er servicio (ago + sep), 1 dosis refuerzo en vacas (sep) y **sumar Toros (`Id=14`)**.
12. **Estándar de marcas y dosis — Aprobado:** adoptar las compras reales recientes como estándar (`Cobrexilin Plus`, `Ivermectina 1%` por peso + HPG descartando `L.A. 3,15%`, `Ricobendazol` por peso, `Biopoligen HS`, `Bioclostrigen J5`, `Bioabortogen H`, `Rotatec J5`, `Bio-Carbogen 2`, `Cacique Pasta`); mantener **«A confirmar»** únicamente `Sales Minerales` (`60 g/día = 1,8 kg/mes`, marca/formulación) y la carencia de inyectables del pack `Dispocel`.
13. **Vínculo técnico del catálogo sanitario con Compras — Aprobado:** habilitar **catálogo sanitario propio** (nombre, unidad, dosis, carencia) vinculado a los rubros de Compras (*Vacunas*, *Productos veterinarios*, *Inseminación*) sin mezclar con el catálogo agrícola (`vw_ProductosBase`).

---

## 2. Cierre de las 6 equivalencias de categorías contra `dbo.GanCategoria` (`WC`)

> **Contexto biológico del rodeo:** servicio `1/10–31/12`, parición `jul–oct`, destete `abril`. La **cohorte N−1** (nacida jul–oct del año anterior) tiene 6–9 meses en abril (~190–200 kg), 8–11 meses en junio y **12–15 meses en noviembre (~280–300 kg)**. La **cohorte N** (nacida jul–oct del año en curso, «al pie») tiene **1–4 meses en noviembre (~70–130 kg)** y no existía en abril.

### 2.1 Mapeo con `IdCategoria` y criterio clínico/zootécnico

| Categoría en Excel 2026 | Filas | `IdCategoria` en `WC` | Nombre en `GanCategoria` | Criterio del mapeo y condiciones de elegibilidad que se conservan |
|---|---:|---:|---|---|
| **Terneros +6 meses** | 6 | **Abr–Jun:** `2`<br>**Nov:** `4` | `Terneros` (200 kg)<br>`Novillitos` (300 kg) | En abril (destete, 6–9m) y junio (8–11m) son `Terneros` (`Id=2`). En noviembre ya tienen **12–15m**: pasan a `Novillitos` (`Id=4`, `IdCategoriaSiguiente` de `Id=2`) para dosificación por peso (Ricobendazol) y **recategorización obligatoria previa en SIGSA** (Res. 711/2025), quedando excluidos de Aftosa 2ª campaña. |
| **Terneros -6 meses** | 6 | `2` | `Terneros` (200 kg) | Cohorte al pie (1–4m en nov). En abril no existen terneros <6m en servicio estacional estricto (1ª campaña cubre 100% del stock). En noviembre llevan Neumonía 2d, Clostridiales 2d y Castración (`Dectomax` + `Cacique`). |
| **Terneras +8 meses** | 7 | **Abr–Jun:** `1`<br>**Nov:** `3` | `Terneras` (190 kg)<br>`Terneras 15 meses` (280 kg) | En abril (destete, 6–9m) y junio (8–11m) son `Terneras` (`Id=1`). En noviembre tienen **12–15m**: pasan a `Terneras 15 meses` (`Id=3`, `IdCategoriaSiguiente` de `Id=1`), quedan excluidas de Aftosa 2ª campaña tras recategorizar en SIGSA y **excluidas de Brucelosis Cepa 19** (prohibida >8m por interferencia serológica). |
| **Terneras -8 meses** | 4 | `1` | `Terneras` (190 kg) | Cohorte al pie (1–4m en nov). Recibe **Brucelosis Cepa 19** con condición **3 a 8 meses, única dosis de por vida**, además de Neumonía 2d y Clostridiales 2d en nov–dic. |
| **Vaquillonas +15 meses (servicio)** | 11 | **Pre-servicio (ago–oct) y Tacto (abr):** `6`<br>**Preparto/invierno (may–ago):** `7` | `Vaquillonas 2 dientes` (`EsRepr=1`)<br>`Vaquillonas preñadas` (`EsRepr=1`) | El Excel mezclaba dos estados fisiológicos: vaquillonas en servicio (`Id=6`; *a confirmar si entoran a 15m en `Id=3` o `Id=5`*) y vaquillonas ya preñadas del ciclo anterior (`Id=7`: Diarrea neonatal, Sales invernales). Retira Aftosa nov; suma **Carbunclo anual (>8m)**. |
| **Vaquillonas +15 meses (venta)** | 2 | `5` | `Vaquillonas 1-2` (`EsRepr=0`) | Destino venta/invernada (`EsRepr=0`). Retira Aftosa nov. Conserva únicamente **Aftosa 1ª campaña (abr)** y **Carbunclo anual (>8m)** si permanecen en el campo. **Sin** Tacto, Reproductivas, IATF, Diarrea neonatal ni Sales de vientres. |

*(Las 4 categorías restantes ya coincidían por nombre en `WC`: `Vacas` `Id=11` / `Vacas preñadas` `Id=12`, `Novillos` `Id=8`, `Toritos` `Id=9`, `Toros` `Id=14`.)*

### 2.2 Conflictos de clave `(IdCategoria, mes, producto)` y cómo representarlos antes de consolidar

| Clave en conflicto | Filas origen | ¿Consolidar? | Conflicto de elegibilidad y representación propuesta |
|---|---|---|---|
| `(Id=2 Terneros, Abr, Aftosa)` | `Terneros +6m` + `Terneros -6m` | **Sí** | 1ª campaña cubre 100% de la categoría sin distinción de edad ni antecedentes. |
| `(Id=1 Terneras, Abr, Aftosa)` | `Terneras +8m` + `Terneras -8m` | **Sí** | Mismo criterio que el anterior. |
| `(Id=2 Terneros, Nov, Aftosa)` | `Terneros +6m` (12–15m, vacunados 1ª) vs `Terneros -6m` (1–4m al pie, sin 1ª) | **NO consolidar** | **Distinta edad, antecedente y estatus SIGSA.** Se resuelve recategorizando los de 12–15m a `Novillitos` (`Id=4`, excluidos de 2ª campaña) y dejando `Id=2` solo para al pie con regla explícita. |
| `(Id=1 Terneras, Nov, Aftosa)` | `Terneras +8m` (12–15m, vacunadas 1ª) vs `Terneras -8m` (1–4m al pie, sin 1ª) | **NO consolidar** | Mismo conflicto: recategorizar >12m a `Terneras 15 meses` (`Id=3`, excluidas de 2ª campaña) y dejar `Id=1` solo para al pie. |
| `(Id=5 Vaq 1-2, Abr, Aftosa)` *(solo si servicio y venta compartieran `Id=5`)* | `Vaq servicio` vs `Vaq venta` | **Sí** solo para Aftosa / **NO** para reproductivos | Si servicio usa `Id=6`/`Id=7` y venta usa `Id=5`, **no existe colisión**. Si en algún año compartieran `Id=5`, exigir discriminador de destino para no mezclar eventos reproductivos. |

> **Alerta biológica-normativa del Veterinario (Aftosa 2ª campaña · noviembre):** Con parición jul–oct, los destetados de abril ya tienen 12–15m en noviembre y al recategorizarse en SIGSA (`Novillitos` / `Terneras 15m`, Res. 711/2025) salen de la 2ª campaña; en cambio, los terneros al pie nacidos jul–oct (1–4m) figuran como `Terneros/Terneras` en SIGSA y no recibieron 1ª campaña. No conviene un filtro rígido «solo vacunados en 1ª» que excluya terneros al pie exigidos por SIGSA/Disp. 21/2026: **dejar «A confirmar» el corte operativo con el vacunador/SIGSA**.

**Representación en plantilla TB06 y modelo futuro del plan:**
- En la plantilla TB06 actual (`GanPlantillaItem`), cada clave `ClaveActividad` discrimina categoría + etapa y guarda la regla explícita en `Nota` (`Elegibilidad: edad, sexo, destino, antecedentes`), verificada intacta al generar borradores.
- Para una futura importación en `GanPlanSanitario` (clave actual `Ejercicio, IdCategoria, Mes, IdProducto`), se recomienda sumar antes discriminadores opcionales (`EdadMinMeses`, `EdadMaxMeses`, `DestinoFiltro`, `AntecedenteRequerido`) para impedir consolidaciones silenciosas entre cohortes con distinta elegibilidad.

---

## 3. Estado del calendario oficial 2027 de Bolívar

- **Verificación web (03/12/2026):** SENASA publicó el marco normativo para 2027 (**Res. 201/2026** y **Disp. 27/2026** — libre elección entre Ente local FUNDEBO o Veterinario Privado Acreditado vía SIGTrámites, plazo 15/10–15/12/2026; **Res. 711/2025** — 2ª campaña exclusiva menores), pero **aún no se publicaron fechas oficiales 2027 de apertura y cierre para el Partido de Bolívar (PBA)**.
- **Regla aplicada:** las 4 campañas oficiales (**Aftosa 1ª**, **Brucelosis Cepa 19**, **Aftosa 2ª** y **Carbunclo anual**) permanecen sin fecha fija (`fechaProgramada = None`) en **«Por ubicar»** hasta publicación oficial.

---

## 4. Vista previa final por mes y categoría (Enero–Diciembre 2027)

*29 ítems de plantilla base → **36 borradores mensuales** en v1 (IATF solo vaquillonas) o **37 borradores** en v2 (IATF vaquillonas + vacas).*

### Enero y Febrero 2027
- Sin aplicaciones programadas en la plantilla base.

### Marzo 2027 *(1 borrador — Decisión #11)*
- **Brucelosis Cepa 19 (pasada única)** — *`Terneras` (`Id=1`, 5–8 meses en marzo, única de por vida)* · **«Por ubicar»** hasta confirmar fecha operativa · `2 ml SC (1 dosis)` · Vacunador: **FUNDEBO / Vacunador privado acreditado**.
- *Manejo previo a 1ª campaña:* recuento/recategorización previa a abril y evaluar adelanto del refuerzo pre-destete (15–21 días antes del destete).

### Abril 2027 *(8 borradores)*
- **Aftosa 1ª campaña** — *Todo el rodeo (`Id=1..14`)* · **«Por ubicar»** · `2 ml IM profunda (1 dosis · Bioaftogen / oficial)` · Vacunador: **FUNDEBO / Vacunador privado acreditado**.
- **Destete + ID electrónica + SIGSA** — *`Terneros` (`Id=2`)* y *`Terneras` (`Id=1`)* (cohorte 6–9m, antes del 1er movimiento) · Refuerzo `1d Biopoligen HS + 1d Bioclostrigen J5`.
- **Tacto diagnóstico** — *`Vacas` (`Id=11`)* y *`Vaquillonas 2 dientes` (`Id=6`, destino servicio; excluye `Vaq 1-2` venta `Id=5`)* · Ventana abr–may; preñadas pasan a `Id=12` / `Id=7`.
- **Sangrado de mantenimiento** — *`Vacas` (`Id=11`)* · Muestreo trazable TB07 (estatus libre).
- **Cobre inyectable** — *`Vacas` (`Id=11`, 5 ml)* y *`Vaquillonas preñadas` (`Id=7`, 4 ml; excluye venta)* · Estándar aprobado: `Cobrexilin Plus` (carencia 0 días).

### Mayo 2027 *(1 borrador)*
- **Preparto · Diarrea neonatal (1ª dosis, 60d preparto)** — *`Vaquillonas preñadas` (`Id=7`, primíparas; excluye venta)* · `3 ml SC/IM` (`Rotatec J5`, **marca y adelanto a mayo a confirmar** para cubrir parición desde julio).

### Junio 2027 *(8 borradores)*
- **Preparto · Diarrea neonatal (2ª dosis / refuerzo, 30d preparto)** — *`Vaquillonas preñadas` (`Id=7`, 2ª dosis)* y *`Vacas preñadas` (`Id=12`, refuerzo)* · `3 ml SC/IM` (**1 vs 2 dosis en vacas y marca a confirmar**).
- **Revisación de toros** — *`Toros` (`Id=14`)* y *`Toritos` (`Id=9`)* · Clínica + raspaje prepucial (*Campylobacter* / *Tritrichomonas*) + sangrado oficial.
- **Antiparasitario invernal (recría 8–11m)** — *`Terneros` (`Id=2`)* y *`Terneras` (`Id=1`)* · **A confirmar** (`1 ml/50 kg SC` por peso real, `Bagomectina 1%` carencia 35d + HPG previo; descartar `L.A. 3,15%` 122d).
- **Sales minerales invernales (mes 1 de 3)** — *`Vacas preñadas` (`Id=12`)* y *`Vaquillonas preñadas` (`Id=7`)* · **A confirmar** (sin marca ni compras 2023–2026; aclarar `60 g/cab/día = 1,8 kg/mes`, magnesiada).

### Julio 2027 *(2 borradores)*
- **Sales minerales invernales (mes 2 de 3)** — *`Vacas preñadas` (`Id=12`)* y *`Vaquillonas preñadas` (`Id=7`)* · Inicio de parición jul–oct.

### Agosto 2027 *(3 borradores)*
- **Sales minerales invernales (mes 3 de 3)** — *`Vacas preñadas` (`Id=12`)* y *`Vaquillonas preñadas` (`Id=7`)*.
- **Reproductivas pre-servicio (1ª dosis primovacunación)** — *`Vaquillonas 2 dientes` (`Id=6`, 30–60d pre-servicio 1/10; excluye venta `Id=5`)* · `5 ml SC` (`Bioabortogen H`, **confirmar 2 dosis**).

### Septiembre 2027 *(3 borradores)*
- **Reproductivas pre-servicio (2ª dosis / refuerzo)** — *`Vaquillonas 2 dientes` (`Id=6`, 2ª dosis)*, *`Vacas` (`Id=11`, 1d refuerzo; excluye `Vacas conserva` `Id=13`)* y *`Toros` (`Id=14`, **inclusión y 1 vs 2d a confirmar**)* · `5 ml SC` (`Bioabortogen H`).

### Octubre 2027 *(1 borrador en v1 / 2 borradores en v2 — configurable año a año)*
- **Servicio / IATF** — *`Vaquillonas 2 dientes` (`Id=6`, activa por defecto; excluye venta `Id=5`)* y *`Vacas` (`Id=11`, opcional configurable en cada campaña)* · `1 Kit Dispocel + 1 Semen + 1 Vaina` (**carencia de inyectables del pack a confirmar**).

### Noviembre 2027 *(7 borradores)*
- **Aftosa 2ª campaña** — *Solo `Terneros`/`Terneras` SIGSA (`Id=1, 2`)* · **«Por ubicar»** · `2 ml IM profunda` · Excluye `Vaq`, `Novillos`, `Toritos` y recategorizados (`Id=3, 4`). **A confirmar** corte de terneros al pie (1–4m) con vacunador/SIGSA. Vacunador: **FUNDEBO / Vacunador privado acreditado**.
- **Carbunclo anual obligatorio (> 8 meses)** — *Todos los bovinos > 8 meses (`Id=3..14`; excluye al pie `Id=1, 2`)* · **«Por ubicar»** · `2 ml SC` (**marca `Bio-Carbogen 2` vs `Providean` a confirmar**; sin antibióticos simultáneos). Vacunador: **FUNDEBO / Vacunador privado acreditado**.
- **Castración + curabichera** — *`Terneros` (`Id=2`, machos al pie 1–4m)* · **A confirmar** (`Dectomax` `1 ml/50 kg` → 1,5–2,5 ml por peso real, carencia 50d + `Cacique Pasta` ~10 g, carencia 3d).
- **Antiparasitario primavera (recría 12–15m)** — *`Novillitos` (`Id=4`)* y *`Terneras 15 meses` (`Id=3`)* · **A confirmar** (`Ricobendazol` por peso 260–300 kg; definir concentración `10%` carencia 49d vs `15%` 14–28d + HPG).
- **Clostridiales + Respiratorias al pie (1ª dosis)** — *`Terneros` (`Id=2`)* y *`Terneras` (`Id=1`, ≥2–3m)* · **A confirmar** marca (`Bioclostrigen J5` / `Biopoligen HS` / `Respi 8 Querato`).

### Diciembre 2027 *(2 borradores)*
- **Clostridiales + Respiratorias al pie (2ª dosis refuerzo, 21–30 días post-1ª)** — *`Terneros` (`Id=2`)* y *`Terneras` (`Id=1`)*.
- Cierre del servicio natural (31/12/2027).

---

## 5. Verificación técnica ejecutada en aislamiento (03/12/2026)

- **Prueba:** `RUN_LOCALDB_PLAN2027=1 pytest tests/ganaderia/test_plan_2027_preview_localdb.py -v` sobre instancia desechable `LaHerencia053Plan2027Final` (eliminada al finalizar; **cero escrituras en `WC`, `LaHerencia` ni Access**).
- **Resultado:** **1/1 aprobada** (`4.13 s`).
  - Confirmó existencia de las categorías mapeadas en `GanCategoria` (`Id=1, 2, 3, 4, 5, 6, 7, 9, 11, 12, 14`).
  - Generó **36 borradores** en los 12 meses de 2027 (v1) con estado `prevista` y regla `Elegibilidad:` preservada en el 100% de las tareas.
  - Regeneró los **12 meses completos** → **0 duplicados** (`0 creados`, `36 omitidos`).
  - Confirmó **4 campañas oficiales en «Por ubicar»** (`fechaProgramada = None`) en `tablero.tablero(2027, "calendario")`, todas con ambas opciones de vacunador (`FUNDEBO / Vacunador privado acreditado`).
  - Verificó **IATF de octubre configurable**: al publicar v2 habilitando `iatf_oct_vacas` y generar octubre, creó solo el borrador nuevo de `Vacas` (`1 creado`, `1 omitido`) sin duplicar ni pisar el borrador previo de `Vaquillonas`.

---

## 6. Pendientes remanentes (resueltos los 5 puntos de decisión el 03/12/2026)

1. **Calendario oficial 2027 de Bolívar (externo):** completar las fechas de las 4 campañas oficiales hoy en «Por ubicar» apenas SENASA/FUNDEBO publiquen las ventanas 2027, y confirmar con el vacunador/SIGSA el corte de terneros al pie (1–4m) en 2ª campaña.
2. **Dos datos puntuales «A confirmar» en el catálogo:** marca/formulación de `Sales Minerales` (`60 g/día = 1,8 kg/mes`, magnesiada) y carencia de inyectables hormonales del pack `Dispocel` (más marbete local de carencia en `Bio-Carbogen 2`, `Ricobendazol` y `Dectomax` al momento de cargar el frasco).
3. **Autorización de próximo tramo (implementación en `WC`):** adaptar `GanProductoSanitario` a catálogo sanitario propio vinculado a rubros de Compras (Decisión #13, con respaldo verificado) y, cuando Sergio lo disponga, dar de alta el catálogo y publicar la plantilla 2027 en `WC`.
