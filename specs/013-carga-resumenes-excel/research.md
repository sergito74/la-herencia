# Research: Confirmar la carga de resúmenes bancarios (BNA/Galicia) desde Excel (013)

## 1. Tablas reales destino (confirmado contra `WC`, 2026-09-22)

- `dbo.[Movimientos BNA]`: `IdMovimientoBNA` (PK identity), `Reg_Concatenado`, `Fecha / Hora Mov#`, `Nro# Comprobante`, `Concepto`, `Importe`, `Nro# Mov#`, `IdContacto`, `Contacto`. `Nro# Mov#` es un número de secuencia del banco (visto en filas reales: 11899807-11899809) que **no viaja en el Excel de 003** (`excel_import.py` solo expone `Fecha, Comprobante, Concepto, Importe, Saldo`) — no sirve como clave de deduplicación para filas nuevas, ni se completa al insertar desde esta spec (queda `NULL`, igual que `Reg_Concatenado`, ambos campos de origen manual histórico).
- `dbo.[Movimientos Galicia]`: `IdMovimiento` (PK identity), `Fecha`, `Descripción`, `Origen` (campo del banco, no relacionado con "origen de importación"), `Débitos`, `Créditos`, `Grupo de Conceptos`, `Concepto`, `Número de Terminal`, `Observaciones Cliente`, `Número de Comprobante`, `LeyendasAdicionales1-4`, `Tipo de Movimiento`, `Saldo`, `IdContacto`, `Contacto`, `Centro de Costos`/`Rubro`/`Destino` (ignorados, FR-011), `F22`, `F23`, `OrdenMovimiento`.
- Filas reales existentes ya conviven con `IdContacto`/`Contacto` en `NULL` (confirmado: movimientos de impuestos/gravámenes bancarios) — insertar así (Clarifications Q1) no rompe ninguna regla ni vista existente.
- Ninguna de las dos tablas tiene una columna de lote/origen de importación — se confirma la Decisión Q3 (tablas nuevas).

## 2. Detección de duplicados (Decisión Q2, confirmada con el usuario)

**Decision**: clave de comparación = `Fecha` + `Importe` (BNA) / `Débitos`-`Créditos` (Galicia) + `Concepto`/`Descripción` normalizado (mayúsculas, `TRIM`, espacios colapsados a uno) + `Número de Comprobante` si el archivo lo trae (Galicia) o `Comprobante` (BNA). Se compara contra los movimientos ya persistidos del mismo banco en el rango de fechas del archivo subido (no toda la tabla, para no escanear miles de filas en cada carga).

**Rationale**: ningún campo persistido hoy es un identificador estable que también viaje en el Excel (`Nro# Mov#`/`Reg_Concatenado` son post-hoc). La combinación fecha+importe+concepto normalizado es el mismo criterio que usaría un humano revisando el resumen, y el `Número de Comprobante`/`Comprobante` (cuando existe) reduce falsos positivos en días con varios movimientos similares (ej. varios débitos del mismo impuesto en fechas distintas del mes).

**Alternatives considered**: hash MD5 de la fila completa (rechazado: cualquier diferencia de formato entre exports del mismo banco en fechas distintas rompería la comparación sin razón real); usar solo fecha+importe (rechazado: dos movimientos legítimos del mismo importe el mismo día — ej. dos gravámenes iguales — se pisarían entre sí, perdiendo uno real).

## 3. Trazabilidad de la carga (Decisión Q3, confirmada)

**Decision**: dos tablas nuevas en `WC`, mismo patrón que `Tarjetas_Resumenes_Lineas_Estado` (009) — infraestructura de esta app, no existen en `LaHerencia`:

- `dbo.CargasResumenBancario`: `IdCarga` (PK identity), `Banco` (`BNA`|`Galicia`), `NombreArchivo`, `FechaHoraCarga` (datetime2, default `SYSUTCDATETIME()`), `CantidadInsertados`, `CantidadOmitidosDuplicado`, `CantidadOmitidosIncompletos`.
- `dbo.CargasResumenBancario_Movimientos`: `IdCarga` (FK), `Banco`, `IdMovimiento` (el `IdMovimientoBNA`/`IdMovimiento` real insertado), PK compuesta `(Banco, IdMovimiento)` — permite `JOIN` directo desde un movimiento hacia su carga de origen (FR-008), y una `UNIQUE` natural evita que el mismo movimiento quede vinculado a dos cargas.

Script de creación idempotente (mismo patrón que `backend/scripts/crear_tabla_estado_lineas.py` de 009): `backend/scripts/crear_tablas_carga_resumenes.py`, con `IF OBJECT_ID(...) IS NULL CREATE TABLE ...`.

## 4. Concurrencia (FR-005)

