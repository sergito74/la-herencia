"""053 Tablero de Sanidad · TB06 (Corte 3): plantilla base versionada por establecimiento,
generación mensual idempotente de borradores y arrastre auditado entre años.

Reutiliza `agenda.crear_tarea` (053) y `jornadas.crear_jornada` (TB05):
- Los borradores nacen en estado `prevista` (053) y `planificada` (TB05), sujetos a la
  validación clínica del veterinario y la aprobación de Sergio (admin).
- Nunca inventa dosis ni fechas clínicas no validadas («A confirmar» por defecto).
- Repetir o ejecutar en paralelo la generación del mismo mes no duplica borradores ni
  pisa ajustes manuales.
- Publicar una nueva versión no reescribe borradores generados con versiones anteriores.
- Arrastrar un pendiente al año siguiente conserva su `IdTarea`, su `GanTarea.Ejercicio`
  histórico y su historial completo en `GanTareaEvento`.
"""

from __future__ import annotations

from datetime import date

from src.features.ganaderia import agenda, jornadas, veterinaria

ESTADOS_PLANTILLA = ("borrador", "publicada", "archivada")
ESTADOS_CONSENSO = ("confirmado", "pendiente_miguel", "pendiente_oficial")


def _d(v) -> date:
    return agenda._d(v)


def _validar_item(raw: dict) -> dict:
    clave = (raw.get("claveActividad") or "").strip()
    if not clave or len(clave) > 60:
        raise ValueError("Cada actividad de la plantilla necesita una clave identificable (máx. 60 caracteres).")
    actividad = jornadas._etiqueta_actividad(raw.get("actividad") or "")
    if not actividad:
        raise ValueError(f"Indicá la actividad visible para «{clave}».")
    titulo = (raw.get("titulo") or "").strip()
    if not titulo:
        raise ValueError(f"Indicá el título de borrador para «{clave}».")
    tipo = raw.get("tipoRecorrido")
    if tipo not in agenda.TIPOS_RECORRIDO:
        raise ValueError(f"Tipo de recorrido inválido en «{clave}».")
    subtipo = (raw.get("subtipoTrabajo") or "").strip() or None
    if tipo == "trabajo":
        if subtipo not in veterinaria.TIPOS_TRABAJO:
            raise ValueError(f"Elegí un subtipo de trabajo válido para «{clave}».")
    else:
        subtipo = None
    alcance = raw.get("alcance") or "propia"
    if alcance not in agenda.ALCANCES:
        raise ValueError(f"Alcance inválido en «{clave}».")
    mes_desde = int(raw.get("mesDesde") or 0)
    mes_hasta = int(raw.get("mesHasta") or mes_desde)
    if not (1 <= mes_desde <= 12 and 1 <= mes_hasta <= 12 and mes_desde <= mes_hasta):
        raise ValueError(f"Ventana de meses inválida en «{clave}» (debe estar entre 1 y 12).")
    dia = int(raw["diaTentativo"]) if raw.get("diaTentativo") not in (None, "") else None
    if dia is not None and not 1 <= dia <= 28:
        raise ValueError(f"El día tentativo de «{clave}» debe estar entre 1 y 28.")
    certeza = raw.get("certezaInicial") or "tentativo"
    if certeza not in jornadas.CERTEZAS:
        raise ValueError(f"Certeza inicial inválida en «{clave}».")
    responsable = (raw.get("responsable") or "").strip()
    if not responsable:
        raise ValueError(f"Indicá el responsable en «{clave}».")
    recordatorio = int(raw["recordatorioDias"]) if raw.get("recordatorioDias") not in (None, "") else agenda.RECORDATORIO_DEFAULT_DIAS
    if recordatorio < 0:
        raise ValueError(f"Los días de recordatorio en «{clave}» no pueden ser negativos.")
    fuente = (raw.get("fuentePlan") or "").strip()
    if not fuente:
        raise ValueError(f"Indicá la fuente del plan para «{clave}».")
    consenso = raw.get("estadoConsenso") or "pendiente_miguel"
    if consenso not in ESTADOS_CONSENSO:
        raise ValueError(f"Estado de consenso inválido en «{clave}».")
    # R7: nunca inventar dosis ni fechas clínicas no validadas.
    dosis_clinica = (raw.get("dosisClinica") or "").strip() or "A confirmar"
    fecha_clinica = (raw.get("fechaClinicaEstado") or "").strip() or "A confirmar"
    return {
        "claveActividad": clave,
        "actividad": actividad,
        "titulo": titulo,
        "tipoRecorrido": tipo,
        "subtipoTrabajo": subtipo,
        "alcance": alcance,
        "idCategoria": int(raw["idCategoria"]) if raw.get("idCategoria") else None,
        "mesDesde": mes_desde,
        "mesHasta": mes_hasta,
        "diaTentativo": dia,
        "certezaInicial": certeza,
        "responsable": responsable,
        "recordatorioDias": recordatorio,
        "generarJornada": bool(raw.get("generarJornada", True)),
        "dosisClinica": dosis_clinica,
        "fechaClinicaEstado": fecha_clinica,
        "fuentePlan": fuente,
        "estadoConsenso": consenso,
        "nota": (raw.get("nota") or "").strip() or None,
    }


