"""053 Tablero de Sanidad · TB05 (Corte 2): jornadas operativas, ejecuciones parciales
y cierre documental con acta.

Reutiliza sin duplicar las tablas y servicios del 052/053 (`GanTarea`, `GanTareaEvento`,
`GanTareaSeguimiento`, `sanidad.registrar_aplicacion`, `veterinaria.crear_trabajo`,
`veterinaria.crear_observado`, `GanActaVacunacion`) y corre todas las escrituras bajo
`ganaderia_transaction("agenda")` o `ganaderia_transaction("agenda-cierre")` (orden fijo
`agenda → sanidad`). No modifica `GanTarea` ni los permisos vigentes.
"""

from __future__ import annotations

from datetime import date

from src.features.ganaderia import agenda, sanidad, veterinaria

CERTEZAS = ("tentativo", "oficial", "confirmado")
ESTADOS_JORNADA = (
    "planificada",
    "preparada",
    "ejecutada_parcial",
    "ejecutada",
    "cerrada_con_acta",
)
ALCANCES = ("propia", "terceros")

_ETIQUETAS_ACTIVIDAD = {
    "RevisiónToros": "Revisación de toros",
}


class ConflictoJornada(Exception):
    """Conflicto operativo o de unicidad (HTTP 409)."""


def _d(v) -> date:
    return agenda._d(v)


def _etiqueta_actividad(nombre: str) -> str:
    limpio = (nombre or "").strip()
    return _ETIQUETAS_ACTIVIDAD.get(limpio, limpio)


def _clave_idempotencia(datos: dict, clave_header: str | None) -> str:
    clave = (clave_header or datos.get("claveIdempotencia") or "").strip()
    if not clave:
        raise ValueError("Indicá una clave de idempotencia para registrar la operación.")
    if len(clave) > 64:
        raise ValueError("La clave de idempotencia no puede superar los 64 caracteres.")
    return clave


def _normalizar_tareas_entrada(datos: dict) -> list[dict]:
    """Acepta `idTareas: [1, 2]` o `tareas: [{idTarea, orden?, cabezasPrevistas?, cabezasPreparadas?, nota?}]`."""
    salida: list[dict] = []
    vistos: set[int] = set()
    if datos.get("tareas"):
        for idx, item in enumerate(datos["tareas"], start=1):
            id_t = int(item["idTarea"])
            if id_t in vistos:
                continue
            vistos.add(id_t)
            cab_prev = int(item["cabezasPrevistas"]) if item.get("cabezasPrevistas") not in (None, "") else None
            if cab_prev is not None and cab_prev <= 0:
                raise ValueError("Las cabezas previstas de cada intervención deben ser mayores a cero.")
            cab_prep = int(item["cabezasPreparadas"]) if item.get("cabezasPreparadas") not in (None, "") else None
            if cab_prep is not None and cab_prep < 0:
                raise ValueError("Las cabezas preparadas no pueden ser negativas.")
            salida.append({
                "idTarea": id_t,
                "orden": int(item.get("orden") or idx),
                "cabezasPrevistas": cab_prev,
                "cabezasPreparadas": cab_prep,
                "nota": (item.get("nota") or "").strip() or None,
            })
    elif datos.get("idTareas"):
        for idx, raw_id in enumerate(datos["idTareas"], start=1):
            id_t = int(raw_id)
            if id_t in vistos:
                continue
            vistos.add(id_t)
            salida.append({
                "idTarea": id_t,
                "orden": idx,
                "cabezasPrevistas": None,
                "cabezasPreparadas": None,
                "nota": None,
            })
    return salida


def _formatear_diferencia(valor: int | None) -> str:
    if valor is None:
        return "sin dato"
    if valor < 0:
        return f"−{abs(valor)}"
    if valor > 0:
        return f"+{valor}"
    return "0"


def _texto_conciliacion(cabezas_acta: int, ejecutadas: int, previstas: int | None) -> str:
    base = f"Acta {cabezas_acta} / Ejecutadas {ejecutadas}"
    if previstas is not None:
        diff = cabezas_acta - previstas
        return f"{base} / Previstas {previstas} · Dif. {_formatear_diferencia(diff)}"
    diff = cabezas_acta - ejecutadas
    return f"{base} · Dif. {_formatear_diferencia(diff)}"


def _saldo_campania_en_tx(id_tarea_campania: int) -> dict:
    """Calcula el saldo de campaña dentro de la transacción/conexión activa."""
    from src.db.connection import fetch_all, fetch_one

    tarea_camp = fetch_one(
        "SELECT IdTarea AS idTarea, Titulo AS titulo, Cabezas AS cabezas, "
        "IdCampaniaOficial AS idCampaniaOficial, IdEstablecimiento AS idEstablecimiento, "
        "Ejercicio AS ejercicio, Alcance AS alcance "
        "FROM dbo.GanTarea WHERE IdTarea = ? AND Anulado = 0",
        (id_tarea_campania,),
    )
    if tarea_camp is None:
        raise LookupError("La campaña indicada no existe.")

    jornadas_rows = fetch_all(
        "SELECT j.IdJornada AS idJornada, j.Titulo AS titulo, j.FechaTentativa AS fechaTentativa, "
        "j.Certeza AS certeza, j.EstadoJornada AS estadoJornada, "
        "j.CabezasPrevistas AS cabezasPrevistas, j.CabezasPreparadas AS cabezasPreparadas, "
        "j.CabezasEjecutadas AS cabezasEjecutadas, j.ActaPendiente AS actaPendiente "
        "FROM dbo.GanJornada j "
        "WHERE j.Anulado = 0 AND ("
        "  j.IdTareaCampania = ? OR EXISTS ("
        "    SELECT 1 FROM dbo.GanJornadaTarea jt "
        "    WHERE jt.IdJornada = j.IdJornada AND jt.IdTarea = ? AND jt.Anulado = 0"
        "  )"
        ") ORDER BY CASE WHEN j.FechaTentativa IS NULL THEN 1 ELSE 0 END, j.FechaTentativa, j.IdJornada",
        (id_tarea_campania, id_tarea_campania),
    )

    ids_jornadas = [r["idJornada"] for r in jornadas_rows]
    if ids_jornadas:
        placeholders = ",".join("?" for _ in ids_jornadas)
        ej_row = fetch_one(
            f"SELECT ISNULL(SUM(CabezasEjecutadas), 0) AS total "
            f"FROM dbo.GanJornadaEjecucion WHERE Anulado = 0 AND IdJornada IN ({placeholders})",
            tuple(ids_jornadas),
        )
        ejecutadas = int(ej_row["total"] or 0) if ej_row else 0
        actas_rows = fetch_all(
            f"SELECT ja.IdJornadaActa AS idJornadaActa, ja.IdJornada AS idJornada, "
            f"ja.IdActa AS idActa, ja.CabezasActa AS cabezasActa, "
            f"ja.DiferenciaContraPrevistas AS diferenciaContraPrevistas, "
            f"ja.DiferenciaContraEjecutadas AS diferenciaContraEjecutadas, "
            f"ja.Nota AS nota, ja.Usuario AS usuario, ja.FechaAlta AS fechaAlta "
            f"FROM dbo.GanJornadaActa ja "
            f"WHERE ja.Anulado = 0 AND (ja.IdTareaCampania = ? OR ja.IdJornada IN ({placeholders})) "
            f"ORDER BY ja.IdJornadaActa",
            (id_tarea_campania, *ids_jornadas),
        )
    else:
        ejecutadas = 0
        actas_rows = fetch_all(
            "SELECT ja.IdJornadaActa AS idJornadaActa, ja.IdJornada AS idJornada, "
            "ja.IdActa AS idActa, ja.CabezasActa AS cabezasActa, "
            "ja.DiferenciaContraPrevistas AS diferenciaContraPrevistas, "
            "ja.DiferenciaContraEjecutadas AS diferenciaContraEjecutadas, "
            "ja.Nota AS nota, ja.Usuario AS usuario, ja.FechaAlta AS fechaAlta "
            "FROM dbo.GanJornadaActa ja "
            "WHERE ja.Anulado = 0 AND ja.IdTareaCampania = ? ORDER BY ja.IdJornadaActa",
            (id_tarea_campania,),
        )

    for j in jornadas_rows:
        if j.get("fechaTentativa") is not None:
            j["fechaTentativa"] = _d(j["fechaTentativa"]).isoformat()
        j["actaPendiente"] = bool(j["actaPendiente"])
    for a in actas_rows:
        if hasattr(a.get("fechaAlta"), "isoformat"):
            a["fechaAlta"] = a["fechaAlta"].isoformat()

    previstas = tarea_camp["cabezas"]
    if previstas is None and jornadas_rows:
        prevs = [j["cabezasPrevistas"] for j in jornadas_rows if j["cabezasPrevistas"] is not None]
        previstas = sum(prevs) if prevs else None

    saldo = max(0, previstas - ejecutadas) if previstas is not None else None
    excedente = max(0, ejecutadas - previstas) if previstas is not None else 0
    cabezas_acta = sum(int(a["cabezasActa"]) for a in actas_rows) if actas_rows else None
    diferencia_acta = (
        cabezas_acta - previstas
        if cabezas_acta is not None and previstas is not None
        else None
    )
    diferencia_acta_ejec = (
        cabezas_acta - ejecutadas
        if cabezas_acta is not None
        else None
    )
    return {
        "idTareaCampania": id_tarea_campania,
        "titulo": tarea_camp["titulo"],
        "previstas": previstas,
        "ejecutadas": ejecutadas,
        "saldo": saldo,
        "excedente": excedente,
        "jornadas": jornadas_rows,
        "actas": actas_rows,
        "cabezasActa": cabezas_acta,
        "diferenciaActa": diferencia_acta,
        "diferenciaActaEjecutadas": diferencia_acta_ejec,
    }


