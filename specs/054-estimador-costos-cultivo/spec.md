# Feature Specification: Estimador de costos de implantación por cultivo

**Feature Branch**: `054-estimador-costos-cultivo`

**Created**: 2026-12-10

**Status**: Draft

**Input**: User description: "Módulo estimador de costos de implantación por cultivo y campaña, en dólares: foto a una fecha de corte con lo hecho y valuado, lo hecho sin valuar y lo pendiente estimado sobre campañas anteriores; exportable para pedir cotización de seguro." (Sergio, 10/12/2026, a partir de la estimación de la Soja primera 2026/27).

## Origen y decisiones de Sergio (10/12/2026)

- Hacía falta el costo total de implantación de la Soja primera 2026/27 para cotizar el seguro de costos. El cálculo a mano dio US$ 32.489, o 369,2 US$/ha sobre 88 ha ([auditoria/costo-implantacion-soja1-2026-27-20261210.md](../../auditoria/costo-implantacion-soja1-2026-27-20261210.md)).
- La estimación se hace **en dólares**.
- El seguimiento agrícola (La Esperanza) se incluye **completo**: 12 cuotas por ciclo, de septiembre a agosto.
- Lo pendiente se estima **en base a las campañas pasadas** del mismo cultivo.
- Una orden de siembra con varios cultivos puede estar **cumplida parcialmente**: no se marca ejecutada hasta que se siembra todo, pero lo ya sembrado cuenta como hecho.
- Un trabajo con orden ejecutada (por ejemplo, el post-emergente de la orden 167) es **hecho**, aunque falte su factura. Nunca se estima como pendiente.
- Criterio agronómico: el agente `agricultural-production-specialist` (.github/agents/05). Coberturas: `agricultural-insurance-specialist` (11).

### Ampliación 10/12/2026 (tras /speckit-analyze, aprobada por Sergio)

- El agente agrícola genera una **plantilla teórica de implantación por cultivo** ([plantillas-teoricas.md](plantillas-teoricas.md)). El avance de la campaña se contrasta contra esa plantilla para establecer qué está hecho y qué está pendiente. Las campañas pasadas ponen el **costo** de cada etapa, no la lista de etapas.
- La salida es un **informe con formato profesional** que se abre en una pestaña propia del navegador y puede descargarse como **PDF (generado en el servidor)** o **Excel** cuando el usuario lo pide.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Foto del costo de implantación de un cultivo (Priority: P1)

Sergio elige un cultivo, una campaña y una fecha de corte (hoy, por defecto). El sistema arma el costo total de implantación en dólares, en tres bloques: **A. Hecho y valuado**, **B. Hecho sin valuar** y **C. Pendiente estimado**. Muestra el total y el costo por hectárea, y cada renglón dice de dónde sale: factura, orden, tarifa o campaña de referencia.

**Why this priority**: es lo que hoy hace falta para pedir la cotización del seguro, y hoy se arma a mano.

**Independent Test**: pedir Soja primera 2026/27 al 10/12/2026 y obtener US$ 32.489 ± 1% (369 US$/ha), con los mismos bloques del caso de referencia.

**Acceptance Scenarios**:

1. **Given** costos ya imputados al cultivo y campaña, **When** se pide la foto, **Then** el bloque A muestra por rubro el mismo total en dólares que la pantalla Costo por cultivo/campaña.
2. **Given** una pulverización con orden ejecutada y sin factura del contratista, **When** se pide la foto, **Then** el bloque B la valúa como superficie del cultivo en la orden × última tarifa facturada por ese contratista para esa labor, pasada a dólares al BNA del día, e indica la tarifa y la factura de donde salió.
3. **Given** una orden de siembra cumplida parcialmente con la siembra del cultivo ya facturada, **When** se pide la foto, **Then** esa siembra cuenta como hecha y no aparece como pendiente.
4. **Given** el seguimiento agrícola con 4 de 12 cuotas facturadas, **When** se pide la foto, **Then** el bloque C suma 8 cuotas al valor en dólares de la última cuota facturada, en la parte que le corresponde al cultivo.
5. **Given** un cultivo todavía no sembrado, **When** se pide la foto, **Then** el costo por hectárea usa la superficie planificada y lo indica.