def crear_version(datos: dict, usuario: str | None) -> dict:
    """Crea una nueva versión (en estado `borrador`) de la plantilla base de un establecimiento."""
    from src.db.connection import execute_write_transaction, fetch_one, ganaderia_transaction

    id_est = int(datos.get("idEstablecimiento") or 0)
    if id_est <= 0:
        raise ValueError("Indicá el establecimiento de la plantilla.")
    nombre = (datos.get("nombre") or "").strip()
    if not nombre:
        raise ValueError("Ponele un nombre a la plantilla.")
    raw_items = datos.get("items") or []
    if not raw_items:
        raise ValueError("Cargá al menos una actividad en la plantilla.")
    items = [_validar_item(it) for it in raw_items]
    claves = [it["claveActividad"] for it in items]
    if len(claves) != len(set(claves)):
        raise ValueError("No repitas claves de actividad dentro de la misma versión de plantilla.")
    nota = (datos.get("nota") or "").strip() or None

    with ganaderia_transaction("agenda"):
        ult = fetch_one(
            "SELECT ISNULL(MAX(Version), 0) AS v FROM dbo.GanPlantillaSanitaria "
            "WHERE IdEstablecimiento = ? AND Anulado = 0",
            (id_est,),
        )
        nueva_version = int(ult["v"] or 0) + 1
        stmts: list = [
            (
                "INSERT INTO dbo.GanPlantillaSanitaria (IdEstablecimiento, Nombre, Version, Estado, Nota, Usuario) "
                "OUTPUT INSERTED.IdPlantilla VALUES (?, ?, ?, 'borrador', ?, ?)",
                (id_est, nombre, nueva_version, nota, usuario),
            )
        ]
        for it in items:
            stmts.append(
                lambda r, item=it: (
                    "INSERT INTO dbo.GanPlantillaItem (IdPlantilla, ClaveActividad, Actividad, Titulo, "
                    "TipoRecorrido, SubtipoTrabajo, Alcance, IdCategoria, MesDesde, MesHasta, DiaTentativo, "
                    "CertezaInicial, Responsable, RecordatorioDias, GenerarJornada, DosisClinica, "
                    "FechaClinicaEstado, FuentePlan, EstadoConsenso, Nota, Usuario) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        r[0], item["claveActividad"], item["actividad"], item["titulo"],
                        item["tipoRecorrido"], item["subtipoTrabajo"], item["alcance"],
                        item["idCategoria"], item["mesDesde"], item["mesHasta"], item["diaTentativo"],
                        item["certezaInicial"], item["responsable"], item["recordatorioDias"],
                        1 if item["generarJornada"] else 0, item["dosisClinica"],
                        item["fechaClinicaEstado"], item["fuentePlan"], item["estadoConsenso"],
                        item["nota"], usuario,
                    ),
                )
            )
        res = execute_write_transaction(stmts)
        id_plantilla = res[0]

    return {
        "idPlantilla": id_plantilla,
        "idEstablecimiento": id_est,
        "version": nueva_version,
        "estado": "borrador",
        "cantidadItems": len(items),
        "usuario": usuario,
    }


