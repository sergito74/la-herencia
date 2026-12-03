# Extensión 053 · Tablero anual de Sanidad 2027

**Rama:** `feat/053-agenda-sanitaria` · **Base:** `978a575` · **Estado:** Preparación (sin código de producción)
**Fecha:** 2026-12-02 · **Destino:** enero–diciembre 2027 (año calendario), con ejercicio ganadero abril–marzo como eje de reportes.

> Esta es una **extensión coherente y acotada del 053**. El 053 (agenda de tareas, tres recorridos, cierre enlazado a Sanidad) está entregado y **verificado** (T001–T029, ver `spec.md` §Validación). **No se reabre ninguna de sus tareas cerradas ni se cambian sus controles.** Lo que sigue agrega una **capa de presentación y organización** (el tablero) sobre esa agenda, más entidades nuevas de **jornada**, **plantilla anual** y **certeza**, y resuelve la convivencia calendario/ejercicio. Los nuevos requisitos llevan prefijo **FR-T** para distinguirlos de los FR del 053.

---

## 1. Problema y por qué el tablero anterior se rechazó

El tablero previo (`specs/052-modulo-ganadero/plan-sanitario-visual.html`) se rechazó porque **parece una planilla**: una tabla grande "Calendario y dosis por categoría" con encabezado fijo y decenas de filas (categoría × mes × producto), que obliga a leer mucho para entender qué hay que hacer. No responde de un vistazo la única pregunta operativa: **¿qué toca ahora, qué viene y qué está atrasado?**

**Dirección propuesta a partir de las respuestas de Sergio:** un panorama **ahora / próximo / atrasado** arriba, y debajo una **banda anual compacta por actividad** (no por producto), con **jornada** y **detalle progresivo** (se abre al tocar, no todo a la vista). Reutilizar agenda, resultados, stock y auditoría del 052/053 sin duplicar.

---

## 2. Alcance de esta extensión

- **Un solo establecimiento operativo:** La Herencia (ya no hay hacienda propia en San Pedro — respuesta 7). El tablero no ofrece selector de establecimiento propio; terceros se muestran con filtro (respuesta 8), mismo calendario.
- **Planificación por establecimiento** (respuesta 9): el plan y las jornadas se arman para La Herencia; la estructura admite más establecimientos sin rediseño, pero el piloto es uno.
- **El tablero lee la agenda del 053** (`GET /api/ganaderia/agenda`) y la reorganiza; agrega jornadas, plantilla anual y certeza. No reemplaza la pantalla de agenda ya entregada (`/ganaderia/sanidad/agenda`): la complementa como vista de entrada.
- **Fuera de alcance (igual que 053):** importar el plan real, compras/avisos externos automáticos, integración SENASA/SIGSA, soporte offline (respuesta 30), DB productiva, commit/push/deploy.

---

## 3. Decisiones (clasificadas como pidió Sergio)

### 3.1 Confirmadas por Sergio (no se discuten, se diseñan)
- **Por actividad** (2): la banda anual agrupa por actividad (aftosa, tacto, revisación de toros, destete, desparasitación…), no por producto ni por categoría.
- **Registrar lo hecho** (5): el tablero muestra y registra lo efectivamente realizado, no solo lo previsto.
- **Actividades productivas incluidas** (6): servicio, parición, destete, tacto, identificación y castración conviven con lo sanitario en la misma banda anual (son hitos del rodeo, no solo vacunas).
- **Solo La Herencia** (7); **terceros con filtro, mismo calendario** (8); **planificación por establecimiento** (9).
- **Jornada con subtareas, tentativa** (10): una jornada agrupa varias tareas del mismo día/lote; su fecha es tentativa hasta confirmarse.
- **Plantilla base reusable con ajustes** (11); **crear todo lo programado por mes** desde la plantilla (13).
- **Varias jornadas por campaña** (31); **saldo visible para la segunda jornada** (20); **cabezas en tres momentos** (19): al programar, al preparar y al ejecutar.
- **Tres niveles de certeza** (15): tentativo / oficial / confirmado, **distintos del estado** del 053.
- **Tentativo = dosis × cabezas** (22): el presupuesto previsto se calcula, sin fijar dosis clínica.
- **Separar costos propios/terceros** (45); **arrastrar pendiente al año siguiente conservando historia** (46); **calendario + ejercicio ganadero** (47).
- **Vincular tubo de muestra diagnóstica a caravana** (37); **separar vaquillonas servicio/venta, tentativo** (17); **historial desde que existan documentos** (40); **faltantes a 10 días** (41); **Sergio genera el pedido** (42); **Sergio destinatario de la alerta si se abre ventana oficial sin fecha** (32).
- **Admite "hecho" con acta pendiente tentativamente** (34); **mostrar diferencia acta/cabezas sin inventar aprobador** (35); nadie asignado a esa conciliación.
- **Notificación al celular** (27); **sin soporte offline** (30).

### 3.2 Delegadas a mi criterio ("proponelo vos": 1,3,4,12,16,18,21,23,25,28,29,33,36,39,43,44,49,50)
Propuestas, todas revisables:
- **(1) Entrada:** próximas cuatro semanas por defecto, con el año completo a un toque. **Nombre:** "**Tablero de Sanidad**" como vista de entrada del módulo Sanidad; subtítulo "Plan anual 2027". El término "agenda" queda para la lista detallada existente.
- **(3/4) Avisos y tarjeta:** priorizar atraso, ventana oficial sin fecha y faltante a 10 días. Mostrar actividad, fecha o mes, estado y responsable; abrir al tocar para ver cabezas y lote. **Banda:** filas = **actividad**; columnas = **12 meses del año calendario**; dentro de cada celda, un punto/burbuja por jornada con color de certeza y badge de estado. Orden de filas por **próxima fecha** de la actividad (lo inminente arriba).
- **Panorama superior:** tres columnas — **Ahora** (en ventana/jornada de hoy o próximos 10 días), **Próximo** (siguientes 30 días), **Atrasado** (vencidas no cerradas). Máx. 3–4 tarjetas por columna; el resto, "ver todas".
- **(16/18) Categorías:** conservar los tramos de edad que cambian una práctica y mostrar solo categorías con actividad salvo filtro. **Granularidad de la banda:** una burbuja por **jornada**, no por tarea; la jornada abre el detalle progresivo (sus subtareas).
- **Detalle progresivo:** nivel 1 banda → nivel 2 jornada (fecha, lote, responsable, cabezas en los tres momentos, certeza) → nivel 3 tarea del 053 (recorrido, enlace a Sanidad, resultado, observados, necesidades).
- **(21) Dosis:** en el detalle de preparación, con unidad y total. **Presupuesto en pantalla:** total tentativo por actividad y por jornada (dosis×cabezas × costo de referencia si existe), marcado "estimado"; nunca dispara compra (FR-012 del 053).
- **(23/25) Insumos:** mostrar producto previsto y aplicado por separado, con necesario, disponible y faltante. Mostrar vencimiento en la preparación. **Saldo/segunda jornada:** la jornada muestra "hechas / previstas / saldo" de cabezas; al crear una segunda jornada de la misma campaña, se precarga el saldo pendiente.
- **(28/29) Notificación:** recordatorio por actividad-jornada a 10 días del faltante de insumo (41) y a `RecordatorioDias` de la fecha; destino celular con degradación segura (ver §6).
- **(33) Avance de campaña:** cabezas trabajadas sobre previstas, con acreditadas por acta en detalle. **Reprogramación:** reusa `POST /agenda/{id}/reprogramar` del 053 (motivo obligatorio); la jornada reprograma sus subtareas en bloque con un único motivo.
- **Conciliación acta/cabezas:** se muestra la diferencia como dato ("acta 258 / previstas 260 / −2"), sin bloquear ni asignar aprobador (35).
- **(36–39) Diagnóstico:** tacto resumido por lote con detalle individual si existe; sangrado y raspaje por animal cuando se identifica la muestra. El número de tubo queda ligado a la caravana y al muestreo. Mostrar en el tablero resultados vencidos o con seguimiento pendiente. Miguel suele revisarlos manualmente; el destinatario del aviso es configurable.
- **(43/44) Costos:** insumos y honorarios primero; separar propios y terceros y comparar por jornada con resumen anual.  cada jornada separa cabezas propias y de terceros; el presupuesto estimado y lo ejecutado se reparten por esa marca (reusa `Alcance` del 053).
- **(12) Plantilla inicial propuesta:** servicio, parición, destete, tacto, identificación, castración, revisación de toros y campañas recurrentes como borradores mensuales. **(49/50) Primer corte:** ver §7 — empezar por la **vista de lectura** (panorama + banda) sobre la agenda existente, sin jornada ni plantilla, para validar la forma con Sergio antes de construir lo demás.