def saldo_campania(id_tarea_campania: int) -> dict:
    """Consulta de saldo por campaña (previstas, ejecutadas, saldo, excedente, jornadas y actas)."""
    return _saldo_campania_en_tx(id_tarea_campania)


# ----------------------------------------------------------------- alta y edición de jornadas

def _validar_tareas_vinculadas(tareas_in: list[dict], *, excluir_jornada: int | None = None) -> list[dict]:
    from src.db.connection import fetch_one

    if not tareas_in:
        raise ValueError("Asociá al menos una intervención de la agenda a la jornada.")
    validadas = []
    for item in tareas_in:
        t = fetch_one(
            "SELECT IdTarea AS idTarea, TipoRecorrido AS tipoRecorrido, SubtipoTrabajo AS subtipoTrabajo, "
            "Titulo AS titulo, Cabezas AS cabezas, Alcance AS alcance, IdEstablecimiento AS idEstablecimiento, "
            "IdCampaniaOficial AS idCampaniaOficial "
            "FROM dbo.GanTarea WHERE IdTarea = ? AND Anulado = 0",
            (item["idTarea"],),
        )
        if t is None:
            raise LookupError("Una de las intervenciones seleccionadas no existe.")
        if t["tipoRecorrido"] != "campania":
            params = [item["idTarea"]]
            extra = ""
            if excluir_jornada is not None:
                extra = " AND jt.IdJornada <> ?"
                params.append(excluir_jornada)
            ya = fetch_one(
                "SELECT TOP 1 jt.IdJornada AS idJornada FROM dbo.GanJornadaTarea jt "
                "JOIN dbo.GanJornada j ON j.IdJornada = jt.IdJornada "
                f"WHERE jt.IdTarea = ? AND jt.Anulado = 0 AND j.Anulado = 0{extra}",
                tuple(params),
            )
            if ya is not None:
                raise ConflictoJornada(
                    f"La intervención «{t['titulo']}» ya está asignada a otra jornada."
                )
        validadas.append({**item, "meta": t})
    return validadas


def crear_jornada(datos: dict, usuario: str | None) -> dict:
    """Crea una jornada operativa con una o varias intervenciones del 053 (FR-T04/FR-T05)."""
    from src.db.connection import execute_write_transaction, ganaderia_transaction

    actividad = _etiqueta_actividad(datos.get("actividad") or "")
    if not actividad:
        raise ValueError("Indicá la actividad principal de la jornada.")
    titulo = (datos.get("titulo") or "").strip()
    if not titulo:
        raise ValueError("Ponele un título a la jornada.")
    alcance = datos.get("alcance") or "propia"
    if alcance not in ALCANCES:
        raise ValueError("Indicá si la jornada es de hacienda propia o de terceros.")
    id_dueno = int(datos["idContactoDueno"]) if datos.get("idContactoDueno") else None
    if alcance == "terceros" and id_dueno is None:
        raise ValueError("Indicá el dueño de la hacienda de terceros.")
    certeza = datos.get("certeza") or "tentativo"
    if certeza not in CERTEZAS:
        raise ValueError("Elegí un nivel de certeza válido: tentativo, oficial o confirmado.")
    responsable = (datos.get("responsable") or "").strip()
    if not responsable:
        raise ValueError("Indicá el responsable de la jornada.")
    ejercicio = int(datos.get("ejercicio") or 0)
    if not 1900 <= ejercicio <= 9999:
        raise ValueError("Indicá un año válido para la jornada.")
    fecha_tentativa = _d(datos["fechaTentativa"]) if datos.get("fechaTentativa") else None
    cab_prev = int(datos["cabezasPrevistas"]) if datos.get("cabezasPrevistas") not in (None, "") else None
    if cab_prev is not None and cab_prev <= 0:
        raise ValueError("Las cabezas previstas deben ser mayores a cero.")
    cab_prep = int(datos["cabezasPreparadas"]) if datos.get("cabezasPreparadas") not in (None, "") else None
    if cab_prep is not None and cab_prep < 0:
        raise ValueError("Las cabezas preparadas no pueden ser negativas.")

    id_est = int(datos["idEstablecimiento"]) if datos.get("idEstablecimiento") else None
    id_camp_of = int(datos["idCampaniaOficial"]) if datos.get("idCampaniaOficial") else None
    id_tarea_camp = int(datos["idTareaCampania"]) if datos.get("idTareaCampania") else None
    ej_ganadero = (datos.get("ejercicioGanadero") or "").strip() or None
    instalaciones = (datos.get("instalaciones") or "").strip() or None
    nota = (datos.get("nota") or "").strip() or None

    tareas_in = _normalizar_tareas_entrada(datos)

    with ganaderia_transaction("agenda"):
        tareas_ok = _validar_tareas_vinculadas(tareas_in)

        # Si no se pasó idTareaCampania explícito pero hay una única intervención de tipo campaña, la inferimos.
        if id_tarea_camp is None:
            camps = [t["idTarea"] for t in tareas_ok if t["meta"]["tipoRecorrido"] == "campania"]
            if len(camps) == 1:
                id_tarea_camp = camps[0]

        # Precarga automática de saldo de campaña cuando se omiten cabezas previstas (FR-T04 / PA-04).
        if cab_prev is None and id_tarea_camp is not None:
            info_camp = _saldo_campania_en_tx(id_tarea_camp)
            if info_camp["saldo"] is not None and info_camp["saldo"] > 0:
                cab_prev = info_camp["saldo"]
        elif cab_prev is None:
            cabs_tareas = [t["cabezasPrevistas"] or t["meta"]["cabezas"] for t in tareas_ok]
            cabs_validas = [c for c in cabs_tareas if c is not None and c > 0]
            if len(cabs_validas) == 1:
                cab_prev = cabs_validas[0]

        if id_est is None:
            ests = {t["meta"]["idEstablecimiento"] for t in tareas_ok if t["meta"]["idEstablecimiento"]}
            if len(ests) == 1:
                id_est = next(iter(ests))

        estado_inicial = "preparada" if (cab_prep is not None and cab_prep > 0) else "planificada"

        stmts: list = [
            (
                "INSERT INTO dbo.GanJornada (IdEstablecimiento, Actividad, Titulo, IdCampaniaOficial, "
                "IdTareaCampania, Alcance, IdContactoDueno, Ejercicio, EjercicioGanadero, FechaTentativa, "
                "Certeza, EstadoJornada, Responsable, Instalaciones, CabezasPrevistas, CabezasPreparadas, "
                "CabezasEjecutadas, ActaPendiente, Nota, Usuario) "
                "OUTPUT INSERTED.IdJornada VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?)",
                (
                    id_est, actividad, titulo, id_camp_of, id_tarea_camp, alcance, id_dueno,
                    ejercicio, ej_ganadero, fecha_tentativa, certeza, estado_inicial, responsable,
                    instalaciones, cab_prev, cab_prep, nota, usuario,
                ),
            )
        ]
        for t in tareas_ok:
            sub_prev = t["cabezasPrevistas"] if t["cabezasPrevistas"] is not None else cab_prev
            stmts.append(
                lambda r, item=t, sp=sub_prev: (
                    "INSERT INTO dbo.GanJornadaTarea (IdJornada, IdTarea, Orden, CabezasPrevistas, "
                    "CabezasPreparadas, Nota, Usuario) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (r[0], item["idTarea"], item["orden"], sp, item["cabezasPreparadas"], item["nota"], usuario),
                )
            )
        res = execute_write_transaction(stmts)
        id_jornada = res[0]

    return {
        "idJornada": id_jornada,
        "cabezasPrevistas": cab_prev,
        "cabezasPreparadas": cab_prep,
        "estadoJornada": estado_inicial,
        "certeza": certeza,
        "idTareaCampania": id_tarea_camp,
    }