def publicar_version(id_plantilla: int, usuario: str | None) -> dict:
    """Publica una versión de plantilla archivando la anterior del mismo establecimiento.

    NO modifica ni reescribe borradores (tareas/jornadas) ya generados por versiones previas.
    """
    from src.db.connection import execute_write_transaction, fetch_one, ganaderia_transaction

    with ganaderia_transaction("agenda"):
        p = fetch_one(
            "SELECT IdPlantilla AS idPlantilla, IdEstablecimiento AS idEstablecimiento, "
            "Version AS version, Estado AS estado "
            "FROM dbo.GanPlantillaSanitaria WHERE IdPlantilla = ? AND Anulado = 0",
            (id_plantilla,),
        )
        if p is None:
            raise LookupError("La versión de plantilla no existe.")
        if p["estado"] == "publicada":
            return {
                "idPlantilla": id_plantilla,
                "idEstablecimiento": p["idEstablecimiento"],
                "version": p["version"],
                "estado": "publicada",
            }
        execute_write_transaction([
            (
                "UPDATE dbo.GanPlantillaSanitaria SET Estado = 'archivada' "
                "WHERE IdEstablecimiento = ? AND Estado = 'publicada' AND Anulado = 0 AND IdPlantilla <> ?",
                (p["idEstablecimiento"], id_plantilla),
            ),
            (
                "UPDATE dbo.GanPlantillaSanitaria SET Estado = 'publicada' WHERE IdPlantilla = ?",
                (id_plantilla,),
            ),
        ])

    return {
        "idPlantilla": id_plantilla,
        "idEstablecimiento": p["idEstablecimiento"],
        "version": p["version"],
        "estado": "publicada",
        "usuario": usuario,
    }


def listar_plantillas(id_establecimiento: int | None = None) -> list[dict]:
    from src.db.connection import fetch_all

    where = "WHERE Anulado = 0"
    params: list = []
    if id_establecimiento is not None:
        where += " AND IdEstablecimiento = ?"
        params.append(id_establecimiento)
    filas = fetch_all(
        "SELECT IdPlantilla AS idPlantilla, IdEstablecimiento AS idEstablecimiento, "
        "Nombre AS nombre, Version AS version, Estado AS estado, Nota AS nota, "
        "Usuario AS usuario, FechaAlta AS fechaAlta "
        f"FROM dbo.GanPlantillaSanitaria {where} ORDER BY IdEstablecimiento, Version DESC",
        tuple(params),
    )
    for f in filas:
        if hasattr(f.get("fechaAlta"), "isoformat"):
            f["fechaAlta"] = f["fechaAlta"].isoformat()
    return filas