### 3.3 Temas de consenso (no frenan el diseño; se diseñan "pendientes de acordar")
- **Divergencias históricas de planes/fechas/dosis (14, 24):** hay que consensuarlas con una decisión registrada. El tablero **nunca inventa dosis ni ventanas**: muestra lo que viene del plan importado o del acta, y marca "a confirmar con el veterinario" lo que no esté validado. Cualquier persona autorizada puede confirmar dosis o cambio de producto (24), registrando autor.
- **Ventanas oficiales 2027 Bolívar:** no verificadas; si se abre una ventana oficial sin fecha cargada, se **alerta a Sergio** (32).
- **Designación del vacunador 2027 / actas FUNDEBO:** pendientes del 053, condicionan campañas; el tablero los muestra como avisos, no los resuelve.

---

## 4. Requisitos funcionales nuevos (FR-T)

- **FR-T01 (Panorama).** El tablero MUST mostrar, de un vistazo y sin tablas anchas, tres grupos: **Ahora**, **Próximo** y **Atrasado**, derivados de la agenda del 053 (estado ≠ hecha, `FechaProgramada` y `atrasada`). Cada ítem dice actividad, fecha, responsable y cabezas previstas, en lenguaje de negocio (FR-015 del 053).
- **FR-T02 (Banda anual por actividad).** El tablero MUST mostrar una banda anual compacta: filas = actividad, columnas = meses del año calendario 2027, una burbuja por **jornada** con color de **certeza** (tentativo/oficial/confirmado) y badge de **estado** del 053. Sin volcar dosis por fila.
- **FR-T03 (Detalle progresivo).** El tablero MUST abrir el detalle en capas (banda → jornada → tarea 053) sin mostrar todo a la vez; el primer vistazo no debe exigir lectura de planilla.
- **FR-T04 (Jornada con subtareas).** El sistema MUST permitir agrupar varias tareas del 053 en una **jornada** (mismo día/lote tentativo, responsable, instalaciones), con **cabezas en tres momentos** (programadas, preparadas, ejecutadas) y **saldo** visible; una campaña puede tener **varias jornadas** y la segunda precarga el saldo.
- **FR-T05 (Certeza).** El sistema MUST registrar por jornada/fecha un nivel de **certeza** ∈ {tentativo, oficial, confirmado}, **independiente** del `Estado` del 053. "Oficial" se asocia a una ventana oficial cargada; "confirmado" a una fecha acordada.
- **FR-T06 (Plantilla anual reusable).** El sistema MUST permitir una **plantilla base por establecimiento** (actividades × ventana habitual × categoría) y **generar las tareas/jornadas programadas de un año** a partir de ella (respuesta 13), ajustables, sin importar dosis clínicas no validadas.
- **FR-T07 (Calendario + ejercicio ganadero).** El tablero MUST presentar el **año calendario** (ene–dic 2027) como eje principal y, para reportes, el **ejercicio ganadero abril–marzo** como agrupación derivada. Ambos se calculan desde `FechaProgramada`; ver §5.
- **FR-T08 (Arrastre entre años).** El sistema MUST permitir **arrastrar una tarea/jornada pendiente al año siguiente conservando su historia** (reusa el historial de eventos del 053; no la recrea).
- **FR-T09 (Cantidad y presupuesto).** Mostrar cantidad prevista = dosis × cabezas. Estimar costo con precio por unidad compatible y moneda explícita, más los costos de servicio disponibles. Separar propios y terceros. Si falta un precio o una dosis, indicar el dato pendiente. La estimación no genera compras.
- **FR-T10 (Faltantes y pedido).** El sistema MUST avisar faltante de insumo a **10 días** de la fecha (respuesta 41) y dejar que **Sergio genere el pedido** (42); el tablero no compra.
- **FR-T11 (Notificación al celular, degradación segura).** El sistema MUST poder notificar recordatorios al celular (27) y, si el canal no está disponible, **degradar sin perder el aviso**: el recordatorio sigue visible en el tablero (fuente de verdad) y queda en cola; nunca se pierde ni se bloquea la operación. Ver §6.
- **FR-T12 (Diferencia acta/cabezas).** El tablero MUST mostrar la diferencia entre cabezas del acta y cabezas previstas (35/36) como dato informativo, sin bloquear el cierre ni inventar un aprobador.
- **FR-T13 (Hecho con acta tentativamente pendiente).** El sistema MUST admitir marcar una jornada como hecha con **acta pendiente en estado tentativo** (34), distinguiéndola visualmente de la confirmada por acta.
- **FR-T14 (Alerta ventana oficial sin fecha).** El sistema MUST **alertar a Sergio** si se abre una ventana oficial de campaña sin fecha programada cargada (32).
- **FR-T15 (Muestra y caravana).** El registro de diagnóstico MUST vincular el tubo de la muestra con la caravana dentro de la jornada de muestreo y conservar el vínculo al incorporar el resultado y su seguimiento.
- **FR-T16 (Autoría en acciones "de cualquiera").** Donde Sergio dijo "cualquiera" (26 programar/asignar/reprogramar; 38 recibir; 48 aprobar/modificar plan), el sistema MUST interpretarlo como **persona autorizada** y **registrar autor y fecha**, **sin** ampliar el acceso más allá de los roles del 053. Ver §8 (conflicto).

---

## 5. Año calendario vs ejercicio ganadero (persistencia, filtros, migración)

**Problema.** El 053 persiste `GanTarea.Ejercicio int` (hoy = 2027) y `FechaProgramada date`. Sergio quiere el **año calendario** como eje y el **ejercicio ganadero abril–marzo** para reportes. Si `Ejercicio` se usa a la vez para "campaña" y para "año", queda ambiguo.

**Decisión propuesta (sin tocar el esquema del 053):**
1. **Fuente de verdad = `FechaProgramada`** (y `FechaEfectiva` al cerrar). Tanto el año calendario como el ejercicio ganadero se **derivan** de la fecha; no se agregan dos columnas ambiguas.
   - Año calendario = `YEAR(FechaProgramada)`.
   - Ejercicio ganadero = si `MONTH ≥ 4` → `AAAA/AAAA+1`; si `MONTH ≤ 3` → `AAAA-1/AAAA`. (abril 2027 → ejercicio 2027/28; febrero 2027 → ejercicio 2026/27.)
