# Quickstart / Validación: Agenda Sanitaria 2027 (053)

Guía de verificación del recorrido vertical **P1 — Revisación de toros** con **evidencia sintética** y de modo aislado (sin escribir datos reales de producción). Los detalles de datos están en [data-model.md](data-model.md); los endpoints, en [contracts/api-agenda.md](contracts/api-agenda.md).

## Prerrequisitos

- Esquema del 052 ya aplicado en `WC` (tablas `Gan*` de sanidad/veterinaria).
- Tablas `GanTarea*` creadas por el script de esta feature:
  - Simulación (por defecto, no ejecuta DDL): `python -m scripts.ganaderia_agenda_20261201`
  - Aplicación con respaldo verificado: `python -m scripts.ganaderia_agenda_20261201 --aplicar`
- Un lote de toros propios **sintético** para la prueba (categoría "Toros", hacienda propia), creado por el fixture de test, no en producción.

## Verificación automatizada (aislada)

```
cd backend
pytest tests/ganaderia/test_agenda.py -q
```

Las pruebas usan datos simulados (fakes de conexión, patrón de `test_veterinaria.py`); no tocan `WC` ni `LaHerencia`. Cubren el recorrido P1 de punta a punta y las reglas de estado/reprogramación.

## Escenarios P1 (corresponden a los Acceptance Scenarios de US1)

1. **Crear la tarea** — `POST /api/ganaderia/agenda` con `tipoRecorrido=trabajo`, `subtipoTrabajo=RevisiónToros`, `alcance=propia`, `categoria=Toros`, `ejercicio=2027`, `fechaProgramada=2027-06-10`, `responsable=Miguel`, `recordatorioDias=15`.
   - **Esperado:** tarea en estado `prevista`, visible en `GET /api/ganaderia/agenda?ejercicio=2027` y en `recordatorios`. No exige ventana oficial 2027 (FR-010/SC-002).

2. **Ciclo de estados** — `POST .../estado {estado:"validada"}` (Miguel), luego `{estado:"aprobada"}` (Sergio/admin).
   - **Esperado:** cada transición queda en el historial con usuario y fecha (FR-002). Transición no permitida → 422.

3. **Cierre con resultado agregado** — `POST .../cerrar` con `fechaEfectiva=2027-06-11`, `cabezas=24`, `resultadoPositivo=22`, `resultadoNegativo=2`, `observados=[{caravana:"A123", motivo:"Aparato reproductor", responsable:"Miguel", fechaObjetivo:"2027-09-30"}, {caravana:"A130", ...}]`.
   - **Esperado:** se crea **un** `GanTrabajoVeterinario` tipo `RevisiónToros` (no un duplicado), la tarea pasa a `hecha` con `enlace.tipo="trabajo"`. Cada observado genera un `GanObservado` + un `GanTareaSeguimiento`. Verificar que `SELECT COUNT(*) FROM GanTrabajoVeterinario` aumentó en 1 y que el `IdTrabajo` de la tarea referencia esa fila.

4. **Observados en seguimiento** — `GET /api/ganaderia/agenda/{id}` tras el cierre.
   - **Esperado:** `seguimientos` lista los 2 toros observados con motivo, responsable y fecha objetivo (antes de octubre), reutilizando `GanObservado` (no una lista paralela).

5. **Reprogramación con motivo** — sobre una tarea aprobada (manga no lista): `POST .../reprogramar {fechaNueva:"2027-06-18", motivo:"Manga en reparación"}`.
   - **Esperado:** `fechaProgramada` y recordatorio pasan al 18/06, el historial guarda la reprogramación con motivo, y no se pierde nada de lo ya registrado (SC-003). Sin `motivo` → 422.

## Verificación de no-duplicación (SC-001, FR-005)

- Cerrar una tarea cuyo trabajo **ya existe** enviando `idTrabajo` existente: la tarea **enlaza** ese id, no crea otro; si ese trabajo ya está enlazado a otra tarea → 409.
- Confirmar que la agenda nunca inserta filas en `GanTrabajoVeterinario`/`GanObservado`/`GanAplicacionSanitaria`/`GanActaVacunacion` por fuera de las funciones del 052.

## Lenguaje de negocio (SC-006)

Recorrer la agenda y el detalle de la tarea: no deben aparecer ids, nombres de tabla, estados internos ni términos técnicos. Los recorridos P3 (aplicación/campaña) que aún no estén construidos se muestran como "Próximamente".

## Registro del resultado

El resultado de esta verificación aislada se anota en la spec (sección de validación) y en `avance-20261201.md`, distinguiendo lo propuesto de lo aplicado, con rama y commit.

## Escenarios US2 y US3

En una instancia LocalDB privada nueva, con PYTHONPATH=. y LA_HERENCIA_LOCALDB_052 configurado, ejecutar desde backend `python ../auditoria/053-agenda-localdb.py`. Crea y prueba el esquema 052/053 con datos sintéticos. Verifica la revisación de toros, el destete con identificación adelantada, el tacto, la aplicación con una única baja y la vinculación de una campaña a un acta existente. El stock disponible y la conversión de unidades se simulan en ese control, mientras las escrituras y vínculos se verifican en SQL Server LocalDB.