def detalle_plantilla(id_plantilla: int) -> dict | None:
    from src.db.connection import fetch_all, fetch_one

    p = fetch_one(
        "SELECT IdPlantilla AS idPlantilla, IdEstablecimiento AS idEstablecimiento, "
        "Nombre AS nombre, Version AS version, Estado AS estado, Nota AS nota, "
        "Usuario AS usuario, FechaAlta AS fechaAlta "
        "FROM dbo.GanPlantillaSanitaria WHERE IdPlantilla = ? AND Anulado = 0",
        (id_plantilla,),
    )
    if p is None:
        return None
    if hasattr(p.get("fechaAlta"), "isoformat"):
        p["fechaAlta"] = p["fechaAlta"].isoformat()
    items = fetch_all(
        "SELECT IdPlantillaItem AS idPlantillaItem, ClaveActividad AS claveActividad, "
        "Actividad AS actividad, Titulo AS titulo, TipoRecorrido AS tipoRecorrido, "
        "SubtipoTrabajo AS subtipoTrabajo, Alcance AS alcance, IdCategoria AS idCategoria, "
        "MesDesde AS mesDesde, MesHasta AS mesHasta, DiaTentativo AS diaTentativo, "
        "CertezaInicial AS certezaInicial, Responsable AS responsable, "
        "RecordatorioDias AS recordatorioDias, GenerarJornada AS generarJornada, "
        "DosisClinica AS dosisClinica, FechaClinicaEstado AS fechaClinicaEstado, "
        "FuentePlan AS fuentePlan, EstadoConsenso AS estadoConsenso, Nota AS nota "
        "FROM dbo.GanPlantillaItem WHERE IdPlantilla = ? AND Anulado = 0 "
        "ORDER BY MesDesde, IdPlantillaItem",
        (id_plantilla,),
    )
    for it in items:
        it["generarJornada"] = bool(it["generarJornada"])
    p["items"] = items
    return p


# ----------------------------------------------------------------- generación mensual idempotente