2. **`GanTarea.Ejercicio` existente** conserva su significado y contrato. El tablero filtra las tareas fechadas por rango de fecha, incluyendo enero–marzo cuando la etiqueta anterior difiere. Una tarea sin fecha requiere año y mes planificado explícitos o una referencia verificable de plantilla/campaña. Los registros ambiguos se muestran como por ubicar, sin reinterpretar su ejercicio.
3. **Filtros del tablero:** por defecto año calendario 2027. El selector ofrece además "ejercicio ganadero" para reportes; ese modo agrupa por el cálculo derivado, sin consultar una columna distinta.
4. **Migración/compatibilidad:** ninguna migración de datos del 053 es necesaria (regla derivada, no persistida). Si en el futuro se necesitara fijar el ejercicio manualmente (p. ej. una tarea de marzo que pertenece a la campaña del ejercicio anterior), se agregaría una columna **opcional** `EjercicioGanadero nvarchar(9) NULL` que, si está presente, **prevalece** sobre el cálculo; mientras sea NULL, se deriva. Esto se deja anotado, no se implementa en el primer corte.

**Riesgo abierto:** una misma campaña (p. ej. aftosa 1ª) puede cruzar el límite de ejercicio según corra la fecha; por eso el eje operativo es el **calendario** y el ejercicio es solo **agrupación de reporte**. A consensuar con Sergio si algún reporte necesita forzar el ejercicio de una tarea de borde.

---

## 6. Notificación al celular y degradación segura (FR-T11)

- **Fuente de verdad = el tablero.** La notificación es un **espejo**, nunca el único canal. Si falla, el aviso sigue en Ahora/Atrasado.
- **Canal:** se define como "Próximamente" hasta que Sergio elija medio (no se inventa integración). El diseño deja un **puerto de notificación** (interfaz) con una implementación "en pantalla" por defecto; una futura (SMS/WhatsApp/push web) se enchufa sin cambiar la lógica del tablero.
- **Degradación segura:** envío en cola idempotente; reintentos acotados; si no hay canal, se marca "pendiente de envío" sin bloquear nada ni exponer el motivo técnico al usuario (FR-015 del 053: nada interno en pantalla; a lo sumo "aviso no enviado, visible en el tablero").
- **Sin dato sensible** en el mensaje (Constitución: no loguear datos personales/credenciales).

---

## 7. Primer corte propuesto (respuestas 49/50)

**Corte 1 — Vista de lectura (solo frontend + 1 endpoint de agregación).** Panorama Ahora/Próximo/Atrasado + banda anual por actividad, leyendo `GET /api/ganaderia/agenda` existente (sin jornada, sin plantilla). Agrega un endpoint de **lectura** `GET /api/ganaderia/sanidad/tablero?ejercicio=&modo=calendario|ganadero` que agrupa las tareas del 053 por actividad y mes y marca certeza derivada. **Valor:** valida con Sergio la forma "no planilla" antes de construir lo demás. **Riesgo bajo:** no escribe, no toca el esquema.

Cortes siguientes (fuera de este corte, ya especificados arriba): Corte 2 jornada+certeza persistidas; Corte 3 plantilla anual y generación por mes; Corte 4 presupuesto/faltantes/pedido; Corte 5 notificación celular.

---

## 8. Conflicto con los controles del 053 (señalado, no resuelto aquí)

Sergio respondió "**cualquiera**" en 26 (programar/asignar/reprogramar), 38 (recibir; Miguel revisa/aprueba manualmente) y 48 (aprobar/modificar el plan). El **053 tiene controles explícitos opuestos**:
- `validada` solo la hace **veterinario/admin** (validación clínica); `aprobada` solo **admin** (Sergio) — ver `contracts/api-agenda.md` y `permisos.py`.
- El cierre de contenido sanitario es de admin/campo; la aprobación es de Sergio.

**Resolución de esta etapa (según encargo):** interpreto "cualquiera" como **persona autorizada con autoría registrada**, **no** acceso irrestricto (FR-T16). **No cambio los controles ni las validaciones clínicas del 053.** Queda el conflicto explícito para que Sergio decida:
- ¿"Cualquiera puede aprobar/modificar el plan" (48) significa relajar que solo Sergio aprueba? El 053 reserva la aprobación a admin. **Propongo mantener 053**: cualquiera autorizado puede *programar/ajustar la plantilla*, pero la *aprobación de recursos* sigue siendo de Sergio, y la *validación clínica* del veterinario. Esto respeta la premisa de autoría sin abrir permisos.
- Si Sergio quiere efectivamente abrir la aprobación, sería una **enmienda** separada al 053 (permisos + validaciones), no un cambio silencioso del tablero.

---

## 9. Reutilización (sin duplicar)

- **Agenda/estados/reprogramación/cierre/observados/necesidades:** todo del 053 (`agenda.py`, `/api/ganaderia/agenda/*`).
- **Resultados, trabajos, aplicaciones, actas, baja de stock FIFO, padrón:** del 052 (`veterinaria.*`, `sanidad.*`, `stock`).
- **Auditoría:** helpers `_aud`/`_anula` del script del 052/053; eventos `GanTareaEvento` para arrastre e historial.
- **Lo nuevo** se limita a: 1 vista de agregación de lectura (corte 1) y, en cortes siguientes, el bloque aditivo de jornadas (`GanJornada`, `GanJornadaTarea`, `GanJornadaEjecucion`, `GanJornadaActa`), `Certeza` por jornada, `GanPlantillaSanitaria`, y el puerto de notificación. Nada de esto modifica tablas del 052 ni del 053.

---

## 10. Implementación TB05 · Jornadas, ejecución parcial y cierre con acta (aprobada y verificada en pruebas aisladas)

> **Estado:** Aprobada por Sergio el 02/12/2026 e implementada desde `396c380`. **TB05 cerrada** en `tasks.md` con verificación completa en LocalDB desechable con datos sintéticos (migración, reversión y PA-17 a PA-22). Sin conexión a `WC`/`LaHerencia` ni aplicación de DDL productivo hasta autorización explícita.

### 10.1 Qué se reutiliza del 053 y qué faltaba cubrir
- **Se reutiliza sin duplicar:** `GanTarea` (ciclo `prevista → validada → aprobada → hecha`, `reprogramada`, `pendiente`), `GanTareaEvento` (historial y motivo obligatorio al reprogramar), `GanTareaNecesidad`, `GanTareaSeguimiento` (sobre `GanObservado`), los endpoints y servicios de ejecución del 052/053 (`veterinaria.crear_trabajo`, `veterinaria.crear_observado`, `sanidad.registrar_aplicacion`, `veterinaria.importar_acta`), `GanCampaniaOficial`, los permisos vigentes (`permisos.py`, sin abrir roles) y el bloqueo compuesto `ganaderia_transaction("agenda-cierre")` (`sp_getapplock` en orden fijo `agenda → sanidad`).
- **Brechas que TB05 resuelve sin alterar tablas del 053:**
  1. Hoy `GanTarea` registra una sola cifra de `Cabezas` (previstas) y cierra 1:1 en un solo paso (`IdTrabajo`/`IdAplicacion`/`IdActa`).
  2. No permite agrupar varias intervenciones en una misma salida de corral/manga (**jornada multi-intervención**).
  3. No admite **registros parciales** ni calcula el **saldo pendiente por campaña** para precargar una segunda jornada.
  4. Hoy `_cerrar_con_acta` acopla el fin de una campaña a tener el acta cargada, impidiendo marcar "ejecutada en campo con acta pendiente" y conciliar después.

