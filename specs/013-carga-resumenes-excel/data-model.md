# Data Model: Confirmar la carga de resúmenes bancarios (BNA/Galicia) desde Excel (013)

## Entidades existentes (sin cambio de esquema)

### Movimiento BNA — `dbo.[Movimientos BNA]`
Reusada de 003. Esta spec solo agrega filas vía `INSERT`:

| Columna | Origen al insertar desde Excel |
|---|---|
| `IdMovimientoBNA` | autogenerado (identity) |
| `Reg_Concatenado` | `NULL` (campo de carga manual histórica, no se reconstruye) |
| `Fecha / Hora Mov#` | `fecha` del preview |
| `Nro# Comprobante` | `comprobante` del preview (si es numérico; si no, `NULL`) |
| `Concepto` | `concepto` del preview |
| `Importe` | `importe` del preview |
| `Nro# Mov#` | `NULL` (no viaja en el Excel, ver research.md §1) |
| `IdContacto` / `Contacto` | `NULL` (Clarifications Q1) |

### Movimiento Galicia — `dbo.[Movimientos Galicia]`
Reusada de 003. Columnas insertadas desde Excel: `Fecha`, `Descripción` (desde `descripcion`), `Débitos`, `Créditos`, `Número de Comprobante` (desde `numeroComprobante`), `Saldo`. El resto (`Origen`, `Grupo de Conceptos`, `Número de Terminal`, `Observaciones Cliente`, `LeyendasAdicionales1-4`, `Tipo de Movimiento`, `Centro de Costos`, `Rubro`, `Destino`, `F22`, `F23`, `OrdenMovimiento`, `IdContacto`, `Contacto`) queda `NULL` — no vienen en la vista previa de 003 y no se inventan.

## Entidades nuevas (infraestructura de esta app, en `WC`)

### CargaResumenBancario — `dbo.CargasResumenBancario`

| Columna | Tipo | Notas |
|---|---|---|
| `IdCarga` | int identity PK | |
| `Banco` | varchar(20) | `'BNA'` \| `'Galicia'` |
| `NombreArchivo` | nvarchar(260) | nombre del archivo subido |
| `FechaHoraCarga` | datetime2 | default `SYSUTCDATETIME()` |
| `CantidadInsertados` | int | nombre real `CantidadCargados` (`INSERT` choca con el guard de solo-lectura; ver validation.md); se aliasa `AS cargados` |
| `CantidadOmitidosDuplicado` | int | |
| `CantidadOmitidosIncompletos` | int | filas descartadas por fecha/importe faltante (Edge Cases) |
| `Origen` | varchar(10) | **TEC-007 (26/11/2026)**: `'excel'` \| `'pdf'` — vía que originó la carga; la vía PDF ahora también registra aquí (FR-022) |
| `Cuenta` | varchar(50) NULL | **TEC-007**: cuenta resuelta (BNA vigente \| `CC79883834`); parte de la identidad del archivo |
| `HuellaSha256` | char(64) NULL | **TEC-007**: SHA-256 de los bytes originales; `NULL` en las cargas históricas |
| `ResultadoJson` | nvarchar(max) NULL | **FR-020 (27/11/2026)**: resultado original completo de la carga **PDF** (`nuevos` con sus `fundamento`, `yaCargados`, `grabados`, `canjesVinculados`, `idCarga`) serializado, para devolverlo intacto ante un reintento del mismo archivo sin reconstruir la lista ni reconsultar contactos; `NULL` en la vía Excel (reconstruye sus conteos) y en las cargas previas |

### VínculoMovimientoCarga — `dbo.CargasResumenBancario_Movimientos`

| Columna | Tipo | Notas |
|---|---|---|
| `IdCarga` | int FK → `CargasResumenBancario.IdCarga` | |
| `Banco` | varchar(20) | redundante con `IdCarga.Banco`, evita un `JOIN` extra al filtrar por banco |
| `IdMovimiento` | int | `IdMovimientoBNA` o `IdMovimiento` real, según `Banco` |
| `Fundamento` | nvarchar(400) NULL | **TEC-007 (26/11/2026)**: `NULL` cuando la fila se resolvió con evidencia suficiente; texto cuando se importó sin poder confirmar una coincidencia (FR-019), explicando por qué (p. ej. "BNA sin saldo ni comprobante común entre formatos") |

PK compuesta `(Banco, IdMovimiento)` — un movimiento pertenece a una sola carga.

### Migración idempotente (TEC-007)

Persistir para cada confirmación nueva la cuenta resuelta, el formato, la huella SHA-256 de los bytes originales y el resultado necesario para devolver la confirmación original. La identidad es única por banco, cuenta, formato y huella. Las cargas históricas sin huella conservan su historial. Consultar y registrar la identidad bajo el bloqueo por banco y en la misma transacción de movimientos y vínculos. Un rollback deja la identidad disponible para reintentar.

El script `crear_tablas_carga_resumenes.py` MUST agregar `Origen`, `Cuenta`, `HuellaSha256`, `Fundamento` y `ResultadoJson` con `IF COL_LENGTH(...) IS NULL ALTER TABLE ... ADD ...`, sin tocar datos existentes. Para las cargas ya registradas sin `Origen` se asume `'excel'` (la única vía que registraba historial antes de TEC-007). `ResultadoJson` (FR-020) se agrega como `nvarchar(max) NULL` de la misma forma aditiva.

## Reglas de validación

- Una fila del archivo sin `fecha` o sin `importe`/`débitos`+`créditos` válidos no se inserta y cuenta en `CantidadOmitidosIncompletos` (Edge Cases de spec.md).
- La comparación de duplicados (research.md §2) corre por fila, contra los movimientos del mismo banco con `Fecha` dentro de `[MIN(fecha archivo), MAX(fecha archivo)]`.
- `CantidadInsertados + CantidadOmitidosDuplicado + CantidadOmitidosIncompletos` MUST igualar la cantidad de filas de datos del archivo (excluyendo encabezado/metadata).
- **TEC-007**: el emparejamiento es uno a uno (cada existente absorbe ≤ 1 fila entrante) y acotado a banco + cuenta. Entre formatos (Excel↔PDF) la clave no incluye comprobante. Una fila que no se puede emparejar con evidencia suficiente se cuenta como insertada (no como incompleta) y se le registra `Fundamento`.
- **TEC-007**: toda fila válida de una carga termina insertada u omitida; ninguna queda pendiente (FR-014).
- **FR-015 (BNA)**: una fila histórica con `IdCuentaBancaria` NULL (cuenta desconocida) NO deduplica una entrante de cuenta conocida — solo se compara contra existentes de la **misma** cuenta comprobada (las que la vía Excel/PDF insertó con su `IdCuentaBancaria` y las históricas cuya cuenta se reconstruyó). Así se conservan las omisiones históricas con cuenta verificada y las regresiones de TEC-006.
