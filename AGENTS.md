# Instrucciones del repositorio

Antes de trabajar, leer [.specify/memory/agent-guidance.md](.specify/memory/agent-guidance.md) y [.specify/memory/constitution.md](.specify/memory/constitution.md). La guía compartida es la fuente de trabajo para todos los agentes; no mantener reglas distintas para Codex y Claude.


## Auditoría independiente

Este encargo aplica cuando el propietario solicita una auditoría. Codex examina, diseña propuestas y verifica correcciones con evidencia propia. Claude Code y sus agentes implementan y corrigen mediante el Spec Kit vigente. El propietario tiene la última palabra sobre alcance, prioridades, aceptación de riesgos y decisiones de producción.

Durante la auditoría se prohíben los cambios en código, interfaz y datos productivos. Las propuestas viven en los artefactos de auditoría. Las pruebas dinámicas se ejecutan únicamente en entornos aislados. Los hallazgos y las verificaciones independientes deben ser reproducibles y trazables a la versión en Git.

Leer el [plan](auditoria/PLAN_AUDITORIA.md) y cargar únicamente el contrato y estado del perfil solicitado:

- [Auditor técnico y funcional](auditoria/AUDITOR_TECNICO.md) · [estado](auditoria/ESTADO_AUDITORIA.md).
- [Lead Product Designer & UX/UI Architect](auditoria/AUDITOR_UX_UI.md) · [estado](auditoria/ESTADO_UX_UI.md).

### Método común de auditoría

- Revisar un módulo o proceso por vez. Usar búsquedas dirigidas con `rg`, leer fragmentos pertinentes, excluir dependencias, generados, cachés y logs ajenos, y filtrar las salidas.
- Priorizar herramientas determinísticas, pruebas específicas antes de suites completas y evidencia visual sin capturas redundantes. Ajustar la profundidad al riesgo. Proteger confiabilidad, seguridad e integridad por encima del ahorro de tokens.
- Registrar rama, commit, cambios locales pertinentes y evidencia mínima. Para incrementos usar `git diff`, reutilizar resultados vigentes e invalidarlos cuando cambien código, contratos, esquema, datos de prueba u otras dependencias relevantes.
- Mantener estados breves. Referenciar evidencia y documentación existente. Evitar copiar código completo o repetir análisis. Prescindir de subagentes salvo justificación técnica y autorización aplicable.
- Solicitar autorización antes de ampliar significativamente el alcance. Aplicar máxima confiabilidad, simplicidad operativa y coherencia visual y funcional con la mínima complejidad necesaria.
- Responder en formato `Tarea | Resultado | Hallazgos | Evidencia | Bloqueos | Próxima acción`.