### 10.2 Representación operativa propuesta
1. **Jornada con varias intervenciones (`GanJornada` + `GanJornadaTarea`):**
   - Una **jornada** representa un encierre u operativo real en un establecimiento (p. ej. *"Encierre junio · Revisación de toros + desparasitación"* o *"Aftosa 1ª · Jornada 1"*), con fecha tentativa, nivel de **certeza** (`tentativo | oficial | confirmado`), responsable, instalaciones y alcance (`propia | terceros`).
   - Puede agrupar **una o varias tareas del 053** de distinto recorrido (p. ej. un `trabajo` + una `aplicacion` + un `destete` en el mismo día). Reprogramar la jornada propaga la nueva fecha y el mismo motivo obligatorio a todas sus subtareas abiertas vía `GanTareaEvento`.
2. **Cabezas en tres momentos (FR-T04):**
   - **Previstas:** al planificar la jornada/intervención (se precargan desde `GanTarea.Cabezas` o desde el saldo restante de la campaña).
   - **Preparadas:** al organizar el encierre/corral antes de trabajar (permite verificar stock/dosis necesarias antes de la manga).
   - **Ejecutadas:** suma derivada/sincronizada de las cabezas asentadas en los registros de ejecución vigentes de la jornada (no se edita a mano por fuera de una ejecución trazable).
3. **Registros parciales (`GanJornadaEjecucion`):**
   - Cada trabajo real en manga/corral genera un registro de ejecución vinculado a la jornada (y a la intervención/tarea 053 correspondiente), indicando fecha efectiva, cabezas ejecutadas y si es parcial.
   - Si la intervención implica aplicación con stock o trabajo veterinario, la ejecución invoca exclusivamente `sanidad.registrar_aplicacion` o `veterinaria.crear_trabajo`/`crear_observado` dentro de la misma transacción y guarda el enlace (`IdAplicacion` o `IdTrabajo`).
   - Mientras el acumulado ejecutado sea menor a las previstas de la jornada, la jornada queda en estado operativo **Ejecutada parcial** (admite otro registro parcial o pasar el saldo a una nueva jornada).
4. **Saldo por campaña:**
   - Para una campaña (identificada por tarea de campaña / `IdCampaniaOficial` + actividad + establecimiento + ejercicio + alcance):
     - `PrevistasCampania` = cabezas previstas del plan de campaña (p. ej. `260`).
     - `EjecutadasCampania` = suma de `CabezasEjecutadas` de todas las ejecuciones vigentes en todas las jornadas de esa campaña (p. ej. `150` en Jornada 1).
     - `SaldoCampania = MAX(0, PrevistasCampania − EjecutadasCampania)` (`110` cab.). Si lo ejecutado supera lo previsto, se informa el excedente (`+N`) como dato sin bloquear.
   - Al crear la **2ª jornada** de la misma campaña, `CabezasPrevistas` se precarga automáticamente con `SaldoCampania` (`110`).
5. **Separación entre registro de ejecución y cierre con acta (FR-T12, FR-T13):**
   - **Paso A — Registro de ejecución en campo:** asienta fecha real, cabezas trabajadas y (si aplica) consumo de stock/trabajo veterinario. En campañas sin acta aún emitida, la jornada pasa a **Ejecutada · acta pendiente** (`ActaPendiente = 1`), distinguida visualmente de la confirmada por acta. **No exige `idActa` para registrar el trabajo del día.**
   - **Paso B — Cierre de campaña con acta (`GanJornadaActa`):** cuando llega el acta oficial (`GanActaVacunacion` registrada en Sanidad 052), se vincula a la campaña/jornada(s) cubierta(s), se apaga `ActaPendiente = 0` y se muestra la conciliación informativa de las tres cifras (`Acta 258 / Ejecutadas 260 / Previstas 260 · Dif. −2`), sin bloquear el cierre ni exigir un aprobador extra. Admite 1 acta consolidada para varias jornadas o N actas separadas (una por jornada).
6. **Protección ante concurrencia y reintentos:**
   - Toda escritura de ejecución parcial o cierre con acta requiere una **`ClaveIdempotencia`** (generada por intento en la interfaz o enviada en cabecera `Idempotency-Key`), bajo `ganaderia_transaction("agenda-cierre")` y protegida por índice `UNIQUE` en SQL Server. Un reintento por timeout o doble clic devuelve el resultado ya grabado **sin duplicar** bajas de stock, trabajos veterinarios, observados ni enlaces de acta.
   - Los enlaces a `IdTrabajo`, `IdAplicacion` e `IdActa` llevan índices únicos filtrados (`WHERE ... IS NOT NULL AND Anulado = 0`) como barrera física adicional en base de datos.


---

## 11. TB06 · Plantilla anual versionada, generación mensual idempotente, arrastre y consenso de fuentes 2027

> **Estado:** Implementada y verificada en pruebas aisladas y LocalDB privada desechable el 02/12/2026 (base `b0fb4d7`). **No se aprueba ni se importa el plan real 2027.** Dosis y fechas clínicas pendientes permanecen como **«A confirmar»**.

### 11.1 Reglas implementadas
- **Versionado por establecimiento (`GanPlantillaSanitaria` + `GanPlantillaItem`):** cada establecimiento mantiene versiones numeradas (`borrador | publicada | archivada`), con a lo sumo una versión `publicada` activa y autoría registrada (`Usuario`, `FechaAlta`). Publicar una nueva versión archiva la anterior **sin reescribir** los borradores generados con versiones previas.
- **Generación mensual idempotente (`GanPlantillaGeneracion`):** genera borradores de `GanTarea` (`Estado = 'prevista'`, conservando `GanTarea.Ejercicio`) y `GanJornada` (`EstadoJornada = 'planificada'`, `Certeza = CertezaInicial`) reutilizando `agenda.crear_tarea` y `jornadas.crear_jornada`. Corre bajo `ganaderia_transaction("agenda")` y clave única `(IdEstablecimiento, Anio, Mes, ClaveActividad)`: repetir o ejecutar en paralelo el mismo mes **no duplica borradores ni pisa ajustes manuales**.
- **Control vigente intacto:** todos los borradores nacen en `prevista` y siguen sujetos a validación clínica (Veterinario) y aprobación de recursos (Administrador/Sergio) sin modificar `permisos.py`.
- **Arrastre auditado entre años (FR-T08 / PA-06):** `arrastrar_tarea` y `arrastrar_jornada` mueven un pendiente a un año posterior conservando su `IdTarea`, su `IdJornada`, su `GanTarea.Ejercicio` histórico y su historial previo, y agregan un `GanTareaEvento` (`Tipo = 'reprograma'`) con autor (`Usuario`), fecha anterior (`FechaAnterior`), fecha nueva (`FechaNueva`), sello temporal (`FechaAlta`) y motivo obligatorio (`Arrastre AAAA→BBBB: ...`).

### 11.2 Matriz de fuentes y consenso del Plan 2027 (piloto + actividades recurrentes)

