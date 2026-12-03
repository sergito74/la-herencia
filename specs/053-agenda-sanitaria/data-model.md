# Data Model: Agenda Sanitaria 2027 (053)

Tablas nuevas con prefijo `GanTarea`. Todas llevan auditoría (`Usuario`, `FechaAlta`) y, cuando corresponde, anulación (`Anulado`, `MotivoAnulacion`, `FechaAnulacion`), con los mismos helpers `_aud`/`_anula` del script del 052. Las fechas de negocio se guardan como día, sin hora. **No se modifica ninguna tabla del 052**: la agenda solo referencia sus registros por FKs opcionales.

## GanTarea (cabecera de la tarea prevista)

| Columna | Tipo | Nota |
|---|---|---|
| IdTarea | int PK identity | |
| TipoRecorrido | nvarchar(12) CHECK ('trabajo','aplicacion','campania') | R4 |
| SubtipoTrabajo | nvarchar(20) NULL CHECK (en TIPOS_TRABAJO del 052: IATF/Tacto/Ecografía/Sangrado/RevisiónToros) | solo `trabajo`; P1 = RevisiónToros, tacto = Tacto |
| Titulo | nvarchar(120) | lenguaje de negocio ("Revisación de toros") |
| Alcance | nvarchar(8) CHECK ('propia','terceros') | R7; piloto = propia |
| IdContactoDueno | int NULL | dueño tercero cuando Alcance='terceros' (igual criterio que GanMovimiento) |
| IdEstablecimiento | int NULL FK Establecimientos | 1 La Herencia, 2 San Pedro |
| IdCategoria | int NULL FK GanCategoria | lote/categoría principal (p. ej. Toros) |
| Cabezas | int NULL | cabezas previstas (plan de Marcelo) |
| Instalaciones | nvarchar(120) NULL | manga, corral (dato operativo de Marcelo) |
| Ejercicio | int | año de campaña (2027) |
| VentanaOficialDesde | date NULL | solo `campania`; puede quedar NULL al planificar (FR-010) |
| VentanaOficialHasta | date NULL | solo `campania` |
| IdCampaniaOficial | int NULL FK GanCampaniaOficial | se asocia al confirmarse la ventana oficial (R4, FR-010) |
| FechaProgramada | date NULL | fecha planificada (mueve el recordatorio al reprogramar) |
| FechaEfectiva | date NULL | fecha real (se completa al cerrar; en campaña = fecha del acta) |
| Responsable | nvarchar(60) | quién ejecuta (Miguel veterinario / Marcelo coordina) |
| Estado | nvarchar(12) CHECK ('prevista','validada','aprobada','hecha','reprogramada','pendiente') | R3 |
| RecordatorioDias | int NULL | aviso N días antes de FechaProgramada (default por tipo) |
| IdentificacionElectronica | bit NOT NULL DEFAULT 0 | destete (R5) |
| ConstanciaSigsa | nvarchar(200) NULL | destete: constancia del registro SIGSA (texto, no integración) |
| IdentificacionAdelantada | bit NOT NULL DEFAULT 0 | destete: movimiento previo al destete |
| FechaIdentificacion | date NULL | destete: fecha en que se identifica si se adelanta |
| IdTrabajo | int NULL FK GanTrabajoVeterinario | enlace al cierre (trabajo/tacto/toros) — UNIQUE si no es NULL |
| IdAplicacion | int NULL FK GanAplicacionSanitaria | enlace al cierre (aplicación con stock) — UNIQUE si no es NULL |
| IdActa | int NULL FK GanActaVacunacion | enlace al cierre (campaña con acta) — UNIQUE si no es NULL |
| Nota | nvarchar(300) NULL | |
| *(auditoría + anulación)* | | `_aud`/`_anula` |

**Reglas de integridad:**
- `SubtipoTrabajo` obligatorio y de `TIPOS_TRABAJO` cuando `TipoRecorrido='trabajo'`; NULL en los otros recorridos.
- `VentanaOficial*`/`IdCampaniaOficial` solo en `campania`; **no** son requisito para crear ni programar (FR-010).
- `Alcance='terceros'` ⇒ al cerrar no se enlaza una baja de stock propio (FR-011): el enlace `IdAplicacion` solo admite una aplicación cuyo detalle de dueño sea tercero sin dosis propia.
- Exactamente uno de `IdTrabajo`/`IdAplicacion`/`IdAplicacion`/`IdActa` se completa al pasar a `hecha`, acorde al `TipoRecorrido`; cada uno es UNIQUE para que un registro del 052 quede enlazado a lo sumo por una tarea (no duplicar — FR-005).
- `atrasada` **no** es un estado persistido: se deriva (FechaProgramada < hoy y Estado ∉ {hecha}).