def generar_mes(
    id_establecimiento: int,
    anio: int,
    mes: int,
    usuario: str | None,
    *,
    id_plantilla: int | None = None,
) -> dict:
    """Genera borradores mensuales de tareas (053) y jornadas (TB05) de forma idempotente.

    - Corre bajo `ganaderia_transaction("agenda")` (`sp_getapplock`) + índice único
      `UX_GanPGen_Unico (IdEstablecimiento, Anio, Mes, ClaveActividad)`.
    - Repetir o ejecutar en paralelo el mismo mes NO duplica borradores ni pisa ajustes manuales.
    - Los borradores nacen en estado `prevista` (053) / `planificada` (TB05), sujetos a los
      controles vigentes de validación clínica y aprobación.
    """
    from src.db.connection import execute_write, fetch_all, fetch_one, ganaderia_transaction

    if id_establecimiento <= 0:
        raise ValueError("Indicá el establecimiento para generar los borradores.")
    if not 1900 <= anio <= 9999:
        raise ValueError("Indicá un año válido.")
    if not 1 <= mes <= 12:
        raise ValueError("Indicá un mes válido (1 a 12).")

    with ganaderia_transaction("agenda"):
        if id_plantilla is not None:
            plant = fetch_one(
                "SELECT IdPlantilla AS idPlantilla, IdEstablecimiento AS idEstablecimiento, "
                "Version AS version, Estado AS estado "
                "FROM dbo.GanPlantillaSanitaria WHERE IdPlantilla = ? AND Anulado = 0",
                (id_plantilla,),
            )
            if plant is None or plant["idEstablecimiento"] != id_establecimiento:
                raise LookupError("La versión de plantilla indicada no corresponde al establecimiento.")
        else:
            plant = fetch_one(
                "SELECT IdPlantilla AS idPlantilla, IdEstablecimiento AS idEstablecimiento, "
                "Version AS version, Estado AS estado "
                "FROM dbo.GanPlantillaSanitaria "
                "WHERE IdEstablecimiento = ? AND Estado = 'publicada' AND Anulado = 0",
                (id_establecimiento,),
            )
            if plant is None:
                raise ValueError("No hay una plantilla publicada para ese establecimiento.")

        items = fetch_all(
            "SELECT IdPlantillaItem AS idPlantillaItem, ClaveActividad AS claveActividad, "
            "Actividad AS actividad, Titulo AS titulo, TipoRecorrido AS tipoRecorrido, "
            "SubtipoTrabajo AS subtipoTrabajo, Alcance AS alcance, IdCategoria AS idCategoria, "
            "MesDesde AS mesDesde, MesHasta AS mesHasta, DiaTentativo AS diaTentativo, "
            "CertezaInicial AS certezaInicial, Responsable AS responsable, "
            "RecordatorioDias AS recordatorioDias, GenerarJornada AS generarJornada, "
            "DosisClinica AS dosisClinica, FechaClinicaEstado AS fechaClinicaEstado, "
            "FuentePlan AS fuentePlan, EstadoConsenso AS estadoConsenso, Nota AS nota "
            "FROM dbo.GanPlantillaItem "
            "WHERE IdPlantilla = ? AND Anulado = 0 AND MesDesde <= ? AND MesHasta >= ? "
            "ORDER BY IdPlantillaItem",
            (plant["idPlantilla"], mes, mes),
        )

        creados: list[dict] = []
        omitidos: list[dict] = []

        for it in items:
            prev = fetch_one(
                "SELECT IdGeneracion AS idGeneracion, IdPlantilla AS idPlantilla, "
                "VersionPlantilla AS versionPlantilla, IdTarea AS idTarea, IdJornada AS idJornada "
                "FROM dbo.GanPlantillaGeneracion "
                "WHERE IdEstablecimiento = ? AND Anio = ? AND Mes = ? AND ClaveActividad = ?",
                (id_establecimiento, anio, mes, it["claveActividad"]),
            )
            if prev is not None:
                omitidos.append({
                    "claveActividad": it["claveActividad"],
                    "idTarea": prev["idTarea"],
                    "idJornada": prev["idJornada"],
                    "versionPlantilla": prev["versionPlantilla"],
                    "motivo": "Ya generado (se preservan los cambios manuales).",
                })
                continue

            # No inventar fechas oficiales si la campaña oficial está pendiente de calendario oficial.
            if it["diaTentativo"] is not None:
                fecha_prog = date(anio, mes, int(it["diaTentativo"]))
            elif it["tipoRecorrido"] == "campania" and it["estadoConsenso"] == "pendiente_oficial":
                fecha_prog = None
            else:
                fecha_prog = date(anio, mes, 15)

            nota_borrador = (
                f"Borrador plantilla v{plant['version']} · Dosis: {it['dosisClinica']} · "
                f"Fecha clínica: {it['fechaClinicaEstado']}"
            )
            if it.get("nota"):
                nota_borrador = f"{nota_borrador} · {it['nota']}"
            nota_borrador = nota_borrador[:300]

            id_tarea = agenda.crear_tarea(
                {
                    "tipoRecorrido": it["tipoRecorrido"],
                    "subtipoTrabajo": it["subtipoTrabajo"],
                    "titulo": it["titulo"],
                    "alcance": it["alcance"],
                    "establecimiento": id_establecimiento,
                    "categoria": it["idCategoria"],
                    "ejercicio": anio,
                    "fechaProgramada": fecha_prog,
                    "responsable": it["responsable"],
                    "recordatorioDias": it["recordatorioDias"],
                    "nota": nota_borrador,
                },
                usuario,
            )

            id_jornada = None
            if bool(it["generarJornada"]):
                res_j = jornadas.crear_jornada(
                    {
                        "actividad": it["actividad"],
                        "titulo": it["titulo"],
                        "alcance": it["alcance"],
                        "idEstablecimiento": id_establecimiento,
                        "ejercicio": anio,
                        "fechaTentativa": fecha_prog,
                        "certeza": it["certezaInicial"],
                        "responsable": it["responsable"],
                        "nota": nota_borrador,
                        "idTareas": [id_tarea],
                    },
                    usuario,
                )
                id_jornada = res_j["idJornada"]

            execute_write(
                "INSERT INTO dbo.GanPlantillaGeneracion (IdEstablecimiento, Anio, Mes, ClaveActividad, "
                "IdPlantilla, VersionPlantilla, IdPlantillaItem, IdTarea, IdJornada, Usuario) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    id_establecimiento, anio, mes, it["claveActividad"],
                    plant["idPlantilla"], plant["version"], it["idPlantillaItem"],
                    id_tarea, id_jornada, usuario,
                ),
            )

            creados.append({
                "claveActividad": it["claveActividad"],
                "actividad": it["actividad"],
                "titulo": it["titulo"],
                "idTarea": id_tarea,
                "idJornada": id_jornada,
                "fechaProgramada": fecha_prog.isoformat() if fecha_prog else None,
                "estado": "prevista",
                "versionPlantilla": plant["version"],
            })

    return {
        "idEstablecimiento": id_establecimiento,
        "anio": anio,
        "mes": mes,
        "idPlantilla": plant["idPlantilla"],
        "versionPlantilla": plant["version"],
        "creados": creados,
        "omitidos": omitidos,
    }