| Actividad | Ventana base | Fuente del plan 2027 | Confirmado | Pendiente de consenso / calendario oficial | Dosis y fecha clínica |
|---|---|---|---|---|---|
| **Destete** *(piloto)* | Abril | Respuestas de Sergio (01/12/2026) + lineamientos SENASA de identificación electrónica | Mes habitual de abril, identificación electrónica al destete (o antes del 1er movimiento) y constancia SIGSA | Ajuste fino por lote y fecha de primer movimiento | **A confirmar** |
| **Tacto** *(piloto)* | Abril–Mayo | Respuestas de Sergio (01/12/2026) | Ventana operativa abril/mayo; servicio 1/10–31/12 | Fechas exactas por lote y seguimiento individual con Miguel | **A confirmar** |
| **Revisación de toros** *(piloto)* | Junio | Respuestas de Sergio (01/12/2026) + piloto P1 del 053 | Ventana operativa en junio; etiqueta visible «Revisación de toros» (valor interno `RevisiónToros`) | Controles venéreos/raspaje pertinentes y fecha clínica exacta con Miguel | **A confirmar** |
| **Aftosa 1ª y 2ª campaña** | 1ª otoño / 2ª refuerzo *(sin fecha 2027)* | Acta FUNDEBO 00094112 (9/4/2026, 258 bovinos), Res. 711/2025, Disp. 27/2026 | Cobertura general en 1ª campaña y refuerzo en 2ª para terneros/terneras vacunados; sin excepción de tránsito en 2ª | **Calendario oficial 2027 para Bolívar** (no publicado/verificado), recategorización previa y designación de vacunador (plazo 15/12/2026 si se designa privado acreditado) | **A confirmar** |
| **Brucelosis (Cepa 19 y sangrados)** | Junto a 1ª campaña / rutina | Acta FUNDEBO 9/4/2026 (50 terneras), Programa SENASA, Res. 936/2025, respuestas de Sergio | Cepa 19 obligatoria a terneras de 3–8 meses; sangrados de mantenimiento de estatus libre como tarea independiente | Cohorte elegible 2027, pertinencia de RB51/DELTAPGM (Res. 936/2025) y cronograma de sangrados con Miguel | **A confirmar** |
| **Carbunclo** | Anual *(sin fecha 2027)* | Excel histórico, «Plan Sanitario Miguel.pptx», Manual operativo PBA | Previsión anual para bovinos > 8 meses en Buenos Aires | Divergencia de categorías (Excel: vacas/toros; PPTX: agrega vaquillonas; PBA: > 8 meses) y fecha/producto con Miguel | **A confirmar** |
| **Preparto / Diarrea neonatal, clostridiales, respiratorias, reproductivas, parásitos** | Según parición (jul–oct) y servicio (oct–dic) | «Plan Sanitario Miguel.pptx», Excel 2026, antecedentes de correos 2013/2017/2019 | Parición julio–octubre y servicio 1/10–31/12 (IATF en vaquillonas 15 meses + repaso) | Divergencias entre Excel y PPTX, marcas, dosis, refuerzos, queratoconjuntivitis y seguimiento de paratuberculosis con Miguel | **A confirmar** |
| **Castración** | Fines de oct / principios de nov | Respuestas de Sergio (01/12/2026) | Ventana operativa fin de octubre / inicio de noviembre para machos | Fecha exacta por lote y manejo sanitario asociado con Miguel | **A confirmar** |


### 11.3 Referencia técnica de Argentina (INTA / SENASA / MDA PBA) para completar el plan base 2027

Relevamiento solicitado por Sergio (02/12/2026) sobre pautas técnicas vigentes en Argentina / Provincia de Buenos Aires para rodeos de cría bovina (las campañas oficiales 2027 de Bolívar y la designación de vacunador quedan **pendientes**):

- **Carbunclo bacteridiano (MDA Provincia de Buenos Aires / SENASA):** vacunación **anual obligatoria** en la Provincia de Buenos Aires con vacuna anticarbunclosa (cepa Sterne atenuada) a bovinos mayores de 6–8 meses (según manual MDA PBA: > 8 meses; vacas, vaquillonas, toros y recría), con carga digital del acta en MDA. Prohibido cuerear animales muertos con sospecha.
- **Brucelosis bovina (SENASA · Res. 936/2025):** vacunación obligatoria con **Cepa 19** a terneras de **3 a 8 meses**. La **Res. SENASA 936/2025** habilita vacunación estratégica voluntaria con **RB51** o **DELTAPGM** en hembras adultas de unidades con estatus sanitario definido (libre/negativo/caso o linderas) bajo veterinario acreditado en SIGSA. Sangrados de mantenimiento del estatus libre como tarea independiente.
- **Reproductivas pre-servicio (INTA / cría Bs. As.):** 2 dosis separadas por 20–30 días (IBR, BVD, Leptospirosis, Campylobacteriosis), finalizando **30 a 60 días antes del servicio** (o previo a IATF en vaquillonas de 15 meses); refuerzo anual en vacas/vaquillonas y toros.
- **Revisación y raspaje de toros (pre-servicio):** examen clínico/físico, **raspaje prepucial** (*Campylobacter fetus* y *Tritrichomonas foetus*) y sangrados oficiales de brucelosis/tuberculosis antes de largar toros al servicio.
- **Diarrea neonatal (complejo entérico · preparto):** vacunación de la **madre gestante** en 2 dosis en el último tercio de gestación (**60 y 30 días antes del parto**) para transferencia de inmunidad calostral (ajustado a parición julio–octubre de La Herencia).
- **Clostridiales (mancha, gangrena, enterotoxemia, tétanos):** 2 dosis de polivalente clostridial en terneros al pie a partir de los 2 meses con refuerzo a los 20–30 días (al destete/marcado), más refuerzo preparto en madres si corresponde.

> Estas referencias arman la base técnica de Argentina para la plantilla 2027; la marca comercial, lote y fecha exacta de cada aplicación clínica se confirman al validar cada tarea en la agenda.

---

## 12. TB07 · Trazabilidad diagnóstica de tubo, caravana, resultado y seguimiento

> **Estado:** Implementada y verificada en LocalDB privada desechable el 02/12/2026 (PA-13 / FR-T15 / R4). Script DDL aditivo `ganaderia_tablero_muestras_20261202.py` **aún no aplicado en `WC`** (espera autorización).

- **`dbo.GanMuestraDiagnostica`** vincula `(IdJornada, NumeroTubo)` ↔ `Caravana` (`Cuig`) ↔ `IdTrabajo` (052) ↔ `IdObservado` (052) ↔ `IdSeguimiento` (053).
- El índice único `UX_GanMuestra_JornadaTubo` impide duplicar un tubo dentro de la misma jornada (`409`) y permite reutilizar el mismo número de tubo en otra jornada/campaña sin mezclar resultados.
- Cargar un resultado `positivo` o `sospechoso` genera atómicamente `GanObservado` vía `veterinaria.crear_observado` y `GanTareaSeguimiento` en `ganaderia_transaction("agenda-cierre")`.
- El Tablero (`tablero.py`) expone avisos de resultados vencidos, resultados pendientes de revisión manual y seguimientos abiertos, dirigidos al destinatario configurable (por defecto Miguel Basterrechea). La revisión clínica (`POST .../revisar`) requiere Veterinario o Administrador.

---

## 13. TB08 · Cantidades previstas, presupuesto estimado vs. real, faltantes a 10 días y pedido manual

> **Estado:** Implementada y verificada en pruebas aisladas y LocalDB privada desechable el 02/12/2026 (Piloto 3 / PA-07 / PA-08 / FR-T09 / FR-T10). **Sin cambios de esquema (cero DDL nuevo)**; reutiliza stock 052, necesidades 053 y jornadas TB05.