def editar_jornada(id_jornada: int, datos: dict, usuario: str | None) -> dict:
    """Actualiza datos operativos, cabezas preparadas, certeza o intervenciones antes del cierre."""
    from src.db.connection import execute_write_transaction, fetch_one, ganaderia_transaction

    with ganaderia_transaction("agenda"):
        actual = fetch_one(
            "SELECT IdJornada AS idJornada, Actividad AS actividad, Titulo AS titulo, "
            "FechaTentativa AS fechaTentativa, Certeza AS certeza, EstadoJornada AS estadoJornada, "
            "Responsable AS responsable, Instalaciones AS instalaciones, "
            "CabezasPrevistas AS cabezasPrevistas, CabezasPreparadas AS cabezasPreparadas, "
            "CabezasEjecutadas AS cabezasEjecutadas, Nota AS nota "
            "FROM dbo.GanJornada WHERE IdJornada = ? AND Anulado = 0",
            (id_jornada,),
        )
        if actual is None:
            raise LookupError("La jornada no existe.")
        if actual["estadoJornada"] == "cerrada_con_acta":
            raise ValueError("La jornada ya está cerrada con acta y no se puede editar.")

        actividad = _etiqueta_actividad(datos["actividad"]) if "actividad" in datos and datos["actividad"] is not None else actual["actividad"]
        if not actividad:
            raise ValueError("Indicá la actividad principal de la jornada.")
        titulo = (datos["titulo"] or "").strip() if "titulo" in datos and datos["titulo"] is not None else actual["titulo"]
        if not titulo:
            raise ValueError("Ponele un título a la jornada.")
        certeza = datos["certeza"] if "certeza" in datos and datos["certeza"] is not None else actual["certeza"]
        if certeza not in CERTEZAS:
            raise ValueError("Elegí un nivel de certeza válido: tentativo, oficial o confirmado.")
        responsable = (datos["responsable"] or "").strip() if "responsable" in datos and datos["responsable"] is not None else actual["responsable"]
        if not responsable:
            raise ValueError("Indicá el responsable de la jornada.")

        fecha_tent = (
            _d(datos["fechaTentativa"]) if datos["fechaTentativa"] else None
            if "fechaTentativa" in datos
            else (_d(actual["fechaTentativa"]) if actual["fechaTentativa"] else None)
        )
        instalaciones = (
            (datos["instalaciones"] or "").strip() or None
            if "instalaciones" in datos
            else actual["instalaciones"]
        )
        nota = (datos["nota"] or "").strip() or None if "nota" in datos else actual["nota"]

        if "cabezasPrevistas" in datos:
            cab_prev = int(datos["cabezasPrevistas"]) if datos["cabezasPrevistas"] not in (None, "") else None
            if cab_prev is not None and cab_prev <= 0:
                raise ValueError("Las cabezas previstas deben ser mayores a cero.")
        else:
            cab_prev = actual["cabezasPrevistas"]

        if "cabezasPreparadas" in datos:
            cab_prep = int(datos["cabezasPreparadas"]) if datos["cabezasPreparadas"] not in (None, "") else None
            if cab_prep is not None and cab_prep < 0:
                raise ValueError("Las cabezas preparadas no pueden ser negativas.")
        else:
            cab_prep = actual["cabezasPreparadas"]

        nuevo_estado = actual["estadoJornada"]
        if nuevo_estado == "planificada" and cab_prep is not None and cab_prep > 0:
            nuevo_estado = "preparada"

        stmts: list = [
            (
                "UPDATE dbo.GanJornada SET Actividad = ?, Titulo = ?, FechaTentativa = ?, Certeza = ?, "
                "EstadoJornada = ?, Responsable = ?, Instalaciones = ?, CabezasPrevistas = ?, "
                "CabezasPreparadas = ?, Nota = ? WHERE IdJornada = ?",
                (
                    actividad, titulo, fecha_tent, certeza, nuevo_estado, responsable,
                    instalaciones, cab_prev, cab_prep, nota, id_jornada,
                ),
            )
        ]

        if "tareas" in datos or "idTareas" in datos:
            if actual["cabezasEjecutadas"] > 0:
                raise ValueError("No se pueden reemplazar las intervenciones de una jornada que ya tiene ejecuciones.")
            tareas_in = _normalizar_tareas_entrada(datos)
            tareas_ok = _validar_tareas_vinculadas(tareas_in, excluir_jornada=id_jornada)
            stmts.append((
                "UPDATE dbo.GanJornadaTarea SET Anulado = 1, MotivoAnulacion = 'Reemplazada al editar jornada', "
                "FechaAnulacion = SYSDATETIME() WHERE IdJornada = ? AND Anulado = 0",
                (id_jornada,),
            ))
            for t in tareas_ok:
                stmts.append((
                    "INSERT INTO dbo.GanJornadaTarea (IdJornada, IdTarea, Orden, CabezasPrevistas, "
                    "CabezasPreparadas, Nota, Usuario) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (id_jornada, t["idTarea"], t["orden"], t["cabezasPrevistas"] or cab_prev,
                     t["cabezasPreparadas"], t["nota"], usuario),
                ))

        execute_write_transaction(stmts)

    return {
        "idJornada": id_jornada,
        "estadoJornada": nuevo_estado,
        "certeza": certeza,
        "cabezasPrevistas": cab_prev,
        "cabezasPreparadas": cab_prep,
    }