---

### User Story 0 - Avance de la campaña contra la plantilla teórica (Priority: P1)

Para un cultivo y una campaña, el sistema muestra la plantilla teórica de implantación etapa por etapa. Cada etapa tiene un estado: **Cumplida**, **Parcial**, **Pendiente**, **No aplica** o **Condicional sin disparar**. Junto al estado va la evidencia: orden, fecha, superficie, insumos y factura.

**Why this priority**: sin saber qué está hecho y qué falta, no se puede estimar el costo total. Además, una etapa que nunca se hizo en campañas pasadas igual tiene que aparecer si la plantilla la prevé.

**Independent Test**: Soja primera 2026/27 al 10/12/2026 muestra el barbecho y la presiembra cumplidos (órdenes 150, 153 y 162), la siembra cumplida (factura Santos 00001-00000085, aunque la orden 168 sigue Planificada por los otros cultivos), el post-emergente cumplido (orden 167), la protección R3–R5 condicional (sin disparar, incluida en el total por defecto) y el seguimiento parcial (4 de 12 cuotas).

**Acceptance Scenarios**:

1. **Given** una etapa con su evidencia dentro de la ventana de la plantilla, **When** se arma el avance, **Then** la etapa figura Cumplida y muestra la evidencia.
2. **Given** una etapa hecha en solo una parte de la superficie del cultivo, **When** se arma el avance, **Then** figura Parcial con las hectáreas hechas y las faltantes.
3. **Given** una etapa condicional, como un insecticida por umbral, **When** no hay evidencia y su ventana no terminó, **Then** figura "Condicional", se estima aparte y el usuario la puede incluir o excluir.
4. **Given** una evidencia que no encaja en ninguna etapa de la plantilla, **When** se arma el avance, **Then** aparece como "Fuera de plantilla", con su costo dentro de lo hecho.

---

### User Story 2 - Pendiente estimado pasada por pasada sobre campañas anteriores (Priority: P1)

Para cada etapa **Pendiente** o **Parcial** de la plantilla, el sistema estima el costo con lo que costó esa misma etapa en las campañas anteriores del cultivo. Si una etapa no tiene antecedentes, queda "sin referencia" y se carga a mano. Cada pasada se valúa con el costo promedio en dólares por hectárea de esas campañas (productos más labor, la labor a la tarifa vigente).

**Why this priority**: sin el pendiente, la foto no sirve para asegurar el costo del cultivo.

**Independent Test**: en Soja primera 2026/27 al 10/12 el sistema propone solo "fungicida + insecticida (feb–mar)" por unos 36,6 US$/ha, basado en 25/26, 23/24 y 22/23. No propone post-emergente, porque ya está ejecutado (orden 167).

**Acceptance Scenarios**:

1. **Given** campañas de referencia con pasadas posteriores a la siembra, **When** se estima, **Then** cada pasada propuesta muestra las campañas usadas, el costo de cada una y el promedio.
2. **Given** una pasada típica que en esta campaña ya tiene orden ejecutada, **When** se estima, **Then** no se propone.
3. **Given** que ninguna campaña anterior tiene datos del cultivo, **When** se estima, **Then** el sistema lo informa y deja cargar pasadas a mano.

---

### User Story 3 - Ajustar la estimación y guardarla (Priority: P2)

Sergio puede elegir las campañas de referencia, quitar o agregar pasadas pendientes y corregir su costo por hectárea. Puede guardar la foto con fecha y comentario, y volver a abrirla después.

**Why this priority**: el promedio histórico es un punto de partida. Sergio conoce el plan real de la campaña.

**Independent Test**: quitar una campaña de referencia, agregar una pasada manual de 20 US$/ha, guardar y volver a abrir: los totales coinciden.

**Acceptance Scenarios**:

