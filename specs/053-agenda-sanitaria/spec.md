# Feature Specification: Agenda Sanitaria 2027

**Feature Branch**: `feat/053-agenda-sanitaria`

**Created**: 2026-12-01

**Status**: Draft

**Input**: User description: "Agenda Sanitaria 2027 de La Herencia — capa de agenda/planificación sobre el módulo Sanidad existente (052). Cada tarea sanitaria prevista tiene lote o alcance, ventana oficial o fecha, responsable, estado, recordatorio visible en la agenda y seguimiento/reprogramación con motivo. Primer tramo abril–junio 2027: destete de abril con identificación electrónica (registro SIGSA), tacto en abril/mayo y revisación de toros en junio. Tres recorridos a soportar: (1) trabajo veterinario sin producto, (2) aplicación vinculada a stock, (3) campaña con acta (distinguir ventana oficial, fecha programada y fecha efectiva del acta). Empezar verticalmente por la revisación de toros con evidencia sintética. Roles: Marcelo Sierra coordina y ve tareas operativas, Miguel Basterrechea es veterinario, Sergio aprueba prioridades y recursos; no inventar permisos nuevos. Separar hacienda propia y de terceros; alcance piloto propio. Registrar presupuesto de insumos y servicios como necesidad del módulo, sin habilitar compras ni avisos externos automáticos. Reutilizar trabajos, actas, aplicaciones y stock existentes sin duplicar registros. Las ventanas oficiales 2027 para Bolívar se cargan al confirmar fechas y no son requisito para planificar el primer tramo."

## Contexto

Esta funcionalidad agrega una **capa de agenda y planificación** sobre el módulo de Sanidad ya definido en `specs/052-modulo-ganadero` (User Story 4 "Sanidad y calendario" y FR-010). El 052 ya cubre el **registro** de lo hecho: aplicaciones que descuentan stock (FIFO existente, baja con centro Ganadería), trabajos veterinarios con resultado agregado y factura de Basterrechea vinculada, actas de vacunación como respaldo y animales observados por caravana/CUIG. Lo que falta, y aporta esta spec, es el **antes**: una tarea prevista con ventana/fecha, responsable, estado, recordatorio visible y seguimiento/reprogramación con motivo, que al ejecutarse se enlaza a esos registros existentes **sin duplicarlos**.

Insumos de negocio (solo lectura, artefactos locales del usuario): `revision-plan-sanitario-20261201.md`, `plan-sanitario-visual.html` y `flujo-plan-sanitario.html` del directorio `specs/052-modulo-ganadero`. De ahí salen el cronograma anual del rodeo propio, los roles y el flujo de trabajo (planificar → validar veterinario → preparar recursos → aprobar Sergio → registrar lo hecho → usar el resultado).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Agendar y cerrar la revisación de toros de junio (Priority: P1)

Recorrido vertical completo del tipo "trabajo veterinario sin producto". Miguel, con una base de planificación que arma Marcelo (lote de toros, cabezas, instalaciones), agenda la revisación de toros de junio de 2027: alcance (toros del rodeo propio), ventana/fecha, responsable (Miguel como veterinario, Marcelo coordina la manga) y recordatorio visible en la agenda antes del inicio del servicio de octubre. La tarea avanza de prevista → programada → aprobada por Sergio → hecha. Al cerrarla se registra la fecha real, los toros atendidos y el resultado agregado (aptos / observados), reutilizando el mecanismo de "trabajo veterinario" del 052 y su factura de Basterrechea cuando aplique. Los toros observados quedan como seguimiento con responsable y fecha, antes de octubre.

**Why this priority**: Es el recorrido elegido para probar verticalmente toda la capa de agenda (planificar, aprobar, recordar, cerrar, seguir) sin la complejidad de stock ni acta oficial. Entrega valor por sí solo: deja la revisación de toros 2027 agendada, aprobada y con sus observados en seguimiento.