## GanTareaEvento (historial de estado y reprogramación)

| Columna | Tipo | Nota |
|---|---|---|
| IdEvento | int PK identity | |
| IdTarea | int FK GanTarea | |
| Tipo | nvarchar(16) CHECK ('estado','reprograma','cierre','nota') | |
| EstadoAnterior | nvarchar(12) NULL | |
| EstadoNuevo | nvarchar(12) NULL | |
| FechaAnterior | date NULL | en reprogramación |
| FechaNueva | date NULL | en reprogramación |
| Motivo | nvarchar(300) NULL | **obligatorio** en `reprograma` y en `pendiente` (FR-003) |
| Usuario | nvarchar(60) | quién (FR-002) |
| FechaAlta | datetime2 | cuándo (FR-002) |

**Regla:** toda transición de estado y toda reprogramación inserta un evento en la misma transacción que actualiza `GanTarea`. El historial no se borra ni al anular la tarea (conserva lo registrado — SC-003).

## GanTareaNecesidad (presupuesto previsto de insumos/servicios)

| Columna | Tipo | Nota |
|---|---|---|
| IdNecesidad | int PK identity | |
| IdTarea | int FK GanTarea | |
| Concepto | nvarchar(120) | insumo o servicio previsto |
| CantidadEstimada | decimal(12,2) NULL | |
| Unidad | nvarchar(20) NULL | |
| Nota | nvarchar(300) NULL | |
| *(auditoría)* | | |

**Regla (FR-012, SC-005):** es solo información para aprobar recursos. No vincula a Compras, no genera orden ni aviso externo.

## GanTareaSeguimiento (observados en seguimiento tras la tarea)

Para no duplicar, el seguimiento de un animal observado **reutiliza `GanObservado` del 052** (caravana/CUIG, motivo, fecha, resultado, destino). La agenda añade solo el vínculo tarea→observado y el responsable/fecha de seguimiento:

| Columna | Tipo | Nota |
|---|---|---|
| IdSeguimiento | int PK identity | |
| IdTarea | int FK GanTarea | |
| IdObservado | int FK GanObservado | reutiliza el observado del 052 (no se recrea) |
| Responsable | nvarchar(60) | quién sigue al animal |
| FechaObjetivo | date NULL | p. ej. antes de octubre (servicio) |
| Cerrado | bit NOT NULL DEFAULT 0 | |
| Nota | nvarchar(300) NULL | |
| *(auditoría)* | | |

**Regla (FR-005, US1 escenario 4):** cada toro observado al cerrar la revisación crea su `GanObservado` (por `veterinaria.crear_observado`) y un `GanTareaSeguimiento` que lo referencia. No hay una segunda lista de observados.

## Entidades reutilizadas del 052 (no se modifican)

- `GanTrabajoVeterinario` / `GanObservado` — cierre de `trabajo` (P1 toros, P2 tacto/destete). Factura de Basterrechea vinculable ya soportada.
- `GanAplicacionSanitaria` / `GanAplicacionDetalle` + baja de stock (`stock_repo`) — cierre de `aplicacion` (P3). Reglas de vencido/carencia/terceros intactas.
- `GanActaVacunacion` / `GanActaDetalle` — cierre de `campania` (P3).
- `GanCampaniaOficial` — ventana oficial 2027 (se carga al confirmar; FR-010).
- `GanCategoria`, `Establecimientos`, `Contactos` — catálogos.

## Transiciones de estado (GanTarea.Estado)

```
prevista ──(Miguel valida)──> validada ──(Sergio aprueba)──> aprobada ──(cierre)──> hecha
   │                              │                              │
   └──(reprograma, motivo)────────┴──────────────────────────────┴──> reprogramada ──> (vuelve a su flujo)
   cambio clínico ──> pendiente (vuelve al veterinario)
```

- `reprogramada` conserva el estado de avance y solo mueve `FechaProgramada` + recordatorio; registra motivo (FR-003).
- `pendiente` (edge "cambio clínico"): la decisión vuelve al veterinario; no se decide en la capa de agenda.
- `hecha` exige el enlace al registro del 052 correspondiente al `TipoRecorrido`.
- Una tarea `hecha` no se edita; se corrige anulando/creando o por el registro del 052.

### Destete

`GanTarea.TipoRecorrido` admite `destete`. `FechaPrimerMovimiento` es opcional.
La fecha límite de identificación se calcula al leer la agenda. El cierre
guarda `FechaIdentificacion`, `ConstanciaSigsa` e `IdentificacionAdelantada`
en la tarea, con `IdTrabajo` vacío.
