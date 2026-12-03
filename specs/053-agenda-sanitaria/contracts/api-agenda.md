# Contrato API: /api/ganaderia/agenda (053 — Agenda Sanitaria 2027)

Capa de agenda sobre Sanidad (052). Todas las rutas cuelgan de `/api/ganaderia/agenda`. Permisos: se **reutilizan los del 052**, sin crear roles ni permisos nuevos (FR-013). Lectura de la agenda: `admin`, `campo`, `veterinario` o `lectura`. Las escrituras de contenido sanitario (crear/validar/cerrar) siguen el criterio del 052 (`admin`/`campo` para la carga de campo; la aprobación de Sergio y lo administrativo, `admin`). Si una acción necesitara un permiso inexistente, se devuelve un aviso de "decisión pendiente" y no se inventa el permiso.

Nada interno en pantalla ni en los mensajes (FR-015): se devuelven nombres de negocio; lo no construido se informa como "Próximamente".

## Entidad de respuesta: tarea

```json
{
  "idTarea": 1,
  "tipoRecorrido": "trabajo|aplicacion|campania|destete",
  "subtipoTrabajo": "RevisiónToros|Tacto|...|null",
  "titulo": "Revisación de toros",
  "alcance": "propia|terceros",
  "dueno": "La Herencia|<nombre del tercero>",
  "establecimiento": "La Herencia|San Pedro|null",
  "categoria": "Toros|null",
  "cabezas": 24,
  "instalaciones": "Manga principal|null",
  "ejercicio": 2027,
  "ventanaOficialDesde": null, "ventanaOficialHasta": null,
  "fechaProgramada": "2027-06-10",
  "fechaEfectiva": null,
  "responsable": "Miguel Basterrechea",
  "estado": "prevista|validada|aprobada|hecha|reprogramada|pendiente",
  "atrasada": false,
  "recordatorioDias": 15,
  "identificacionElectronica": false,
  "constanciaSigsa": null,
  "enlace": {"tipo": "trabajo", "id": 42, "detalle": "Revisación de toros — 24 aptos, 2 observados"},
  "seguimientos": [{"idSeguimiento": 1, "caravana": "A123", "motivo": "...", "responsable": "...", "fechaObjetivo": "2027-09-30", "cerrado": false}],
  "necesidades": [{"idNecesidad": 1, "concepto": "Tacto a campo", "cantidadEstimada": 1, "unidad": "servicio"}],
  "anulado": false
}
```

`enlace` es `null` mientras la tarea no está `hecha`. `atrasada` se calcula (fechaProgramada < hoy y estado ≠ hecha); no es un estado persistido (R3).

## GET /api/ganaderia/agenda?ejercicio=&estado=&tipo=&alcance=&incluirAnuladas=

Lista de tareas de la agenda, ordenadas por `fechaProgramada` (las atrasadas y las próximas primero). Filtros opcionales por `ejercicio`, `estado`, `tipo` (recorrido), `alcance`. Devuelve `{items: [tarea...], recordatorios: [{idTarea, titulo, fechaProgramada, responsable, atrasada}]}`. `recordatorios` son las tareas no cerradas con recordatorio vigente o vencido (FR-014); una atrasada aparece marcada, nunca cerrada automáticamente.

## GET /api/ganaderia/agenda/{id}

Una tarea con su historial de estado/reprogramación (`eventos`), `seguimientos` y `necesidades`. 404 si no existe.

## POST /api/ganaderia/agenda (admin, campo)

Crea una tarea prevista (FR-001). **Body:** `{tipoRecorrido, subtipoTrabajo?, titulo, alcance, idContactoDueno?, establecimiento?, categoria?, cabezas?, instalaciones?, ejercicio, fechaProgramada?, ventanaOficialDesde?, ventanaOficialHasta?, responsable, recordatorioDias?, identificacionElectronica?, constanciaSigsa?, nota?}`.

- 422 si `tipoRecorrido` no es válido; si es `trabajo` y `subtipoTrabajo` falta o no está en los tipos del 052; si `alcance` no es `propia`/`terceros`; si `alcance='terceros'` sin `idContactoDueno`.
- **No** exige ventana oficial 2027 para planificar el primer tramo (FR-010, SC-002): una campaña se puede crear solo con `fechaProgramada`.
- La tarea nace en estado `prevista`. Devuelve la tarea creada.

## PUT /api/ganaderia/agenda/{id} (admin, campo)

Edita los datos de una tarea **no cerrada** (misma validación que el alta). Una tarea `hecha` no se edita (409, se corrige por el registro del 052 o anulando). No cambia el estado (eso va por `/estado` y `/reprogramar`).

## POST /api/ganaderia/agenda/{id}/estado (admin, campo, veterinario)

Avanza el ciclo de estados (FR-002). **Body:** `{estado, motivo?}`. Transiciones permitidas (R3):

- `prevista → validada` (veterinario valida el contenido sanitario).
- `validada → aprobada` (Sergio aprueba prioridad y recursos; requiere permiso `admin`).
- `aprobada → hecha` **solo** vía `POST .../cerrar` (este endpoint no cierra).
- cualquiera no cerrada `→ pendiente` (edge "cambio clínico": vuelve al veterinario; `motivo` obligatorio).

Cada transición registra quién y cuándo en el historial. 422 si la transición no está permitida o falta el motivo donde es obligatorio. Devuelve la tarea actualizada.

## POST /api/ganaderia/agenda/{id}/reprogramar (admin, campo)

