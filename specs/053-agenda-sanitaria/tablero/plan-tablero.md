# Plan técnico · Tablero anual de Sanidad 2027 (extensión 053)

**Rama:** `feat/053-agenda-sanitaria` · **Base:** `978a575` · Preparación, sin código de producción.
Referencia: `spec-tablero.md` (requisitos FR-T), `../data-model.md`, `../contracts/api-agenda.md`, Constitución v1.4.0.

## 1. Enfoque arquitectónico

El tablero es **capa de lectura y organización** sobre la agenda del 053, siguiendo el patrón del módulo más cercano (Ganadería/Sanidad). Stack obligado: Python/FastAPI + SQL Server `WC` + Next.js/TS/Tailwind/TanStack Query. Nada escribe en `LaHerencia` ni toca Access.

Capas nuevas, de menor a mayor riesgo:
1. **Agregación de lectura** (corte 1): un servicio `tablero.py` que consume `agenda.tareas()` y arma panorama + banda. Sin esquema nuevo.
2. **Jornada/certeza** (corte 2): tabla `GanJornada`; vínculo N:1 `GanTarea.IdJornada NULL`. Script DDL idempotente, simula por defecto, `--aplicar` con backup verificado (patrón `ganaderia_agenda_20261201.py`).
3. **Plantilla anual** (corte 3): `GanPlantillaSanitaria` + generación de tareas/jornadas por mes.
4. **Presupuesto/faltantes/pedido** (corte 4): lectura sobre stock 052 + necesidades 053; "Sergio genera pedido" como acción manual.
5. **Puerto de notificación** (corte 5): interfaz + impl "en pantalla"; canal celular "Próximamente".

## 2. Modelo de datos (delta TB05 y cortes siguientes; 100 % aditivo, sin tocar tablas del 052 ni del 053)

> **Decisión de esquema para TB05 (propuesta pendiente de validación):** se usa **tabla puente `GanJornadaTarea`** en lugar de `ALTER TABLE dbo.GanTarea ADD IdJornada`. Así **no se modifica ninguna tabla existente del 052 ni del 053**, los datos previos quedan intactos y la reversión es completamente limpia.

### 2.1 Tablas nuevas propuestas para TB05 (Corte 2)

#### `dbo.GanJornada` (cabecera de jornada operativa)
| Columna | Tipo | Nota |
|---|---|---|
| IdJornada | int PK identity | |
| IdEstablecimiento | int NULL | piloto La Herencia (mismo criterio que `GanTarea`) |
| Actividad | nvarchar(60) NOT NULL | p. ej. `"Revisación de toros"`, `"Aftosa 1ª"`, `"Destete"` (FR-T02) |
| Titulo | nvarchar(120) NOT NULL | nombre operativo de la jornada (p. ej. `"Aftosa 1ª · Jornada 1"`) |
| IdCampaniaOficial | int NULL FK `GanCampaniaOficial` | si pertenece a una campaña oficial |
| IdTareaCampania | int NULL FK `GanTarea` | opcional: tarea raíz de campaña (260 cab. previstas) para calcular saldo de campaña |
| Alcance | nvarchar(8) NOT NULL CHECK (`'propia'`, `'terceros'`) | separa costos/hacienda propia y terceros |
| IdContactoDueno | int NULL | dueño tercero si `Alcance = 'terceros'` |
| Ejercicio | int NOT NULL | año operativo de referencia (p. ej. 2027) |
| EjercicioGanadero | nvarchar(9) NULL | solo si hay que forzarlo; si `NULL` se deriva de la fecha (spec §5) |
| FechaTentativa | date NULL | tentativa hasta confirmarse (resp. 10) |
| Certeza | nvarchar(10) NOT NULL CHECK (`'tentativo'`, `'oficial'`, `'confirmado'`) | FR-T05; independiente del `Estado` del 053 |
| EstadoJornada | nvarchar(20) NOT NULL CHECK (`'planificada'`, `'preparada'`, `'ejecutada_parcial'`, `'ejecutada'`, `'cerrada_con_acta'`) | estado operativo de la jornada |
| Responsable | nvarchar(60) NOT NULL | |
| Instalaciones | nvarchar(120) NULL | manga, corral |
| CabezasPrevistas | int NULL CHECK (`> 0`) | momento 1 (en 2ª jornada de campaña se precarga con el saldo) |
| CabezasPreparadas | int NULL CHECK (`>= 0`) | momento 2 (al preparar el encierre) |
| CabezasEjecutadas | int NOT NULL DEFAULT 0 CHECK (`>= 0`) | momento 3 (sincronizado atómicamente desde `GanJornadaEjecucion`) |
| ActaPendiente | bit NOT NULL DEFAULT 0 | `1` = ejecutada en campo con acta pendiente tentativa (FR-T13) |
| Nota | nvarchar(300) NULL | |
| *(auditoría + anulación)* | | `_aud('GanJornada')`, `_anula('GanJornada')` |