**Independent Test**: Con evidencia sintética (un lote de toros propios de prueba), se crea la tarea, se la hace avanzar por los estados, se verifica el recordatorio en la agenda, se la cierra con resultado agregado y se confirma que quedó enlazada al trabajo veterinario sin crear un registro duplicado. Un toro observado genera una tarea de seguimiento visible.

**Acceptance Scenarios**:

1. **Given** la agenda sanitaria del piloto propio sin tareas de junio, **When** Miguel crea la tarea "Revisación de toros" con alcance "toros propios", ventana junio/2027 y responsable, **Then** la tarea aparece en la agenda en estado "prevista" con su recordatorio y es visible para Marcelo como tarea operativa.
2. **Given** la tarea "prevista" revisada por Miguel, **When** Sergio aprueba prioridad y recursos, **Then** la tarea pasa a "aprobada" y queda con fecha de vigencia; el cambio es identificable (quién y cuándo).
3. **Given** la tarea aprobada, **When** Miguel registra fecha real, toros atendidos y resultado agregado (aptos/observados), **Then** la tarea pasa a "hecha" y queda enlazada al trabajo veterinario del módulo Sanidad, sin crear un segundo registro del mismo trabajo.
4. **Given** una revisación con toros observados, **When** se cierra la tarea, **Then** cada observado queda como seguimiento con motivo, responsable y fecha, reutilizando la lista de "animales observados" existente.
5. **Given** la manga no está lista en la fecha prevista, **When** se reprograma la tarea, **Then** se exige un motivo, la tarea conserva su historial y el recordatorio se corre a la nueva fecha sin perder lo ya registrado.

---

### User Story 2 - Agendar el destete de abril con identificación electrónica y el tacto (Priority: P2)

Completar el primer tramo abril–mayo del cronograma propio. Se agendan el **destete general de abril** (con la **identificación electrónica** de los terneros y su **registro en SIGSA**; si un movimiento ocurre antes del destete, se adelanta la identificación) y el **tacto/diagnóstico de preñez de abril o mayo** como trabajo veterinario con resultado agregado (preñadas/vacías), igual que la revisación de toros. Cada tarea lleva lote o alcance, ventana/fecha, responsable, estado, recordatorio y seguimiento/reprogramación con motivo.

**Why this priority**: Extiende el recorrido validado en P1 a las otras tareas del primer tramo acordado (abril–junio 2027). El tacto reutiliza el mismo tipo "trabajo veterinario"; el destete agrega el dato de identificación electrónica/SIGSA como atributo de la tarea, sin construir un sistema externo de trazabilidad.

**Independent Test**: Se agendan destete y tacto con sus ventanas de abril/mayo, se verifican sus recordatorios, se registran resultados agregados (tacto: preñadas/vacías; destete: cabezas identificadas y nota de registro SIGSA) y se confirma el enlace a los registros existentes sin duplicar.

**Acceptance Scenarios**:

1. **Given** la agenda del piloto propio, **When** se crea la tarea "Destete" de abril/2027 con su lote y responsable, **Then** incluye el recordatorio de identificación electrónica y un campo para dejar constancia del registro en SIGSA.
2. **Given** un movimiento de terneros anterior al destete, **When** se registra esa condición en la tarea, **Then** la agenda adelanta/avisa la identificación electrónica antes de la fecha de destete.
3. **Given** la tarea "Tacto" de abril o mayo, **When** se cierra con el resultado agregado, **Then** reutiliza el trabajo veterinario del 052 (preñadas/vacías) y su factura vinculable, sin duplicar el registro.

---

### User Story 3 - Preparar los recorridos de aplicación con stock y de campaña con acta (Priority: P3)

