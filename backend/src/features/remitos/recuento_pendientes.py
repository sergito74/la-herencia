"""Cultivos sin sembrar en el recuento (22/12/2026, pedido de Sergio).

Regla: un cultivo de una orden que todavía no se sembró no puede tener asignados más kilos de los que quedan en el
depósito. Al confirmar un recuento, si lo asignado a los cultivos pendientes de un producto supera lo contado, a esos
cultivos se les deja lo contado (repartido según lo planificado) y el exceso pasa a los cultivos ya sembrados de esa
misma orden, en proporción a lo que tenían asignado (dentro de un cultivo, eso es la superficie de cada lote).

El total de la orden no cambia (el stock queda igual); cambia solo el reparto entre cultivos, que es lo que da el costo
de cada cultivo. Cada renglón tocado queda en Ordenes_Trabajo_ReasignacionRecuento para mostrarlo y revertirlo.

Solo mira órdenes con ejecución parcial (algún cultivo sembrado): una orden sin ninguno es un plan a futuro. No se
reparte solo (y se avisa) si el producto está pendiente en más de una de esas órdenes, o si la orden no tiene ningún
cultivo sembrado con ese insumo.
"""

from __future__ import annotations

from src.db.connection import fetch_all

TOLERANCIA = 0.005


def _filas(id_producto: int) -> list[dict]:
    return fetch_all(
        """
        SELECT d.IdDistrib AS idDistrib, oi.IdOrdenInsumo AS idOrdenInsumo, ot.IdOrdenTrabajo AS idOrdenTrabajo,
               d.IdCultivo AS idCultivo, c.Cultivo AS cultivo, d.CantidadAsignada AS cantidad,
               CASE WHEN ot.Estado = 'Ejecutada' OR EXISTS (
                   SELECT 1 FROM dbo.OrdenesTrabajoEjecucionCultivo e WHERE e.IdOrdenTrabajo = ot.IdOrdenTrabajo
                   AND e.IdCultivo = d.IdCultivo AND e.IdCampania = d.IdCampania AND e.FechaEjecucion IS NOT NULL)
               THEN 1 ELSE 0 END AS sembrado
        FROM dbo.Ordenes_Trabajo_Distrib d
        JOIN dbo.Ordenes_Trabajo_Insumos oi ON oi.IdOrdenInsumo = d.IdOrdenInsumo
        JOIN dbo.Ordenes_Trabajo ot ON ot.IdOrdenTrabajo = oi.IdOrdenTrabajo
        LEFT JOIN dbo.Cultivos c ON c.IdCultivo = d.IdCultivo
        WHERE oi.IdProducto = ? AND ot.Estado = 'Planificada' AND d.Aplicar = 1
          -- solo órdenes con ejecución parcial: una orden sin ningún cultivo sembrado es un plan a futuro
          AND EXISTS (SELECT 1 FROM dbo.OrdenesTrabajoEjecucionCultivo e2 WHERE e2.IdOrdenTrabajo = ot.IdOrdenTrabajo
                      AND e2.FechaEjecucion IS NOT NULL)
        """,
        (id_producto,),
    )


def calcular(id_producto: int, contado: float) -> dict | None:
    """`None` si no hay nada que mover. Si no, `{filas, movido, cultivos, aviso}`: `filas` = renglones del reparto con
    cantidad anterior y nueva (vacío cuando solo hay aviso)."""
    filas = [{**f, "cantidad": float(f["cantidad"] or 0)} for f in _filas(id_producto)]
    pendientes = [f for f in filas if not f["sembrado"] and f["cantidad"] > TOLERANCIA]
    total_pend = sum(f["cantidad"] for f in pendientes)
    contado = max(float(contado), 0.0)
    if total_pend <= contado + TOLERANCIA:
        return None
    ordenes = sorted({f["idOrdenTrabajo"] for f in pendientes})
    if len(ordenes) > 1:
        lista = ", ".join(str(o) for o in ordenes)
        return {"filas": [], "movido": 0.0, "cultivos": [],
                "aviso": f"Hay cultivos sin sembrar con este producto en las órdenes {lista} y quedan menos kilos de los "
                         "asignados: no se puede saber cuál se quedó sin producto, revisalo en las órdenes"}
    insumos = {f["idOrdenInsumo"] for f in pendientes}
    sembrados = [f for f in filas if f["sembrado"] and f["idOrdenInsumo"] in insumos and f["cantidad"] > TOLERANCIA]
    if any(not any(s["idOrdenInsumo"] == i for s in sembrados) for i in insumos):
        return {"filas": [], "movido": 0.0, "cultivos": [],
                "aviso": f"La orden {ordenes[0]} no tiene cultivos sembrados con este producto: el sobrante asignado a "
                         "cultivos sin sembrar no se puede pasar a ninguno"}
    factor = contado / total_pend
    nuevas: dict[int, float] = {}
    for f in pendientes:
        nuevas[f["idDistrib"]] = round(f["cantidad"] * factor, 4)
    for i in insumos:
        exceso = sum(f["cantidad"] - nuevas[f["idDistrib"]] for f in pendientes if f["idOrdenInsumo"] == i)
        destino = [s for s in sembrados if s["idOrdenInsumo"] == i]
        base = sum(s["cantidad"] for s in destino)
        acumulado = 0.0
        for k, s in enumerate(destino):
            parte = round(exceso - acumulado, 4) if k == len(destino) - 1 else round(exceso * s["cantidad"] / base, 4)
            acumulado += parte
            nuevas[s["idDistrib"]] = round(s["cantidad"] + parte, 4)
    por_id = {f["idDistrib"]: f for f in filas}
    cambios = [{"idDistrib": i, "anterior": round(por_id[i]["cantidad"], 4), "nueva": n}
               for i, n in nuevas.items() if abs(n - por_id[i]["cantidad"]) > 0.00005]
    cultivos: dict[str, dict] = {}
    for c in cambios:
        f = por_id[c["idDistrib"]]
        g = cultivos.setdefault(f["cultivo"] or f"Cultivo {f['idCultivo']}",
                                {"cultivo": f["cultivo"] or f"Cultivo {f['idCultivo']}", "sembrado": bool(f["sembrado"]),
                                 "antes": 0.0, "despues": 0.0})
        g["antes"] += c["anterior"]
        g["despues"] += c["nueva"]
    return {"filas": cambios, "movido": round(total_pend - contado, 4), "idOrdenTrabajo": ordenes[0],
            "cultivos": [{**g, "antes": round(g["antes"], 4), "despues": round(g["despues"], 4)} for g in cultivos.values()],
            "aviso": None}