*Derivados en consulta (no persistidos para evitar desincronización):*
- `SaldoJornada = CASE WHEN CabezasPrevistas IS NULL THEN NULL ELSE MAX(0, CabezasPrevistas - CabezasEjecutadas) END`
- `SaldoCampania = MAX(0, PrevistasCampania - SUM(CabezasEjecutadas vigentes de la campaña))`

#### `dbo.GanJornadaTarea` (puente jornada ↔ intervenciones del 053, sin alterar `GanTarea`)
| Columna | Tipo | Nota |
|---|---|---|
| IdJornadaTarea | int PK identity | |
| IdJornada | int NOT NULL FK `GanJornada` | |
| IdTarea | int NOT NULL FK `GanTarea` | intervención/subtarea del 053 (trabajo, aplicación, destete o campaña) |
| Orden | int NOT NULL DEFAULT 1 | orden operativo en la manga |
| CabezasPrevistas | int NULL CHECK (`> 0`) | cabezas previstas para esta intervención en esta jornada |
| CabezasPreparadas | int NULL CHECK (`>= 0`) | cabezas preparadas para esta intervención |
| Nota | nvarchar(300) NULL | |
| *(auditoría + anulación)* | | `_aud('GanJT')`, `_anula('GanJT')` |

*Índices:* `UX_GanJornadaTarea_Par` UNIQUE `(IdJornada, IdTarea) WHERE Anulado = 0`; `IX_GanJornadaTarea_Tarea` sobre `(IdTarea)`. (Permite que una tarea de campaña con 260 cabezas participe en Jornada 1 con 150 previstas y Jornada 2 con 110 previstas, mientras que tareas de intervención única validan en servicio que no se repitan en dos jornadas abiertas salvo campaña.)

#### `dbo.GanJornadaEjecucion` (registros parciales o totales de ejecución en campo)
| Columna | Tipo | Nota |
|---|---|---|
| IdEjecucion | int PK identity | |
| IdJornada | int NOT NULL FK `GanJornada` | |
| IdTarea | int NULL FK `GanTarea` | intervención del 053 ejecutada |
| FechaEjecucion | date NOT NULL | fecha real del trabajo en corral/manga |
| CabezasEjecutadas | int NOT NULL CHECK (`> 0`) | cabezas efectivamente trabajadas en este registro |
| EsParcial | bit NOT NULL DEFAULT 0 | marca explícita de registro parcial |
| IdTrabajo | int NULL FK `GanTrabajoVeterinario` | creado exclusivamente vía `veterinaria.crear_trabajo` (052) |
| IdAplicacion | int NULL FK `GanAplicacionSanitaria` | creado exclusivamente vía `sanidad.registrar_aplicacion` (052) |
| ClaveIdempotencia | nvarchar(64) NOT NULL | clave única por intento para evitar duplicados en reintentos/doble clic |
| Nota | nvarchar(300) NULL | |
| *(auditoría + anulación)* | | `_aud('GanJE')`, `_anula('GanJE')` |

*Índices anti-duplicación:*
- `UX_GanJE_Idempotencia`: `UNIQUE (ClaveIdempotencia)`
- `UX_GanJE_Trabajo`: `UNIQUE (IdTrabajo) WHERE IdTrabajo IS NOT NULL AND Anulado = 0`
- `UX_GanJE_Aplicacion`: `UNIQUE (IdAplicacion) WHERE IdAplicacion IS NOT NULL AND Anulado = 0`
- `IX_GanJE_Jornada`: `(IdJornada, Anulado)`