def reprogramar_jornada(id_jornada: int, fecha_nueva, motivo: str, usuario: str | None) -> dict:
    """Reprograma la jornada y sus subtareas abiertas en bloque con un único motivo obligatorio."""
    from src.db.connection import execute_write_transaction, fetch_all, fetch_one, ganaderia_transaction

    motivo_limpio = (motivo or "").strip()
    if not motivo_limpio:
        raise ValueError("Indicá el motivo de la reprogramación.")
    if not fecha_nueva:
        raise ValueError("Indicá la nueva fecha.")
    nueva = _d(fecha_nueva)

    with ganaderia_transaction("agenda"):
        j = fetch_one(
            "SELECT EstadoJornada AS estadoJornada FROM dbo.GanJornada WHERE IdJornada = ? AND Anulado = 0",
            (id_jornada,),
        )
        if j is None:
            raise LookupError("La jornada no existe.")
        if j["estadoJornada"] in ("ejecutada", "cerrada_con_acta"):
            raise ValueError("La jornada ya está ejecutada o cerrada y no se puede reprogramar.")

        abiertas = fetch_all(
            "SELECT t.IdTarea AS idTarea, t.Estado AS estado, t.FechaProgramada AS fecha "
            "FROM dbo.GanJornadaTarea jt "
            "JOIN dbo.GanTarea t ON t.IdTarea = jt.IdTarea "
            "WHERE jt.IdJornada = ? AND jt.Anulado = 0 AND t.Anulado = 0 AND t.Estado <> 'hecha'",
            (id_jornada,),
        )
        stmts: list = [
            ("UPDATE dbo.GanJornada SET FechaTentativa = ? WHERE IdJornada = ?", (nueva, id_jornada))
        ]
        for t in abiertas:
            anterior = _d(t["fecha"]) if t["fecha"] else None
            stmts.append((
                "UPDATE dbo.GanTarea SET FechaProgramada = ?, Estado = 'reprogramada' WHERE IdTarea = ?",
                (nueva, t["idTarea"]),
            ))
            stmts.append((
                "INSERT INTO dbo.GanTareaEvento (IdTarea, Tipo, EstadoAnterior, EstadoNuevo, "
                "FechaAnterior, FechaNueva, Motivo, Usuario) "
                "VALUES (?, 'reprograma', ?, 'reprogramada', ?, ?, ?, ?)",
                (t["idTarea"], t["estado"], anterior, nueva, motivo_limpio, usuario),
            ))
        execute_write_transaction(stmts)

    return {
        "idJornada": id_jornada,
        "fechaTentativa": nueva.isoformat(),
        "tareasReprogramadas": len(abiertas),
    }


# ----------------------------------------------------------------- registro de ejecución en campo (PA-17..PA-22)

def _respuesta_ejecucion_existente(row: dict, jornada: dict) -> dict:
    saldo_j = (
        max(0, jornada["cabezasPrevistas"] - jornada["cabezasEjecutadas"])
        if jornada["cabezasPrevistas"] is not None
        else None
    )
    saldo_c = (
        _saldo_campania_en_tx(jornada["idTareaCampania"])["saldo"]
        if jornada["idTareaCampania"]
        else None
    )
    return {
        "idEjecucion": row["idEjecucion"],
        "idJornada": row["idJornada"],
        "idTarea": row["idTarea"],
        "fechaEjecucion": _d(row["fechaEjecucion"]).isoformat(),
        "cabezasEjecutadas": row["cabezasEjecutadas"],
        "esParcial": bool(row["esParcial"]),
        "idTrabajo": row["idTrabajo"],
        "idAplicacion": row["idAplicacion"],
        "claveIdempotencia": row["claveIdempotencia"],
        "totalEjecutadasJornada": jornada["cabezasEjecutadas"],
        "estadoJornada": jornada["estadoJornada"],
        "actaPendiente": bool(jornada["actaPendiente"]),
        "saldoJornada": saldo_j,
        "saldoCampania": saldo_c,
        "reprocesado": True,
    }