Reprograma la tarea (FR-003). **Body:** `{fechaNueva, motivo}`. `motivo` **obligatorio** (422 si falta). Mueve `FechaProgramada` y el recordatorio a `fechaNueva`, conserva el estado de avance y todo lo ya registrado (SC-003), y guarda un evento `reprograma` con fecha anterior/nueva, motivo, usuario y fecha. No pierde enlaces ni seguimientos.

## POST /api/ganaderia/agenda/{id}/cerrar (admin, campo)

Cierra la tarea enlazándola al registro de ejecución del 052 **sin duplicarlo** (FR-005, SC-001/SC-004). Toma el bloqueo `sanidad` del 052 (R2). La tarea debe estar `aprobada`. El body depende del `tipoRecorrido`:

- **trabajo** (P1 toros / P2 tacto, destete): `{fechaEfectiva, cabezas, resultadoPositivo?, resultadoNegativo?, detalle?, idCompra?, observados?: [{caravana, cuig?, motivo, resultado?, destino?, responsable, fechaObjetivo?}], identificacionElectronica?, constanciaSigsa?}`.
  - Crea un `GanTrabajoVeterinario` por `veterinaria.crear_trabajo` (tipo = `subtipoTrabajo`; `idCompra` = factura de Basterrechea de la lista tildable, si aplica) y guarda `IdTrabajo` en la tarea. Aplica las mismas validaciones del 052 (resultados no superan cabezas, etc.).
  - Por cada `observados[]` crea un `GanObservado` (`veterinaria.crear_observado`) y un `GanTareaSeguimiento` que lo referencia (US1 escenario 4). No crea una segunda lista de observados.
  - Si `idTrabajo` ya viene informado (el trabajo ya existe en Sanidad), **enlaza** ese id en lugar de crear uno (edge "doble registro"); 409 si ese trabajo ya está enlazado a otra tarea.
- **aplicacion** (P3): `{fechaEfectiva, idFrasco, establecimiento, detalle: [{categoria, dueno, cabezas, dosisPropia?}], motivoVencido?, confirmar?}`.
  - Llama a `sanidad.registrar_aplicacion` (baja de stock FIFO, centro Ganadería, reglas de vencido/carencia). Guarda `IdAplicacion`. Hereda los códigos del 052: 422 frasco vencido sin motivo, 409 `SinStockOConfirmar`, aviso de carencia. `alcance='terceros'` ⇒ no se descuenta stock propio (FR-011).
- **campania** (P3): `{fechaEfectiva (= fecha del acta), idActa?, archivo?, renglones?, ventanaOficialDesde?, ventanaOficialHasta?, idCampaniaOficial?}`.
  - Enlaza un `GanActaVacunacion` existente (`idActa`) o lo importa por el helper del 052 (`veterinaria.importar_acta`). Al cerrar quedan las tres fechas diferenciadas (ventana oficial, programada, efectiva del acta). Si se confirma la ventana oficial, se asocia `IdCampaniaOficial`.

En todos los casos: la tarea pasa a `hecha`, se completa `FechaEfectiva`, se registra un evento `cierre` y se devuelve la tarea con su `enlace`. 409 si la tarea no está `aprobada` o si el registro del 052 que se intenta enlazar ya pertenece a otra tarea.

## POST /api/ganaderia/agenda/{id}/anular (admin)

Marca la tarea `Anulado=1` con motivo (conserva el historial). **No** anula el registro del 052 enlazado (eso se hace desde Sanidad, por sus propias vías). 422 si falta el motivo o si ya está anulada.

## Necesidades y seguimiento

- **GET|POST /api/ganaderia/agenda/{id}/necesidades** (admin, campo): presupuesto previsto de insumos/servicios (FR-012). **Nunca** genera orden de compra ni aviso externo (SC-005): es solo información. **DELETE .../necesidades/{idNecesidad}** quita una.
- **POST /api/ganaderia/agenda/{id}/seguimientos/{idSeguimiento}/cerrar** (admin, campo): marca un seguimiento de observado como cerrado, con nota.

## Sin cambios en contratos existentes

Esta feature **no modifica** ningún endpoint del 052: reutiliza `veterinaria.*`, `sanidad.*` y la baja de stock tal como están. Solo agrega rutas bajo `/api/ganaderia/agenda`.

### Destete e identificación electrónica

El alta y la edición de una tarea de tipo `destete` aceptan `fechaPrimerMovimiento`
opcional. La agenda devuelve `identificarAntesDe` con la primera fecha disponible
entre esa fecha y el destete programado. El cierre usa `fechaEfectiva`,
`fechaIdentificacion` y `constanciaSigsa` y registra el resultado en agenda.
Si la identificación es posterior al destete o al movimiento previsto, se rechaza
el cierre con 422. El destete no crea un trabajo veterinario.

El tacto sigue el recorrido `trabajo` con subtipo `Tacto`. Los resultados
positivos y negativos se presentan como preñadas y vacías.

## Cierre de aplicaciones y campañas

El cierre recibe `aplicacion` con el mismo cuerpo que el alta de aplicación de Sanidad. Conserva HTTP 422 por frasco vencido sin motivo y HTTP 409 cuando falta confirmar stock. La hacienda de terceros no consume stock propio desde la agenda. El cierre devuelve el consumo, la referencia de aplicación y el plazo de retiro disponible.

Para campañas se elige un acta vigente preexistente en Sanidad. Se envían `idActa`, `ventanaOficialDesde`, `ventanaOficialHasta` y la fecha programada si aún falta. La fecha efectiva sale del acta. Se enlaza la campaña oficial si su ejercicio y ventana coinciden con una registrada. Un acta solo puede quedar vinculada a una tarea.