#### `dbo.GanJornadaActa` (cierre documental de campaña con acta, separado de la ejecución)
| Columna | Tipo | Nota |
|---|---|---|
| IdJornadaActa | int PK identity | |
| IdJornada | int NULL FK `GanJornada` | jornada cubierta (NULL si el acta consolida toda la campaña) |
| IdTareaCampania | int NULL FK `GanTarea` | tarea de campaña cubierta (al menos uno de `IdJornada`/`IdTareaCampania` NOT NULL) |
| IdActa | int NOT NULL FK `GanActaVacunacion` | acta vigente registrada en Sanidad 052 |
| CabezasActa | int NOT NULL CHECK (`>= 0`) | total acreditado en `GanActaDetalle` al momento del cierre |
| DiferenciaContraPrevistas | int NULL | dato informativo: `CabezasActa - Previstas` (FR-T12) |
| DiferenciaContraEjecutadas | int NULL | dato informativo: `CabezasActa - Ejecutadas` |
| ClaveIdempotencia | nvarchar(64) NOT NULL | clave única por intento de cierre |
| Nota | nvarchar(300) NULL | |
| *(auditoría + anulación)* | | `_aud('GanJA')`, `_anula('GanJA')` |

*Índices anti-duplicación:*
- `UX_GanJA_Idempotencia`: `UNIQUE (ClaveIdempotencia)`
- `UX_GanJA_Acta`: `UNIQUE (IdActa) WHERE Anulado = 0` (un acta vigente no se enlaza dos veces a cierres distintos)
- `CK_GanJA_Destino`: `CHECK (IdJornada IS NOT NULL OR IdTareaCampania IS NOT NULL)`

### 2.2 Impacto en datos, respaldo y reversión (TB05)

- **Datos afectados en `WC`:**
  - **Cero filas existentes modificadas, migradas o borradas.** Ninguna tabla del 052 (`GanTrabajoVeterinario`, `GanAplicacionSanitaria`, `GanActaVacunacion`, `GanObservado`, `GanCampaniaOficial`, `GanFrasco`, stock) ni del 053 (`GanTarea*`) sufre `ALTER TABLE` ni cambios de contenido.
  - **Prerequisito:** el script DDL del 053 (`backend/scripts/ganaderia_agenda_20261201.py`) debe estar aplicado antes de ejecutar el de TB05, porque `GanJornada*` referencia `dbo.GanTarea(IdTarea)`. Ninguno de los dos scripts se aplica en `WC` sin autorización explícita de Sergio.
- **Respaldo verificado (Constitución Principio II):**
  - El script DDL implementado (`backend/scripts/ganaderia_tablero_jornadas_20261202.py`) corre en **modo simulación por defecto** (sin `--aplicar` ni `--revertir`, no ejecuta DDL).
  - Validado íntegramente el 02/12/2026 en **LocalDB privada desechable** (`LaHerencia053TB05Dec02`, eliminada al finalizar) con datos sintéticos: creación idempotente, `GanTarea` sin cambios, reversión limpia sin datos, rechazo de reversión con datos operativos y casos PA-17 a PA-22.
  - Al ejecutar con `--aplicar` (solo tras autorización de Sergio), invoca `_backup()` (mismo helper verificado de `ganaderia_tablas_20261125.py`): genera `BACKUP DATABASE [WC] TO DISK = '<carpeta_externa_fuera_de_git>\WC_pre_tablero_tb05_YYYYMMDD_HHMMSS.bak' WITH CHECKSUM, STATS = 10` y ejecuta `RESTORE VERIFYONLY FROM DISK = '...' WITH CHECKSUM` antes de abrir la transacción DDL. La ruta del `.bak` y la salida de verificación se registran en el avance.
- **Plan de reversión (rollback):**
  1. *Fallo durante `--aplicar`:* transacción única con `ROLLBACK` automático; no queda ningún objeto creado.
  2. *Reversión controlada sin datos operativos cargados en `GanJornada*`:* ejecutar en orden inverso de FKs solo sobre las 4 tablas nuevas:
     ```sql
     DROP TABLE IF EXISTS dbo.GanJornadaActa;
     DROP TABLE IF EXISTS dbo.GanJornadaEjecucion;
     DROP TABLE IF EXISTS dbo.GanJornadaTarea;
     DROP TABLE IF EXISTS dbo.GanJornada;
     ```
     No toca `GanTarea` ni ninguna tabla del 052.
  3. *Reversión si ya existieran datos operativos en `GanJornada*`:* no hacer `DROP TABLE` directo; congelar la vista/escritura de jornadas conservando los registros ya asentados en el 052 (que siguen íntegros e independientes), o restaurar el `.bak` verificado solo bajo ventana acordada y autorización explícita de Sergio.

### 2.3 Corte 3 · TB06 (Plantilla anual versionada e historial de generación — 100 % aditivo)

