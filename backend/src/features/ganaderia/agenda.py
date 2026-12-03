"""Agenda Sanitaria 2027 (053): capa de planificación sobre el módulo Sanidad (052).

Una «tarea sanitaria prevista» tiene alcance (lote/animales, propia o de terceros), ventana oficial o fecha
programada, responsable, estado, recordatorio y seguimiento/reprogramación con motivo. Al cerrarse, la tarea
ENLAZA al registro de ejecución ya existente del 052 (trabajo veterinario, aplicación con baja de stock, acta,
animal observado) SIN duplicarlo (FR-005).

Esta entrega implementa el recorrido vertical P1 «Revisación de toros» (trabajo veterinario sin producto):
crear → prevista → validada → aprobada por Sergio → hecha, con resultado agregado (aptos/observados) enlazado a
`GanTrabajoVeterinario` y los observados a `GanObservado` + `GanTareaSeguimiento`, más reprogramación con motivo.
Los recorridos de aplicación-con-stock y campaña-con-acta quedan definidos en el contrato y se informan como
«Próximamente» hasta construirse.

Regla de oro (052 FR-024): leer + decidir + escribir atómico bajo el bloqueo tomado antes de leer. Las escrituras
puramente de agenda van bajo `ganaderia_transaction("agenda")`; el cierre, que además escribe en el 052, va bajo
`ganaderia_transaction("agenda-cierre")`, que toma los recursos de agenda y de Sanidad juntos para serializarse
contra ambas vías (R2). Lenguaje de negocio en los errores, sin ids ni términos internos (FR-015).
"""

from __future__ import annotations

from datetime import date

from src.features.ganaderia import sanidad, veterinaria

TIPOS_RECORRIDO = ("trabajo", "aplicacion", "campania", "destete")
ALCANCES = ("propia", "terceros")
ESTADOS = ("prevista", "validada", "aprobada", "hecha", "reprogramada", "pendiente")
RECORDATORIO_DEFAULT_DIAS = 15

# R3: transiciones permitidas por `POST .../estado`. El paso a «hecha» no va por acá, solo por el cierre;
# «reprogramada» la maneja `reprogramar`. Desde cualquier estado no cerrado se puede volver a «pendiente»
# (edge «cambio clínico»: la decisión vuelve al veterinario).
_TRANSICIONES = {
    "prevista": ("validada", "pendiente"),
    "validada": ("aprobada", "pendiente"),
    "aprobada": ("pendiente",),
    "reprogramada": ("validada", "pendiente"),
    "pendiente": ("validada",),
    "hecha": (),
}


def _d(v) -> date:
    if isinstance(v, str):
        return date.fromisoformat(v[:10])
    return v.date() if hasattr(v, "hour") else v


def _atrasada(fecha_programada, estado: str) -> bool:
    """Marca derivada (no persistida): la fecha programada ya pasó y la tarea no está hecha (FR-014)."""
    if not fecha_programada or estado == "hecha":
        return False
    return _d(fecha_programada) < date.today()


# ----------------------------------------------------------------- validación del alta/edición

