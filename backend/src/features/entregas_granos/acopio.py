"""Grano en acopio (058 US3, research.md R5): por campaña, acopiador y grano, kilos entregados (Datos Cosecha, a
liquidar) menos kilos liquidados (Ventas de granos, cantidad vendida). Lo liquidado de más se marca y no se corrige.

El grano se agrupa por `IdGrano` del cultivo (soja primera y segunda se ven por separado, como en Resultado de cultivo).
Lo entregado incluye las cargas manuales con ese comprador, no solo lo leído de los portales.
"""
from __future__ import annotations

from src.db.connection import fetch_all, fetch_one

# Acopiador → (Comprador en Datos Cosecha, IdContacto del consignatario en Ventas de granos).
ACOPIADORES = {"cargill": ("Cargill", 258), "guazzaroni": ("Guazzaroni", 604), "lartirigoyen": ("Lartirigoyen", 61)}


def _campania(id_campania: int) -> str | None:
    f = fetch_one("SELECT Campaña AS c FROM dbo.Campañas WHERE IdCampaña = ?", (id_campania,))
    return f["c"] if f else None


def _entregado(comprador: str, id_campania: int) -> dict[int, dict]:
    filas = fetch_all(
        "SELECT m.IdGrano AS idGrano, m.NombreDatosCosecha AS grano, SUM(d.[Cantidad a Liquidar]) AS kg, COUNT(*) AS n "
        "FROM dbo.[Datos Cosecha] d JOIN dbo.Map_CultivoResultado m ON m.IdDestino = d.IdDestino "
        "WHERE d.Comprador = ? AND d.[IdCampaña] = ? AND m.IdGrano IS NOT NULL GROUP BY m.IdGrano, m.NombreDatosCosecha",
        (comprador, id_campania))
    return {f["idGrano"]: f for f in filas}


def _liquidado(id_contacto: int, campania: str) -> dict[int, dict]:
    filas = fetch_all(
        "SELECT v.IdProducto AS idGrano, SUM(COALESCE(v.[Cantidad vendida], 0)) AS kg, COUNT(*) AS n "
        "FROM dbo.[Venta Granos] v WHERE v.IdConsignatario = ? AND v.Campaña = ? GROUP BY v.IdProducto",
        (id_contacto, campania))
    return {f["idGrano"]: f for f in filas}


def _nombres_grano() -> dict[int, str]:
    return {f["id"]: f["nombre"] for f in fetch_all(
        "SELECT IdGrano AS id, NombreDatosCosecha AS nombre FROM dbo.Map_CultivoResultado WHERE IdGrano IS NOT NULL")}


def saldos(id_campania: int) -> list[dict]:
    campania = _campania(id_campania)
    if campania is None:
        return []
    nombres = _nombres_grano()
    salida = []
    for acopiador, (comprador, id_contacto) in ACOPIADORES.items():
        ent, liq = _entregado(comprador, id_campania), _liquidado(id_contacto, campania)
        for id_grano in sorted(set(ent) | set(liq)):
            kg_ent = float(ent.get(id_grano, {}).get("kg") or 0)
            kg_liq = float(liq.get(id_grano, {}).get("kg") or 0)
            salida.append({
                "acopiador": acopiador, "idGrano": id_grano, "grano": nombres.get(id_grano, f"Grano {id_grano}"),
                "kgEntregados": kg_ent, "kgLiquidados": kg_liq, "saldo": kg_ent - kg_liq, "excedido": kg_liq > kg_ent,
            })
    return salida


def detalle(acopiador: str, id_grano: int, id_campania: int) -> dict:
    comprador, id_contacto = ACOPIADORES[acopiador]
    campania = _campania(id_campania)
    entregas = fetch_all(
        "SELECT d.IdDatoCosecha AS id, d.Fecha AS fecha, p.CTG AS ctg, d.[Cantidad a Liquidar] AS kg, d.Destino AS destino, "
        "CASE WHEN p.IdEntregaPortal IS NULL THEN 1 ELSE 0 END AS manual "
        "FROM dbo.[Datos Cosecha] d JOIN dbo.Map_CultivoResultado m ON m.IdDestino = d.IdDestino "
        "LEFT JOIN dbo.EntregasPortal p ON p.IdDatoCosecha = d.IdDatoCosecha "
        "WHERE d.Comprador = ? AND d.[IdCampaña] = ? AND m.IdGrano = ? ORDER BY d.Fecha, d.IdDatoCosecha",
        (comprador, id_campania, id_grano))
    liquidaciones = fetch_all(
        "SELECT v.IdVenta AS idVenta, v.Fecha AS fecha, v.[Nro Documento] AS numero, "
        "COALESCE(v.[Cantidad vendida], 0) AS kg FROM dbo.[Venta Granos] v "
        "WHERE v.IdConsignatario = ? AND v.Campaña = ? AND v.IdProducto = ? ORDER BY v.Fecha, v.IdVenta",
        (id_contacto, campania, id_grano))
    for e in entregas:
        e["manual"] = bool(e["manual"])
        e["kg"] = float(e["kg"] or 0)
    for l in liquidaciones:
        l["kg"] = float(l["kg"])
    return {"entregas": entregas, "liquidaciones": liquidaciones}
