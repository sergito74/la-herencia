# Instrucciones compartidas para agentes

Este documento es la guía común de trabajo para Claude Code, Codex y cualquier otro agente que trabaje en el repositorio. `AGENTS.md` y `CLAUDE.md` solo indican a cada herramienta que lea esta guía; las reglas del proyecto se mantienen aquí y en la Constitución, no se copian entre archivos de agente.

## Autoridad y contexto

1. Seguir la instrucción más reciente del usuario.
2. Tratar `.specify/memory/constitution.md` como norma de arquitectura y seguridad.
3. Para una funcionalidad, usar como fuente funcional su `spec.md` y los contratos/modelos/decisiones de la misma carpeta `specs/NNN-*/`.
4. Antes de editar, leer esta guía, la documentación relevante y el código actual. Consultar en `memory.md` solo las secciones pertinentes cuando se necesiten antecedentes; no cargar toda la memoria histórica por rutina. La memoria puede estar desactualizada y no prevalece sobre la Constitución ni sobre una aclaración posterior del usuario.
5. Si código, memoria y especificación discrepan, no ocultar la discrepancia: señalarla y actualizar los documentos afectados en el mismo cambio cuando el alcance lo permita.

## Bases de datos y archivos Access

- `WC` es la base de producción del sistema (desde el corte del 25/09/2026, según la Constitución v1.4.0). Es donde van las escrituras de la aplicación y del trabajo de las tareas. No pedir autorización de nuevo para cada escritura normal sobre `WC` cuando la tarea del usuario ya la implique, pero tomar un respaldo verificado antes de cualquier cambio de esquema o escritura masiva, y no dejar que las pruebas automáticas escriban datos reales (usar datos simulados).
- La base SQL Server `LaHerencia` está congelada: no se escribe en ella, no se ejecutan DDL, migraciones ni pruebas con efectos secundarios, y la aplicación no se configura para usarla. Solo se permiten lecturas puntuales de verificación, con justificación explícita.
- El paso desde `WC` a la base `LaHerencia` ya ocurrió en sentido inverso (se congeló `LaHerencia`): no existe una "puesta en marcha futura" pendiente. Cualquier cambio de sistema de registro vuelve a requerir una decisión explícita del usuario, un respaldo y un plan de restauración.
- Los archivos Access locales pertenecen al sistema que sigue en uso. Son artefactos protegidos: no borrarlos, reemplazarlos, modificar sus datos ni ejecutar scripts que los alteren. Su eventual retiro requiere una decisión posterior del usuario.
- La aplicación nueva usa SQL Server a través del backend Python. No agregar una conexión directa del navegador a SQL Server, nuevas dependencias de Access, ni persistencia paralela.

## Forma de trabajar con Spec Kit

- Claude y Codex usan el mismo Spec Kit, las mismas carpetas `specs/`, la misma Constitución y el mismo Git. No iniciar una metodología paralela para uno de los agentes.
- Para trabajo funcional, respetar la fase de Spec Kit que corresponda (`specify`, `clarify`, `plan`, `tasks`, `analyze`, `implement`, `converge`). No regenerar una especificación aprobada solo por preferencia del agente.
- Antes de implementar, leer `spec.md`, `plan.md`, `tasks.md` y los documentos existentes de `research.md`, `data-model.md`, `contracts/`, `quickstart.md` y `checklists/`.
- En `/speckit-implement`, continuar desde el estado real de `tasks.md` y del código. Revisar `git status` y los cambios locales antes de tocar archivos. Preservar trabajo existente de Claude/Codex; no descartar ni sobrescribir cambios ajenos.
- Marcar una tarea como terminada solo cuando el código/documentación pedido esté presente y las verificaciones requeridas para esa tarea se hayan completado. No confundir checklist de calidad de una especificación con checklist de implementación.
- Mantener juntas la especificación y su implementación: si una decisión cambia, actualizar la spec/contrato/plan/tareas afectados. No declarar un módulo terminado por la sola existencia de código.

## Colaboración entre Codex y Claude Code