Dejar lista la agenda para los otros dos recorridos previstos, aun sin fechas oficiales 2027 confirmadas para Bolívar. (1) **Aplicación vinculada a stock**: una tarea de aplicación sanitaria que, al cerrarse, descuenta dosis del stock por el mecanismo FIFO existente (baja con centro Ganadería), sin crear una persistencia paralela, y que advierte producto vencido/carencia según el 052. (2) **Campaña con acta**: una tarea de campaña que distingue explícitamente **ventana oficial**, **fecha programada** y **fecha efectiva del acta**, y que al cerrarse se enlaza al acta de vacunación existente con cabezas por categoría. Las ventanas oficiales 2027 para Bolívar se cargan **al confirmar fechas** y **no son requisito** para planificar este tramo.

**Why this priority**: Amplía la capa de agenda a los dos recorridos restantes para que el modelo quede probado de punta a punta, pero depende de datos oficiales aún no confirmados, por eso es P3. No habilita compras ni avisos externos automáticos.

**Independent Test**: Con evidencia sintética se crea una tarea de aplicación que al cerrarse descuenta stock reutilizando la baja existente, y una tarea de campaña con los tres campos de fecha diferenciados enlazada a un acta de prueba; se verifica que no se generan registros duplicados ni compras automáticas.

**Acceptance Scenarios**:

1. **Given** una tarea de aplicación agendada con producto y cabezas previstas, **When** se la cierra con la aplicación real, **Then** descuenta dosis del stock por el mecanismo FIFO existente y queda enlazada a esa aplicación, sin persistencia paralela.
2. **Given** un producto vencido o en carencia, **When** se cierra la aplicación, **Then** se aplican las mismas advertencias/bloqueos del 052 (vencido bloquea salvo motivo; carencia avisa).
3. **Given** una tarea de campaña sin ventana oficial 2027 cargada, **When** se la planifica, **Then** se puede fijar la fecha programada y el recordatorio sin exigir la ventana oficial; al confirmarse la ventana oficial y registrarse el acta, quedan los tres campos (ventana oficial, fecha programada, fecha efectiva del acta) y el enlace al acta existente.

---

### Edge Cases