- **Script DDL:** `backend/scripts/ganaderia_tablero_plantilla_20261202.py` (simula por defecto; `--aplicar` con respaldo verificado `_backup()`; `--revertir` en orden inverso de FKs solo sin datos cargados).
- **Tablas nuevas (sin alterar `GanTarea` ni `GanJornada*`):**
  - `dbo.GanPlantillaSanitaria`: cabecera versionada por establecimiento (`Version >= 1`, `Estado IN ('borrador','publicada','archivada')`, `UX_GanPSan_EstVersion`, `UX_GanPSan_EstPublicada`).
  - `dbo.GanPlantillaItem`: actividades de cada versión (`ClaveActividad`, ventana `MesDesde..MesHasta`, `DiaTentativo`, `CertezaInicial`, `GenerarJornada`, `DosisClinica DEFAULT N'A confirmar'`, `FechaClinicaEstado DEFAULT N'A confirmar'`, `FuentePlan`, `EstadoConsenso`).
  - `dbo.GanPlantillaGeneracion`: puente de idempotencia y trazabilidad (`UX_GanPGen_Unico (IdEstablecimiento, Anio, Mes, ClaveActividad)` → `IdPlantilla`, `VersionPlantilla`, `IdTarea`, `IdJornada`).
- **Contratos TB06 (mismos permisos vigentes del 053, sin tocar `permisos.py`):**
  - `GET /api/ganaderia/sanidad/plantillas` y `GET /api/ganaderia/sanidad/plantillas/{id}` (lectura).
  - `POST /api/ganaderia/sanidad/plantillas` y `POST /api/ganaderia/sanidad/plantillas/{id}/publicar` (admin, campo).
  - `POST /api/ganaderia/sanidad/plantillas/generar-mes` (admin, campo): generación mensual idempotente bajo `ganaderia_transaction("agenda")`.
  - `POST /api/ganaderia/agenda/{id}/arrastrar` y `POST /api/ganaderia/sanidad/jornadas/{id}/arrastrar` (admin, campo): arrastre auditado al año siguiente conservando `IdTarea`, `GanTarea.Ejercicio` e historial en `GanTareaEvento`.
- **TB07 (Muestra diagnóstica y caravana — 100 % aditivo):**
  - Script DDL: `backend/scripts/ganaderia_tablero_muestras_20261202.py` (`dbo.GanMuestraDiagnostica`, `UX_GanMuestra_JornadaTubo`, `UX_GanMuestra_JornadaCaravana`, `IX_GanMuestra_Pendientes`).
  - Contratos: `GET /api/ganaderia/sanidad/muestras`, `POST /api/ganaderia/sanidad/jornadas/{id}/muestras`, `POST /api/ganaderia/sanidad/muestras/{id}/resultado`, `POST /api/ganaderia/sanidad/muestras/{id}/revisar` (Veterinario/Admin). Proyección de avisos vencidos/sin revisión/seguimiento en `GET /api/ganaderia/sanidad/tablero`.
- **TB08 (Cantidades previstas, presupuesto, faltantes a 10 días y pedido manual — cero DDL nuevo):**
  - Servicio: `backend/src/features/ganaderia/presupuesto.py`. Reutiliza en solo lectura stock 052 (`GanProductoSanitario`, `GanFrasco`, `GanAplicacionSanitaria`, `GanTrabajoVeterinario`, `Compras`/`Det_Compras`/`tblRemitoCompra`), necesidades 053 (`GanTareaNecesidad`, `GanTareaEvento`) y jornadas TB05 (`GanJornada*`).
  - Contratos: `GET /api/ganaderia/sanidad/presupuesto` (solo lectura), proyección `avisos` (`faltante-insumo` a ≤ 10 días) y `presupuesto` en `GET /api/ganaderia/sanidad/tablero`, y `POST /api/ganaderia/sanidad/pedidos` (`exigir_admin`, solo Sergio: borrador manual sin crear compras ni enviar comunicaciones, con constancia auditada opcional en `GanTareaEvento`). Interfaz actualizada en `frontend/src/app/ganaderia/sanidad/tablero/page.tsx` y `frontend/src/services/ganaderiaApi.ts`.