- Ambos agentes trabajan sobre este repositorio y continúan las mismas tareas de `specs/`; las conversaciones de una herramienta no se transfieren automáticamente a la otra.
- El usuario elige indistintamente Codex o Claude Code según su conveniencia, sobre la misma carpeta del proyecto. No imponer turnos, roles fijos, una entrega formal ni un commit como requisito para cambiar de herramienta.
- Antes de retomar, comprobar la rama, `git status` y el diff existente, y leer la spec y las tareas de la funcionalidad. No atribuirse cambios previos ni asumir que están terminados.
- Mantener el contexto útil en los archivos compartidos durante el trabajo: decisiones funcionales en spec/plan/contratos, avance y pendientes en `tasks.md`, y verificaciones en el documento de validación de la funcionalidad cuando exista. No depender de la conversación privada de una herramienta para que la otra pueda continuar.
- Recordatorio explícito de Sergio (22/10/2026): todo el trabajo debe quedar registrado para que Claude o Codex puedan continuarlo. Actualizar el registro durante cada tramo: acciones ejecutadas, respuestas y autorizaciones del usuario, fuentes y evidencias, hallazgos, correcciones de hipótesis, verificaciones y pendientes. Distinguir lo propuesto de lo aplicado; indicar rutas de informes y archivos locales de respaldo. No dejar la única copia del contexto en el chat ni en un HTML de `backups/`.
- No exigir `handoff.md`; si ya existe, usarlo como contexto auxiliar y contrastarlo con el código y Git.
- Si hay actividad simultánea, preservar los cambios del otro agente y volver a leer los archivos antes de editarlos. Ante una colisión concreta sobre el mismo archivo o una operación Git que afecte trabajo activo, coordinar ese conflicto puntual con el usuario. Las carpetas Git independientes (worktrees) son una opción para aislar trabajo paralelo, no un requisito para elegir herramienta; tampoco aíslan SQL Server.
- La revisión cruzada puede repartirse entre Codex y Claude según la tarea; no hay una especialidad fija por herramienta. Estas reglas no autorizan invocar al otro agente, publicar, hacer push ni integrar ramas sin el alcance solicitado por el usuario.

## Conciliación con resúmenes de proveedores

- Premisa general aprobada por Sergio (20/10/2026): cuando exista resumen de cuenta del proveedor, el sistema debe reproducir ese libro al mismo corte: documentos, créditos, recibos, aplicaciones, tipos de cambio, fechas y saldos separados por moneda. No imponer FIFO, capacidad histórica errónea ni conversiones genéricas sobre una aplicación documentada por el proveedor.
- Contrastar cada movimiento con comprobantes y registrar discrepancias. Conservar importes fiscales de los originales y movimientos bancarios reales; si difieren del resumen, reproducir la valuación/aplicación externa mediante los mecanismos de conciliación, con fuente y auditoría, sin falsificar el documento ni inventar un ajuste para cerrar en cero. Las diferencias internas son pendientes de registro/valuación, no deuda nueva por defecto.
- Separar cuenta corriente de resultados: una compra o gasto exclusivamente en pesos puede tener costo económico convertido a dólares para el cultivo, sin modificar el libro del proveedor en dólares. No marcar un gasto real como diferencia de cambio para lograr esta separación. Aplicar igual criterio al pago y sus retenciones.
- FIFO es un recurso para lo no respaldado por aplicaciones externas; preservar las imputaciones documentadas. Si falta resumen o cobertura de un período, explicitarlo y usar la evidencia disponible sin atribuir al proveedor un saldo o aplicación no comprobados. Esta premisa no habilita contactos, envíos de correo ni escrituras en portales sin autorización.

## Arquitectura y calidad

- Antes de validar resultados por campaña o cerrar una conciliación con imputaciones productivas, ejecutar la auditoría de vínculos descrita en `specs/036-revision-sistematica-cuentas/auditoria-campanias.md`. Tener texto de campaña no sustituye el identificador; revisar candidatos sin reasignar automáticamente No Aplica ni partidas ambiguas.