- **Hacienda de terceros**: una tarea con alcance de terceros no consume stock propio ni genera costo propio; queda la nota "a cargo del dueño". El piloto se limita a hacienda propia, pero la agenda debe distinguir el alcance para no mezclar.
- **Reprogramación sin perder historial**: al reprogramar o dejar pendiente una tarea se exige motivo y se conserva lo ya registrado; el recordatorio se mueve a la nueva fecha.
- **Tarea vencida sin ejecutar**: la agenda la muestra como atrasada con su recordatorio, sin cerrarse sola.
- **Cambio clínico**: si cambia la indicación sanitaria, la decisión vuelve al veterinario (la tarea queda pendiente de validación), no se decide en la capa de agenda.
- **Gasto nuevo**: una necesidad de insumo/servicio registrada en la tarea es presupuesto previsto; no dispara compra ni aviso externo. Un aumento de costo vuelve a Sergio para aprobar recursos.
- **Doble registro**: cerrar una tarea cuyo trabajo/aplicación/acta ya existe debe enlazar al registro existente, no crear uno nuevo.
- **Permisos**: Marcelo ve y coordina tareas operativas; Miguel define y cierra contenido sanitario; Sergio aprueba prioridades/recursos. No se crean roles ni permisos nuevos más allá de los ya definidos en el 052 (Sanidad para Sierra y el rol veterinario sin usuario activo); si una acción necesitara un permiso inexistente, se marca como decisión pendiente, no se inventa.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema MUST permitir crear una **tarea sanitaria prevista** con: alcance (lote o conjunto de animales, y marca propia / de terceros), ventana oficial o fecha programada, responsable, estado y un recordatorio visible en la agenda.
- **FR-002**: El sistema MUST soportar un ciclo de estados que refleje el flujo acordado: prevista → (validada por veterinario) → aprobada por Sergio → hecha, con los estados de excepción pendiente/reprogramada y atrasada. Los cambios de estado MUST ser identificables (quién y cuándo).
- **FR-003**: El sistema MUST registrar seguimiento y **reprogramación con motivo obligatorio**, conservando el historial de la tarea y lo ya registrado, y moviendo el recordatorio a la nueva fecha.
- **FR-004**: El sistema MUST soportar los tres recorridos de tarea: (a) **trabajo veterinario sin producto**, (b) **aplicación vinculada a stock**, (c) **campaña con acta**; y para campañas MUST distinguir **ventana oficial**, **fecha programada** y **fecha efectiva del acta**.
- **FR-005**: Al cerrar una tarea, el sistema MUST **enlazar** el resultado a los registros existentes del módulo Sanidad (052) sin duplicarlos: trabajo veterinario (resultado agregado y factura de Basterrechea vinculable), aplicación (baja de stock por el mecanismo FIFO existente, centro Ganadería), acta de vacunación (cabezas por categoría) y animales observados (por caravana/CUIG).
- **FR-006**: El sistema MUST entregar el recorrido vertical de **revisación de toros** (US1) completo y verificable con **evidencia sintética** (lote de toros propios de prueba), incluyendo cierre con resultado agregado aptos/observados y generación de seguimiento para los observados.
- **FR-007**: El sistema MUST permitir agendar el **destete de abril** con el recordatorio de **identificación electrónica** y un campo para dejar constancia del **registro en SIGSA**, incluyendo el caso de adelantar la identificación si hay un movimiento previo al destete.
- **FR-008**: El sistema MUST permitir agendar el **tacto de abril/mayo** como trabajo veterinario con resultado agregado (preñadas/vacías), reutilizando el tipo "trabajo veterinario" del 052.
- **FR-009**: El sistema MUST aplicar en las tareas de aplicación las mismas reglas del 052: producto vencido bloquea salvo motivo; carencia avisa; hacienda de terceros no consume stock propio.
- **FR-010**: El sistema MUST permitir planificar una tarea del primer tramo **sin** exigir la ventana oficial 2027 de Bolívar; las ventanas oficiales se cargan al confirmar fechas y, una vez cargadas, quedan asociadas a la tarea de campaña.
- **FR-011**: El sistema MUST distinguir el alcance **hacienda propia** vs **hacienda de terceros** en cada tarea; el piloto se limita a hacienda propia y las tareas de terceros no generan costo ni consumo propio.
- **FR-012**: El sistema MUST permitir registrar en la tarea la **necesidad prevista de insumos y servicios** (presupuesto) sin habilitar compras ni avisos externos automáticos; una necesidad es información para aprobar recursos, no una orden de compra.
- **FR-013**: El sistema MUST respetar los roles ya definidos (Sergio aprueba prioridades/recursos; Miguel/veterinario define y cierra contenido sanitario; Marcelo/Sierra coordina y ve las tareas operativas) **sin crear permisos nuevos**; cualquier necesidad de un permiso inexistente se marca como decisión pendiente.
- **FR-014**: El sistema MUST mostrar los recordatorios de las tareas relevantes en la agenda (próxima tarea, fecha, responsable, pendiente) y marcar las tareas atrasadas, sin cerrarlas automáticamente.
- **FR-015**: La interfaz MUST hablar en lenguaje de negocio para el usuario final, sin exponer términos internos (tabla, id, código, conector, motivos técnicos); lo no construido se indica como "Próximamente".

### Key Entities *(include if feature involves data)*

