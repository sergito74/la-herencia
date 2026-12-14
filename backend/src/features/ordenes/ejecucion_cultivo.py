"""055 (Sergio, 11/12/2026): ejecución parcial de una orden por cultivo y superficie sembrada según factura.

- Una orden con varios cultivos (ej. 168: soja, maíz y sorgo) se ejecuta de a un cultivo, cada uno con su fecha.
  Mientras falte alguno sigue "Planificada" con ejecución parcial; con todos, pasa a "Ejecutada" (fecha = la última).
- Una orden con al menos un cultivo ejecutado ya admite facturas del contratista (documentos_contratista).
- La superficie sembrada de cada cultivo sale de las facturas de siembra vinculadas a la orden y queda registrada.
  Solo se registra y se muestra: no cambia el reparto de insumos entre lotes.
"""

from __future__ import annotations

import re
from datetime import date

from src.db.connection import execute_write_transaction, fetch_all, fetch_one

# Orden con al menos un cultivo ejecutado (para el SQL de otros módulos; alias de la orden: o).
SQL_CON_EJECUCION = ("(o.Estado = 'Ejecutada' OR (o.Estado = 'Planificada' AND EXISTS (SELECT 1 FROM "
                     "dbo.OrdenesTrabajoEjecucionCultivo e WHERE e.IdOrdenTrabajo = o.IdOrdenTrabajo "
                     "AND e.FechaEjecucion IS NOT NULL)))")

def sql_fecha_cultivo(o: str = "o", d: str = "d") -> str:
    """Fecha de ejecución de un cultivo de la orden (alias `o` = Ordenes_Trabajo, `d` = Ordenes_Trabajo_Distrib): la
    registrada para ese cultivo (ejecución parcial, 055); si no hay, la de la orden ejecutada entera. NULL = pendiente."""
    return (f"COALESCE((SELECT e.FechaEjecucion FROM dbo.OrdenesTrabajoEjecucionCultivo e "
            f"WHERE e.IdOrdenTrabajo = {o}.IdOrdenTrabajo AND e.IdCultivo = {d}.IdCultivo AND e.IdCampania = {d}.IdCampania), "
            f"CASE WHEN {o}.Estado = 'Ejecutada' THEN {o}.FechaEjecucion END)")


def _f(v) -> float:
    return float(v) if v is not None else 0.0


def _d(v):
    return v.isoformat() if hasattr(v, "isoformat") else v


def _orden(id_orden: int) -> dict | None:
    return fetch_one("SELECT Estado AS estado, FechaEjecucion AS fecha FROM dbo.Ordenes_Trabajo WHERE IdOrdenTrabajo = ?",
                     (id_orden,))


def _cultivos_planificados(id_orden: int) -> list[dict]:
    """Cultivo/campaña de la orden con sus lotes y hectáreas (cada lote una vez: la mayor superficie de sus renglones)."""
    filas = fetch_all(
        "SELECT x.IdCultivo AS idCultivo, cu.Cultivo AS cultivo, x.IdCampania AS idCampania, ca.Campaña AS campania, "
        "l.[Numero Lote] AS lote, x.ha FROM (SELECT d.IdCultivo, d.IdCampania, d.IdLote, MAX(d.Superficie) AS ha "
        "  FROM dbo.Ordenes_Trabajo_Distrib d JOIN dbo.Ordenes_Trabajo_Insumos i ON i.IdOrdenInsumo = d.IdOrdenInsumo "
        "  WHERE i.IdOrdenTrabajo = ? AND d.Aplicar = 1 AND d.IdCultivo IS NOT NULL AND d.IdCampania IS NOT NULL "
        "  GROUP BY d.IdCultivo, d.IdCampania, d.IdLote) x "
        "LEFT JOIN dbo.Cultivos cu ON cu.IdCultivo = x.IdCultivo LEFT JOIN dbo.Campañas ca ON ca.IdCampaña = x.IdCampania "
        "LEFT JOIN dbo.Lotes l ON l.IdLote = x.IdLote ORDER BY cu.Cultivo, l.[Numero Lote]", (id_orden,))
    por_clave: dict[tuple, dict] = {}
    for f in filas:
        c = por_clave.setdefault((f["idCultivo"], f["idCampania"]), {
            "idCultivo": f["idCultivo"], "cultivo": f["cultivo"], "idCampania": f["idCampania"],
            "campania": f["campania"], "lotes": [], "hectareasPlanificadas": 0.0})
        if f["lote"] and f["lote"] not in c["lotes"]:
            c["lotes"].append(f["lote"])
        c["hectareasPlanificadas"] = round(c["hectareasPlanificadas"] + _f(f["ha"]), 2)
    return list(por_clave.values())