# ----------------------------------------------------------------- arrastre auditado entre años (FR-T08 / PA-06)

def arrastrar_tarea(id_tarea: int, fecha_nueva, motivo: str, usuario: str | None) -> dict:
    """Arrastra una tarea pendiente al año siguiente conservando identidad, `Ejercicio` histórico e historial.

    Registra en `GanTareaEvento` quién la movió (`Usuario`), desde cuándo (`FechaAnterior` y `FechaAlta`),
    hacia qué fecha (`FechaNueva`) y el motivo. No recrea la tarea ni cambia `GanTarea.Ejercicio`.
    """
    from src.db.connection import execute_write_transaction, fetch_all, fetch_one, ganaderia_transaction

    motivo_limpio = (motivo or "").strip()
    if not motivo_limpio:
        raise ValueError("Indicá el motivo del arrastre al año siguiente.")
    if not fecha_nueva:
        raise ValueError("Indicá la nueva fecha en el año destino.")
    nueva = _d(fecha_nueva)

    with ganaderia_transaction("agenda"):
        t = fetch_one(
            "SELECT IdTarea AS idTarea, Estado AS estado, Ejercicio AS ejercicio, "
            "FechaProgramada AS fechaProgramada "
            "FROM dbo.GanTarea WHERE IdTarea = ? AND Anulado = 0",
            (id_tarea,),
        )
        if t is None:
            raise LookupError("La tarea no existe.")
        if t["estado"] == "hecha":
            raise ValueError("La tarea ya está hecha y no se arrastra al año siguiente.")

        anterior = _d(t["fechaProgramada"]) if t["fechaProgramada"] else None
        anio_origen = anterior.year if anterior else int(t["ejercicio"])
        if nueva.year <= anio_origen:
            raise ValueError(f"El arrastre debe mover la fecha a un año posterior a {anio_origen}.")

        motivo_evento = f"Arrastre {anio_origen}→{nueva.year}: {motivo_limpio}"[:300]
        stmts: list = [
            (
                "UPDATE dbo.GanTarea SET FechaProgramada = ?, Estado = 'reprogramada' WHERE IdTarea = ?",
                (nueva, id_tarea),
            ),
            (
                "INSERT INTO dbo.GanTareaEvento (IdTarea, Tipo, EstadoAnterior, EstadoNuevo, "
                "FechaAnterior, FechaNueva, Motivo, Usuario) "
                "VALUES (?, 'reprograma', ?, 'reprogramada', ?, ?, ?, ?)",
                (id_tarea, t["estado"], anterior, nueva, motivo_evento, usuario),
            ),
        ]

        # Si pertenece a jornadas abiertas (sin cerrar), sincronizar su fecha tentativa conservando su IdJornada y Ejercicio.
        existe_j = fetch_one("SELECT OBJECT_ID('dbo.GanJornadaTarea') AS obj")
        if existe_j and existe_j["obj"] is not None:
            js = fetch_all(
                "SELECT j.IdJornada AS idJornada FROM dbo.GanJornadaTarea jt "
                "JOIN dbo.GanJornada j ON j.IdJornada = jt.IdJornada "
                "WHERE jt.IdTarea = ? AND jt.Anulado = 0 AND j.Anulado = 0 "
                "AND j.EstadoJornada NOT IN ('ejecutada', 'cerrada_con_acta')",
                (id_tarea,),
            )
            for j in js:
                stmts.append((
                    "UPDATE dbo.GanJornada SET FechaTentativa = ? WHERE IdJornada = ?",
                    (nueva, j["idJornada"]),
                ))

        execute_write_transaction(stmts)

    return {
        "idTarea": id_tarea,
        "ejercicioHistorico": t["ejercicio"],
        "fechaAnterior": anterior.isoformat() if anterior else None,
        "fechaNueva": nueva.isoformat(),
        "estado": "reprogramada",
        "motivo": motivo_evento,
        "usuario": usuario,
    }