def _validar_tarea(datos: dict) -> dict:
    tipo = datos.get("tipoRecorrido")
    if tipo not in TIPOS_RECORRIDO:
        raise ValueError("Elegí un tipo de tarea válido (trabajo veterinario, destete, aplicación o campaña).")
    if not (datos.get("titulo") or "").strip():
        raise ValueError("Ponele un título a la tarea.")
    alcance = datos.get("alcance")
    if alcance not in ALCANCES:
        raise ValueError("Indicá si la tarea es de hacienda propia o de terceros.")
    id_dueno = int(datos["idContactoDueno"]) if datos.get("idContactoDueno") else None
    if alcance == "terceros" and id_dueno is None:
        raise ValueError("Indicá el dueño de la hacienda de terceros.")
    subtipo = (datos.get("subtipoTrabajo") or "").strip() or None
    if tipo == "trabajo":
        if subtipo not in veterinaria.TIPOS_TRABAJO:
            raise ValueError(f"Elegí el tipo de trabajo: {', '.join(veterinaria.TIPOS_TRABAJO)}.")
    else:
        subtipo = None
    ejercicio = int(datos.get("ejercicio") or 0)
    if not 1900 <= ejercicio <= 9999:
        raise ValueError("Indicá el año de la campaña.")
    cabezas = int(datos["cabezas"]) if datos.get("cabezas") not in (None, "") else None
    if cabezas is not None and cabezas <= 0:
        raise ValueError("Las cabezas previstas deben ser mayores a cero.")
    if not (datos.get("responsable") or "").strip():
        raise ValueError("Indicá el responsable de la tarea.")
    recordatorio = datos.get("recordatorioDias")
    recordatorio = int(recordatorio) if recordatorio not in (None, "") else RECORDATORIO_DEFAULT_DIAS
    if recordatorio < 0:
        raise ValueError("El recordatorio no puede ser de días negativos.")
    desde = _d(datos["ventanaOficialDesde"]) if datos.get("ventanaOficialDesde") else None
    hasta = _d(datos["ventanaOficialHasta"]) if datos.get("ventanaOficialHasta") else None
    if desde and hasta and desde > hasta:
        raise ValueError("El fin de la ventana oficial debe ser igual o posterior al inicio.")
    # FR-010: la ventana oficial NO es requisito para planificar; se carga al confirmar fechas.
    return {
        "tipo": tipo, "subtipo": subtipo, "titulo": datos["titulo"].strip(), "alcance": alcance,
        "idDueno": id_dueno,
        "establecimiento": int(datos["establecimiento"]) if datos.get("establecimiento") else None,
        "categoria": int(datos["categoria"]) if datos.get("categoria") else None,
        "cabezas": cabezas, "instalaciones": (datos.get("instalaciones") or "").strip() or None,
        "ejercicio": ejercicio,
        "fechaProgramada": _d(datos["fechaProgramada"]) if datos.get("fechaProgramada") else None,
        "ventanaDesde": desde,
        "ventanaHasta": hasta,
        "responsable": datos["responsable"].strip(), "recordatorio": recordatorio,
        "movimiento": _d(datos["fechaPrimerMovimiento"]) if tipo == "destete" and datos.get("fechaPrimerMovimiento") else None,
        "identificacion": bool(datos.get("identificacionElectronica")),
        "constanciaSigsa": (datos.get("constanciaSigsa") or "").strip() or None,
        "nota": (datos.get("nota") or "").strip() or None,
    }


# ----------------------------------------------------------------- alta

def crear_tarea(datos: dict, usuario: str | None) -> int:
    """Alta de una tarea prevista (FR-001). Nace en estado «prevista» con su evento de historial."""
    from src.db.connection import execute_write_transaction, ganaderia_transaction

    d = _validar_tarea(datos)
    with ganaderia_transaction("agenda"):
        res = execute_write_transaction([
            ("INSERT INTO dbo.GanTarea (TipoRecorrido, SubtipoTrabajo, Titulo, Alcance, IdContactoDueno, "
             "IdEstablecimiento, IdCategoria, Cabezas, Instalaciones, Ejercicio, VentanaOficialDesde, "
             "VentanaOficialHasta, FechaProgramada, Responsable, Estado, RecordatorioDias, "
              "IdentificacionElectronica, ConstanciaSigsa, FechaPrimerMovimiento, Nota, Usuario) "
             "OUTPUT INSERTED.IdTarea VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'prevista', ?, ?, ?, ?, ?, ?)",
             (d["tipo"], d["subtipo"], d["titulo"], d["alcance"], d["idDueno"], d["establecimiento"],
              d["categoria"], d["cabezas"], d["instalaciones"], d["ejercicio"], d["ventanaDesde"],
              d["ventanaHasta"], d["fechaProgramada"], d["responsable"], d["recordatorio"],
              1 if d["identificacion"] else 0, d["constanciaSigsa"], d["movimiento"], d["nota"], usuario)),
            lambda r: ("INSERT INTO dbo.GanTareaEvento (IdTarea, Tipo, EstadoNuevo, Usuario) "
                       "VALUES (?, 'estado', 'prevista', ?)", (r[0], usuario)),
        ])
    return res[0]


# ----------------------------------------------------------------- lectura