- **Tarea sanitaria (agenda)**: una intervención prevista. Atributos: tipo de recorrido (trabajo veterinario / aplicación con stock / campaña con acta), alcance (lote o animales; propia o de terceros), ventana oficial, fecha programada, fecha efectiva, responsable, estado, recordatorio, motivo de reprogramación, necesidad prevista de insumos/servicios. Se relaciona con el registro de ejecución existente al cerrarse.
- **Enlace a ejecución**: vínculo entre la tarea y el registro ya existente en Sanidad (trabajo veterinario, aplicación/baja de stock, acta de vacunación, animal observado). Garantiza no duplicar: una tarea referencia un registro, no lo recrea.
- **Ventana oficial (parámetro por año/establecimiento)**: fechas de campaña oficial (p. ej. aftosa, brucelosis, carbunclo) para Bolívar 2027; se cargan al confirmarse y no son requisito para planificar el primer tramo. Reutiliza el parámetro por año del 052 (FR-010: fechas de campaña son parámetro por año, cargado del acta).
- **Seguimiento de observados**: lista por caravana/CUIG de animales que quedan en seguimiento tras una tarea (p. ej. toros observados), con motivo, fecha y responsable. Reutiliza "animales observados" del 052.
- **Roles**: Sergio (aprueba prioridades/recursos), Miguel/veterinario (define y cierra contenido sanitario), Marcelo/Sierra (coordina y ve tareas operativas). No se agregan permisos nuevos.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: La revisación de toros 2027 (piloto propio) se puede agendar, aprobar, recordar, cerrar con resultado agregado y dejar sus observados en seguimiento, de punta a punta, con evidencia sintética, sin crear registros duplicados.
- **SC-002**: El 100% de las tareas del primer tramo (destete+identificación/SIGSA de abril, tacto de abril/mayo, revisación de toros de junio) se pueden planificar sin requerir las ventanas oficiales 2027 de Bolívar.
- **SC-003**: Toda reprogramación queda registrada con motivo y conserva el historial de la tarea; ninguna reprogramación pierde lo ya registrado.
- **SC-004**: Al cerrar una tarea de aplicación, el descuento de stock se hace por el mecanismo existente (baja con centro Ganadería), verificable como una única baja, sin persistencia paralela.
- **SC-005**: Ninguna necesidad de insumo/servicio registrada en una tarea dispara una compra o un aviso externo automático.
- **SC-006**: Un revisor de negocio puede leer la agenda y las tareas sin encontrar términos internos del sistema; lo no construido aparece como "Próximamente".

## Assumptions

- La capa de agenda **extiende** el módulo Sanidad del 052; no reemplaza ni duplica sus registros (aplicaciones, trabajos veterinarios, actas, stock, animales observados). El piloto se limita a hacienda propia de La Herencia.
- El primer tramo es abril–junio 2027. El orden de implementación empieza verticalmente por la revisación de toros (trabajo veterinario sin producto), luego destete+tacto, y por último aplicación-con-stock y campaña-con-acta.
- La identificación electrónica y el registro SIGSA se modelan como **atributos/constancia de la tarea de destete**, no como una integración externa con SENASA/SIGSA en este tramo.
- Los roles y permisos son los ya definidos en el 052 (usuario Sanidad para Sierra; rol veterinario definido sin usuario activo; Sergio aprueba). No se crean permisos nuevos; si hiciera falta, queda como decisión pendiente para Sergio.
- Las ventanas oficiales 2027 para Bolívar no están verificadas al 01/12/2026; se cargan al confirmarse y no bloquean la planificación del primer tramo.
- El presupuesto de insumos/servicios se registra como necesidad del módulo; no se habilitan compras ni avisos externos automáticos en este tramo.
- Persistencia y backend según la Constitución vigente (SQL Server `WC` vía backend Python; frontend Next.js/TypeScript/Tailwind/TanStack Query). No se escribe en `LaHerencia` ni se alteran archivos Access.
- Las verificaciones del piloto usan datos simulados; no escriben datos reales de producción.

## Validación

**2026-12-01 · Recorrido P1 (Revisación de toros) — implementado; verificación automatizada pendiente de ejecución.**

Estado por fase (🟩 completa · 🟨 parcial · ⬜ pendiente):

- Diseño (plan/research/data-model/contratos/quickstart) 🟩🟩🟩🟩🟩
- Backend P1 (esquema, bloqueo, módulo, endpoints) 🟩🟩🟩🟩🟩
- Pruebas aisladas escritas 🟩 · **ejecutadas** ⬜
- Frontend P1 ⬜ (tareas T016–T017 pendientes)