def registrar_ejecucion(
    id_jornada: int,
    datos: dict,
    usuario: str | None,
    *,
    clave_header: str | None = None,
) -> dict:
    """Registro de ejecución en campo (total o parcial), separado del cierre con acta.

    - Requiere `claveIdempotencia` (en body o header `Idempotency-Key`).
    - Corre bajo `ganaderia_transaction("agenda-cierre")` (lock compuesto `agenda → sanidad`).
    - Si la clave ya existe, devuelve el registro previo sin re-ejecutar bajas ni resultados.
    - Invoca exclusivamente `veterinaria.crear_trabajo`/`crear_observado` y `sanidad.registrar_aplicacion`.
    - Ante cualquier fallo (p. ej. falta de stock, frasco vencido, falta de rubro), la transacción
      hace rollback completo (PA-18, PA-21).
    """
    from src.db.connection import (
        execute_insert_returning_id,
        execute_write,
        execute_write_transaction,
        fetch_all,
        fetch_one,
        ganaderia_transaction,
    )

    clave = _clave_idempotencia(datos, clave_header)
    fecha_ej = _d(datos["fechaEjecucion"]) if datos.get("fechaEjecucion") else date.today()
    cab_ej = int(datos.get("cabezasEjecutadas") or 0)
    if cab_ej <= 0:
        raise ValueError("Indicá una cantidad de cabezas ejecutadas mayor a cero.")
    es_parcial = bool(datos.get("esParcial"))
    nota = (datos.get("nota") or "").strip() or None
    id_tarea = int(datos["idTarea"]) if datos.get("idTarea") else None

    with ganaderia_transaction("agenda-cierre"):
        # 1. Idempotencia dentro del lock antes de cualquier efecto secundario.
        existente = fetch_one(
            "SELECT IdEjecucion AS idEjecucion, IdJornada AS idJornada, IdTarea AS idTarea, "
            "FechaEjecucion AS fechaEjecucion, CabezasEjecutadas AS cabezasEjecutadas, "
            "EsParcial AS esParcial, IdTrabajo AS idTrabajo, IdAplicacion AS idAplicacion, "
            "ClaveIdempotencia AS claveIdempotencia "
            "FROM dbo.GanJornadaEjecucion WHERE ClaveIdempotencia = ?",
            (clave,),
        )
        if existente is not None:
            if existente["idJornada"] != id_jornada:
                raise ConflictoJornada("Esa clave de idempotencia ya fue usada en otra jornada.")
            j_actual = fetch_one(
                "SELECT CabezasPrevistas AS cabezasPrevistas, CabezasEjecutadas AS cabezasEjecutadas, "
                "EstadoJornada AS estadoJornada, ActaPendiente AS actaPendiente, "
                "IdTareaCampania AS idTareaCampania "
                "FROM dbo.GanJornada WHERE IdJornada = ?",
                (id_jornada,),
            )
            return _respuesta_ejecucion_existente(existente, j_actual)

        # 2. Validar jornada e intervenciones vinculadas.
        j = fetch_one(
            "SELECT IdJornada AS idJornada, IdEstablecimiento AS idEstablecimiento, "
            "IdCampaniaOficial AS idCampaniaOficial, IdTareaCampania AS idTareaCampania, "
            "Alcance AS alcance, EstadoJornada AS estadoJornada, "
            "CabezasPrevistas AS cabezasPrevistas, CabezasEjecutadas AS cabezasEjecutadas, "
            "ActaPendiente AS actaPendiente "
            "FROM dbo.GanJornada WHERE IdJornada = ? AND Anulado = 0",
            (id_jornada,),
        )
        if j is None:
            raise LookupError("La jornada no existe.")
        if j["estadoJornada"] == "cerrada_con_acta":
            raise ValueError("La jornada ya está cerrada con acta.")

        tareas_jornada = fetch_all(
            "SELECT jt.IdTarea AS idTarea, t.TipoRecorrido AS tipoRecorrido, "
            "t.SubtipoTrabajo AS subtipoTrabajo, t.Alcance AS alcance, "
            "t.IdEstablecimiento AS idEstablecimiento, t.Cabezas AS cabezas "
            "FROM dbo.GanJornadaTarea jt "
            "JOIN dbo.GanTarea t ON t.IdTarea = jt.IdTarea "
            "WHERE jt.IdJornada = ? AND jt.Anulado = 0 AND t.Anulado = 0",
            (id_jornada,),
        )
        por_id_tarea = {t["idTarea"]: t for t in tareas_jornada}
        tarea_meta = None
        if id_tarea is not None:
            tarea_meta = por_id_tarea.get(id_tarea)
            if tarea_meta is None:
                raise ValueError("La intervención indicada no pertenece a esta jornada.")
        elif len(tareas_jornada) == 1:
            tarea_meta = tareas_jornada[0]
            id_tarea = tarea_meta["idTarea"]

        # 3. Ejecutar trabajo veterinario (si aplica), reutilizando veterinaria.* del 052.
        id_trabajo = int(datos["idTrabajo"]) if datos.get("idTrabajo") else None
        trabajo_in = datos.get("trabajo")
        observados_in = datos.get("observados") or []
        ids_observados: list[int] = []

        if id_trabajo is not None:
            trab = fetch_one(
                "SELECT Anulado AS anulado FROM dbo.GanTrabajoVeterinario WHERE IdTrabajo = ?",
                (id_trabajo,),
            )
            if trab is None:
                raise ValueError("El trabajo veterinario indicado no existe.")
            if trab["anulado"]:
                raise ValueError("El trabajo veterinario indicado está anulado.")
            ya_trab = fetch_one(
                "SELECT IdEjecucion AS idEjecucion FROM dbo.GanJornadaEjecucion "
                "WHERE IdTrabajo = ? AND Anulado = 0",
                (id_trabajo,),
            )
            if ya_trab is not None:
                raise ConflictoJornada("Ese trabajo veterinario ya está vinculado a otra ejecución.")
        elif trabajo_in is not None:
            subtipo = trabajo_in.get("tipo") or (tarea_meta["subtipoTrabajo"] if tarea_meta else None)
            id_trabajo = veterinaria.crear_trabajo(
                {
                    "tipo": subtipo,
                    "fecha": trabajo_in.get("fecha") or fecha_ej,
                    "categoria": trabajo_in.get("categoria"),
                    "cabezas": trabajo_in.get("cabezas") or cab_ej,
                    "resultadoPositivo": trabajo_in.get("resultadoPositivo"),
                    "resultadoNegativo": trabajo_in.get("resultadoNegativo"),
                    "detalle": trabajo_in.get("detalle"),
                    "idCompra": trabajo_in.get("idCompra"),
                },
                usuario,
            )

        id_tarea_seg = id_tarea or next(
            (t["idTarea"] for t in tareas_jornada if t["tipoRecorrido"] == "trabajo"),
            None,
        )
        for obs in observados_in:
            id_obs = veterinaria.crear_observado(
                {
                    "caravana": obs.get("caravana"),
                    "cuig": obs.get("cuig"),
                    "motivo": obs.get("motivo"),
                    "fecha": obs.get("fecha") or fecha_ej,
                    "resultado": obs.get("resultado"),
                    "destino": obs.get("destino"),
                    "idTrabajo": id_trabajo,
                },
                usuario,
            )
            ids_observados.append(id_obs)
            if id_tarea_seg is not None:
                execute_write_transaction([
                    (
                        "INSERT INTO dbo.GanTareaSeguimiento (IdTarea, IdObservado, Responsable, "
                        "FechaObjetivo, Nota, Usuario) VALUES (?, ?, ?, ?, ?, ?)",
                        (
                            id_tarea_seg,
                            id_obs,
                            (obs.get("responsable") or "").strip() or None,
                            _d(obs["fechaObjetivo"]) if obs.get("fechaObjetivo") else None,
                            (obs.get("nota") or "").strip() or None,
                            usuario,
                        ),
                    )
                ])

        # 4. Ejecutar aplicación sanitaria con stock FIFO (si aplica), reutilizando sanidad.registrar_aplicacion.
        id_aplicacion = int(datos["idAplicacion"]) if datos.get("idAplicacion") else None
        aplicacion_in = datos.get("aplicacion")
        res_aplicacion: dict | None = None

        if id_aplicacion is not None:
            apl = fetch_one(
                "SELECT Anulado AS anulado FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion = ?",
                (id_aplicacion,),
            )
            if apl is None:
                raise ValueError("La aplicación sanitaria indicada no existe.")
            if apl["anulado"]:
                raise ValueError("La aplicación sanitaria indicada está anulada.")
            ya_apl = fetch_one(
                "SELECT IdEjecucion AS idEjecucion FROM dbo.GanJornadaEjecucion "
                "WHERE IdAplicacion = ? AND Anulado = 0",
                (id_aplicacion,),
            )
            if ya_apl is not None:
                raise ConflictoJornada("Esa aplicación sanitaria ya está vinculada a otra ejecución.")
        elif aplicacion_in is not None:
            est_j = j["idEstablecimiento"]
            if est_j and aplicacion_in.get("establecimiento") and est_j != aplicacion_in["establecimiento"]:
                raise ValueError("La aplicación debe corresponder al establecimiento de la jornada.")
            dueno = "tercero" if j["alcance"] == "terceros" else "propio"
            payload_apl = {
                **aplicacion_in,
                "fecha": aplicacion_in.get("fecha") or fecha_ej,
                "establecimiento": aplicacion_in.get("establecimiento") or est_j,
                "detalle": [
                    {**linea, "dueno": linea.get("dueno") or dueno,
                     "dosisPropia": linea.get("dosisPropia") if "dosisPropia" in linea else (dueno == "propio")}
                    for linea in aplicacion_in["detalle"]
                ],
            }
            res_aplicacion = sanidad.registrar_aplicacion(
                payload_apl, usuario, bool(aplicacion_in.get("confirmar"))
            )
            id_aplicacion = res_aplicacion["idAplicacion"]

        # 5. Grabar GanJornadaEjecucion y sincronizar totales/estado de GanJornada atómicamente.
        id_ejecucion = execute_insert_returning_id(
            "INSERT INTO dbo.GanJornadaEjecucion (IdJornada, IdTarea, FechaEjecucion, "
            "CabezasEjecutadas, EsParcial, IdTrabajo, IdAplicacion, ClaveIdempotencia, Nota, Usuario) "
            "OUTPUT INSERTED.IdEjecucion VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                id_jornada, id_tarea, fecha_ej, cab_ej, 1 if es_parcial else 0,
                id_trabajo, id_aplicacion, clave, nota, usuario,
            ),
        )

        total_row = fetch_one(
            "SELECT ISNULL(SUM(CabezasEjecutadas), 0) AS total "
            "FROM dbo.GanJornadaEjecucion WHERE IdJornada = ? AND Anulado = 0",
            (id_jornada,),
        )
        total_ejecutadas = int(total_row["total"] or 0) if total_row else cab_ej

        es_campania = bool(
            j["idTareaCampania"]
            or j["idCampaniaOficial"]
            or any(t["tipoRecorrido"] == "campania" for t in tareas_jornada)
            or datos.get("actaPendiente")
        )
        if es_parcial or (j["cabezasPrevistas"] is not None and total_ejecutadas < j["cabezasPrevistas"]):
            nuevo_estado = "ejecutada_parcial"
        else:
            nuevo_estado = "ejecutada"

        acta_pendiente = 1 if es_campania else int(bool(j["actaPendiente"]))

        execute_write(
            "UPDATE dbo.GanJornada SET CabezasEjecutadas = ?, EstadoJornada = ?, ActaPendiente = ? "
            "WHERE IdJornada = ?",
            (total_ejecutadas, nuevo_estado, acta_pendiente, id_jornada),
        )

        saldo_j = (
            max(0, j["cabezasPrevistas"] - total_ejecutadas)
            if j["cabezasPrevistas"] is not None
            else None
        )
        saldo_c = (
            _saldo_campania_en_tx(j["idTareaCampania"])["saldo"]
            if j["idTareaCampania"]
            else None
        )

    respuesta = {
        "idEjecucion": id_ejecucion,
        "idJornada": id_jornada,
        "idTarea": id_tarea,
        "fechaEjecucion": fecha_ej.isoformat(),
        "cabezasEjecutadas": cab_ej,
        "esParcial": es_parcial,
        "idTrabajo": id_trabajo,
        "idAplicacion": id_aplicacion,
        "idsObservados": ids_observados,
        "claveIdempotencia": clave,
        "totalEjecutadasJornada": total_ejecutadas,
        "estadoJornada": nuevo_estado,
        "actaPendiente": bool(acta_pendiente),
        "saldoJornada": saldo_j,
        "saldoCampania": saldo_c,
        "reprocesado": False,
    }
    if res_aplicacion is not None:
        respuesta["dosis"] = res_aplicacion.get("dosis")
        respuesta["bajaStock"] = res_aplicacion.get("bajaStock")
    return respuesta