### 13.1 Reglas implementadas
- **Cantidad prevista (`dosis × cabezas`):** calcula `dosisPorCabeza × cabezasPrevistas` cuando ambos datos están presentes, mostrando la unidad explícita y enumerando cualquier dato pendiente (dosis, cabezas, unidad, precio de referencia).
- **Precios de referencia y monedas:** toma el último comprobante verificable (insumos desde `tblRemitoCompra`/`Det_Compras`/`Compras`; honorarios desde `GanTrabajoVeterinario.IdCompra`/`Compras`) **solo** si la unidad es estrictamente compatible (TEC-022, sin inventar equivalencias) y la moneda está identificada (`ARS` / `USD`). Nunca mezcla monedas ni aplica tipos de cambio implícitos.
- **Estimado vs. real por jornada y total anual:** compara estimado y real por jornada (insumos y honorarios), con total anual separado por moneda (`ARS`, `USD`) y por alcance (`propia` vs. `terceros`). Si falta factura o evidencia del costo real, queda marcado explícitamente como **Pendiente**.
- **Faltantes en ventana de 10 días:** compara la cantidad prevista con el saldo positivo de frascos vigentes del 052 (`vencimiento >= max(hoy, fechaJornada)`, regla TEC-020). Al entrar en la ventana de **≤ 10 días** (no a 11 días) y en hacienda propia, proyecta el aviso `faltante-insumo` en el tablero. La consulta, el cálculo y el aviso no escriben nada, no crean compras ni envían comunicaciones.
- **Pedido manual de Sergio:** `POST /api/ganaderia/sanidad/pedidos` reservado exclusivamente a Administrador (`exigir_admin`; Campo, Veterinario y Lectura reciben `403`, sin modificar `permisos.py`). Arma un **borrador manual** (`estado = 'borrador_manual'`, `creoCompra = false`, `envioComunicacion = false`) con constancia auditada opcional en `GanTareaEvento` (`Tipo = 'nota'`).

### 13.2 Decisiones abiertas para validación de Sergio
1. **Circuito posterior del pedido manual:** hoy «Generar pedido» entrega un borrador manual listo para gestionar y deja constancia en `GanTareaEvento` sin tocar `Compras`. Confirmar si alcanza este circuito o si en un tramo posterior desea una tabla propia de pedidos internos / vínculo futuro con órdenes de compra.
2. **Valuación de referencia:** se usa el último precio unitario con unidad compatible y moneda explícita, sin convertir ARS↔USD. Confirmar si prefiere mantenerlo estrictamente por moneda original o agregar además una referencia consolidada con dólar de gestión.

---

## 14. TB09 · Puerto de notificación al celular, consentimiento verificable, reintentos y deduplicación *(parcial — canal real pendiente)*

> **Estado:** Flujo interno implementado y verificado con **datos sintéticos y adaptador simulado** (`AdaptadorCelularSimulado`, sin envíos reales) en LocalDB privada desechable el 02/12/2026 (PA-09 / FR-T11 / R6). **TB09 permanece abierta (`[ ]`)** porque el criterio de validar el **canal real al celular** requiere definiciones previas y una prueba real autorizada por Sergio. Script DDL aditivo `ganaderia_tablero_notificaciones_20261202.py` **aún no aplicado en `WC`** (al igual que el DDL pendiente de TB07).

### 14.1 Relevamiento de avisos y canales existentes en el repositorio
- **Avisos vigentes del Tablero de Sanidad (`tablero.py`):**
  - `faltante-insumo` (a ≤ 10 días en hacienda propia, `presupuesto.py`) → destinatario previsto por la spec: **Sergio** (FR-T10 / resp. 41–42).
  - `ventana-sin-fecha` (ventana oficial abierta sin fecha programada, `tablero.py`) → destinatario previsto: **Sergio** (FR-T14 / resp. 32).
  - `diagnostico-vencido`, `diagnostico-sin-revision`, `diagnostico-seguimiento` (`muestras.py`) → destinatario configurable, por defecto **Miguel Basterrechea** (FR-T15 / resp. 39).
  - Recordatorios de pantalla en Agenda (`agenda.py`, FR-014).
- **Canales al celular reutilizables en el repositorio:** **ninguno**. Al 02/12/2026 no existe integración saliente de WhatsApp Business API, SMS/Twilio, Telegram, Web Push/VAPID ni correo automático saliente. La única referencia a WhatsApp en el código (`ordenes/planilla_matias.py`) es manual/informativa. Por ello se implementa el puerto desacoplado (`CanalNotificacion`) con adaptador seguro por defecto (`AdaptadorSoloPantalla`, sin red ni envíos reales) y `AdaptadorCelularSimulado` para pruebas.

### 14.2 Qué quedó implementado y probado (simulado) vs. qué requiere prueba real autorizada
- **Probado con datos sintéticos en LocalDB desechable (sin envíos reales):**
  - Consentimiento verificable (`dbo.GanNotificacionConsentimiento`): registro y revocación por `(DestinatarioClave, Canal)` con fuente de verificación, sello temporal, autor y comprobante SHA-256 verificable. Sin consentimiento o tras revocación, el envío se retiene (`sin_consentimiento`), no invoca al adaptador y el aviso sigue visible en el tablero.
  - Degradación segura ante canal indisponible (`AdaptadorSoloPantalla` y simulación `canal_indisponible`): no bloquea operaciones, no agota reintentos y conserva visible el aviso en el tablero con etiqueta en lenguaje de negocio (sin términos internos).
  - Reintentos acotados con backoff ante fallas transitorias (`falla_transitoria` → `reintento_pendiente` → reintento tras ventana → `enviado`, o `fallido` tras `falla_permanente`/tope de intentos conservando el aviso visible).
  - Deduplicación verificada en tres frentes: (a) reintentos/re-despachos de un aviso ya enviado (`ClaveDeduplicacion` + `UX_GanNotifEnv_Dedup`), (b) **ejecuciones concurrentes reales en 4 hilos** (`sp_getapplock` + índice único → exactamente 1 envío), y (c) **confirmaciones de entrega repetidas y concurrentes** (`ClaveEvento` + `UX_GanNotifInt_ClaveEvento` + monotonicidad de estado `entregado`).
  - Recorrido verificado sobre **faltante de insumos a 10 días** respetando el destinatario previsto (**Sergio**), preservando permisos 053 (`permisos.py` intacto) y el pedido manual de Sergio (`POST /api/ganaderia/sanidad/pedidos` reservado a Administrador, cero escrituras en `Compras`).
- **Simulado (no ejecutado contra proveedor real):** el transporte hacia el celular y la recepción de confirmaciones de entrega del proveedor (`AdaptadorCelularSimulado`).
- **Pendiente de prueba real autorizada (bloquea cierre de TB09):** integrar el adaptador del proveedor elegido por Sergio, cargar credenciales fuera de Git, validar plantillas/opt-in reales y verificar entrega, reintento y confirmación real hacia un número autorizado.

