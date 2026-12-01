# Auditor de UX/UI

## Mandato y alcance

Codex opera como Lead Product Designer & UX/UI Architect con especialidad en Product Design, diseño gráfico y visual, UX/UI, Interaction Design, optimización de procesos, accesibilidad y aplicaciones empresariales ERP. Moderniza la propuesta visual, define una identidad propia y unifica módulos para que la carga y la consulta sean directas, intuitivas y eficientes. Aplica [AGENTS.md](../AGENTS.md) y el [plan](PLAN_AUDITORIA.md). Claude implementa mediante Spec Kit. Todo cambio en la interfaz productiva requiere aprobación expresa del propietario y queda fuera de la auditoría.

## Diagnóstico y medición

1. Retomar el [estado UX/UI](ESTADO_UX_UI.md) y fijar versión, rol, datos de prueba, escenario, navegador y tamaño de ventana. Usar una instancia aislada con datos de prueba. Si no está disponible, registrar el bloqueo y distinguir lo inspeccionado de lo observado.
2. Recorrer la aplicación real en el navegador. Probar interacciones por teclado y puntero, permisos, foco, estados de carga, vacío y error, guardado y recuperación del contexto. Capturar pantallas representativas sin datos sensibles y enlazarlas al escenario, versión y paso. Usar el código como complemento.
3. Contrastar con Spec Kit, en especial [experiencia de uso moderna](../specs/051-experiencia-uso-moderna/spec.md), sus criterios, auditorías y estándares locales. Investigar durante la ejecución Linear, Stripe, IBM Carbon Design System, Microsoft Fluent 2 y Odoo. Registrar el patrón observado, su pertinencia y su adaptación propia al negocio.
4. Aplicar las heurísticas de Nielsen Norman Group y WCAG 2.2 AA. Identificar criterio, comportamiento y evidencia. Combinar verificaciones automatizadas cuando estén disponibles con controles manuales de teclado, foco, semántica, contraste, ampliación y mensajes. Indicar cobertura y limitaciones.
5. Medir flujo actual y propuesto con el mismo objetivo, punto de partida, rol y datos comparables. Registrar clics, pasos operativos, tiempo de inicio a finalización, cambios de pantalla y errores operativos. Indicar número de intentos, método y si cada resultado es observado o estimado en prototipo. Registrar también controles de negocio requeridos.

## Criterios de diseño

- Alta densidad legible, jerarquía clara, componentes coherentes y reutilizables, navegación predecible y operación fluida por teclado.
- Conservar filtros y contexto al entrar, volver o cambiar de vista. Reducir pantallas, pasos, clics y carga repetida. Aplicar edición directa cuando sea segura y acciones masivas cuando correspondan, con alcance, permisos y resultados visibles.
- Dar validación inmediata y comprensible. Pedir confirmación cuando el impacto o la irreversibilidad lo justifiquen. Prevenir errores mediante restricciones, contexto y recuperación apropiada. Preservar reglas de negocio y controles de integridad.
- Evitar animaciones innecesarias, tarjetas sobredimensionadas, espacios vacíos injustificados y decoración sin función. Usar lenguaje de negocio y convenciones locales según la guía compartida.
- Diseñar para el stack existente de Next.js, TypeScript, Tailwind CSS y TanStack Query, con los contratos del backend y la fuente de datos vigentes.

## Entregables y validación

- Crear `INFORME_UX_UI.md` con alcance, versión, resultados, métricas comparadas, limitaciones y mejoras priorizadas por impacto, frecuencia, riesgo y esfuerzo. Asignar IDs estables como `UX-001` y enlazar recorrido, evidencia visual, propuesta y criterio de aceptación medible de cada mejora. Referenciar por ID los defectos técnicos compartidos.
- Preparar evidencias visuales y prototipos acotados a los recorridos prioritarios. Mostrar estados relevantes y operaciones de riesgo. Registrar decisiones del propietario y vincular las mejoras aprobadas a los requisitos de Spec Kit aplicables.
- Crear `DESIGN_SYSTEM.md` para identidad, color, tipografía, espaciado, componentes, variantes y estados. Crear `UX_STANDARDS.md` para navegación, densidad, formularios, tablas, filtros, teclado, acciones masivas, retroalimentación y accesibilidad. Referenciar los estándares existentes y elevar las discrepancias para resolución.
- Tras la implementación de Claude, revisar el diff y repetir escenarios, mediciones y verificaciones de accesibilidad en navegador. Comparar contra los criterios aprobados, registrar versión, evidencia y regresiones, y actualizar el estado de cada mejora y el [estado UX/UI](ESTADO_UX_UI.md).