_SELECT_TAREA = (
    "SELECT t.IdTarea AS idTarea, t.TipoRecorrido AS tipoRecorrido, t.SubtipoTrabajo AS subtipoTrabajo, "
    "t.Titulo AS titulo, t.Alcance AS alcance, t.IdContactoDueno AS idContactoDueno, d.[Razon Social] AS dueno, "
    "t.IdEstablecimiento AS idEstablecimiento, e.Establecimiento AS establecimiento, t.IdCategoria AS idCategoria, "
    "c.Nombre AS categoria, t.Cabezas AS cabezas, t.Instalaciones AS instalaciones, t.Ejercicio AS ejercicio, "
    "t.VentanaOficialDesde AS ventanaOficialDesde, t.VentanaOficialHasta AS ventanaOficialHasta, "
    "t.FechaProgramada AS fechaProgramada, t.FechaEfectiva AS fechaEfectiva, t.Responsable AS responsable, "
    "t.Estado AS estado, t.RecordatorioDias AS recordatorioDias, "
    "t.IdentificacionElectronica AS identificacionElectronica, t.ConstanciaSigsa AS constanciaSigsa, "
    "t.FechaPrimerMovimiento AS fechaPrimerMovimiento, t.FechaIdentificacion AS fechaIdentificacion, "
    "t.IdentificacionAdelantada AS identificacionAdelantada, t.IdTrabajo AS idTrabajo, t.IdAplicacion AS idAplicacion, t.IdActa AS idActa, t.Nota AS nota, "
    "t.Anulado AS anulado "
    "FROM dbo.GanTarea t "
    "LEFT JOIN dbo.Contactos d ON d.IdContacto = t.IdContactoDueno "
    "LEFT JOIN dbo.Establecimientos e ON e.Id = t.IdEstablecimiento "
    "LEFT JOIN dbo.GanCategoria c ON c.IdCategoria = t.IdCategoria ")


def _fila_tarea(f: dict) -> dict:
    for k in ("ventanaOficialDesde", "ventanaOficialHasta", "fechaProgramada", "fechaEfectiva", "fechaPrimerMovimiento", "fechaIdentificacion"):
        if f.get(k) is not None:
            f[k] = _d(f[k]).isoformat()
    f["anulado"] = bool(f["anulado"])
    f["identificacionElectronica"] = bool(f["identificacionElectronica"])
    f["atrasada"] = _atrasada(f.get("fechaProgramada"), f["estado"])
    if f["alcance"] == "propia":
        f["dueno"] = "La Herencia"
    movimiento = f.get("fechaPrimerMovimiento")
    destete = f.get("fechaProgramada")
    f["identificarAntesDe"] = min(movimiento, destete) if movimiento and destete else movimiento or destete
    if f["tipoRecorrido"] != "destete":
        f["identificarAntesDe"] = None
    f["enlace"] = _enlace(f)
    return f


def _enlace(f: dict) -> dict | None:
    """Enlace al registro de ejecución del 052 (solo si la tarea ya se cerró)."""
    if f.get("idTrabajo"):
        return {"tipo": "trabajo", "id": f["idTrabajo"]}
    if f.get("idAplicacion"):
        return {"tipo": "aplicacion", "id": f["idAplicacion"]}
    if f.get("idActa"):
        return {"tipo": "campania", "id": f["idActa"]}
    return None


def tareas(ejercicio: int | None = None, estado: str | None = None, tipo: str | None = None,
           alcance: str | None = None, incluir_anuladas: bool = False, *,
           rango_programado: tuple[date, date] | None = None,
           id_establecimiento: int | None = None) -> dict:
    """Lista de tareas (FR-014), ordenadas por fecha programada, con los recordatorios vigentes/atrasados."""
    from src.db.connection import fetch_all

    filtros, params = [], []
    if not incluir_anuladas:
        filtros.append("t.Anulado = 0")
    if ejercicio:
        filtros.append("t.Ejercicio = ?"); params.append(int(ejercicio))
    if estado in ESTADOS:
        filtros.append("t.Estado = ?"); params.append(estado)
    if tipo in TIPOS_RECORRIDO:
        filtros.append("t.TipoRecorrido = ?"); params.append(tipo)
    if alcance in ALCANCES:
        filtros.append("t.Alcance = ?"); params.append(alcance)
    if rango_programado:
        filtros.append("(t.FechaProgramada BETWEEN ? AND ? OR t.FechaProgramada IS NULL)")
        params.extend(rango_programado)
    if id_establecimiento is not None:
        filtros.append("t.IdEstablecimiento = ?")
        params.append(id_establecimiento)
    where = f"WHERE {' AND '.join(filtros)} " if filtros else ""
    filas = [_fila_tarea(f) for f in fetch_all(
        _SELECT_TAREA + where + "ORDER BY CASE WHEN t.FechaProgramada IS NULL THEN 1 ELSE 0 END, "
        "t.FechaProgramada, t.IdTarea", tuple(params))]
    recordatorios = [{"idTarea": f["idTarea"], "titulo": f["titulo"], "fechaProgramada": f["fechaProgramada"],
                      "responsable": f["responsable"], "atrasada": f["atrasada"]}
                     for f in filas if f["estado"] != "hecha" and f["fechaProgramada"]]
    return {"items": filas, "recordatorios": recordatorios}