def arrastrar_jornada(id_jornada: int, fecha_nueva, motivo: str, usuario: str | None) -> dict:
    """Arrastra una jornada pendiente y sus subtareas abiertas al año siguiente conservando identidad e historial."""
    from src.db.connection import execute_write_transaction, fetch_all, fetch_one, ganaderia_transaction

    motivo_limpio = (motivo or "").strip()
    if not motivo_limpio:
        raise ValueError("Indicá el motivo del arrastre al año siguiente.")
    if not fecha_nueva:
        raise ValueError("Indicá la nueva fecha en el año destino.")
    nueva = _d(fecha_nueva)

    with ganaderia_transaction("agenda"):
        j = fetch_one(
            "SELECT IdJornada AS idJornada, Ejercicio AS ejercicio, FechaTentativa AS fechaTentativa, "
            "EstadoJornada AS estadoJornada FROM dbo.GanJornada WHERE IdJornada = ? AND Anulado = 0",
            (id_jornada,),
        )
        if j is None:
            raise LookupError("La jornada no existe.")
        if j["estadoJornada"] in ("ejecutada", "cerrada_con_acta"):
            raise ValueError("La jornada ya está ejecutada o cerrada y no se arrastra.")

        anterior = _d(j["fechaTentativa"]) if j["fechaTentativa"] else None
        anio_origen = anterior.year if anterior else int(j["ejercicio"])
        if nueva.year <= anio_origen:
            raise ValueError(f"El arrastre debe mover la fecha a un año posterior a {anio_origen}.")

        abiertas = fetch_all(
            "SELECT t.IdTarea AS idTarea, t.Estado AS estado, t.FechaProgramada AS fecha "
            "FROM dbo.GanJornadaTarea jt "
            "JOIN dbo.GanTarea t ON t.IdTarea = jt.IdTarea "
            "WHERE jt.IdJornada = ? AND jt.Anulado = 0 AND t.Anulado = 0 AND t.Estado <> 'hecha'",
            (id_jornada,),
        )
        motivo_evento = f"Arrastre {anio_origen}→{nueva.year}: {motivo_limpio}"[:300]
        stmts: list = [
            ("UPDATE dbo.GanJornada SET FechaTentativa = ? WHERE IdJornada = ?", (nueva, id_jornada))
        ]
        for t in abiertas:
            f_ant = _d(t["fecha"]) if t["fecha"] else None
            stmts.append((
                "UPDATE dbo.GanTarea SET FechaProgramada = ?, Estado = 'reprogramada' WHERE IdTarea = ?",
                (nueva, t["idTarea"]),
            ))
            stmts.append((
                "INSERT INTO dbo.GanTareaEvento (IdTarea, Tipo, EstadoAnterior, EstadoNuevo, "
                "FechaAnterior, FechaNueva, Motivo, Usuario) "
                "VALUES (?, 'reprograma', ?, 'reprogramada', ?, ?, ?, ?)",
                (t["idTarea"], t["estado"], f_ant, nueva, motivo_evento, usuario),
            ))
        execute_write_transaction(stmts)

    return {
        "idJornada": id_jornada,
        "ejercicioHistorico": j["ejercicio"],
        "fechaAnterior": anterior.isoformat() if anterior else None,
        "fechaNueva": nueva.isoformat(),
        "tareasArrastradas": len(abiertas),
        "motivo": motivo_evento,
        "usuario": usuario,
    }