# ----------------------------------------------------------------- cierre documental con acta (PA-20, PA-22)

def cerrar_con_acta(
    id_jornada: int,
    datos: dict,
    usuario: str | None,
    *,
    clave_header: str | None = None,
) -> dict:
    """Cierre documental con acta oficial del 052, separado del registro de ejecución (FR-T12/FR-T13).

    - Requiere `idActa` vigente del 052 y `claveIdempotencia` (body o header `Idempotency-Key`).
    - Corre bajo `ganaderia_transaction("agenda-cierre")`.
    - Muestra la diferencia informativa contra previstas y ejecutadas sin bloquear ni exigir aprobador extra.
    - Admite 1 acta consolidada para todas las jornadas de una campaña o N actas separadas.
    """
    from src.db.connection import (
        execute_insert_returning_id,
        execute_write,
        fetch_one,
        ganaderia_transaction,
    )

    clave = _clave_idempotencia(datos, clave_header)
    id_acta = int(datos.get("idActa") or 0)
    if id_acta <= 0:
        raise ValueError("Elegí un acta registrada en Sanidad.")
    # TB10 (decisión Sergio 03/12/2026): cierre por jornada por defecto; consolidar campaña solo explícito.
    consolidar = bool(datos.get("consolidarCampania", False))
    acta_complementaria = bool(datos.get("actaComplementaria", False))
    nota = (datos.get("nota") or "").strip() or None

    with ganaderia_transaction("agenda-cierre"):
        # 1. Idempotencia dentro del lock.
        existente = fetch_one(
            "SELECT IdJornadaActa AS idJornadaActa, IdJornada AS idJornada, "
            "IdTareaCampania AS idTareaCampania, IdActa AS idActa, CabezasActa AS cabezasActa, "
            "DiferenciaContraPrevistas AS diferenciaContraPrevistas, "
            "DiferenciaContraEjecutadas AS diferenciaContraEjecutadas, "
            "ClaveIdempotencia AS claveIdempotencia "
            "FROM dbo.GanJornadaActa WHERE ClaveIdempotencia = ?",
            (clave,),
        )
        if existente is not None:
            if existente["idJornada"] is not None and existente["idJornada"] != id_jornada:
                raise ConflictoJornada("Esa clave de idempotencia ya fue usada en otra jornada.")
            previstas_ex = (
                existente["cabezasActa"] - existente["diferenciaContraPrevistas"]
                if existente["diferenciaContraPrevistas"] is not None
                else None
            )
            ejecutadas_ex = (
                existente["cabezasActa"] - existente["diferenciaContraEjecutadas"]
                if existente["diferenciaContraEjecutadas"] is not None
                else 0
            )
            return {
                "idJornadaActa": existente["idJornadaActa"],
                "idJornada": existente["idJornada"],
                "idTareaCampania": existente["idTareaCampania"],
                "idActa": existente["idActa"],
                "cabezasActa": existente["cabezasActa"],
                "cabezasPrevistas": previstas_ex,
                "cabezasEjecutadas": ejecutadas_ex,
                "diferenciaContraPrevistas": existente["diferenciaContraPrevistas"],
                "diferenciaContraEjecutadas": existente["diferenciaContraEjecutadas"],
                "conciliacion": _texto_conciliacion(
                    existente["cabezasActa"], ejecutadas_ex, previstas_ex
                ),
                "claveIdempotencia": existente["claveIdempotencia"],
                "actaPendiente": False,
                "estadoJornada": "cerrada_con_acta",
                "reprocesado": True,
            }

        # 2. Validar jornada y acta vigente del 052.
        j = fetch_one(
            "SELECT IdJornada AS idJornada, IdEstablecimiento AS idEstablecimiento, "
            "IdTareaCampania AS idTareaCampania, CabezasPrevistas AS cabezasPrevistas, "
            "CabezasEjecutadas AS cabezasEjecutadas, EstadoJornada AS estadoJornada "
            "FROM dbo.GanJornada WHERE IdJornada = ? AND Anulado = 0",
            (id_jornada,),
        )
        if j is None:
            raise LookupError("La jornada no existe.")
        # TB10 (decisión 3, Opción 1): bloquear 2ª acta sobre jornada ya cerrada salvo marca complementaria.
        if j["estadoJornada"] == "cerrada_con_acta" and not acta_complementaria:
            raise ConflictoJornada(
                "Esta jornada ya está cerrada con acta. Si necesitás agregar otra, marcala como acta complementaria."
            )

        acta = fetch_one(
            "SELECT a.IdActa AS idActa, a.Fecha AS fecha, a.IdEstablecimiento AS idEstablecimiento, "
            "ISNULL((SELECT SUM(d.Cabezas) FROM dbo.GanActaDetalle d WHERE d.IdActa = a.IdActa), 0) AS cabezasActa "
            "FROM dbo.GanActaVacunacion a WHERE a.IdActa = ? AND a.Anulado = 0",
            (id_acta,),
        )
        if acta is None:
            raise ValueError("Elegí un acta vigente registrada en Sanidad.")
        if j["idEstablecimiento"] and acta["idEstablecimiento"] and j["idEstablecimiento"] != acta["idEstablecimiento"]:
            raise ValueError("El acta debe corresponder al establecimiento de la jornada.")

        ya_acta = fetch_one(
            "SELECT IdJornadaActa AS idJornadaActa FROM dbo.GanJornadaActa "
            "WHERE IdActa = ? AND Anulado = 0",
            (id_acta,),
        )
        if ya_acta is not None:
            raise ConflictoJornada("Esa acta ya está vinculada a otro cierre.")

        # 3. Calcular conciliación informativa (FR-T12: nunca bloquea ni exige aprobador extra).
        id_tarea_campania = int(datos["idTareaCampania"]) if datos.get("idTareaCampania") else j["idTareaCampania"]
        cabezas_acta = int(acta["cabezasActa"] or 0)

        if id_tarea_campania and consolidar:
            info_camp = _saldo_campania_en_tx(id_tarea_campania)
            # TB10 (decisión 1, Opción 1): no consolidar si quedan jornadas parciales/abiertas o saldo > 0.
            hay_parciales = any(
                x["estadoJornada"] in ("planificada", "preparada", "ejecutada_parcial")
                for x in info_camp["jornadas"]
            )
            if hay_parciales or (info_camp["saldo"] is not None and info_camp["saldo"] > 0):
                raise ValueError(
                    "No se puede consolidar toda la campaña con un solo acta mientras haya jornadas "
                    "parciales o saldo pendiente. Cerrá esta jornada por separado."
                )
            previstas = info_camp["previstas"]
            ejecutadas = info_camp["ejecutadas"]
        else:
            previstas = j["cabezasPrevistas"]
            ejecutadas = int(j["cabezasEjecutadas"] or 0)

        diff_prev = (cabezas_acta - previstas) if previstas is not None else None
        diff_ejec = cabezas_acta - ejecutadas

        # 4. Persistir cierre documental y apagar ActaPendiente.
        id_ja = execute_insert_returning_id(
            "INSERT INTO dbo.GanJornadaActa (IdJornada, IdTareaCampania, IdActa, CabezasActa, "
            "DiferenciaContraPrevistas, DiferenciaContraEjecutadas, ClaveIdempotencia, Nota, Usuario) "
            "OUTPUT INSERTED.IdJornadaActa VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                id_jornada, id_tarea_campania, id_acta, cabezas_acta,
                diff_prev, diff_ejec, clave, nota, usuario,
            ),
        )

        execute_write(
            "UPDATE dbo.GanJornada SET ActaPendiente = 0, EstadoJornada = 'cerrada_con_acta' "
            "WHERE IdJornada = ?",
            (id_jornada,),
        )
        if id_tarea_campania and consolidar:
            execute_write(
                "UPDATE dbo.GanJornada SET ActaPendiente = 0, EstadoJornada = 'cerrada_con_acta' "
                "WHERE IdTareaCampania = ? AND Anulado = 0 AND EstadoJornada IN ('ejecutada_parcial', 'ejecutada')",
                (id_tarea_campania,),
            )

        # TB10 (decisión 2, Opción 1): cerrar automáticamente la tarea raíz de campaña cuando todas
        # sus jornadas estén cerradas con acta y el saldo de campaña sea 0.
        campania_cerrada = False
        if id_tarea_campania:
            info_post = _saldo_campania_en_tx(id_tarea_campania)
            todas_cerradas = bool(info_post["jornadas"]) and all(
                x["estadoJornada"] == "cerrada_con_acta" and not x["actaPendiente"]
                for x in info_post["jornadas"]
            )
            if todas_cerradas and info_post["saldo"] == 0:
                t_raiz = fetch_one(
                    "SELECT Estado AS estado, Anulado AS anulado FROM dbo.GanTarea WHERE IdTarea = ?",
                    (id_tarea_campania,),
                )
                if t_raiz and not t_raiz["anulado"] and t_raiz["estado"] != "hecha":
                    execute_write(
                        "UPDATE dbo.GanTarea SET Estado = 'hecha', FechaEfectiva = COALESCE(FechaEfectiva, ?) "
                        "WHERE IdTarea = ?",
                        (acta["fecha"], id_tarea_campania),
                    )
                    execute_write(
                        "INSERT INTO dbo.GanTareaEvento (IdTarea, Tipo, EstadoAnterior, EstadoNuevo, Motivo, Usuario) "
                        "VALUES (?, 'cierre', ?, 'hecha', ?, ?)",
                        (
                            id_tarea_campania,
                            t_raiz["estado"],
                            f"Cierre automático de campaña: todas las jornadas cerradas con acta "
                            f"({len(info_post['actas'])} acta/s, {info_post['cabezasActa']} cab.).",
                            usuario,
                        ),
                    )
                campania_cerrada = True

    return {
        "idJornadaActa": id_ja,
        "idJornada": id_jornada,
        "idTareaCampania": id_tarea_campania,
        "idActa": id_acta,
        "cabezasActa": cabezas_acta,
        "cabezasPrevistas": previstas,
        "cabezasEjecutadas": ejecutadas,
        "diferenciaContraPrevistas": diff_prev,
        "diferenciaContraEjecutadas": diff_ejec,
        "conciliacion": _texto_conciliacion(cabezas_acta, ejecutadas, previstas),
        "claveIdempotencia": clave,
        "actaPendiente": False,
        "estadoJornada": "cerrada_con_acta",
        "campaniaCerrada": campania_cerrada,
        "reprocesado": False,
    }