**Decision**: la detección de duplicados + el `INSERT` de los movimientos nuevos + el `INSERT` del registro de `CargasResumenBancario`/`_Movimientos` se ejecutan dentro de una única transacción SQL Server (`execute_write_transaction`, ya usado en compras/tarjetas) con nivel de aislamiento `SERIALIZABLE` acotado al rango de fechas del archivo (`SELECT ... WITH (UPDLOCK, SERIALIZABLE) WHERE Fecha BETWEEN ? AND ?` antes del `INSERT`), evitando escanear/bloquear toda la tabla.

**Rationale**: mismo mecanismo ya disponible en `connection.py` (`execute_write_transaction`), sin introducir un nuevo mecanismo de locking (constitución VII, simplicidad). El rango acotado por fecha limita el bloqueo a la ventana real del archivo (semanas, no toda la tabla histórica).

**Alternatives considered**: `sp_getapplock` con un nombre de lock por banco (rechazado por ahora: agrega una primitiva nueva sin necesidad — el volumen real es bajo, una persona sube resúmenes mensuales, no hay evidencia de cargas concurrentes reales del mismo banco; documentado como mejora futura si aparece el caso).

**Revisión 26/11/2026 (auditoría TEC-004, reemplaza la decisión anterior)**: la decisión de arriba nunca se implementó: la lectura de duplicados corría con `fetch_all` en su propia conexión, fuera de la transacción de escritura, y dos confirmaciones simultáneas duplicaban (reproducido por Codex en LocalDB). Ahora `confirmar_carga` usa `connection.bank_statement_import_transaction(banco)`: misma conexión y transacción para leer existentes, insertar movimientos, registrar la carga y vincular; `sp_getapplock` exclusivo con `@LockOwner='Transaction'` tomado **antes** de la lectura, con recurso fijo por banco (`LaHerencia:carga-resumen:bna|galicia`, nunca armado con datos del usuario), timeout 10 s. Es el patrón ya existente de `reconciliation_transaction` (026), generalizado en `_applock_transaction` sin cambiar su comportamiento. Se prefirió a `UPDLOCK, SERIALIZABLE` por rango porque es explícito, no depende de índices sobre la fecha y no bloquea lecturas normales. Bancos distintos no se bloquean entre sí. La conciliación automática en segundo plano arranca después del `COMMIT`. Alcance: Excel contra Excel; la carga por PDF (`extractos_pdf.confirmar`) no toma este bloqueo (queda con TEC-007).

## 4b. Rango de existentes y fechas con hora (TEC-005/TEC-006, 26/11/2026)

- Los existentes se buscan con `fecha >= primer día 00:00 AND fecha < día siguiente al último 00:00`; si el último día es 31/12/9999 no hay límite superior (mismo criterio que TEC-003 en el listado). `BETWEEN ... AND último día` dejaba afuera un movimiento guardado con hora en el último día.
- `excel_import.normalizar_fecha` es la única normalización de fecha para validación, vista previa y confirmación: celda fecha/hora, `date`, texto `dd/mm/aaaa`, `dd/mm/aa` e ISO con o sin hora → día calendario (se guarda a medianoche). Lo que no es fecha válida queda `None` y la fila cuenta como incompleta.
- El listado de Galicia (`MovimientoGalicia.fecha`) acepta filas históricas guardadas con hora y devuelve su día; no se migran datos.

## 6. Emparejamiento automático entre lectores Excel y PDF (TEC-007, 26/11/2026)

**Evidencia (código auditado `dd81082`).** Hoy existen dos lectores con criterios de duplicado distintos para el mismo banco:

| Vía | Función | Clave de duplicado | Toma bloqueo por banco | Registra carga/historial |
|---|---|---|---|---|
| Excel BNA | `confirmacion_carga.detectar_duplicados` | fecha + importe + concepto normalizado (**sin** comprobante: el `[:-1]` descarta el último campo de la clave) | sí (TEC-004) | sí |
| Excel Galicia | `confirmacion_carga.detectar_duplicados` | fecha + débito + crédito + descripción normalizada (**sin** comprobante) | sí | sí |
| PDF BNA | `extractos_pdf.nuevos_bna` | fecha + importe con signo + **comprobante** + concepto | **no** (`grabar` usa `execute_write_transaction` directo) | **no** |
| PDF Galicia | `extractos_pdf.nuevos_galicia` | fecha + débito + crédito + **saldo** del banco | **no** | **no** |

Consecuencias detectadas:

- **Asimetría de comprobante en BNA.** El Excel del BNA numera "1699" y el PDF "26103001" el mismo movimiento. La vía Excel ya descarta el comprobante (comentario en `detectar_duplicados`, 19/11/2026), pero la vía PDF lo incluye al comparar contra la base. Si un movimiento entró primero por Excel (comprobante "1699" en `Movimientos BNA`) y luego llega por PDF, la clave del PDF ("26103001") no coincide y se **duplica**. En el orden inverso no se duplica. El resultado depende del orden de carga.
- **Galicia usa ejes distintos.** La vía Excel empareja por descripción normalizada; la vía PDF por saldo. La descripción difiere entre formatos (el PDF aplica `.title()`, rearma descripciones partidas en dos líneas y quita el "Origen"), de modo que la descripción no es una evidencia confiable entre formatos. El **saldo** del banco sí es un ancla estable cuando está disponible (Galicia lo guarda en `Movimientos Galicia.Saldo`).
- **BNA no guarda saldo.** `Movimientos BNA` no tiene columna de saldo, y el `INSERT` de la vía PDF (`grabar`) tampoco conserva el saldo de la fila. Para BNA no hay ancla de secuencia por saldo persistida: fecha + importe + concepto normalizado solo reduce los candidatos.
- **La vía PDF no tiene bloqueo ni trazabilidad.** No toma el bloqueo por banco de TEC-004 ni registra `CargasResumenBancario`/`_Movimientos`, así que no hay historial de cargas PDF, no hay `idCarga` para esos movimientos, y una confirmación PDF simultánea con una Excel del mismo banco puede duplicar.

**Decisión (Sergio, 26/11/2026).** La importación resuelve cada fila automáticamente y termina sin filas pendientes ni intervención del usuario.

**Diseño elegido.**

1. **Clave de emparejamiento unificada**, acotada a banco + cuenta (FR-015):
   - *Mismo formato*: fecha + importe/(débito,crédito) + concepto/descripción normalizado + comprobante **solo si ambos lados lo traen** (FR-016).
   - *Entre formatos*: identificador común, equivalencia verificable o posición en la secuencia respaldada por los saldos del extracto, para una correspondencia **uno a uno** única; nunca el comprobante (FR-017). En Galicia el eje práctico entre formatos es fecha + débito/crédito + saldo (ya guardado). En BNA, la terna fecha + importe + concepto normalizado solo reduce los candidatos. Hace falta evidencia adicional aun si queda un solo candidato.
2. **Emparejamiento uno a uno con conteo de repeticiones** (`Counter`), ya usado por ambas funciones, para no pisar movimientos repetidos legítimos (FR-018).
3. **Evidencia insuficiente → importar + fundamento** (FR-019): la fila se inserta y se registra por qué se importó sin confirmar coincidencia (p. ej. "sin saldo utilizable ni comprobante común"). Se asume el riesgo acotado de un duplicado histórico antes que perder un movimiento real.
4. **Bloqueo por banco y transacción en ambas vías** (FR-021): la vía PDF pasa a tomar `connection.bank_statement_import_transaction(banco)` igual que la Excel (TEC-004), con lectura de existentes + inserción + registro de carga + vínculos en la misma transacción; el segundo plano arranca tras el `COMMIT`.
5. **Historial unificado** (FR-022): la vía PDF registra `CargasResumenBancario`/`_Movimientos` como la Excel, de modo que sus movimientos exponen `idCarga` y aparecen en el historial.

**Alternativas descartadas.**

- *Normalizar los comprobantes entre formatos a un identificador común* — rechazada: no hay una regla estable y verificable entre la numeración del Excel y la del PDF del BNA; forzarla inventaría coincidencias.
- *Dejar filas pendientes para que el usuario resuelva las ambiguas* — rechazada explícitamente por Sergio: la importación debe cerrar sola, sin pendientes ni intervención.
- *Persistir el saldo del BNA para habilitar el ancla de secuencia* — fuera de alcance de este tramo (cambiaría el esquema/`INSERT` del BNA y tocaría datos históricos sin saldo); documentado como posible mejora futura. Mientras tanto, BNA usa fecha + importe + concepto para buscar candidatos e importa con fundamento si ninguna otra evidencia confirma identidad.

**Alcance.** TEC-007 no cambia el parseo del PDF ni la asignación automática de contacto de la vía PDF; solo unifica deduplicación, bloqueo y trazabilidad. TEC-008 (forma del HTTP 422) queda fuera de este tramo.

## 5. Reuso de 003

- `excel_import.py::validar_y_previsualizar` se reusa sin cambios para el primer paso (ya está probado). Esta spec agrega una función nueva `confirmar_carga(filename, contenido, banco)` en el mismo módulo (o uno nuevo `importar.py` del feature `tesoreria`) que reprocesa el archivo (FR-002), aplica la deduplicación (§2) y persiste (§3) dentro de la transacción (§4).
- El componente `CargaExcel.tsx` (003) se extiende con un paso de confirmación (mostrar "N nuevos / M omitidos" antes de un botón "Confirmar carga"), reenviando el mismo archivo (no una copia cacheada) al nuevo endpoint.