### 14.3 Decisiones pendientes para validación de Sergio
1. **Proveedor / canal al celular:** **RESUELTO (03/12/2026)** → **Notificación Push en el celular desde la web** (Web Push RFC 8291/8292, sin costo de mensajería).
2. **Destinatarios reales y cobertura por tipo de aviso:** Sergio (faltantes a 10 días y ventanas oficiales sin fecha); Miguel (diagnósticos); Sierra (recordatorios operativos).
3. **Consentimiento verificable:** opt-in/opt-out directo desde la sesión del usuario en el Tablero («Activar avisos en este celular» / «Avisos en celular: Activos»).
4. **Autorización específica pendiente para ejecutar el piloto real (TB09 sigue abierta `[ ]`):**
   - Aplicar DDL TB09 (`ganaderia_tablero_notificaciones_20261202.py --aplicar`) en `WC` (TB07 queda fuera de este encargo).
   - Generar claves VAPID fuera de Git (`%LOCALAPPDATA%\LaHerencia\webpush_vapid.json`).
   - Preparar el único aviso sintético (`ganaderia_piloto_webpush_tb09.py --preparar`) y abrir acceso HTTPS hacia el frontend (puerto 3000) para confirmar recepción real en el teléfono.

### 14.4 Preparación del piloto de punta a punta para el celular (03/12/2026)
- **Acceso HTTPS desde el celular (mismo origen):** `frontend/next.config.mjs` reescribe `/api/:path*` hacia `http://127.0.0.1:8000/api/:path*` y `frontend/src/services/apiClient.ts` usa origen relativo `""` cuando el navegador accede desde un host remoto (no loopback). Así un único túnel HTTPS apuntando al puerto 3000 sirve frontend + API sin Mixed Content, sin abrir CORS y preservando la cookie de sesión en Android e iPhone. `manifest.json` (con ícono `icon-192.svg`) y `appleWebApp` en `layout.tsx` habilitan instalación PWA en iOS/Android.
- **Claves VAPID fuera de Git:** `webpush.config_vapid()` lee variables `LAHERENCIA_VAPID_*` o el archivo local `%LOCALAPPDATA%\LaHerencia\webpush_vapid.json` (creado con `python -m scripts.ganaderia_piloto_webpush_tb09 --generar-claves`, nunca en Git ni logs).
- **Proceso normal de despacho (sin endpoint de diagnóstico):** `notificaciones.ciclo_despacho_push()` lee los avisos vigentes de `tablero.tablero(...)`, despacha por `AdaptadorWebPush` con consentimiento verificable y deduplicación, y reintenta `reintento_pendiente` tras backoff. Montado en `backend/src/main.py` (`_arrancar_despachador_push_sanidad`, activo solo si existen claves VAPID y `LA_HERENCIA_SIN_PLANIFICADOR != "1"`).
- **Confirmación real vs. respuesta del proveedor:** una respuesta HTTP 201 del servidor push deja el estado en `enviado`, **no** en `entregado`; TB09 solo se cierra cuando Sergio confirme que el aviso llegó a su teléfono, que al tocarlo abrió `/ganaderia/sanidad/tablero`, que un reintento no lo duplicó y que tras revocar o fallar el aviso sigue visible en el tablero.
- **Plan de respaldo y reversión en `WC` (cuando Sergio autorice):**
  - *Respaldo:* `ganaderia_tablero_notificaciones_20261202.py --aplicar` ejecuta `_backup()` (`BACKUP DATABASE [WC] ... WITH CHECKSUM` + `RESTORE VERIFYONLY`) antes de crear las 4 tablas aditivas (`GanNotificacionConsentimiento`, `GanNotificacionEnvio`, `GanNotificacionIntento`, `GanNotificacionSuscripcionPush`). Cero filas existentes modificadas; TB07 no se toca.
  - *Reversión:* `--limpiar` en `ganaderia_piloto_webpush_tb09.py` anula el aviso sintético; `--revertir` en el script DDL elimina las 4 tablas TB09 en orden inverso de FKs si no hay datos operativos (o congelar/restaurar `.bak` con autorización).

---

## 15. TB10 · Matriz de permisos efectivos (API + Frontend) y revisión de cierre multi-jornada / multi-acta

> **Estado:** Auditado y verificado con pruebas aisladas y LocalDB privada desechable el 02/12/2026 (sin modificar `permisos.py`, sin cambiar comportamiento de cierre hasta decisión de Sergio, sin tocar `WC`/`LaHerencia`/Access y manteniendo **TB09 abierta**).

### 15.1 Matriz de permisos efectivos por responsabilidad (API + Frontend vs. Especificación 053)

Se contrastaron `backend/src/auth/permisos.py`, `backend/src/features/ganaderia/router.py`, `frontend/src/app/ganaderia/sanidad/agenda/page.tsx`, `frontend/src/app/ganaderia/sanidad/tablero/page.tsx`, `frontend/src/app/ganaderia/sanidad/page.tsx` y `NavHeader.tsx`. Todos los permisos del 053 se mantienen intactos.

1. **Aprobar / gestionar el plan** *(plantillas anuales, generación mensual de borradores, alta/edición/reprogramación de agenda y jornadas, arrastre entre años; anulación)*:
   - **Administrador (Sergio):** permitido en API y Frontend en todas las acciones, incluida **anulación** (`POST /agenda/{id}/anular`).
   - **Campo (Sierra):** permitido en API y Frontend para crear/publicar plantilla, generar borradores mensuales (nacen en `prevista`), crear/editar/reprogramar/arrastrar tareas y jornadas; **denegado (`403`)** en anulación.
   - **Veterinario (Miguel):** **denegado (`403`)** en alta/edición/reprogramación de agenda/jornadas, plantillas y anulación. Solo lectura en Tablero/Agenda.
   - **Lectura:** **denegado (`403`)** en toda escritura.
2. **Aprobar recursos** *(pasar tarea `validada → aprobada`, generar pedido manual de insumos TB08, despachar/confirmar avisos TB09)*:
   - **Administrador (Sergio):** **único rol permitido** en API (`exigir_admin`) y en Frontend (botón «Aprobar» en Agenda y «Generar pedido» en Tablero).
   - **Campo (Sierra), Veterinario (Miguel) y Lectura:** **denegados (`403`)** en API y botones ocultos en Frontend. Coherencia 100 % API ↔ UI.
3. **Registrar resultados** *(cierre de tareas en Agenda 053, ejecución parcial/total y cierre con acta en Jornadas TB05, carga de muestras y resultados TB07, carga en Sanidad 052)*:
   - **Administrador (Sergio) y Campo (Sierra):** permitidos en API y Frontend en Agenda, Jornadas, Muestras diagnósticas y Sanidad 052.
   - **Veterinario (Miguel):** **denegado (`403`)** en cierre de Agenda (`POST /agenda/{id}/cerrar`) y en ejecuciones/cierres de Jornadas (`POST /sanidad/jornadas/{id}/ejecuciones` y `cierre-acta`; en Tablero/Agenda no ve «Registrar lo hecho»). En cambio, **sí está permitido** para cargar muestras/resultados diagnósticos (`POST /sanidad/jornadas/{id}/muestras` y `POST /sanidad/muestras/{id}/resultado`) y para cargar trabajos/observados/aplicaciones en Sanidad 052 (`puedeCargarSanidad`).
   - **Lectura:** **denegado (`403`)** en toda escritura.
4. **Validación clínica** *(pasar tarea `prevista/reprogramada/pendiente → validada`, revisar resultado de muestra TB07, devolver tarea a `pendiente` por cambio clínico)*:
   - **Administrador (Sergio) y Veterinario (Miguel):** permitidos en API (`exigir_admin_o_veterinario`) y Frontend (botón «Validar» en Agenda) para validación clínica y revisión de muestras (`POST /sanidad/muestras/{id}/revisar`).
   - **Campo (Sierra):** **denegado (`403`)** en validación clínica y revisión de muestras; **sí permitido** (junto con Admin y Veterinario) para «Volver al veterinario» (`→ pendiente` con motivo obligatorio).
   - **Lectura:** **denegado (`403`)** en toda escritura.

