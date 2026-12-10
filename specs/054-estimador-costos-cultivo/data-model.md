# Data Model — 054 Estimador de costos de implantación

## Calculado (no persistido)

### Foto
| Campo | Tipo | Regla |
|---|---|---|
| cultivo, idCultivo | texto, int | |
| campania, idCampania | texto, int | |
| fechaCorte | date | ≤ hoy |
| superficie | decimal(10,2) | sembrada; si es 0, planificada |
| baseSuperficie | `sembrada` \| `planificada` | |
| cotizacion | {valor, fecha} | BNA a la fecha de corte o la última anterior |
| campaniasReferencia | int[] | por defecto, las 3 últimas sembradas |
| bloques | {A, B, C} | totales US$ y US$/ha |
| renglones | Renglón[] | |
| total, totalHa | decimal | A + B + C |

### Renglón
| Campo | Tipo | Regla |
|---|---|---|
| bloque | `A` \| `B` \| `C` | |
| rubro | texto | rubro del sistema |
| descripcion | texto | lenguaje del usuario |
| momento | presiembra \| siembra \| post_emergente \| proteccion \| refertilizacion \| otra_post \| seguimiento \| null | |
| superficie | decimal | ha a las que aplica |
| dolares, dolaresHa | decimal(14,2) | |
| origen | {tipo: factura\|orden\|tarifa\|campanias\|cuotas\|manual, texto} | obligatorio (FR-011) |
| detalleReferencia | [{campania, dolaresHa}] | solo en C |
| editable | bool | C sí; A y B no |

### Pasada típica (por momento)
momento, rubros incluidos, costo de productos US$/ha por campaña de referencia, promedio, labor (tarifa vigente US$/ha), total US$/ha.

### Tarifa de labor (derivada)
contratista, rubro de labor, precio por ha, moneda, comprobante (proveedor + número), fecha.

### Plantilla de cultivo (JSON versionado en Git: `backend/src/features/estimador_costos/plantillas/<cultivo>.json`)
```json
{ "idCultivo": 3, "cultivo": "Soja primera", "version": "2026.1", "aprobada": "2026-12-xx", "aprobadaPor": "Sergio",
  "etapas": [ { "codigo": "SJ1-05", "orden": 5, "nombre": "Post-emergente", "momento": "post_emergente",
    "ventana": {"desdeDiasSiembra": 0, "hastaDiasSiembra": 20}, "labor": "Pulverizacion terrestre",
    "familias": ["herbicida", "insecticida"], "tipo": "obligatoria", "disparador": null,
    "evidencia": "orden de pulverización ejecutada dentro de la ventana" } ] }
```
**Validación**: los códigos son únicos, el momento pertenece al vocabulario de R4 y la ventana está en días respecto de la siembra o en meses (`desdeMes`/`hastaMes`).

### Avance de etapa (calculado)
etapa (código, nombre), estado (cumplida | parcial | pendiente | condicional | no_aplica), haHechas, haFaltantes, evidencias [{orden, fecha, superficie, insumos[], comprobante}], costoHecho (US$, bloques A+B), costoPendiente (US$, bloque C). Además, "Fuera de plantilla": lista de órdenes sin etapa.

### Informe (calculado; fuente única de la pestaña, el PDF y el Excel)
encabezado, resumen, avance[], costos por bloque y rubro, pendiente[], notas, versión de plantilla.

## Persistido (WC, tablas nuevas)

### EstimadorCostoFoto
| Columna | Tipo | Nota |
|---|---|---|
| IdFoto | int identity PK | |
| IdCultivo | int not null | |
| IdCampania | int not null | |
| FechaCorte | date not null | |
| Superficie | decimal(10,2) | |
| BaseSuperficie | varchar(12) | |
| Cotizacion | decimal(12,4) | |
| FechaCotizacion | date | |
| CampaniasReferencia | varchar(100) | ids separados por coma |
| VersionPlantilla | varchar(20) | FR-020 |
| IncluyeCondicionales | bit | FR-019 |
| TotalDolares | decimal(14,2) | |
| Comentario | nvarchar(500) | |
| Usuario | nvarchar(100) | del login (016) |
| FechaGuardado | datetime2 default sysdatetime() | |

### EstimadorCostoFotoRenglon
| Columna | Tipo | Nota |
|---|---|---|
| IdRenglon | int identity PK | |
| IdFoto | int FK → EstimadorCostoFoto ON DELETE CASCADE | |
| Bloque | char(1) | A/B/C |
| Rubro | nvarchar(100) | |
| Descripcion | nvarchar(300) | |
| Momento | varchar(20) null | |
| Superficie | decimal(10,2) | |
| Dolares | decimal(14,2) | |
| OrigenTipo | varchar(12) | |
| OrigenTexto | nvarchar(300) | |
| Manual | bit default 0 | pasada agregada o editada por el usuario |

**Reglas**: la foto guardada es inmutable (FR-012). Solo se borra una foto entera. Índice por (IdCultivo, IdCampania, FechaGuardado).
