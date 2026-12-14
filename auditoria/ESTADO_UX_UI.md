# Estado de auditoría UX/UI

- **Versión auditada.** Pendiente. Referencia del relevamiento preparatorio en `main`, commit `acaef003e77b70f9f3202cd1fa6c1129e98eeb3f`.
- **Módulos revisados.** Ninguno.
- **Resultados relevantes.** Identificados los antecedentes de experiencia de uso en `specs/051-experiencia-uso-moderna/`.
- **Pendientes.** Fijar versión, entorno aislado, rol de prueba y primer recorrido.
- **Decisiones aprobadas.** Codex diseña y valida. Los cambios en la interfaz productiva requieren aprobación expresa e implementación de Claude.
- **Bloqueos.** Ninguno identificado para el relevamiento inicial. Disponibilidad del entorno aislado pendiente de comprobación.
- **Próxima tarea.** Identificar la versión y relevar un recorrido prioritario en navegador cuando se compruebe el aislamiento.

## Reanudación · 03/12/2026

- **Base de revisión.** `main` y `origin/main` en `94ae6d9`; cambio local en `launcher/LaHerencia.ps1` excluido. El alcance incluye Ganadería 052 y Sanidad 052/053. Esta revisión fue documental y estática.
- **Evidencia reutilizable.** Los controles versionados de pantalla 052 y 053 cubren partes de cierre, conciliación, carga móvil y agenda. La [revisión operativa 2027](../specs/053-agenda-sanitaria/tablero/revision-operativa-20261203.md) registra tres roles a 390 y 1280 px. Quedan pendientes el recorrido UX formal, accesibilidad y métricas comparables.
- **Próximo recorrido.** Campo, Tablero 2027 → Agenda → aplicación sintética → vuelta, a 390 px y escritorio. Verificar teclado, foco, cierre de paneles anidados, estados de carga/vacío/error y conservación del contexto. Medir pasos y duración. Luego recorrer Ganadería, desde resultado o stock por ejercicio hasta el origen de una cifra. Usar navegador aislado y datos sintéticos.
- **Optimización operativa.** La revisión especializada de pasos evitables y validaciones internas queda registrada en [Optimización operativa](OPTIMIZACION_OPERATIVA.md), con propuestas y criterios de aceptación para el primer tramo de Ganadería y Sanidad.
- **Primera prueba en navegador.** Chrome aislado, rol Campo, 390×900 y 1280×900 sobre `94ae6d9`. Confirmados UX-001, UX-002 y UX-003, con mediciones automatizadas y criterios de entrega a 053. Quedan pendientes la comparación posterior a la corrección, teclado y foco, y el recorrido formal de resultado y stock de Ganadería.
