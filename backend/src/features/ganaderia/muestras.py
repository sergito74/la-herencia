"""053 Tablero de Sanidad · TB07: trazabilidad diagnóstica de tubo de muestra, caravana,
resultado y seguimiento dentro de cada jornada (FR-T15 / R4 / PA-13).

Reutiliza `GanJornada` (TB05), `GanTarea` y `GanTareaSeguimiento` (053), y
`GanTrabajoVeterinario` / `GanObservado` (052).
- El número de tubo es único DENTRO de la jornada (`UX_GanMuestra_JornadaTubo`),
  por lo que un mismo número en otra jornada/campaña nunca mezcla resultados.
- Al cargar un resultado positivo o sospechoso (o si se pide seguimiento), crea
  automáticamente `GanObservado` vía `veterinaria.crear_observado` y su
  `GanTareaSeguimiento` asociado en la misma transacción.
- Expone avisos de resultados vencidos y muestras pendientes de revisión al Tablero,
  con destinatario configurable (por defecto Miguel Basterrechea).
"""

from __future__ import annotations

from datetime import date

from src.features.ganaderia import agenda, veterinaria

TIPOS_MUESTREO = ("sangrado", "raspaje", "tacto", "otro")
ESTADOS_RESULTADO = ("pendiente", "negativo", "positivo", "sospechoso", "invalido")
DESTINATARIO_DEFAULT = "Miguel Basterrechea"


class ConflictoMuestra(Exception):
    """Conflicto de unicidad de tubo o caravana dentro de la misma jornada (HTTP 409)."""


def _d(v) -> date:
    return agenda._d(v)


def registrar_muestras(id_jornada: int, datos: dict, usuario: str | None) -> dict:
    """Registra una o más muestras (tubo ↔ caravana) dentro de una jornada de muestreo."""
    from src.db.connection import execute_write_transaction, fetch_one, ganaderia_transaction

    tipo = (datos.get("tipoMuestreo") or "sangrado").strip().lower()
    if tipo not in TIPOS_MUESTREO:
        raise ValueError("Elegí un tipo de muestreo válido: sangrado, raspaje, tacto u otro.")
    fecha_toma = _d(datos["fechaToma"]) if datos.get("fechaToma") else date.today()
    fecha_limite = _d(datos["fechaLimiteResultado"]) if datos.get("fechaLimiteResultado") else None
    if fecha_limite and fecha_limite < fecha_toma:
        raise ValueError("La fecha límite de resultado no puede ser anterior a la toma de muestra.")
    destinatario = (datos.get("destinatarioAviso") or "").strip() or DESTINATARIO_DEFAULT
    id_tarea = int(datos["idTarea"]) if datos.get("idTarea") else None
    id_trabajo = int(datos["idTrabajo"]) if datos.get("idTrabajo") else None

    raw_muestras = datos.get("muestras") or []
    if not raw_muestras:
        raise ValueError("Cargá al menos un tubo con su caravana.")

    normalizadas: list[dict] = []
    tubos_lote: set[str] = set()
    caravanas_lote: set[str] = set()
    for m in raw_muestras:
        tubo = (m.get("numeroTubo") or "").strip()
        caravana = (m.get("caravana") or "").strip()
        if not tubo or not caravana:
            raise ValueError("Cada muestra necesita número de tubo y caravana.")
        if tubo in tubos_lote:
            raise ConflictoMuestra(f"El tubo «{tubo}» está repetido en la misma carga.")
        if caravana in caravanas_lote:
            raise ConflictoMuestra(f"La caravana «{caravana}» está repetida en la misma carga.")
        tubos_lote.add(tubo)
        caravanas_lote.add(caravana)
        normalizadas.append({
            "numeroTubo": tubo,
            "caravana": caravana,
            "cuig": (m.get("cuig") or "").strip() or None,
            "nota": (m.get("nota") or "").strip() or None,
        })

    with ganaderia_transaction("agenda"):
        j = fetch_one(
            "SELECT IdJornada AS idJornada FROM dbo.GanJornada WHERE IdJornada = ? AND Anulado = 0",
            (id_jornada,),
        )
        if j is None:
            raise LookupError("La jornada no existe.")

        if id_tarea is not None:
            vinc = fetch_one(
                "SELECT 1 AS ok FROM dbo.GanJornadaTarea WHERE IdJornada = ? AND IdTarea = ? AND Anulado = 0",
                (id_jornada, id_tarea),
            )
            if vinc is None:
                raise ValueError("La tarea indicada no pertenece a esta jornada.")
        if id_trabajo is not None:
            tr = fetch_one(
                "SELECT Anulado AS anulado FROM dbo.GanTrabajoVeterinario WHERE IdTrabajo = ?",
                (id_trabajo,),
            )
            if tr is None or tr["anulado"]:
                raise ValueError("El trabajo veterinario indicado no existe o está anulado.")

        for item in normalizadas:
            dup_t = fetch_one(
                "SELECT IdMuestra AS id FROM dbo.GanMuestraDiagnostica "
                "WHERE IdJornada = ? AND NumeroTubo = ? AND Anulado = 0",
                (id_jornada, item["numeroTubo"]),
            )
            if dup_t is not None:
                raise ConflictoMuestra(
                    f"El tubo «{item['numeroTubo']}» ya está registrado en esta jornada."
                )
            dup_c = fetch_one(
                "SELECT IdMuestra AS id FROM dbo.GanMuestraDiagnostica "
                "WHERE IdJornada = ? AND Caravana = ? AND Anulado = 0",
                (id_jornada, item["caravana"]),
            )
            if dup_c is not None:
                raise ConflictoMuestra(
                    f"La caravana «{item['caravana']}» ya tiene un tubo registrado en esta jornada."
                )

        stmts = [
            (
                "INSERT INTO dbo.GanMuestraDiagnostica (IdJornada, IdTarea, IdTrabajo, TipoMuestreo, "
                "NumeroTubo, Caravana, Cuig, FechaToma, FechaLimiteResultado, EstadoResultado, "
                "DestinatarioAviso, Nota, Usuario) "
                "OUTPUT INSERTED.IdMuestra VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, N'pendiente', ?, ?, ?)",
                (
                    id_jornada, id_tarea, id_trabajo, tipo, item["numeroTubo"], item["caravana"],
                    item["cuig"], fecha_toma, fecha_limite, destinatario, item["nota"], usuario,
                ),
            )
            for item in normalizadas
        ]
        ids = execute_write_transaction(stmts)

    return {
        "idJornada": id_jornada,
        "tipoMuestreo": tipo,
        "registradas": [
            {"idMuestra": mid, "numeroTubo": it["numeroTubo"], "caravana": it["caravana"]}
            for mid, it in zip(ids, normalizadas)
        ],
    }


