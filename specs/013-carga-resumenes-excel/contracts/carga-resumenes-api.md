# API Contract: Confirmación de carga de resúmenes bancarios (013)

Extiende `specs/003-tesoreria/contracts/tesoreria-api.md`. Prefijo base: `/api/tesoreria`.

Banco Nación admite también el XLS con encabezado «Fecha Mvto, Fecha Valor, Monto, Referencia, Concepto, Saldo». Usa Fecha Mvto como fecha del movimiento. La Referencia no se registra como comprobante porque no hay equivalencia acreditada. La validación, la vista previa y la confirmación comparten el lector y conservan el control de duplicados para movimientos sin comprobante.

## POST /api/tesoreria/excel/confirmar

Reprocesa el archivo subido (FR-002), detecta duplicados (FR-003, research.md §2) y persiste los movimientos nuevos en `WC` dentro de una transacción (FR-005). Reusa exactamente el mismo parseo que `POST /api/tesoreria/excel/validar` — si el archivo ya no valida (FR-010), responde 422 sin escribir nada.

**Request**: `multipart/form-data`, campo `archivo` (mismo formato que `/excel/validar`).

**Response 200**:

```json
{
  "banco": "bna",
  "idCarga": 12,
  "insertados": 37,
  "omitidosDuplicado": 3,
  "omitidosIncompletos": 0,
  "total": 40
}
```

**Response 422** (archivo inválido o formato no reconocido, mismo `errores` que `/excel/validar`):

```json
{
  "valido": false,
  "errores": ["No se encontró la fila de encabezado esperada..."]
}
```

## POST /api/tesoreria/excel/previsualizar-confirmacion

Paso intermedio de la Historia 3 (FR-004): igual que `/excel/validar`, pero además marca cada movimiento previsualizado como `nuevo` u `omitidoDuplicado` sin escribir nada, para que el usuario vea el conteo antes de confirmar.

**Request**: igual que `/excel/validar`.

**Response 200**:

```json
{
  "medioDetectado": "bna",
  "valido": true,
  "errores": [],
  "resumen": { "nuevos": 37, "omitidosDuplicado": 3, "omitidosIncompletos": 0, "total": 40 },
  "movimientosPrevisualizados": [
    { "fecha": "2026-01-19", "comprobante": "81415", "concepto": "PLAZO FIJO", "importe": 5107397.26, "saldo": 3230108.83, "estado": "nuevo" },
    { "fecha": "2026-01-20", "comprobante": "81416", "concepto": "IMPUESTO SELLOS", "importe": -1200.00, "saldo": 3228908.83, "estado": "omitidoDuplicado" }
  ]
}
```

## GET /api/tesoreria/{medio}/cargas

Historial de cargas confirmadas de un banco (FR-009). `medio` ∈ `bna`, `galicia`.

**Response 200**:

```json
{
  "items": [
    { "idCarga": 12, "nombreArchivo": "BNA_agosto_2026.xls", "fechaHoraCarga": "2026-09-22T14:03:00Z", "insertados": 37, "omitidosDuplicado": 3, "omitidosIncompletos": 0 }
  ]
}
```

## GET /api/tesoreria/{medio}/movimientos (extensión de 003)

Cada movimiento devuelto MUST incluir `idCarga: number | null` cuando fue importado por esta vía (FR-008), reusando el `JOIN` contra `CargasResumenBancario_Movimientos`. `null` para movimientos que no vienen de una carga Excel/PDF (carga manual histórica).

## TEC-007 — Emparejamiento automático y vía PDF (26/11/2026)

### POST /api/tesoreria/extractos-pdf/confirmar (alineación con 013)

Endpoint existente de la vía PDF (`extractos_pdf.confirmar`). Tras TEC-007, además de grabar los movimientos nuevos:

- MUST ejecutar la detección de duplicados y la inserción dentro del bloqueo por banco (FR-021), compartido con la vía Excel.
- MUST registrar la carga en `CargasResumenBancario`/`_Movimientos` y devolver el `idCarga` (FR-022).
- La respuesta MUST exponer, además de los campos actuales (`banco`, `nuevos`, `yaCargados`, `grabados`, `canjesVinculados`), el `idCarga` de la carga registrada y, por cada movimiento importado **sin** coincidencia confirmada, un `fundamento` textual (FR-019).

**Response 200** (campos nuevos marcados):

```json
{
  "banco": "Banco Nación",
  "idCarga": 48,
  "grabados": 3,
  "yaCargados": 12,
  "canjesVinculados": 1,
  "nuevos": [
    { "fecha": "2026-11-04", "descripcion": "TRF INMED PROVEED", "importe": -120000.0, "saldo": 3100000.0, "contacto": "Criado", "sinContacto": false, "detalle": null, "fundamento": null },
    { "fecha": "2026-11-05", "descripcion": "GASTO VARIOS", "importe": -5000.0, "saldo": null, "contacto": null, "sinContacto": true, "detalle": null, "fundamento": "Importado sin coincidencia confirmable: BNA sin saldo persistido ni comprobante común entre formatos." }
  ]
}
```

`fundamento: null` cuando la fila se resolvió con evidencia suficiente (nuevo sin ambigüedad o duplicado omitido). `fundamento` con texto cuando se importó bajo FR-019.

### Reglas de emparejamiento (comunes a Excel y PDF)

- En BNA, fecha, importe y concepto normalizado solo seleccionan candidatos entre formatos. Una coincidencia única de esos campos sin evidencia adicional se importa con fundamento (FR-019).
- Confirmar otra vez los mismos bytes para el mismo banco, cuenta y formato devuelve el `idCarga` y el resultado originales con `reprocesado: true`. Los conteos corresponden a la carga original y el reintento genera 0 movimientos, vínculos o cargas adicionales. Una primera confirmación devuelve `reprocesado: false`. El nombre del archivo no forma parte de la identidad.
- **FR-020 (PDF)**: el reintento MUST devolver **exactamente** el resultado original de la primera carga — `nuevos` (con sus `fundamento`), `yaCargados`, `grabados`, `canjesVinculados` e `idCarga` idénticos — difiriendo solo en `reprocesado: true`. El resultado original se persiste serializado (`ResultadoJson`) en la confirmación inicial; el reintento NO reconstruye `nuevos` ni consulta la tabla de contactos, y NO escribe nada.

- La clave de duplicado MUST calcularse por banco + cuenta (FR-015). En BNA, una fila existente de cuenta desconocida (`IdCuentaBancaria` NULL) MUST NOT deduplicar una entrante de cuenta conocida: solo se compara contra existentes de la misma cuenta comprobada (preserva omisiones históricas con cuenta verificada y las regresiones de TEC-006). Entre formatos MUST NOT incluir el número de comprobante (FR-017).
- El emparejamiento MUST ser uno a uno por conteo de repeticiones (FR-018); dos filas idénticas entrantes contra una existente → una omitida, una insertada.
- Ninguna respuesta de confirmación (Excel o PDF) deja filas en estado pendiente: cada fila válida termina insertada u omitida (FR-014).

### GET /api/tesoreria/{medio}/cargas (extensión)

El historial MUST incluir las cargas de **ambas** vías (Excel y PDF) del banco, cada una con su `origen` (`excel` | `pdf`) para que el usuario distinga de dónde salió. Las cargas que importaron filas bajo FR-019 MUST permitir consultar el `fundamento` de esas filas (campo o endpoint de detalle, según diseño de implementación).