- **TB09 (Puerto de notificación al celular, consentimiento verificable, reintentos y deduplicación — 100 % aditivo, sin depender de TB07; canal real pendiente):**
  - Script DDL: `backend/scripts/ganaderia_tablero_notificaciones_20261202.py` (simula por defecto; `--aplicar` con respaldo verificado `_backup()`; `--revertir` en orden inverso de FKs solo sin datos cargados). Tablas: `dbo.GanNotificacionConsentimiento` (`UX_GanNotifCons_DestCanal`), `dbo.GanNotificacionEnvio` (`UX_GanNotifEnv_Dedup`, `IX_GanNotifEnv_RefProv`, `IX_GanNotifEnv_TipoEstado`) y `dbo.GanNotificacionIntento` (`UX_GanNotifInt_ClaveEvento`).
  - Servicio y puerto: `backend/src/features/ganaderia/notificaciones.py` (`CanalNotificacion`, `AdaptadorSoloPantalla` por defecto sin red, `AdaptadorCelularSimulado` para pruebas sintéticas). Serialización bajo `ganaderia_transaction("agenda")`. Enriquecimiento de solo lectura `enriquecer_avisos_tablero` en `tablero.py` (degrada con seguridad si el DDL aún no está aplicado y nunca oculta avisos del tablero).
  - Contratos (mismos permisos 053, sin tocar `permisos.py`): `GET /api/ganaderia/sanidad/notificaciones`, `GET/POST /api/ganaderia/sanidad/notificaciones/consentimientos` (Admin para cualquiera; Campo/Veterinario solo propio), `POST /api/ganaderia/sanidad/notificaciones/despachar`, `POST /api/ganaderia/sanidad/notificaciones/{id}/reintentar` y `POST /api/ganaderia/sanidad/notificaciones/confirmar` (`exigir_admin`). Interfaz actualizada en `frontend/src/app/ganaderia/sanidad/tablero/page.tsx` y `frontend/src/services/ganaderiaApi.ts` mostrando estado de aviso en lenguaje de negocio.

## 3. Contratos nuevos (lectura primero; propuesta TB05 pendiente de validación)

- **GET `/api/ganaderia/sanidad/tablero?ejercicio=&modo=calendario|ganadero&alcance=&idEstablecimiento=`** (corte 1, implementado, solo lectura):
  devuelve `{ panorama, banda, porUbicar, avisos }`. En TB05, las burbujas de la banda agruparán por `idJornada` (manteniendo compatibilidad con tareas sueltas sin jornada) y sumarán `cabezasPrevistas`, `cabezasPreparadas`, `cabezasEjecutadas`, `saldoCampania` y `actaPendiente`.
- **Propuesta TB05 (Corte 2 — escritura bajo `ganaderia_transaction`, mismos roles del 053, sin tocar `permisos.py`):**
  - `POST /api/ganaderia/sanidad/jornadas` (admin, campo): crea jornada con 1 o más `idTareas` (intervenciones 053), `certeza`, `fechaTentativa`, `cabezasPrevistas` (si indica `idTareaCampania` y omite cabezas, precarga el `saldoCampania`).
  - `PUT /api/ganaderia/sanidad/jornadas/{id}` (admin, campo): actualiza datos operativos, `cabezasPreparadas`, `certeza` o agrega/quita intervenciones antes del cierre.
  - `POST /api/ganaderia/sanidad/jornadas/{id}/reprogramar` (admin, campo): reprograma la jornada y sus subtareas abiertas en bloque con un único motivo obligatorio (reusa `GanTareaEvento` bajo `ganaderia_transaction("agenda")`).
  - `POST /api/ganaderia/sanidad/jornadas/{id}/ejecuciones` (admin, campo): **registro de ejecución en campo** (total o parcial). Exige `claveIdempotencia` (en body o header `Idempotency-Key`). Corre bajo `ganaderia_transaction("agenda-cierre")` (lock compuesto `agenda → sanidad`). Invoca `sanidad.registrar_aplicacion` o `veterinaria.crear_trabajo`/`crear_observado` según el recorrido; si es campaña sin acta, marca `ActaPendiente = 1`. Si la `claveIdempotencia` ya existe, devuelve el registro previo sin re-ejecutar bajas ni resultados.
  - `POST /api/ganaderia/sanidad/jornadas/{id}/cierre-acta` (admin, campo): **cierre documental con acta** (separado de la ejecución). Exige `idActa` vigente del 052 y `claveIdempotencia`. Corre bajo `ganaderia_transaction("agenda-cierre")`. Vincula el acta en `GanJornadaActa`, apaga `ActaPendiente = 0`, calcula diferencias informativas contra previstas y ejecutadas (FR-T12) sin bloquear y sin inventar aprobador.
  - `GET /api/ganaderia/sanidad/campanias/{idTareaCampania}/saldo` (lectura): devuelve `{ previstas, ejecutadas, saldo, excedente, jornadas, actas, cabezasActa, diferenciaActa }`.