def registrar_resultado(id_muestra: int, datos: dict, usuario: str | None) -> dict:
    """Incorpora el resultado de una muestra conservando el vínculo tubo ↔ caravana y creando
    `GanObservado` + `GanTareaSeguimiento` (052/053) cuando el resultado requiere seguimiento."""
    from src.db.connection import execute_insert_returning_id, execute_write, fetch_one, ganaderia_transaction

    estado = (datos.get("estadoResultado") or "").strip().lower()
    if estado not in ("negativo", "positivo", "sospechoso", "invalido"):
        raise ValueError("Indicá un resultado válido: negativo, positivo, sospechoso o inválido.")
    fecha_res = _d(datos["fechaResultado"]) if datos.get("fechaResultado") else date.today()
    detalle = (datos.get("resultadoDetalle") or "").strip() or None
    requiere_seg = bool(datos.get("crearSeguimiento")) or estado in ("positivo", "sospechoso")

    with ganaderia_transaction("agenda-cierre"):
        m = fetch_one(
            "SELECT IdMuestra AS idMuestra, IdJornada AS idJornada, IdTarea AS idTarea, "
            "IdTrabajo AS idTrabajo, TipoMuestreo AS tipoMuestreo, NumeroTubo AS numeroTubo, "
            "Caravana AS caravana, Cuig AS cuig, IdObservado AS idObservado, "
            "IdSeguimiento AS idSeguimiento, DestinatarioAviso AS destinatarioAviso "
            "FROM dbo.GanMuestraDiagnostica WHERE IdMuestra = ? AND Anulado = 0",
            (id_muestra,),
        )
        if m is None:
            raise LookupError("La muestra indicada no existe.")

        id_obs = m["idObservado"]
        id_seg = m["idSeguimiento"]

        if requiere_seg and id_obs is None:
            motivo_obs = (
                (datos.get("motivoObservado") or "").strip()
                or f"{m['tipoMuestreo'].capitalize()} {estado} ({m['numeroTubo']})"
            )[:40]
            id_obs = veterinaria.crear_observado(
                {
                    "caravana": m["caravana"],
                    "cuig": m["cuig"],
                    "motivo": motivo_obs,
                    "fecha": fecha_res,
                    "resultado": detalle or estado,
                    "destino": datos.get("destino"),
                    "idTrabajo": m["idTrabajo"],
                },
                usuario,
            )
            id_tarea_seg = m["idTarea"]
            if id_tarea_seg is None:
                t_j = fetch_one(
                    "SELECT TOP 1 IdTarea AS idTarea FROM dbo.GanJornadaTarea "
                    "WHERE IdJornada = ? AND Anulado = 0 ORDER BY Orden, IdJornadaTarea",
                    (m["idJornada"],),
                )
                id_tarea_seg = t_j["idTarea"] if t_j else None
            if id_tarea_seg is not None and id_seg is None:
                id_seg = execute_insert_returning_id(
                    "INSERT INTO dbo.GanTareaSeguimiento (IdTarea, IdObservado, Responsable, "
                    "FechaObjetivo, Nota, Usuario) OUTPUT INSERTED.IdSeguimiento VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        id_tarea_seg,
                        id_obs,
                        (datos.get("responsableSeguimiento") or m["destinatarioAviso"] or DESTINATARIO_DEFAULT),
                        _d(datos["fechaObjetivoSeguimiento"]) if datos.get("fechaObjetivoSeguimiento") else None,
                        detalle,
                        usuario,
                    ),
                )

        execute_write(
            "UPDATE dbo.GanMuestraDiagnostica SET EstadoResultado = ?, ResultadoDetalle = ?, "
            "FechaResultado = ?, IdObservado = ?, IdSeguimiento = ? WHERE IdMuestra = ?",
            (estado, detalle, fecha_res, id_obs, id_seg, id_muestra),
        )

    return {
        "idMuestra": id_muestra,
        "idJornada": m["idJornada"],
        "numeroTubo": m["numeroTubo"],
        "caravana": m["caravana"],
        "estadoResultado": estado,
        "fechaResultado": fecha_res.isoformat(),
        "idObservado": id_obs,
        "idSeguimiento": id_seg,
        "pendienteRevision": True,
    }