def tarea(id_tarea: int) -> dict | None:
    """Una tarea con su historial, seguimientos y necesidades. None si no existe."""
    from src.db.connection import fetch_all, fetch_one

    f = fetch_one(_SELECT_TAREA + "WHERE t.IdTarea = ?", (id_tarea,))
    if f is None:
        return None
    t = _fila_tarea(f)
    eventos = fetch_all(
        "SELECT Tipo AS tipo, EstadoAnterior AS estadoAnterior, EstadoNuevo AS estadoNuevo, "
        "FechaAnterior AS fechaAnterior, FechaNueva AS fechaNueva, Motivo AS motivo, Usuario AS usuario, "
        "FechaAlta AS fechaAlta FROM dbo.GanTareaEvento WHERE IdTarea = ? ORDER BY IdEvento", (id_tarea,))
    for e in eventos:
        for k in ("fechaAnterior", "fechaNueva"):
            if e.get(k) is not None:
                e[k] = _d(e[k]).isoformat()
        if hasattr(e.get("fechaAlta"), "isoformat"):
            e["fechaAlta"] = e["fechaAlta"].isoformat()
    t["eventos"] = eventos
    t["seguimientos"] = seguimientos(id_tarea)
    t["necesidades"] = listar_necesidades(id_tarea)
    return t


# ----------------------------------------------------------------- edición y estados

def editar_tarea(id_tarea: int, datos: dict, usuario: str | None) -> dict:
    """Edita los datos de una tarea no cerrada. Una tarea «hecha» no se edita (se corrige por el 052)."""
    from src.db.connection import execute_write, fetch_one, ganaderia_transaction

    d = _validar_tarea(datos)
    with ganaderia_transaction("agenda"):
        actual = fetch_one("SELECT Estado AS estado FROM dbo.GanTarea WHERE IdTarea = ? AND Anulado = 0",
                           (id_tarea,))
        if actual is None:
            raise LookupError("La tarea no existe.")
        if actual["estado"] == "hecha":
            raise ValueError("La tarea ya está hecha: no se edita (corregí el registro desde Sanidad).")
        if actual["estado"] in ("validada", "aprobada"):
            raise ValueError("Volvé a dejar la tarea pendiente antes de modificarla.")
        execute_write(
            "UPDATE dbo.GanTarea SET TipoRecorrido = ?, SubtipoTrabajo = ?, Titulo = ?, Alcance = ?, "
            "IdContactoDueno = ?, IdEstablecimiento = ?, IdCategoria = ?, Cabezas = ?, Instalaciones = ?, "
            "Ejercicio = ?, VentanaOficialDesde = ?, VentanaOficialHasta = ?, FechaProgramada = ?, "
            "Responsable = ?, RecordatorioDias = ?, IdentificacionElectronica = ?, ConstanciaSigsa = ?, "
            "FechaPrimerMovimiento = ?, Nota = ? WHERE IdTarea = ?",
            (d["tipo"], d["subtipo"], d["titulo"], d["alcance"], d["idDueno"], d["establecimiento"],
             d["categoria"], d["cabezas"], d["instalaciones"], d["ejercicio"], d["ventanaDesde"],
             d["ventanaHasta"], d["fechaProgramada"], d["responsable"], d["recordatorio"],
             1 if d["identificacion"] else 0, d["constanciaSigsa"], d["movimiento"], d["nota"], id_tarea))
    return {"idTarea": id_tarea}


def cambiar_estado(id_tarea: int, estado: str, motivo: str | None, usuario: str | None) -> dict:
    """Avanza el ciclo de estados (FR-002). «hecha» va por el cierre; «reprogramada», por reprogramar."""
    from src.db.connection import execute_write_transaction, fetch_one, ganaderia_transaction

    if estado not in ESTADOS:
        raise ValueError("Estado inválido.")
    if estado in ("hecha", "reprogramada"):
        raise ValueError("Ese paso se hace cerrando o reprogramando la tarea, no desde acá.")
    with ganaderia_transaction("agenda"):
        actual = fetch_one("SELECT Estado AS estado FROM dbo.GanTarea WHERE IdTarea = ? AND Anulado = 0",
                           (id_tarea,))
        if actual is None:
            raise LookupError("La tarea no existe.")
        anterior = actual["estado"]
        if estado not in _TRANSICIONES.get(anterior, ()):
            raise ValueError(f"No se puede pasar de «{anterior}» a «{estado}».")
        motivo_limpio = (motivo or "").strip() or None
        if estado == "pendiente" and not motivo_limpio:
            raise ValueError("Indicá el motivo por el que la tarea vuelve a revisión del veterinario.")
        execute_write_transaction([
            ("UPDATE dbo.GanTarea SET Estado = ? WHERE IdTarea = ?", (estado, id_tarea)),
            ("INSERT INTO dbo.GanTareaEvento (IdTarea, Tipo, EstadoAnterior, EstadoNuevo, Motivo, Usuario) "
             "VALUES (?, 'estado', ?, ?, ?, ?)", (id_tarea, anterior, estado, motivo_limpio, usuario)),
        ])
    return {"idTarea": id_tarea, "estado": estado}