def ejecucion_por_cultivo(id_orden: int) -> list[dict]:
    """Un renglón por cultivo/campaña: hectáreas planificadas, fecha de ejecución y superficie según factura."""
    orden = _orden(id_orden)
    if orden is None:
        return []
    registrados = {(r["idCultivo"], r["idCampania"]): r for r in fetch_all(
        "SELECT IdCultivo AS idCultivo, IdCampania AS idCampania, FechaEjecucion AS fecha, SuperficieFacturada AS sup "
        "FROM dbo.OrdenesTrabajoEjecucionCultivo WHERE IdOrdenTrabajo = ?", (id_orden,))}
    salida = []
    for c in _cultivos_planificados(id_orden):
        r = registrados.get((c["idCultivo"], c["idCampania"])) or {}
        fecha = r.get("fecha")
        if fecha is None and orden["estado"] == "Ejecutada":
            fecha = orden["fecha"]  # orden ejecutada entera (antes de 055 o con "Marcar ejecutada")
        salida.append({**c, "fechaEjecucion": _d(fecha) if fecha else None,
                       "superficieFacturada": _f(r["sup"]) if r.get("sup") is not None else None})
    return salida


def ejecucion_parcial(id_orden: int) -> bool:
    orden = _orden(id_orden)
    return bool(orden and orden["estado"] == "Planificada" and fetch_one(
        "SELECT 1 AS si FROM dbo.OrdenesTrabajoEjecucionCultivo WHERE IdOrdenTrabajo = ? AND FechaEjecucion IS NOT NULL",
        (id_orden,)))


def _upsert_fecha(id_orden: int, id_cultivo: int, id_campania: int, fecha, usuario: str) -> list[tuple]:
    # UPDATE + INSERT si falta: la capa de escritura no acepta MERGE.
    clave = (id_orden, id_cultivo, id_campania)
    return [("UPDATE dbo.OrdenesTrabajoEjecucionCultivo SET FechaEjecucion = ?, Usuario = ? "
             "WHERE IdOrdenTrabajo = ? AND IdCultivo = ? AND IdCampania = ?", (fecha, usuario, *clave)),
            ("INSERT INTO dbo.OrdenesTrabajoEjecucionCultivo (IdOrdenTrabajo, IdCultivo, IdCampania, FechaEjecucion, Usuario) "
             "SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM dbo.OrdenesTrabajoEjecucionCultivo "
             "WHERE IdOrdenTrabajo = ? AND IdCultivo = ? AND IdCampania = ?)", (*clave, fecha, usuario, *clave))]


def registrar_ejecucion(id_orden: int, cultivos: list[dict], usuario: str) -> list[dict]:
    """Fija la fecha de ejecución de cada cultivo indicado (`fecha` None = vuelve a pendiente). Con todos los cultivos
    ejecutados la orden pasa a Ejecutada con la última fecha; si falta alguno, queda Planificada (ejecución parcial)."""
    orden = _orden(id_orden)
    if orden is None:
        raise ValueError([f"La orden {id_orden} no existe."])
    if orden["estado"] == "Anulada":
        raise ValueError(["La orden está anulada."])
    plan = {(c["idCultivo"], c["idCampania"]): c for c in _cultivos_planificados(id_orden)}
    if not plan:
        raise ValueError(["La orden no tiene cultivos para ejecutar por separado."])
    actuales = {(c["idCultivo"], c["idCampania"]): c["fechaEjecucion"] for c in ejecucion_por_cultivo(id_orden)}
    hoy = date.today().isoformat()
    stmts = []
    for item in cultivos:
        clave = (int(item["idCultivo"]), int(item["idCampania"]))
        if clave not in plan:
            raise ValueError([f"El cultivo indicado no está en la orden {id_orden}."])
        fecha = item.get("fechaEjecucion") or None
        if fecha and str(fecha) > hoy:
            raise ValueError([f"{plan[clave]['cultivo']}: la fecha de ejecución no puede ser futura."])
        actuales[clave] = fecha
        stmts += _upsert_fecha(id_orden, *clave, fecha, usuario)
    if orden["estado"] == "Ejecutada":
        # Se pasa una orden ejecutada entera a detalle por cultivo: los no tocados conservan la fecha de la orden.
        stmts += [st for k, f in actuales.items()
                  if f and k not in {(int(i["idCultivo"]), int(i["idCampania"])) for i in cultivos}
                  for st in _upsert_fecha(id_orden, *k, f, usuario)]
    fechas = [actuales[k] for k in plan]
    if all(fechas):
        stmts.append(("UPDATE dbo.Ordenes_Trabajo SET Estado = 'Ejecutada', FechaEjecucion = ? WHERE IdOrdenTrabajo = ?",
                      (max(str(f) for f in fechas), id_orden)))
    else:
        stmts.append(("UPDATE dbo.Ordenes_Trabajo SET Estado = 'Planificada', FechaEjecucion = NULL WHERE IdOrdenTrabajo = ?",
                      (id_orden,)))
    execute_write_transaction(stmts)
    return ejecucion_por_cultivo(id_orden)