- **Sin cambios** en los contratos 052/053 existentes (`agenda.py` sigue funcionando para tareas sueltas).

## 4. Riesgos técnicos

- **R1 · "Otra planilla".** El mayor riesgo es de diseño, no de código: que el tablero vuelva a parecer planilla. Mitigación: corte 1 es solo lectura y se valida la forma con Sergio antes de construir jornada/plantilla. Criterio de aceptación: el primer vistazo responde "qué toca ahora" sin scroll ni tabla ancha (PA-01).
- **R2 · Agregación en SQL vs en memoria.** La banda por actividad×mes puede armarse en Python sobre `agenda.tareas()` (pocas filas en el piloto) sin SQL nuevo. Evita consultas pesadas y respeta objetos allowlisted. Si el volumen crece, pasar a una vista `vw_...` parametrizada (no SQL libre).
- **R3 · Ambigüedad calendario/ejercicio** (spec §5). Mitigación: derivar de la fecha, no persistir dos años ambiguos; `EjercicioGanadero` opcional solo si Sergio lo pide. Riesgo residual: campañas de borde (marzo/abril). A consensuar.
- **R4 · Trazabilidad de la muestra (37).** Un mismo número de tubo puede aparecer en campañas distintas. Resolver dentro del muestreo y conservar el resultado y seguimiento con la caravana vinculada.
- **R5 · Impacto en `GanTarea` (resuelto en propuesta TB05).** En lugar de agregar `IdJornada` a `GanTarea`, se adopta la tabla puente `GanJornadaTarea`: cero `ALTER TABLE` sobre el 053, compatibilidad total con tareas existentes y reversión limpia en 4 `DROP TABLE` aditivos.
- **R6 · Notificación celular.** Sin canal elegido; riesgo de acoplar el tablero a un proveedor. Mitigación: puerto/adaptador, impl "en pantalla" por defecto, degradación segura (spec §6). Nada de credenciales en repo/logs.
- **R7 · Dosis/ventanas inventadas.** Prohibido. El tablero distingue dosis históricas y ventanas oficiales verificadas; lo no validado va como "a confirmar con el veterinario". Las divergencias históricas (14) se consensúan, no se autocompletan.
- **R8 · Conflicto de permisos (spec §8).** Riesgo de "abrir" la aprobación por la respuesta "cualquiera". Mitigación: FR-T16 registra autoría sin ampliar acceso; no se tocan `permisos.py` ni los gates del 053 en esta etapa.
- **R9 · Doble registro / escritura fuera de 052.** El tablero no debe insertar en `GanTrabajoVeterinario`/`GanAplicacionSanitaria`/`GanActaVacunacion` por fuera de las funciones del 052/053. Reusa `sanidad.registrar_aplicacion`, `veterinaria.crear_trabajo`/`crear_observado` y `agenda.*`. Misma verificación que T027 del 053.
- **R10 · Concurrencia y reintentos en ejecuciones parciales y cierres (TB05).** A diferencia del cierre único del 053 (donde la tarea pasa a `hecha` y rechaza un segundo intento), en una **ejecución parcial** la jornada sigue abierta y un reintento de red o doble clic podría duplicar una baja FIFO de stock o un trabajo veterinario. Mitigación en dos capas: (1) `ClaveIdempotencia` obligatoria con índice `UNIQUE` y respuesta idempotente; (2) serialización obligatoria con `ganaderia_transaction("agenda-cierre")` (`sp_getapplock` orden fijo `agenda → sanidad`) + índices únicos filtrados sobre `IdTrabajo`, `IdAplicacion` e `IdActa` vigentes. Ver PA-17 a PA-21.

## 5. Verificaciones previstas (cuando se implemente, no ahora)

Patrón 053: pytest aislado con datos simulados (no escribe `WC`/`LaHerencia`), `npm run build` + chequeo TS, y control LocalDB privada para el DDL. Ver `pruebas-aceptacion.md`.

## 6. Qué NO hace esta preparación

No escribe código de producción, no crea el DDL, no importa plan, no toca DB productiva, no hace commit/push/merge/deploy, no contacta a Miguel ni envía notificaciones. Deja artefactos versionables para que Claude/Codex continúen.