def reprogramar(id_tarea: int, fecha_nueva, motivo: str, usuario: str | None) -> dict:
    """Reprograma la tarea (FR-003): motivo obligatorio, mueve la fecha y el recordatorio, conserva el historial."""
    from src.db.connection import execute_write_transaction, fetch_one, ganaderia_transaction

    if not (motivo or "").strip():
        raise ValueError("Indicá el motivo de la reprogramación.")
    if not fecha_nueva:
        raise ValueError("Indicá la nueva fecha.")
    nueva = _d(fecha_nueva)
    with ganaderia_transaction("agenda"):
        actual = fetch_one(
            "SELECT Estado AS estado, FechaProgramada AS fecha FROM dbo.GanTarea WHERE IdTarea = ? AND Anulado = 0",
            (id_tarea,))
        if actual is None:
            raise LookupError("La tarea no existe.")
        if actual["estado"] == "hecha":
            raise ValueError("La tarea ya está hecha: no se reprograma.")
        anterior = _d(actual["fecha"]) if actual["fecha"] else None
        execute_write_transaction([
            ("UPDATE dbo.GanTarea SET FechaProgramada = ?, Estado = 'reprogramada' WHERE IdTarea = ?",
             (nueva, id_tarea)),
            ("INSERT INTO dbo.GanTareaEvento (IdTarea, Tipo, EstadoAnterior, EstadoNuevo, FechaAnterior, "
             "FechaNueva, Motivo, Usuario) VALUES (?, 'reprograma', ?, 'reprogramada', ?, ?, ?, ?)",
             (id_tarea, actual["estado"], anterior, nueva, motivo.strip(), usuario)),
        ])
    return {"idTarea": id_tarea, "fechaProgramada": nueva.isoformat()}


# ----------------------------------------------------------------- cierre: enlace al registro del 052