def stmts(reasignacion: dict | None, idx_detalle: int) -> list:
    """Sentencias para grabar la reasignación (dentro de la transacción del recuento)."""
    out: list = []
    for c in (reasignacion or {}).get("filas", []):
        out.append(("UPDATE dbo.Ordenes_Trabajo_Distrib SET CantidadAsignada = ? WHERE IdDistrib = ?",
                    (c["nueva"], c["idDistrib"])))

        def registro(res, c=c):
            return ("INSERT INTO dbo.Ordenes_Trabajo_ReasignacionRecuento (IdRecuentoDetalle, IdDistrib, CantidadAnterior, "
                    "CantidadNueva) VALUES (?, ?, ?, ?)", (res[idx_detalle], c["idDistrib"], c["anterior"], c["nueva"]))

        out.append(registro)
    return out


def stmts_revertir(id_recuento: int) -> list:
    """Al anular el recuento: vuelve cada renglón a su cantidad anterior, solo si nadie lo cambió después."""
    return [(
        "UPDATE d SET d.CantidadAsignada = r.CantidadAnterior FROM dbo.Ordenes_Trabajo_Distrib d "
        "JOIN dbo.Ordenes_Trabajo_ReasignacionRecuento r ON r.IdDistrib = d.IdDistrib "
        "JOIN dbo.Stock_Recuentos_Detalle x ON x.IdRecuentoDetalle = r.IdRecuentoDetalle "
        "WHERE x.IdRecuento = ? AND ABS(d.CantidadAsignada - r.CantidadNueva) < 0.0001", (id_recuento,))]


def por_recuento(id_recuento: int) -> dict[int, dict]:
    """Reasignaciones grabadas de un recuento, por renglón del recuento, agrupadas por cultivo."""
    filas = fetch_all(
        """
        SELECT r.IdRecuentoDetalle AS idDetalle, oi.IdOrdenTrabajo AS idOrdenTrabajo, c.Cultivo AS cultivo,
               d.IdCultivo AS idCultivo, r.CantidadAnterior AS antes, r.CantidadNueva AS despues
        FROM dbo.Ordenes_Trabajo_ReasignacionRecuento r
        JOIN dbo.Stock_Recuentos_Detalle x ON x.IdRecuentoDetalle = r.IdRecuentoDetalle
        JOIN dbo.Ordenes_Trabajo_Distrib d ON d.IdDistrib = r.IdDistrib
        JOIN dbo.Ordenes_Trabajo_Insumos oi ON oi.IdOrdenInsumo = d.IdOrdenInsumo
        LEFT JOIN dbo.Cultivos c ON c.IdCultivo = d.IdCultivo
        WHERE x.IdRecuento = ?
        """, (id_recuento,))
    salida: dict[int, dict] = {}
    for f in filas:
        g = salida.setdefault(f["idDetalle"], {"idOrdenTrabajo": f["idOrdenTrabajo"], "cultivos": {}})
        nombre = f["cultivo"] or f"Cultivo {f['idCultivo']}"
        c = g["cultivos"].setdefault(nombre, {"cultivo": nombre, "antes": 0.0, "despues": 0.0})
        c["antes"] += float(f["antes"])
        c["despues"] += float(f["despues"])
    for g in salida.values():
        g["cultivos"] = [{**c, "antes": round(c["antes"], 4), "despues": round(c["despues"], 4)}
                         for c in g["cultivos"].values()]
    return salida