**Decisiones de rol pendientes para aprobación de Sergio (sin aplicar cambios):**
1. **Plan anual (resp. 48 vs. 053):** hoy `Administrador` y `Campo` pueden ajustar/publicar plantillas y generar borradores (`prevista`), mientras `Veterinario` recibe `403`. Confirmar si se mantiene así o si se habilita a `Veterinario` a editar/proponer borradores del plan (manteniendo `aprobada` solo para Sergio).
2. **Registro de resultados por el Veterinario:** hoy `Veterinario` puede cargar resultados en Sanidad 052 y muestras diagnósticas TB07, pero no cerrar tareas de Agenda 053 ni ejecuciones de Jornadas TB05 (`403`). Confirmar si se mantiene esta separación (Campo registra el trabajo de corral y Veterinario valida/revisa) o si se habilita a `Veterinario` a registrar resultados de trabajos veterinarios desde Agenda/Jornadas.

### 15.2 Revisión de cierre de campaña con varias jornadas y actas separadas (piloto sintético)

Verificado en LocalDB desechable (`LaHerencia053TB10Dec02`, sin cambiar `jornadas.py`) con un piloto sintético de **Aftosa 1ª (260 cabezas previstas)**:
- **Jornada 1:** 150 previstas, 150 ejecutadas (`ejecutada`, `ActaPendiente=True`, saldo campaña = `110`).
- **Jornada 2:** precarga automática `110`; ejecución parcial de `60` (`ejecutada_parcial`, `ActaPendiente=True`, saldo J2 = `50`, saldo campaña = `50`).
- **Tras cargar Acta 1 (`148` cab.) sobre J1 con `consolidarCampania=False`:**
  - J1 pasa a `cerrada_con_acta` (`ActaPendiente=False`, conciliación `Acta 148 / Ejecutadas 150 / Previstas 150 · Dif. −2`).
  - J2 **queda pendiente** (`ejecutada_parcial`, `ActaPendiente=True`, saldo J2 = `50`, saldo campaña = `50`).
  - `saldo_campania` informa `previstas=260`, `ejecutadas=210`, `saldo=50`, `cabezasActa=148` (1 acta).
  - **Reintentos:** repetir con la misma `claveIdempotencia` devuelve `reprocesado=True` sin duplicar; reintentar con distinta clave y el mismo `idActa` falla con `409 ConflictoJornada`.
- **Tras completar las `50` cab. restantes en J2 y cargar Acta 2 (`110` cab.) con `consolidarCampania=False`:**
  - J2 pasa a `cerrada_con_acta` (`ActaPendiente=False`); `saldo_campania` consolida ambas actas (`cabezasActa=258`, `ejecutadas=260`, `previstas=260`, `saldo=0`, `Dif. −2`).

**Ambigüedades detectadas en la regla actual (requieren decisión de Sergio antes de cambiar comportamiento):**
1. **Valor por defecto `consolidarCampania = True` en `cerrar_con_acta`:**
   - *Ejemplo verificado en LocalDB:* con J1 ejecutada (`150`) y J2 en ejecución parcial (`60` de `110`), si se carga Acta 1 (`148` cab.) omitiendo `consolidarCampania=False`, el sistema cierra **también J2** (`cerrada_con_acta`), calcula diferencia `−112` contra las `260` previstas de toda la campaña y **bloquea registrar las 50 cabezas restantes de J2**.
   - *Opción 1 (recomendada):* cambiar el default a `consolidarCampania = False` (cierre por jornada por defecto) y exigir confirmación explícita para consolidar toda la campaña con un acta única, bloqueando además consolidar si hay jornadas en `ejecutada_parcial` o `saldo > 0`.
   - *Opción 2:* mantener `consolidarCampania = True` solo cuando no queden jornadas parciales ni saldo pendiente.
2. **Cierre de la tarea raíz de campaña (`GanTarea`) con varias actas:**
   - *Ejemplo verificado en LocalDB:* aun después de cerrar J1 (Acta 1, `148`) y J2 (Acta 2, `110`) con saldo `0`, la tarea raíz `GanTarea` permanece en estado `aprobada` (no pasa a `hecha`, y su columna `IdActa` solo admite un único acta).
   - *Opción 1 (recomendada):* pasar automáticamente `GanTarea` a `hecha` cuando todas sus jornadas estén en `cerrada_con_acta` y el saldo sea `0`, conservando las N actas en `GanJornadaActa`.
   - *Opción 2:* mantener el cierre de la tarea raíz manual mediante un botón explícito «Cerrar campaña» (permitiendo cerrarla incluso si quedaron pocas cabezas sin vacunar).
3. **Segunda acta sobre una jornada ya `cerrada_con_acta`:**
   - Hoy `cerrar_con_acta` no impide asociar otra acta nueva a una jornada ya cerrada.
   - *Opción 1 (recomendada):* bloquear con `409` salvo marca explícita de «acta complementaria».
   - *Opción 2:* permitir múltiples actas libres por jornada.

### 15.3 Decisiones aprobadas por Sergio el 03/12/2026 e implementadas
- **Decisión 1 (Opción 1 — aplicada):** `consolidarCampania = False` por defecto en `cerrar_con_acta`. Consolidar toda la campaña solo es explícito y se bloquea (`422`) si quedan jornadas parciales/abiertas o `saldo > 0`.
- **Decisión 2 (Opción 1 — aplicada):** cuando todas las jornadas de una campaña quedan en `cerrada_con_acta` con `saldo = 0`, la tarea raíz `GanTarea` pasa automáticamente a `hecha` registrando evento `cierre` en `GanTareaEvento`.
- **Decisión 3 (Opción 1 — aplicada):** una 2ª acta sobre una jornada ya `cerrada_con_acta` devuelve `409 ConflictoJornada`, salvo que se marque explícitamente `actaComplementaria = True`.
- **Decisión 4 («Puede editarlo» — aplicada):** `Veterinario` queda habilitado en API (`exigir_admin_campo_o_veterinario`, sin tocar `permisos.py`) y en Agenda UI para proponer/editar/publicar plantillas, generar borradores mensuales y crear/editar/reprogramar/arrastrar tareas y jornadas. La aprobación de recursos (`aprobada`), anulación, pedido manual y despacho de avisos siguen reservados a **Administrador (Sergio)**; la ejecución/cierre de tareas y jornadas sigue en **Administrador y Campo**.
- **Decisión 5 («Notificación Push en el celular desde la web» — implementada sin envío real, TB09 sigue abierta hasta prueba real):** implementado soporte Web Push estándar RFC 8291 (`aes128gcm`) + RFC 8292 (VAPID ES256) en `backend/src/features/ganaderia/webpush.py` sin instalar dependencias extra, tabla aditiva `dbo.GanNotificacionSuscripcionPush` en `ganaderia_tablero_notificaciones_20261202.py`, `AdaptadorWebPush` en `notificaciones.py`, endpoints `/api/ganaderia/sanidad/notificaciones/push/*` en `router.py`, Service Worker `frontend/public/sw-sanidad-push.js`, `manifest.json` y botón «Activar avisos en este celular» en el Tablero. Solo resta configurar las claves VAPID en entorno fuera de Git, aplicar el DDL de TB09 en `WC` con respaldo verificado y ejecutar la prueba real en el celular de Sergio para cerrar TB09.