def cerrar_trabajo(id_tarea: int, datos: dict, usuario: str | None) -> dict:
    """Cierra un destete operativo o un trabajo enlazado a Sanidad.

    - Crea el trabajo con `veterinaria.crear_trabajo` (tipo = subtipo de la tarea; factura de Basterrechea
      opcional) o, si viene `idTrabajo`, enlaza ese registro existente (edge «doble registro»).
    - Por cada observado crea un `GanObservado` (`veterinaria.crear_observado`) y un `GanTareaSeguimiento` que lo
      referencia (US1 escenario 4): no hay una segunda lista de observados.
    - La tarea pasa a «hecha» con la fecha efectiva y un evento de cierre.

    Va bajo `ganaderia_transaction("agenda-cierre")` (R2): toma en una sola transacción los recursos de agenda
    y de Sanidad, así se serializa a la vez contra las demás mutaciones de la tarea (reprogramar/anular/estado,
    que tocan la misma GanTarea) y contra las escrituras de Sanidad. El bloqueo se toma antes de leer;
    `veterinaria.crear_trabajo` reusa esa misma transacción (no re-bloquea)."""
    from src.db.connection import execute_write_transaction, fetch_one, ganaderia_transaction

    with ganaderia_transaction("agenda-cierre"):
        t = fetch_one(
            "SELECT TipoRecorrido AS tipo, SubtipoTrabajo AS subtipo, Estado AS estado, Cabezas AS cabezas, "
            "FechaPrimerMovimiento AS movimiento, Alcance AS alcance, IdEstablecimiento AS establecimiento, "
            "Ejercicio AS ejercicio, FechaProgramada AS programada FROM dbo.GanTarea WHERE IdTarea = ? AND Anulado = 0", (id_tarea,))
        if t is None:
            raise LookupError("La tarea no existe.")
        if t["estado"] != "aprobada":
            raise ValueError("La tarea tiene que estar aprobada antes de cerrarla.")
        if t["tipo"] == "aplicacion":
            aplicacion = datos.get("aplicacion")
            if not aplicacion:
                raise ValueError("Completá los datos de la aplicación.")
            if t.get("establecimiento") and t["establecimiento"] != aplicacion["establecimiento"]:
                raise ValueError("La aplicación debe corresponder al establecimiento de la tarea.")
            dueno = "tercero" if t["alcance"] == "terceros" else "propio"
            aplicacion = {**aplicacion, "detalle": [
                {**linea, "dueno": dueno, "dosisPropia": dueno == "propio"}
                for linea in aplicacion["detalle"]
            ]}
            resultado = sanidad.registrar_aplicacion(aplicacion, usuario, bool(aplicacion.get("confirmar")))
            _guardar_cierre(id_tarea, _d(aplicacion["fecha"]), usuario, id_aplicacion=resultado["idAplicacion"])
            return {**resultado, "idTarea": id_tarea, "estado": "hecha"}
        if t["tipo"] == "campania":
            return _cerrar_con_acta(id_tarea, t, datos, usuario)
        if t["tipo"] == "destete":
            if not datos.get("fechaEfectiva"):
                raise ValueError("Indicá la fecha del destete.")
            fecha = _d(datos["fechaEfectiva"])
            identificacion = _d(datos["fechaIdentificacion"]) if datos.get("fechaIdentificacion") else None
            constancia = (datos.get("constanciaSigsa") or "").strip()
            if not identificacion or not constancia:
                raise ValueError("Indicá la fecha de identificación y la constancia SIGSA.")
            movimiento = _d(t["movimiento"]) if t.get("movimiento") else None
            if identificacion > fecha or (movimiento and identificacion > movimiento):
                raise ValueError("La identificación debe quedar registrada al destete o antes del primer movimiento.")
            execute_write_transaction([
                ("UPDATE dbo.GanTarea SET FechaEfectiva = ?, Estado = 'hecha', IdentificacionElectronica = 1, "
                 "FechaIdentificacion = ?, IdentificacionAdelantada = ?, ConstanciaSigsa = ? WHERE IdTarea = ?",
                 (fecha, identificacion, int(identificacion < fecha), constancia, id_tarea)),
                ("INSERT INTO dbo.GanTareaEvento (IdTarea, Tipo, EstadoAnterior, EstadoNuevo, Usuario) "
                 "VALUES (?, 'cierre', 'aprobada', 'hecha', ?)", (id_tarea, usuario)),
            ])
            return {"idTarea": id_tarea, "estado": "hecha", "idTrabajo": None}
        if t["tipo"] != "trabajo":
            raise ValueError("Esta tarea no es un trabajo veterinario.")

        id_trabajo = int(datos["idTrabajo"]) if datos.get("idTrabajo") else None
        if id_trabajo is not None:
            # Enlazar un trabajo ya registrado en Sanidad: no se recrea (FR-005). Tiene que existir, no estar
            # anulado y no estar ya enlazado a otra tarea.
            trabajo = fetch_one(
                "SELECT Anulado AS anulado FROM dbo.GanTrabajoVeterinario WHERE IdTrabajo = ?", (id_trabajo,))
            if trabajo is None:
                raise ValueError("El trabajo veterinario que querés enlazar no existe.")
            if trabajo["anulado"]:
                raise ValueError("El trabajo veterinario que querés enlazar está anulado.")
            ya = fetch_one("SELECT IdTarea AS idTarea FROM dbo.GanTarea WHERE IdTrabajo = ? AND IdTarea <> ? "
                           "AND Anulado = 0", (id_trabajo, id_tarea))
            if ya is not None:
                raise ValueError("Ese trabajo ya está enlazado a otra tarea de la agenda.")
        else:
            id_trabajo = veterinaria.crear_trabajo({
                "tipo": t["subtipo"], "fecha": datos.get("fechaEfectiva"),
                "categoria": datos.get("categoria"), "cabezas": datos.get("cabezas") or t["cabezas"],
                "resultadoPositivo": datos.get("resultadoPositivo"),
                "resultadoNegativo": datos.get("resultadoNegativo"),
                "detalle": datos.get("detalle"), "idCompra": datos.get("idCompra"),
            }, usuario)

        fecha = _d(datos["fechaEfectiva"]) if datos.get("fechaEfectiva") else date.today()
        for obs in (datos.get("observados") or []):
            id_obs = veterinaria.crear_observado({
                "caravana": obs.get("caravana"), "cuig": obs.get("cuig"), "motivo": obs.get("motivo"),
                "fecha": obs.get("fecha") or fecha, "resultado": obs.get("resultado"),
                "destino": obs.get("destino"), "idTrabajo": id_trabajo,
            }, usuario)
            execute_write_transaction([
                ("INSERT INTO dbo.GanTareaSeguimiento (IdTarea, IdObservado, Responsable, FechaObjetivo, Nota, "
                 "Usuario) VALUES (?, ?, ?, ?, ?, ?)",
                 (id_tarea, id_obs, (obs.get("responsable") or "").strip() or None,
                  _d(obs["fechaObjetivo"]) if obs.get("fechaObjetivo") else None,
                  (obs.get("nota") or "").strip() or None, usuario)),
            ])

        execute_write_transaction([
            ("UPDATE dbo.GanTarea SET IdTrabajo = ?, FechaEfectiva = ?, Estado = 'hecha', "
             "ConstanciaSigsa = ISNULL(?, ConstanciaSigsa), IdentificacionElectronica = "
             "CASE WHEN ? = 1 THEN 1 ELSE IdentificacionElectronica END WHERE IdTarea = ?",
             (id_trabajo, fecha, (datos.get("constanciaSigsa") or "").strip() or None,
              1 if datos.get("identificacionElectronica") else 0, id_tarea)),
            ("INSERT INTO dbo.GanTareaEvento (IdTarea, Tipo, EstadoAnterior, EstadoNuevo, Usuario) "
             "VALUES (?, 'cierre', 'aprobada', 'hecha', ?)", (id_tarea, usuario)),
        ])
    return {"idTarea": id_tarea, "estado": "hecha", "idTrabajo": id_trabajo}