def marcar_revisada(id_muestra: int, nota: str | None, usuario: str | None) -> dict:
    """Registra la revisión manual del resultado diagnóstico (por Miguel/Veterinario o Admin)."""
    from src.db.connection import execute_write, fetch_one, ganaderia_transaction

    with ganaderia_transaction("agenda"):
        m = fetch_one(
            "SELECT IdMuestra AS idMuestra, EstadoResultado AS estadoResultado "
            "FROM dbo.GanMuestraDiagnostica WHERE IdMuestra = ? AND Anulado = 0",
            (id_muestra,),
        )
        if m is None:
            raise LookupError("La muestra indicada no existe.")
        if m["estadoResultado"] == "pendiente":
            raise ValueError("Cargá primero el resultado de la muestra antes de marcarla como revisada.")
        execute_write(
            "UPDATE dbo.GanMuestraDiagnostica SET RevisadoPor = ?, FechaRevision = SYSDATETIME(), "
            "Nota = COALESCE(?, Nota) WHERE IdMuestra = ?",
            (usuario, (nota or "").strip() or None, id_muestra),
        )
    return {"idMuestra": id_muestra, "revisadoPor": usuario, "pendienteRevision": False}


def listar_muestras(
    *,
    id_jornada: int | None = None,
    solo_pendientes: bool = False,
    hoy: date | None = None,
) -> list[dict]:
    """Lista muestras diagnósticas con su vínculo tubo ↔ caravana, resultado, vencimiento y seguimiento."""
    from src.db.connection import fetch_all, fetch_one

    existe = fetch_one("SELECT OBJECT_ID('dbo.GanMuestraDiagnostica') AS obj")
    if not existe or existe["obj"] is None:
        return []

    ref = hoy or date.today()
    filtros = ["m.Anulado = 0"]
    params: list = []
    if id_jornada is not None:
        filtros.append("m.IdJornada = ?")
        params.append(id_jornada)
    if solo_pendientes:
        filtros.append(
            "(m.EstadoResultado = N'pendiente' OR m.RevisadoPor IS NULL OR ISNULL(s.Cerrado, 1) = 0)"
        )

    filas = fetch_all(
        "SELECT m.IdMuestra AS idMuestra, m.IdJornada AS idJornada, j.Titulo AS jornadaTitulo, "
        "m.IdTarea AS idTarea, m.IdTrabajo AS idTrabajo, m.TipoMuestreo AS tipoMuestreo, "
        "m.NumeroTubo AS numeroTubo, m.Caravana AS caravana, m.Cuig AS cuig, "
        "m.FechaToma AS fechaToma, m.FechaLimiteResultado AS fechaLimiteResultado, "
        "m.EstadoResultado AS estadoResultado, m.ResultadoDetalle AS resultadoDetalle, "
        "m.FechaResultado AS fechaResultado, m.RevisadoPor AS revisadoPor, "
        "m.FechaRevision AS fechaRevision, m.DestinatarioAviso AS destinatarioAviso, "
        "m.IdObservado AS idObservado, m.IdSeguimiento AS idSeguimiento, "
        "s.Cerrado AS seguimientoCerrado, m.Nota AS nota "
        "FROM dbo.GanMuestraDiagnostica m "
        "JOIN dbo.GanJornada j ON j.IdJornada = m.IdJornada "
        "LEFT JOIN dbo.GanTareaSeguimiento s ON s.IdSeguimiento = m.IdSeguimiento "
        f"WHERE {' AND '.join(filtros)} "
        "ORDER BY m.IdJornada, m.NumeroTubo, m.IdMuestra",
        tuple(params),
    )
    for f in filas:
        for k in ("fechaToma", "fechaLimiteResultado", "fechaResultado"):
            if f.get(k) is not None:
                f[k] = _d(f[k]).isoformat()
        if hasattr(f.get("fechaRevision"), "isoformat"):
            f["fechaRevision"] = f["fechaRevision"].isoformat()
        f["vencida"] = bool(
            f["estadoResultado"] == "pendiente"
            and f["fechaLimiteResultado"] is not None
            and _d(f["fechaLimiteResultado"]) < ref
        )
        f["pendienteRevision"] = bool(f["estadoResultado"] != "pendiente" and not f["revisadoPor"])
        f["seguimientoPendiente"] = bool(f["idSeguimiento"] is not None and not f["seguimientoCerrado"])
    return filas