- Stack objetivo: Python + FastAPI, SQL Server, Next.js + TypeScript, Tailwind CSS y TanStack Query, según la Constitución vigente.
- Organizar el backend por módulos en `backend/src/features/` y el frontend por rutas/componentes/servicios en `frontend/src/`, siguiendo el patrón existente del módulo más cercano.
- Las consultas SQL deben usar parámetros, objetos conocidos y límites apropiados. Mantener los resguardos centrales de conexión; nunca construir SQL ejecutable con datos libres del usuario.
- Cada cambio debe ser acotado, revisable y reversible; preservar los cambios locales sin commit y evitar refactors ajenos al alcance.
- Añadir o ejecutar verificaciones solo cuando el usuario o la tarea activa lo pida o lo requiera expresamente. No afirmar que algo fue probado si no se ejecutó.
- **Interfaz sin cosas internas (Sergio, 27/10/2026, premisa fundamental de todo el sistema):** las pantallas son para el usuario final. No mostrar términos ni estados internos (conector, código, tabla, id, "solo bóveda", motivos técnicos, nombres de procesos). Lo que es del backend se resuelve en el backend; la pantalla solo pide lo que necesita del usuario (un dato, una autorización, una contraseña) o le informa un resultado en palabras de negocio. Si algo todavía no está hecho del lado del sistema, decir "Próximamente" y nada más. Aplica también a lo que se le explica a Sergio en el chat.
- **Sin avisos de procesos internos (Sergio, 11/12/2026, regla repetida — aplicar sistemáticamente):** lo que el sistema hace solo (propagaciones, vínculos automáticos, conciliaciones, recálculos) NO se anuncia en pantalla con avisos, recuadros ni banners. El resultado se ve en el dato mismo (la orden figura Pagada, el saldo cambia). Solo llega al usuario lo que requiere una decisión suya, y eso va a la lista de revisión correspondiente, no como aviso en cada pantalla. Antes de agregar cualquier aviso, preguntarse: ¿el usuario tiene que hacer algo con esto? Si no, no va.
- No instalar dependencias, publicar, hacer push, modificar datos fuera de `WC` ni ejecutar acciones destructivas salvo que el usuario lo solicite explícitamente.

## Uso eficiente de recursos

- Para consultas autorizadas a portales y correo local, consultar `.specify/memory/local-access.md` antes de afirmar que falta acceso o pedir instalaciones; documenta las vías verificadas de Chromium y Outlook.

- Trabajar con el alcance concreto pedido. Buscar primero rutas y símbolos relevantes y leer fragmentos acotados; ampliar la exploración solo si falta información para resolver la tarea.
- Reutilizar información ya leída en la sesión mientras siga vigente. Volver a leer archivos si cambiaron o si hay indicios de actividad de otro agente, sin repetir por rutina la exploración completa.
- No lanzar subagentes ni revisiones adicionales salvo pedido explícito del usuario o requisito aplicable de la tarea. No regenerar fases de Spec Kit ya resueltas.
- Ejecutar las verificaciones mínimas útiles exigidas por la Constitución y la tarea. Una vez que pasan, no repetirlas ni ampliar a toda la aplicación sin cambios nuevos, fallos o una duda concreta.
- Mantener breves las respuestas y salidas de herramientas. Evitar volcados completos de archivos grandes, registros y diffs si bastan búsquedas o fragmentos.

## Comunicación

- **Barras de avance en colores visibles en el chat (Sergio, 30/11/2026):** al comienzo de cada actualización e informe de seguimiento, mostrar una barra de emojis por indicador, en líneas separadas. Usar 🟩 para completas o cerradas, 🟨 para parciales y ⬜ para pendientes o sin iniciar. Ejemplo: **Sanidad** 🟩🟩🟩🟩🟩🟩🟩🟩⬜⬜ · 11 de 14 (79 %). Insertar los emojis directamente en el mensaje, con sus recuentos. El tablero HTML puede enlazarse como complemento.
- Presentar los informes en formato vertical, con títulos breves, un campo por bloque y listas cortas que entren en el ancho del chat. En auditoría, conservar el orden Tarea, Resultado, Hallazgos, Evidencia, Bloqueos y Próxima acción como secciones apiladas. Evitar tablas anchas y filas con campos separados por barras verticales.

- Hablar con el usuario en español claro y coloquial. Explicar términos técnicos con palabras sencillas la primera vez.
- Informar discrepancias, decisiones asumidas, riesgos concretos y verificaciones realizadas. No esconder incertidumbre ni convertir una inferencia en un hecho.

- Conciliaciones de cuentas (036): antes de seguir, leer `specs/036-revision-sistematica-cuentas/avance-conciliaciones-20261021.md` (reglas acordadas con Sergio para cuentas en dólares, cierre al centavo contra el proveedor, cuentas cerradas y pendientes en orden).

- **Access solo como referencia (Sergio, 21/10/2026):** Access ya no es base ni prueba de cierre (tiene errores estructurales, p. ej. sumaba US$ como pesos). La fuente de verdad es el sistema; las cuentas se cierran contra el proveedor u organismo (portal, resumen, aviso de deuda). Access sirve solo para buscar documentos o historia faltante.

- **Umbral de $300 (Sergio, 27/10/2026):** solo relativiza cuentas cuyo saldo total es menor a $300. No justifica diferencias contra proveedores/portales, saldos residuales ni redondeos: las cuentas se concilian al centavo.
