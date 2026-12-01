# Plan de auditoría independiente

## Punto de partida

El relevamiento de preparación identificó la Constitución y la guía en `.specify/memory/`, los requisitos y contratos por funcionalidad en `specs/`, el backend FastAPI en `backend/` y el frontend Next.js en `frontend/`. El repositorio incluye artefactos legados en `La Herencia*`, antecedentes en `docs/`, material visual en `design/` y una spec con auditorías UX locales en `specs/051-experiencia-uso-moderna/`. Usar estos antecedentes como referencias sujetas a verificación. La estimación del 90 % queda por contrastar contra requisitos y recorridos.

## Secuencia priorizada

| Orden | Etapa | Resultado esperado |
| --- | --- | --- |
| 1 | Relevamiento e inventario | Mapa acotado de módulos, procesos, requisitos, contratos, datos, pruebas y evidencias existentes. Identificar dependencias y responsables. |
| 2 | Versión y estado de Git | Rama, commit, cambios locales pertinentes y versión del entorno aislado. Identificar diferencias entre lo revisado, lo ejecutado y lo desplegado cuando haya evidencia. |
| 3 | Avance funcional real | Contrastar requisitos originales y criterios de aceptación con recorridos completos. Registrar cobertura y brechas por requisito. |
| 4 | Arquitectura e integridad de datos | Revisar contratos, vínculos, transacciones y flujos de escritura y recuperación. Priorizar riesgo de pérdida, duplicación y corrupción. |
| 5 | Reglas de negocio y cálculos | Conciliar muestras por moneda y corte. Verificar saldos, imputaciones, stock, costos, campañas y conversiones con fuentes independientes. |
| 6 | Auditoría funcional por módulos | Priorizar tesorería, bancos y tarjetas, cuentas y compras/ventas, stock e insumos y luego agricultura, campañas, costos y ganadería. Ajustar el orden por dependencias y riesgo. |
| 7 | Seguridad, performance y testing | Revisar controles defensivos, pruebas focalizadas, mediciones y recuperación en aislamiento. Documentar cobertura y brechas. |
| 8 | Auditoría visual y de experiencia | Observar recorridos en navegador, capturar evidencia y medir la base operativa con el contrato UX/UI. |
| 9 | Modernización y simplificación | Presentar prototipos, estándares, métricas propuestas y mejoras priorizadas para decisión del propietario. |
| 10 | Correcciones de Claude | El propietario prioriza. Claude implementa en Spec Kit y devuelve versión, requisitos, diff y evidencia de sus controles. |
| 11 | Verificación independiente | Codex contrasta criterios, reproduce comprobaciones seguras y verifica regresiones. Reabrir hallazgos o devolverlos al paso 10 según evidencia. |
| 12 | Dictamen final | Publicar el dictamen técnico con alcance y limitaciones, enlazar el informe UX/UI y dejar identificados riesgos, pendientes y decisiones del propietario. |

Iniciar cada perfil con un tramo acotado de las etapas 1 y 2. El perfil UX/UI continúa en la etapa 8 cuando estén fijados el entorno y los recorridos. Registrar bloqueos y continuar con verificaciones independientes que puedan hacerse dentro del alcance. Atender hallazgos críticos cuando aparezcan. Al terminar cada tramo, actualizar únicamente el estado del perfil y enlazar evidencia, requisitos y hallazgos en sus documentos de origen.