# ----------------------------------------------------------------- lectura para el Tablero y detalle

def detalle_jornada(id_jornada: int) -> dict | None:
    """Devuelve la jornada completa con sus intervenciones, ejecuciones, actas y saldo de campaña."""
    from src.db.connection import fetch_all, fetch_one

    j = fetch_one(
        "SELECT j.IdJornada AS idJornada, j.IdEstablecimiento AS idEstablecimiento, "
        "e.Establecimiento AS establecimiento, j.Actividad AS actividad, j.Titulo AS titulo, "
        "j.IdCampaniaOficial AS idCampaniaOficial, j.IdTareaCampania AS idTareaCampania, "
        "j.Alcance AS alcance, j.IdContactoDueno AS idContactoDueno, d.[Razon Social] AS dueno, "
        "j.Ejercicio AS ejercicio, j.EjercicioGanadero AS ejercicioGanadero, "
        "j.FechaTentativa AS fechaTentativa, j.Certeza AS certeza, j.EstadoJornada AS estadoJornada, "
        "j.Responsable AS responsable, j.Instalaciones AS instalaciones, "
        "j.CabezasPrevistas AS cabezasPrevistas, j.CabezasPreparadas AS cabezasPreparadas, "
        "j.CabezasEjecutadas AS cabezasEjecutadas, j.ActaPendiente AS actaPendiente, j.Nota AS nota "
        "FROM dbo.GanJornada j "
        "LEFT JOIN dbo.Establecimientos e ON e.Id = j.IdEstablecimiento "
        "LEFT JOIN dbo.Contactos d ON d.IdContacto = j.IdContactoDueno "
        "WHERE j.IdJornada = ? AND j.Anulado = 0",
        (id_jornada,),
    )
    if j is None:
        return None
    if j.get("fechaTentativa") is not None:
        j["fechaTentativa"] = _d(j["fechaTentativa"]).isoformat()
    j["actividad"] = _etiqueta_actividad(j["actividad"])
    j["actaPendiente"] = bool(j["actaPendiente"])
    if j["alcance"] == "propia":
        j["dueno"] = "La Herencia"
    j["saldoJornada"] = (
        max(0, j["cabezasPrevistas"] - j["cabezasEjecutadas"])
        if j["cabezasPrevistas"] is not None
        else None
    )

    tareas = fetch_all(
        "SELECT jt.IdJornadaTarea AS idJornadaTarea, jt.IdTarea AS idTarea, jt.Orden AS orden, "
        "jt.CabezasPrevistas AS cabezasPrevistas, jt.CabezasPreparadas AS cabezasPreparadas, "
        "jt.Nota AS nota, t.TipoRecorrido AS tipoRecorrido, t.SubtipoTrabajo AS subtipoTrabajo, "
        "t.Titulo AS titulo, t.Estado AS estado, t.FechaProgramada AS fechaProgramada "
        "FROM dbo.GanJornadaTarea jt "
        "JOIN dbo.GanTarea t ON t.IdTarea = jt.IdTarea "
        "WHERE jt.IdJornada = ? AND jt.Anulado = 0 AND t.Anulado = 0 "
        "ORDER BY jt.Orden, jt.IdJornadaTarea",
        (id_jornada,),
    )
    for t in tareas:
        if t.get("fechaProgramada") is not None:
            t["fechaProgramada"] = _d(t["fechaProgramada"]).isoformat()

    ejecuciones = fetch_all(
        "SELECT IdEjecucion AS idEjecucion, IdTarea AS idTarea, FechaEjecucion AS fechaEjecucion, "
        "CabezasEjecutadas AS cabezasEjecutadas, EsParcial AS esParcial, "
        "IdTrabajo AS idTrabajo, IdAplicacion AS idAplicacion, Nota AS nota, "
        "Usuario AS usuario, FechaAlta AS fechaAlta "
        "FROM dbo.GanJornadaEjecucion WHERE IdJornada = ? AND Anulado = 0 ORDER BY IdEjecucion",
        (id_jornada,),
    )
    for ej in ejecuciones:
        ej["fechaEjecucion"] = _d(ej["fechaEjecucion"]).isoformat()
        ej["esParcial"] = bool(ej["esParcial"])
        if hasattr(ej.get("fechaAlta"), "isoformat"):
            ej["fechaAlta"] = ej["fechaAlta"].isoformat()

    actas = fetch_all(
        "SELECT IdJornadaActa AS idJornadaActa, IdActa AS idActa, CabezasActa AS cabezasActa, "
        "DiferenciaContraPrevistas AS diferenciaContraPrevistas, "
        "DiferenciaContraEjecutadas AS diferenciaContraEjecutadas, Nota AS nota, "
        "Usuario AS usuario, FechaAlta AS fechaAlta "
        "FROM dbo.GanJornadaActa WHERE Anulado = 0 AND ("
        "  IdJornada = ? OR (IdTareaCampania IS NOT NULL AND IdTareaCampania = ?)"
        ") ORDER BY IdJornadaActa",
        (id_jornada, j["idTareaCampania"] or -1),
    )
    for a in actas:
        if hasattr(a.get("fechaAlta"), "isoformat"):
            a["fechaAlta"] = a["fechaAlta"].isoformat()

    j["tareas"] = tareas
    j["ejecuciones"] = ejecuciones
    j["actas"] = actas
    j["campania"] = _saldo_campania_en_tx(j["idTareaCampania"]) if j["idTareaCampania"] else None
    j["saldoCampania"] = j["campania"]["saldo"] if j["campania"] else None
    return j