def _guardar_cierre(id_tarea, fecha, usuario, *, id_aplicacion=None, id_acta=None, campania=None):
    from src.db.connection import execute_write_transaction

    desde, hasta, programada, id_campania = campania or (None, None, None, None)
    execute_write_transaction([
        ("UPDATE dbo.GanTarea SET FechaEfectiva = ?, Estado = 'hecha', IdAplicacion = ?, IdActa = ?, "
         "VentanaOficialDesde = COALESCE(?, VentanaOficialDesde), VentanaOficialHasta = COALESCE(?, VentanaOficialHasta), "
         "FechaProgramada = COALESCE(?, FechaProgramada), IdCampaniaOficial = ? WHERE IdTarea = ?",
         (fecha, id_aplicacion, id_acta, desde, hasta, programada, id_campania, id_tarea)),
        ("INSERT INTO dbo.GanTareaEvento (IdTarea, Tipo, EstadoAnterior, EstadoNuevo, Usuario) "
         "VALUES (?, 'cierre', 'aprobada', 'hecha', ?)", (id_tarea, usuario)),
    ])


def _cerrar_con_acta(id_tarea, tarea, datos, usuario):
    from src.db.connection import fetch_one

    id_acta = datos.get("idActa")
    if not id_acta:
        raise ValueError("Elegí un acta registrada en Sanidad.")
    acta = fetch_one(
        "SELECT Fecha AS fecha, IdEstablecimiento AS establecimiento FROM dbo.GanActaVacunacion "
        "WHERE IdActa = ? AND Anulado = 0", (id_acta,))
    if not acta or (tarea.get("establecimiento") and tarea["establecimiento"] != acta["establecimiento"]):
        raise ValueError("Elegí un acta vigente del establecimiento.")
    if fetch_one("SELECT IdTarea AS id FROM dbo.GanTarea WHERE IdActa = ?", (id_acta,)):
        raise ValueError("El acta ya está vinculada a otra tarea.")
    desde = datos.get("ventanaOficialDesde")
    hasta = datos.get("ventanaOficialHasta")
    programada = datos.get("fechaProgramada") or tarea.get("programada")
    if not desde or not hasta or not programada or _d(desde) > _d(hasta):
        raise ValueError("Indicá una ventana oficial válida y la fecha programada.")
    desde, hasta, programada = map(_d, (desde, hasta, programada))
    campania = fetch_one(
        "SELECT IdCampaniaOficial AS id FROM dbo.GanCampaniaOficial WHERE Ejercicio = ? AND Desde = ? AND Hasta = ?",
        (tarea["ejercicio"], desde, hasta))
    _guardar_cierre(id_tarea, _d(acta["fecha"]), usuario, id_acta=id_acta,
                    campania=(desde, hasta, programada, campania["id"] if campania else None))
    return {"idTarea": id_tarea, "estado": "hecha", "idActa": id_acta}


# ----------------------------------------------------------------- anulación, necesidades, seguimiento