1. **Given** una foto calculada, **When** Sergio cambia las campañas de referencia, **Then** el bloque C se recalcula.
2. **Given** una pasada agregada a mano, **When** se guarda, **Then** queda marcada como "manual" en la foto guardada.
3. **Given** fotos guardadas, **When** se consulta la lista, **Then** se ven fecha, cultivo, campaña, total y US$/ha de cada una.

---

### User Story 4 - Informe profesional en pestaña, con PDF y Excel a pedido (Priority: P1)

Desde la foto, "Ver informe" abre una pestaña nueva del navegador con un informe de formato profesional, con estas secciones:

1. Encabezado: establecimiento, cultivo, campaña, superficie, fecha de corte y cotización usada.
2. Resumen ejecutivo: total en US$, US$/ha y la composición hecho / sin valuar / pendiente.
3. Avance contra la plantilla teórica, etapa por etapa, con estado y evidencia.
4. Costos por bloque y rubro.
5. Detalle del pendiente, con sus campañas de referencia.
6. Notas, supuestos y fuentes.

En el informe hay dos botones: **Descargar PDF**, que genera el archivo en el servidor, y **Descargar Excel**. Sirve para pedir la cotización de la cobertura de costos.

**Why this priority**: es el uso final del número, frente a la aseguradora.

**Independent Test**: abrir el informe de Soja primera 2026/27 y descargar el PDF y el Excel. Los tres (pestaña, PDF y Excel) muestran los mismos totales y estados.

**Acceptance Scenarios**:

1. **Given** una foto, **When** se pide el informe, **Then** se abre en una pestaña nueva, sin menús de la aplicación y con formato de página A4.
2. **Given** el informe abierto, **When** se pulsa Descargar PDF, **Then** el servidor genera un archivo con nombre "Costo implantación – <Cultivo> <Campaña> – <fecha>.pdf" y el mismo contenido.
3. **Given** el informe abierto, **When** se pulsa Descargar Excel, **Then** se descarga un .xlsx con las hojas Resumen, Avance, Costos y Pendiente, con números y no textos.
4. **Given** cualquier formato, **Then** no aparecen identificadores internos y los números siguen el formato del sistema.

---

### User Story 5 - Todos los cultivos de una campaña (Priority: P3)

Una vista resume las fotos de todos los cultivos de la campaña (Soja primera y segunda, Maíz y Maíz diferido, Girasol, Trigo y Sorgo), con el total por cultivo y el total general.

**Why this priority**: sirve para asegurar o planificar toda la campaña, pero se puede armar cultivo por cultivo.

**Independent Test**: la suma de la vista coincide con la suma de las fotos individuales.

**Acceptance Scenarios**:

1. **Given** una campaña con 4 cultivos, **When** se abre la vista, **Then** se ven 4 filas más el total, y cada fila abre la foto del cultivo.

### Edge Cases