def listar_para_tablero(
    *,
    rango_programado: tuple[date, date] | None = None,
    alcance: str | None = None,
    id_establecimiento: int | None = None,
) -> list[dict]:
    """Lista las jornadas vigentes para proyectarlas en el Tablero de Sanidad.

    Si las tablas TB05 todavía no existen en la base, devuelve lista vacía sin romper Corte 1.
    """
    from src.db.connection import fetch_all, fetch_one

    existe = fetch_one("SELECT OBJECT_ID('dbo.GanJornada') AS obj")
    if not existe or existe["obj"] is None:
        return []

    filtros = ["j.Anulado = 0"]
    params: list = []
    if alcance in ALCANCES:
        filtros.append("j.Alcance = ?")
        params.append(alcance)
    if id_establecimiento is not None:
        filtros.append("j.IdEstablecimiento = ?")
        params.append(id_establecimiento)
    if rango_programado:
        filtros.append("(j.FechaTentativa BETWEEN ? AND ? OR j.FechaTentativa IS NULL)")
        params.extend(rango_programado)

    filas = fetch_all(
        "SELECT j.IdJornada AS idJornada, j.IdEstablecimiento AS idEstablecimiento, "
        "j.Actividad AS actividad, j.Titulo AS titulo, j.IdCampaniaOficial AS idCampaniaOficial, "
        "j.IdTareaCampania AS idTareaCampania, j.Alcance AS alcance, "
        "d.[Razon Social] AS dueno, j.Ejercicio AS ejercicio, j.FechaTentativa AS fechaTentativa, "
        "j.Certeza AS certeza, j.EstadoJornada AS estadoJornada, j.Responsable AS responsable, "
        "j.CabezasPrevistas AS cabezasPrevistas, j.CabezasPreparadas AS cabezasPreparadas, "
        "j.CabezasEjecutadas AS cabezasEjecutadas, j.ActaPendiente AS actaPendiente "
        "FROM dbo.GanJornada j "
        "LEFT JOIN dbo.Contactos d ON d.IdContacto = j.IdContactoDueno "
        f"WHERE {' AND '.join(filtros)} "
        "ORDER BY CASE WHEN j.FechaTentativa IS NULL THEN 1 ELSE 0 END, j.FechaTentativa, j.IdJornada",
        tuple(params),
    )
    if not filas:
        return []

    ids = [f["idJornada"] for f in filas]
    placeholders = ",".join("?" for _ in ids)
    vinculos = fetch_all(
        f"SELECT jt.IdJornada AS idJornada, jt.IdTarea AS idTarea, t.TipoRecorrido AS tipoRecorrido, "
        f"t.Estado AS estado, t.VentanaOficialDesde AS ventanaOficialDesde, "
        f"t.VentanaOficialHasta AS ventanaOficialHasta "
        f"FROM dbo.GanJornadaTarea jt "
        f"JOIN dbo.GanTarea t ON t.IdTarea = jt.IdTarea "
        f"WHERE jt.Anulado = 0 AND t.Anulado = 0 AND jt.IdJornada IN ({placeholders}) "
        f"ORDER BY jt.Orden, jt.IdJornadaTarea",
        tuple(ids),
    )
    por_j: dict[int, list[dict]] = {}
    for v in vinculos:
        por_j.setdefault(v["idJornada"], []).append(v)

    saldos_cache: dict[int, int | None] = {}
    for f in filas:
        if f.get("fechaTentativa") is not None:
            f["fechaTentativa"] = _d(f["fechaTentativa"]).isoformat()
        f["actividad"] = _etiqueta_actividad(f["actividad"])
        f["actaPendiente"] = bool(f["actaPendiente"])
        if f["alcance"] == "propia":
            f["dueno"] = "La Herencia"
        f["tareas"] = por_j.get(f["idJornada"], [])
        id_tc = f["idTareaCampania"]
        if id_tc:
            if id_tc not in saldos_cache:
                saldos_cache[id_tc] = _saldo_campania_en_tx(id_tc)["saldo"]
            f["saldoCampania"] = saldos_cache[id_tc]
        else:
            f["saldoCampania"] = None
    return filas