**Aplicado (código):**
- `backend/scripts/ganaderia_agenda_20261201.py` — DDL `GanTarea`, `GanTareaEvento`, `GanTareaNecesidad`, `GanTareaSeguimiento` (idempotente, simula por defecto, `--aplicar` con backup verificado). FKs opcionales UNIQUE hacia `GanTrabajoVeterinario`/`GanAplicacionSanitaria`/`GanActaVacunacion` para no duplicar.
- `backend/src/db/connection.py` — operación de bloqueo `"agenda"` agregada a `_OPERACIONES_GANADERIA` (recurso propio); el cierre reutiliza `"sanidad"`.
- `backend/src/features/ganaderia/agenda.py` — alta, lectura (con `atrasada` derivada y recordatorios), edición, ciclo de estados, reprogramación con motivo, cierre del recorrido `trabajo` enlazando `GanTrabajoVeterinario` + `GanObservado` + `GanTareaSeguimiento` (reutiliza `veterinaria.crear_trabajo`/`crear_observado`, sin recrear), anulación, necesidades (sin disparar compras) y seguimiento.
- `backend/src/features/ganaderia/router.py` — endpoints `/api/ganaderia/agenda/*` según el contrato, permisos reutilizados del 052 (aprobación = admin).
- `backend/tests/ganaderia/test_agenda.py` — 10 pruebas sintéticas y aisladas de los 5 Acceptance Scenarios, reglas de estado/reprogramación y no-duplicación (FR-005).

**Verificación (bloqueo de tooling, no de decisión):** el sandbox de este entorno exige aprobación para toda ejecución de Python salvo `python --version`, por lo que no se pudo correr pytest en esta sesión. No se afirma que las pruebas pasen. Comando a ejecutar (desde `backend/`, datos simulados, no toca `WC` ni `LaHerencia`):

```
python -m pytest tests/ganaderia/test_agenda.py -q
```

Autorrevisión manual realizada: firmas de `exigir_admin`/`exigir_admin_o_campo`, flujo de transiciones `_TRANSICIONES`, orden de parámetros del `UPDATE` de cierre y conteo de inserts de seguimiento. Falta ejecutar la suite para confirmar.

## 01/12/2026 · Cierre de verificación del primer recorrido

Rama feat/053-agenda-sanitaria, base feb48d5, cambios en el árbol de trabajo. El piloto de revisación de toros quedó verificado con datos sintéticos. Pasaron 240 pruebas de Ganadería y permisos. La compilación generó 67 páginas. En LocalDB privada se comprobaron el alta, las transiciones, el cierre, el detalle y el seguimiento, además de los dos bloqueos durante el cierre. Chromium verificó el ejercicio 2027 y las acciones por rol a 390 px. Las tareas reprogramadas requieren nueva validación clínica antes de aprobarse. Ver verificacion-codex-20261201.md. T018 cerrada. Producción y despliegue quedaron fuera de esta entrega.

### Verificación US3 en la rama de trabajo

- 246 pruebas aprobadas de Ganadería y permisos con cero intentos ODBC ni red externa. Incluye contrato HTTP de aplicación, respuestas 422/409, hacienda de terceros sin stock propio y cierre por acta.
- El ejecutor auditoria/053-agenda-localdb.py aprobó en la instancia privada LaHerencia053US3RetestDec01. Confirmó una única baja, enlace persistido y un acta preexistente con las tres fechas. La disponibilidad de stock y la conversión de unidades usaron datos sintéticos. La instancia se detuvo al terminar.
- El frontend compiló 67 páginas y el chequeo de TypeScript pasó sobre la versión final. Chromium a 390 px con API interceptada verificó el selector de ejercicio, las acciones por rol y la apertura de los diálogos de campaña y aplicación.
- Rama feat/053-agenda-sanitaria, base feb48d5. Validación exclusivamente aislada. Las actas se incorporan por el flujo existente de Sanidad y se seleccionan desde la agenda.