def al_ejecutar_orden_entera(id_orden: int, fecha, usuario: str = "sistema") -> list[tuple]:
    """Sentencias para que "Marcar ejecutada" complete con esa fecha los cultivos todavía pendientes."""
    hechos = {(r["c"], r["ca"]) for r in fetch_all(
        "SELECT IdCultivo AS c, IdCampania AS ca FROM dbo.OrdenesTrabajoEjecucionCultivo "
        "WHERE IdOrdenTrabajo = ? AND FechaEjecucion IS NOT NULL", (id_orden,))}
    return [_upsert_fecha(id_orden, c["idCultivo"], c["idCampania"], fecha, usuario)
            for c in _cultivos_planificados(id_orden) if (c["idCultivo"], c["idCampania"]) not in hechos]


# ------------------------------------------------------------------ superficie sembrada según factura

def superficie_de_lineas(lineas: list[dict]) -> dict[tuple, float]:
    """Pura. Hectáreas sembradas por (idCultivo, idCampania) a partir de renglones de siembra de facturas
    ({compra, idCultivo, idCampania, ha, item}). Mismas reglas que la superficie real del Resultado (12/11/2026):
    sin resiembras ni diferencias de cambio; en una factura, la misma superficie repetida para el mismo lote cuenta
    una vez; con varias facturas del mismo contratista para un cultivo se toma la mayor (la otra suele ser un
    adelanto que repite la superficie)."""
    por_factura: dict[tuple, dict] = {}
    for f in lineas:
        item = (f.get("item") or "").lower()
        if "resiembra" in item or ("dif" in item and "cambio" in item) or _f(f.get("ha")) <= 0:
            continue
        lote = re.search(r"\(([^)]*)\)", item)
        clave_linea = (lote.group(1).strip() if lote else item.replace("c/sembradora propia", "").strip(), round(_f(f["ha"]), 2))
        por_factura.setdefault((f["idCultivo"], f["idCampania"], f["compra"]), {})[clave_linea] = _f(f["ha"])
    salida: dict[tuple, float] = {}
    for (id_cultivo, id_campania, _), lineas_factura in por_factura.items():
        clave = (id_cultivo, id_campania)
        salida[clave] = round(max(salida.get(clave, 0.0), sum(lineas_factura.values())), 2)
    return salida


def actualizar_superficie_facturada(id_orden: int) -> None:
    """Registra en la orden la superficie sembrada por cultivo según sus facturas de siembra vinculadas."""
    lineas = fetch_all(
        "SELECT c.IdDeuda AS compra, cu.IdCultivo AS idCultivo, dc.IdCampaña AS idCampania, dc.Cantidad AS ha, "
        "dc.[Producto/Servicio] AS item FROM dbo.OrdenesContratistaFacturas v "
        "JOIN dbo.Compras c ON c.IdDeuda = v.IdCompra JOIN dbo.Det_Compras dc ON dc.IdCompra = c.IdDeuda "
        "JOIN dbo.Rubros r ON r.IdRubro = dc.IdRubro JOIN dbo.DestinoCompras de ON de.IdDestino = dc.IdDestino "
        "JOIN dbo.Cultivos cu ON cu.Cultivo = de.Destino "
        "WHERE v.IdOrdenTrabajo = ? AND r.Rubro = 'Siembra' AND ISNULL(dc.[Ajuste financiero], 0) = 0 "
        "AND c.[Tipo documento] NOT LIKE 'Nota de%'", (id_orden,))
    superficies = superficie_de_lineas(lineas)
    plan = {(c["idCultivo"], c["idCampania"]) for c in _cultivos_planificados(id_orden)}
    stmts = [("UPDATE dbo.OrdenesTrabajoEjecucionCultivo SET SuperficieFacturada = NULL WHERE IdOrdenTrabajo = ?", (id_orden,))]
    for (id_cultivo, id_campania), ha in superficies.items():
        if (id_cultivo, id_campania) not in plan:
            continue
        stmts.append((
            "UPDATE dbo.OrdenesTrabajoEjecucionCultivo SET SuperficieFacturada = ? "
            "WHERE IdOrdenTrabajo = ? AND IdCultivo = ? AND IdCampania = ?",
            (ha, id_orden, id_cultivo, id_campania)))
        stmts.append((
            "INSERT INTO dbo.OrdenesTrabajoEjecucionCultivo (IdOrdenTrabajo, IdCultivo, IdCampania, SuperficieFacturada) "
            "SELECT ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM dbo.OrdenesTrabajoEjecucionCultivo "
            "WHERE IdOrdenTrabajo = ? AND IdCultivo = ? AND IdCampania = ?)",
            (id_orden, id_cultivo, id_campania, ha, id_orden, id_cultivo, id_campania)))
    execute_write_transaction(stmts)