- **Factura de labor que mezcla cultivos o lotes:** solo cuenta la parte imputada al cultivo. Ya está resuelta en el bloque A.
- **Orden ejecutada con factura parcial:** solo va al bloque B la superficie no facturada.
- **Contratista sin tarifa histórica para la labor:** el renglón queda "sin valuar", a la vista y pidiendo una tarifa; no se usa cero en silencio.
- **Sin cotización BNA del día:** se usa la última disponible y se muestra su fecha.
- **Campaña de referencia anómala** (por ejemplo, Trigo 25/26 no sembrado o Sorgo 2023/24 en 679 US$/ha): se puede excluir. La exclusión queda registrada.
- **Insumo aplicado sin precio** (sin factura vinculada): se valúa al último precio en dólares del producto y se marca.
- **Fecha de corte en el pasado:** solo cuenta lo hecho hasta esa fecha.
- **Seguimiento agrícola repartido entre cultivos:** las cuotas futuras se reparten en la misma proporción que la última cuota. En lotes de doble cultivo, la cuota de esas hectáreas va 50% al trigo y 50% a la soja segunda.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El sistema MUST calcular, para un cultivo, una campaña y una fecha de corte, el costo de implantación en dólares, separado en A (hecho y valuado), B (hecho sin valuar) y C (pendiente estimado).
- **FR-002**: El bloque A MUST salir del mismo cálculo de costos de la pantalla Costo por cultivo/campaña (implantación). No es un cálculo paralelo.
- **FR-003**: El bloque B MUST incluir las órdenes ejecutadas hasta la fecha de corte que no tengan factura de contratista para esa superficie, y los insumos aplicados sin precio.
- **FR-004**: Las labores del bloque B MUST valuarse a la última tarifa facturada por el mismo contratista para el mismo tipo de labor. Si no hay, a la última tarifa de esa labor de cualquier contratista, marcada así.
- **FR-005**: Las conversiones a dólares MUST usar el tipo de cambio del comprobante para lo facturado y la cotización BNA del día (o la última disponible, con su fecha) para lo no facturado.
- **FR-006**: El bloque C MUST tomar las etapas en estado Pendiente o Parcial de la plantilla teórica (FR-017). El costo por hectárea de cada etapa MUST derivarse de las campañas de referencia, agrupando sus órdenes por momento del ciclo relativo a la siembra. Las etapas sin antecedentes quedan "sin referencia" y se valúan a mano.
- **FR-007**: Por defecto, las campañas de referencia MUST ser las 3 últimas campañas cerradas del mismo cultivo con superficie sembrada. El usuario MUST poder cambiarlas.
- **FR-008**: El costo de cada pasada pendiente MUST ser el promedio en dólares por hectárea de los productos en las campañas de referencia, más la labor a la tarifa vigente.
- **FR-009**: El seguimiento agrícola MUST incluirse completo: cuotas del ciclo aún no facturadas × valor de la última cuota en dólares × participación del cultivo.
- **FR-010**: El costo por hectárea MUST calcularse sobre la superficie sembrada. Si todavía no se sembró, sobre la planificada, indicándolo.
- **FR-011**: Cada renglón MUST mostrar su origen en lenguaje del usuario: factura (proveedor y número), orden (número y fecha), tarifa usada o campañas de referencia.
- **FR-012**: El usuario MUST poder quitar, agregar y editar pasadas pendientes, y guardar la foto con fecha, comentario y autor. Las fotos guardadas no cambian aunque después cambien los datos.
- **FR-013**: El sistema MUST presentar la foto como un informe profesional en una pestaña propia del navegador (US4). Desde ahí, a pedido del usuario, MUST generar en el servidor un PDF y un Excel con el mismo contenido y totales, con los formatos de número y moneda del sistema.
- **FR-014**: El sistema MUST ofrecer un resumen de todos los cultivos de una campaña.
- **FR-015**: La pantalla MUST NOT mostrar identificadores internos y MUST respetar los permisos de solo lectura existentes.
- **FR-016**: El cálculo MUST NOT modificar costos, órdenes ni imputaciones. Es solo lectura, salvo la foto guardada.
- **FR-017**: Cada cultivo MUST tener una plantilla teórica de implantación, propuesta por el agente agrícola y aprobada por Sergio. Cada etapa tiene código, momento del ciclo, ventana relativa a la siembra (o en meses), labor, familias de insumos, si es obligatoria o condicional (con su disparador) y el criterio de evidencia que la da por cumplida.
- **FR-018**: El sistema MUST contrastar la campaña contra la plantilla y asignar a cada etapa uno de estos estados: Cumplida, Parcial (con hectáreas hechas y faltantes), Pendiente, Condicional o No aplica, con su evidencia. Las órdenes que no encajan en ninguna etapa se muestran como "Fuera de plantilla".
- **FR-019**: Las etapas condicionales sin disparar MUST **sumar al total por defecto**, porque se asegura el escenario completo (Sergio, 10/12, opción a). Se muestran identificadas como condicionales y el usuario puede excluirlas; en ese caso el informe lo indica.
- **FR-020**: Las plantillas MUST estar versionadas. Una foto guardada registra la versión de plantilla con que se calculó.

### Key Entities