def anular_tarea(id_tarea: int, motivo: str, usuario: str | None) -> dict:
    """Anula la tarea (conserva el historial). NO anula el registro del 052 enlazado (eso se hace en Sanidad)."""
    from src.db.connection import execute_write_transaction, fetch_one, ganaderia_transaction

    if not (motivo or "").strip():
        raise ValueError("Indicá el motivo de la anulación.")
    with ganaderia_transaction("agenda"):
        t = fetch_one("SELECT Anulado AS anulado FROM dbo.GanTarea WHERE IdTarea = ?", (id_tarea,))
        if t is None:
            raise LookupError("La tarea no existe.")
        if t["anulado"]:
            raise ValueError("La tarea ya está anulada.")
        execute_write_transaction([
            ("UPDATE dbo.GanTarea SET Anulado = 1, MotivoAnulacion = ?, FechaAnulacion = SYSDATETIME() "
             "WHERE IdTarea = ?", (motivo.strip(), id_tarea)),
            ("INSERT INTO dbo.GanTareaEvento (IdTarea, Tipo, Motivo, Usuario) VALUES (?, 'nota', ?, ?)",
             (id_tarea, f"Anulada: {motivo.strip()}", usuario)),
        ])
    return {"idTarea": id_tarea, "anulado": True}


def listar_necesidades(id_tarea: int) -> list[dict]:
    from src.db.connection import fetch_all

    return fetch_all(
        "SELECT IdNecesidad AS idNecesidad, Concepto AS concepto, CantidadEstimada AS cantidadEstimada, "
        "Unidad AS unidad, Nota AS nota FROM dbo.GanTareaNecesidad WHERE IdTarea = ? ORDER BY IdNecesidad",
        (id_tarea,))


def agregar_necesidad(id_tarea: int, datos: dict, usuario: str | None) -> int:
    """Presupuesto previsto de insumos/servicios (FR-012). Es información; NO genera compra ni aviso externo."""
    from src.db.connection import execute_insert_returning_id, ganaderia_transaction

    if not (datos.get("concepto") or "").strip():
        raise ValueError("Indicá el insumo o servicio previsto.")
    cantidad = float(datos["cantidadEstimada"]) if datos.get("cantidadEstimada") not in (None, "") else None
    with ganaderia_transaction("agenda"):
        return execute_insert_returning_id(
            "INSERT INTO dbo.GanTareaNecesidad (IdTarea, Concepto, CantidadEstimada, Unidad, Nota, Usuario) "
            "OUTPUT INSERTED.IdNecesidad VALUES (?, ?, ?, ?, ?, ?)",
            (id_tarea, datos["concepto"].strip(), cantidad, (datos.get("unidad") or "").strip() or None,
             (datos.get("nota") or "").strip() or None, usuario))


def quitar_necesidad(id_tarea: int, id_necesidad: int) -> dict:
    from src.db.connection import execute_write, ganaderia_transaction

    with ganaderia_transaction("agenda"):
        execute_write("DELETE FROM dbo.GanTareaNecesidad WHERE IdNecesidad = ? AND IdTarea = ?",
                      (id_necesidad, id_tarea))
    return {"idNecesidad": id_necesidad}


def seguimientos(id_tarea: int) -> list[dict]:
    """Observados en seguimiento de la tarea, reutilizando `GanObservado` del 052 (no una lista paralela)."""
    from src.db.connection import fetch_all

    filas = fetch_all(
        "SELECT s.IdSeguimiento AS idSeguimiento, s.IdObservado AS idObservado, o.Caravana AS caravana, "
        "o.Cuig AS cuig, o.Motivo AS motivo, s.Responsable AS responsable, s.FechaObjetivo AS fechaObjetivo, "
        "s.Cerrado AS cerrado, s.Nota AS nota FROM dbo.GanTareaSeguimiento s "
        "JOIN dbo.GanObservado o ON o.IdObservado = s.IdObservado "
        "WHERE s.IdTarea = ? ORDER BY s.IdSeguimiento", (id_tarea,))
    for f in filas:
        if f.get("fechaObjetivo") is not None:
            f["fechaObjetivo"] = _d(f["fechaObjetivo"]).isoformat()
        f["cerrado"] = bool(f["cerrado"])
    return filas


def cerrar_seguimiento(id_seguimiento: int, nota: str | None, usuario: str | None) -> dict:
    from src.db.connection import execute_write, ganaderia_transaction

    with ganaderia_transaction("agenda"):
        execute_write("UPDATE dbo.GanTareaSeguimiento SET Cerrado = 1, Nota = ISNULL(?, Nota) "
                      "WHERE IdSeguimiento = ?", ((nota or "").strip() or None, id_seguimiento))
    return {"idSeguimiento": id_seguimiento, "cerrado": True}
