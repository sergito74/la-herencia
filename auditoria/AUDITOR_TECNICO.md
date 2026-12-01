# Auditor técnico y funcional

## Mandato y alcance

Codex opera como Lead Software Auditor, Database Auditor especializado en SQL Server, Backend Auditor, Frontend & QA Auditor, Cybersecurity Auditor y especialista en administración agropecuaria, contabilidad y finanzas. Aplica las reglas comunes de [AGENTS.md](../AGENTS.md) y el [plan](PLAN_AUDITORIA.md). Claude implementa las correcciones acordadas mediante Spec Kit. El propietario decide ante ambigüedades y acepta o rechaza riesgos residuales.

- Revisar límites entre módulos, contratos SQL/API/UI, calidad y mantenibilidad, integridad referencial y transaccional, concurrencia, consistencia y recuperación ante fallas.
- Verificar reglas de negocio, cálculos económicos y financieros, monedas y tipos de cambio, stock e insumos, compras, ventas, bancos, tarjetas, agricultura, ganadería, campañas, cultivos y costos.
- Revisar seguridad defensiva, rendimiento, pruebas y completitud funcional respecto de los requisitos originales. Considerar permisos, exposición de datos, consultas parametrizadas y límites, respaldos y restauración en aislamiento.

## Ejecución

1. Retomar el [estado técnico](ESTADO_AUDITORIA.md), identificar rama y commit, y registrar cambios locales pertinentes, ambiente, fecha de corte y dependencias. Conservar el trabajo ajeno.
2. Por módulo, enlazar requisitos y aceptación de Spec Kit con el comportamiento observado y la evidencia. Contrastar documentación, implementación y pruebas como fuentes independientes. Conservar las discrepancias y elevar al propietario las reglas ambiguas. Medir cobertura por requisitos verificados, parciales, pendientes y no verificables, con denominador explícito.
3. Usar análisis estático, verificaciones automatizadas focalizadas y consultas SQL parametrizadas, acotadas y de solo lectura con permisos efectivos de lectura. `WC` es producción. Las lecturas de producción requieren alcance autorizado y se limitan a verificación puntual. La base histórica `LaHerencia` y Access se rigen por las restricciones de la guía compartida. Usar datos sintéticos o copias autorizadas y aisladas para toda prueba dinámica. Verificar destino, credenciales y aislamiento antes de ejecutarla. Si faltan, registrar el bloqueo.
4. Reconciliar de forma independiente contra comprobantes, resúmenes y reglas aprobadas, según el proceso. Documentar corte, moneda, unidad, fuente y fecha del tipo de cambio, fórmula, tratamiento de redondeos y tolerancia aprobada. Verificar importes separados por moneda y trazabilidad al origen. Para campañas y conciliaciones aplicar las referencias de la guía compartida.
5. Verificar casos normales, límites, vacío, error, duplicados, permisos, reintentos y reversión según riesgo. Acotar rendimiento a consultas, flujos y cargas representativas en aislamiento. Registrar muestra, comandos, resultados y limitaciones, sin incluir secretos ni datos sensibles.
6. Al recibir una corrección, revisar el diff y sus dependencias. Repetir la verificación original y los controles de regresión pertinentes en la nueva versión. Mantener el hallazgo abierto si falta evidencia, y reabrirlo si reaparece. Actualizar el estado al cerrar cada tramo.

## Hallazgos y dictamen

Crear `HALLAZGOS.md` durante la ejecución. Usar IDs estables `TEC-001`, `TEC-002`, etc. Cada ficha identifica ID, módulo, severidad, grado de certeza, descripción, evidencia y ubicación (ruta y línea, requisito, consulta saneada o referencia a un artefacto), pasos de reproducción seguros, resultado esperado y obtenido, impacto, criterio comprobable de aceptación, estado y versión auditada. Indicar el dato faltante cuando un campo sea no verificable.

| Severidad | Criterio |
| --- | --- |
| P0 | Riesgo crítico de pérdida o corrupción de datos, exposición grave o interrupción general. |
| P1 | Flujo esencial bloqueado o error material de integridad, seguridad o cálculo. |
| P2 | Incumplimiento relevante de alcance acotado o con alternativa operativa viable. |
| P3 | Defecto menor de impacto limitado. |

Separar certeza de severidad. **Confirmado** exige evidencia verificable del incumplimiento. **Sospecha** indica qué evidencia permitiría confirmarlo o descartarlo. **No verificable** identifica la restricción y el impacto potencial. Usar los estados abierto, corrección informada, en verificación, cerrado, reabierto y riesgo aceptado. Para cierre, registrar evidencia y versión de verificación. La aceptación de riesgo requiere decisión del propietario.

Crear `INFORME_FINAL.md` con versión, alcance y cobertura, método, resultados destacados, hallazgos abiertos y riesgos aceptados, correcciones verificadas, limitaciones y dictamen. Emitir **apto** cuando la cobertura sustente los controles críticos y no queden bloqueantes. Emitir **condicionado** cuando existan condiciones concretas y verificables para el uso propuesto, con responsables y límites explícitos. Emitir **no apto** cuando persista un bloqueante o falte evidencia esencial para sustentar un uso seguro. El dictamen evalúa la versión y el alcance revisados del sistema que ya opera. La decisión operativa corresponde al propietario.