- **Plantilla de cultivo:** cultivo, versión, fecha de aprobación, aprobada por.
- **Etapa de plantilla:** código, orden, nombre, momento del ciclo, ventana, labor, familias de insumos, obligatoria/condicional (con disparador) y criterio de evidencia.
- **Avance de etapa:** la etapa, su estado, las hectáreas hechas y faltantes, la evidencia (orden, fecha, insumos, factura) y su costo en el bloque A o B.

- **Foto de costo:** cultivo, campaña, fecha de corte, superficie (sembrada o planificada), cotización usada, total y US$/ha, comentario, autor y fecha de guardado.
- **Renglón de foto:** bloque (A/B/C), rubro, descripción, superficie, US$ y US$/ha, origen (factura, orden, tarifa, campañas o manual).
- **Pasada típica:** cultivo, momento del ciclo, rubros que incluye, costo por campaña de referencia y promedio.
- **Tarifa de labor:** contratista, labor, precio por ha, moneda, factura de origen y fecha (se deriva de las facturas).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: La foto de Soja primera 2026/27 al 10/12/2026, con los valores por defecto (condicionales incluidas), da US$ 32.489 ± 1% (369,2 US$/ha) sin trabajo manual.
- **SC-002**: Sergio obtiene la foto de cualquier cultivo en menos de 1 minuto, contra horas de armado manual.
- **SC-003**: El 100% de los renglones muestra su origen. Ningún número aparece sin explicación.
- **SC-004**: El 0% de los trabajos con orden ejecutada aparece como pendiente.
- **SC-005**: El documento exportado alcanza para pedir la cotización a la aseguradora sin rehacerlo a mano.
- **SC-006**: En Soja primera 2026/27 al 10/12/2026, el estado de cada etapa coincide con lo que Sergio sabe que se hizo: 100% de acierto en el caso de referencia.
- **SC-007**: El informe en pestaña, el PDF y el Excel muestran exactamente los mismos totales y estados.

## Assumptions

- "Implantación" es lo que ya define la pantalla de costos (clasificación de implantación): excluye cosecha, flete, comercialización y arrendamiento.
- El seguro agrícola ya contratado para la campaña no forma parte del costo a asegurar.
- Las tarifas de labor se deducen de las facturas de los contratistas. No se crea un tarifario aparte.
- El momento del ciclo de cada orden se deduce de su fecha respecto de la siembra del cultivo y de sus insumos (herbicida, fungicida, insecticida, fertilizante).
- Cultivos cubiertos: Soja primera, Soja segunda, Maíz, Maíz diferido, Girasol, Trigo y Sorgo.
- Asegurabilidad (Sergio, 10/12): el sorgo, la avena y las pasturas **no se aseguran**. El sorgo sigue en el estimador, pero su informe no se presenta como base para pedir una cotización de seguro. La pastura queda fuera por ahora. Estas estimaciones también van a alimentar la futura sección de flujo de caja y requerimientos financieros, que todavía no está diseñada.
- Las plantillas las propone el agente `agricultural-production-specialist` a partir de la práctica real del campo (órdenes 2022–2026) y de fuentes técnicas (INTA, MAGyP). Sergio las aprueba. Se revisan al cerrar cada campaña y la revisión crea una versión nueva.

## Decisión 10/12/2026 (Sergio)

- Alcance solo para cultivos en curso: campaña vigente (ciclo sep–ago que no terminó) y sin cosecha registrada. No se consultan cultivos cosechados ni campañas anteriores (las anteriores solo se usan como referencia para estimar lo pendiente). Las fotos guardadas sí se pueden reabrir.
- La pestaña "Toda la campaña" (US5 / T036) no se hace.
- Revisión del agente 11 (seguros), respuestas de Sergio: el seguimiento agrícola es costo variable y va incluido; la protección posterior a la siembra está incluida en los costos; no se agrega bloque "Datos del riesgo". Sí habrá una versión para aseguradora basada en el plano de lotes que ya se usó para cotizar el girasol 26/27 (Dropbox/La Herencia/Planos/Seguros/Plano Lotes Girasol 26-27.pdf).
- Barbechos: se hacen siempre antes de la siembra; nunca pueden quedar pendientes una vez sembrado el cultivo.
