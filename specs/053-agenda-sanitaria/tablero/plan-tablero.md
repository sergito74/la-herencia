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

## 2. Modelo de datos (delta, cortes 2–3; no toca 052/053)

### GanJornada (agrupa tareas del mismo día/lote tentativo)
| Columna | Tipo | Nota |
|---|---|---|
| IdJornada | int PK identity | |
| IdEstablecimiento | int NULL FK Establecimientos | piloto La Herencia |
| Actividad | nvarchar(40) | p. ej. "Revisación de toros", "Aftosa 1ª", "Destete" (FR-T02) |
| IdCampaniaOficial | int NULL FK GanCampaniaOficial | si es campaña |
| FechaTentativa | date NULL | tentativa hasta confirmarse (resp. 10) |
| Certeza | nvarchar(10) CHECK ('tentativo','oficial','confirmado') | FR-T05; independiente del Estado 053 |
| Responsable | nvarchar(60) | |
| Instalaciones | nvarchar(120) NULL | |
| CabezasProgramadas | int NULL | momento 1 (FR-T04) |
| CabezasPreparadas | int NULL | momento 2 |
| CabezasEjecutadas | int NULL | momento 3 |
| EjercicioGanadero | nvarchar(9) NULL | solo si hay que forzarlo; si NULL se deriva (spec §5) |
| ActaTentativa | bit DEFAULT 0 | "hecho con acta pendiente" (FR-T13, resp. 34) |
| *(auditoría + anulación)* | | `_aud`/`_anula` |

`Saldo = CabezasProgramadas − CabezasEjecutadas` (derivado, FR-T04/resp.20). Varias jornadas por campaña: N filas con misma Actividad/IdCampaniaOficial.

### Relación de tarea con jornada (N:1)
Alternativa mínima: columna `GanTarea.IdJornada int NULL FK GanJornada`. **Decisión:** usar la columna en `GanTarea` (una tarea pertenece a lo sumo a una jornada) en vez de tabla puente, salvo que se necesite N:N (no previsto). Esto **sí agrega una columna** a `GanTarea` → requiere DDL con backup; no cambia la semántica existente (NULL = tareas 053 actuales).

### GanPlantillaSanitaria (corte 3)
Actividad × categoría × ventana habitual (mes desde/hasta) × certeza inicial × recordatorioDías, por establecimiento. La generación crea `GanTarea`/`GanJornada` en estado `prevista`/`tentativo`. **No** guarda dosis clínicas no validadas (resp. 14/24): la dosis queda "a confirmar".

### Muestra diagnóstica y caravana (FR-T15, resp. 37)
Reutilizar la identificación animal del 052. Modelar número de tubo único dentro del muestreo, caravana vinculada y resultado asociado. Verificar el soporte existente del 052 antes de definir el delta de persistencia.

## 3. Contratos nuevos (lectura primero)

- **GET `/api/ganaderia/sanidad/tablero?ejercicio=&modo=calendario|ganadero&alcance=`** (corte 1, solo lectura):
  `{ panorama: {ahora:[...], proximo:[...], atrasado:[...]}, banda: [{actividad, meses:[{mes, jornadas:[{idJornada?, certeza, estado, cabezas, fecha}]}]}], avisos:[{tipo:"ventana-sin-fecha"|"faltante-insumo"|"vacunador-2027", texto}] }`.
  Permisos de **lectura** del 053 (`admin|campo|veterinario|lectura`). Nombres de negocio (FR-015).
- **Cortes 2–3** agregan `POST/PUT /api/ganaderia/sanidad/jornadas`, `POST .../jornadas/{id}/reprogramar` (reusa motivo obligatorio), `POST .../plantilla/generar?ejercicio=`. Reutilizan los gates del 053; **no** crean permisos nuevos (FR-T16).
- **Sin cambios** en los contratos 052/053.

## 4. Riesgos técnicos

- **R1 · "Otra planilla".** El mayor riesgo es de diseño, no de código: que el tablero vuelva a parecer planilla. Mitigación: corte 1 es solo lectura y se valida la forma con Sergio antes de construir jornada/plantilla. Criterio de aceptación: el primer vistazo responde "qué toca ahora" sin scroll ni tabla ancha (PA-01).
- **R2 · Agregación en SQL vs en memoria.** La banda por actividad×mes puede armarse en Python sobre `agenda.tareas()` (pocas filas en el piloto) sin SQL nuevo. Evita consultas pesadas y respeta objetos allowlisted. Si el volumen crece, pasar a una vista `vw_...` parametrizada (no SQL libre).
- **R3 · Ambigüedad calendario/ejercicio** (spec §5). Mitigación: derivar de la fecha, no persistir dos años ambiguos; `EjercicioGanadero` opcional solo si Sergio lo pide. Riesgo residual: campañas de borde (marzo/abril). A consensuar.
- **R4 · Trazabilidad de la muestra (37).** Un mismo número de tubo puede aparecer en campañas distintas. Resolver dentro del muestreo y conservar el resultado y seguimiento con la caravana vinculada.
- **R5 · Columna nueva en `GanTarea` (IdJornada).** Toca una tabla del 053. Mitigación: NULLable, DDL idempotente con backup verificado, `--aplicar` solo con autorización de Sergio; las tareas 053 existentes quedan sin jornada (NULL) y siguen funcionando. Alternativa sin tocar `GanTarea`: tabla puente `GanJornadaTarea(IdJornada, IdTarea)` — se deja como opción si Sergio prefiere no alterar `GanTarea`.
- **R6 · Notificación celular.** Sin canal elegido; riesgo de acoplar el tablero a un proveedor. Mitigación: puerto/adaptador, impl "en pantalla" por defecto, degradación segura (spec §6). Nada de credenciales en repo/logs.
- **R7 · Dosis/ventanas inventadas.** Prohibido. El tablero distingue dosis históricas y ventanas oficiales verificadas; lo no validado va como "a confirmar con el veterinario". Las divergencias históricas (14) se consensúan, no se autocompletan.
- **R8 · Conflicto de permisos (spec §8).** Riesgo de "abrir" la aprobación por la respuesta "cualquiera". Mitigación: FR-T16 registra autoría sin ampliar acceso; no se tocan `permisos.py` ni los gates del 053 en esta etapa.
- **R9 · Doble registro / escritura fuera de 052.** El tablero no debe insertar en `GanTrabajoVeterinario`/`GanAplicacionSanitaria`/`GanActaVacunacion` por fuera de las funciones del 052/053. Reusa `agenda.cerrar_*`. Misma verificación que T027 del 053.

## 5. Verificaciones previstas (cuando se implemente, no ahora)

Patrón 053: pytest aislado con datos simulados (no escribe `WC`/`LaHerencia`), `npm run build` + chequeo TS, y control LocalDB privada para el DDL. Ver `pruebas-aceptacion.md`.

## 6. Qué NO hace esta preparación

No escribe código de producción, no crea el DDL, no importa plan, no toca DB productiva, no hace commit/push/merge/deploy, no contacta a Miguel ni envía notificaciones. Deja artefactos versionables para que Claude/Codex continúen.