def avisos_para_tablero(hoy: date, *, id_establecimiento: int | None = None) -> list[dict]:
    """Avisos de diagnóstico vencidos o pendientes de revisión/seguimiento para el Tablero (FR-T15)."""
    from src.db.connection import fetch_all, fetch_one

    existe = fetch_one("SELECT OBJECT_ID('dbo.GanMuestraDiagnostica') AS obj")
    if not existe or existe["obj"] is None:
        return []

    filtros = ["m.Anulado = 0", "j.Anulado = 0"]
    params: list = []
    if id_establecimiento is not None:
        filtros.append("j.IdEstablecimiento = ?")
        params.append(id_establecimiento)

    filas = fetch_all(
        "SELECT m.IdMuestra AS idMuestra, j.Titulo AS jornadaTitulo, m.TipoMuestreo AS tipoMuestreo, "
        "m.NumeroTubo AS numeroTubo, m.Caravana AS caravana, m.FechaLimiteResultado AS fechaLimite, "
        "m.EstadoResultado AS estadoResultado, m.RevisadoPor AS revisadoPor, "
        "m.DestinatarioAviso AS destinatarioAviso, m.IdSeguimiento AS idSeguimiento, "
        "s.Cerrado AS seguimientoCerrado "
        "FROM dbo.GanMuestraDiagnostica m "
        "JOIN dbo.GanJornada j ON j.IdJornada = m.IdJornada "
        "LEFT JOIN dbo.GanTareaSeguimiento s ON s.IdSeguimiento = m.IdSeguimiento "
        f"WHERE {' AND '.join(filtros)}",
        tuple(params),
    )
    avisos: list[dict] = []
    vencidas = [
        f for f in filas
        if f["estadoResultado"] == "pendiente" and f["fechaLimite"] is not None and _d(f["fechaLimite"]) < hoy
    ]
    sin_revision = [
        f for f in filas
        if f["estadoResultado"] != "pendiente" and not f["revisadoPor"]
    ]
    con_seg = [
        f for f in filas
        if f["idSeguimiento"] is not None and not f["seguimientoCerrado"]
    ]
    if vencidas:
        dest = vencidas[0]["destinatarioAviso"] or DESTINATARIO_DEFAULT
        avisos.append({
            "tipo": "diagnostico-vencido",
            "destinatario": dest,
            "texto": f"Hay {len(vencidas)} resultado(s) de muestreo vencido(s) sin cargar (avisar a {dest}).",
        })
    if sin_revision:
        dest = sin_revision[0]["destinatarioAviso"] or DESTINATARIO_DEFAULT
        avisos.append({
            "tipo": "diagnostico-sin-revision",
            "destinatario": dest,
            "texto": f"Hay {len(sin_revision)} resultado(s) de muestreo pendiente(s) de revisión por {dest}.",
        })
    if con_seg:
        dest = con_seg[0]["destinatarioAviso"] or DESTINATARIO_DEFAULT
        avisos.append({
            "tipo": "diagnostico-seguimiento",
            "destinatario": dest,
            "texto": f"Hay {len(con_seg)} animal(es) con seguimiento diagnóstico abierto (destinatario: {dest}).",
        })
    return avisos
