"""Fecha de siembra y cultivo antecesor por lote (054, research R11/R12)."""

from __future__ import annotations

from datetime import date

from src.db.connection import fetch_all
from src.features.estimador_costos.datos import dia


def _anio_inicio(campania: str) -> int:
    return int(str(campania)[:4])


def fecha_tipica(campania: str, mm_dd: str) -> date:
    """La siembra típica cae en el año de inicio si es de julio en adelante; si no, en el siguiente."""
    anio = _anio_inicio(campania)
    mes, d = (int(x) for x in mm_dd.split("-"))
    return date(anio if mes >= 7 else anio + 1, mes, d)


def fecha_siembra(ordenes: list[dict], lineas_siembra: list[dict], campania: str, mm_dd: str,
                  corte: date | None = None) -> dict:
    """1) orden de Siembra ejecutada; 2) orden de Siembra planificada cuya siembra ya está facturada
    (cumplida parcial: la orden sigue abierta por otros cultivos) → fecha de pedido, nunca posterior a la
    factura; 3) solo factura; 4) fecha típica de la plantilla."""
    siembras = [o for o in ordenes if o["labor"] == 3]
    ejec = [o for o in siembras if o["ejecucion"]]
    if ejec:
        return {"fecha": min(o["ejecucion"] for o in ejec), "fuente": "orden", "real": True}
    fact = sorted(l["fecha"] for l in lineas_siembra if l.get("fecha"))
    if fact:
        pedidos = [o["pedido"] for o in siembras if o["pedido"] and o["pedido"] <= fact[0]]
        if pedidos:
            return {"fecha": min(pedidos), "fuente": "orden parcial + factura", "real": True}
        return {"fecha": fact[0], "fuente": "factura", "real": True}
    planificadas = [o["pedido"] for o in siembras if o["pedido"]]
    if planificadas:
        # Orden de siembra pedida y todavía sin sembrar: se siembra desde el pedido (o desde hoy si ya pasó).
        ancla = max(min(planificadas), min(corte or date.today(), date.today()))
        return {"fecha": ancla, "fuente": "orden planificada", "real": False}
    return {"fecha": fecha_tipica(campania, mm_dd), "fuente": "típica de la plantilla", "real": False}


def antecesor_por_lote(id_cultivo: int, id_campania: int) -> dict[int, dict]:
    """Por lote del cultivo: cultivo de la campaña anterior (PlanAgricola) y superficie del lote."""
    lotes = fetch_all(
        "SELECT DISTINCT P.IdLote AS lote, L.Superficie AS sup FROM dbo.PlanAgricola P JOIN dbo.Lotes L ON L.IdLote = P.IdLote "
        "WHERE P.IdCultivo = ? AND P.IdCampaña = ?", (id_cultivo, id_campania))
    if not lotes:
        return {}
    camp = fetch_all("SELECT IdCampaña AS id, Campaña AS nombre FROM dbo.Campañas WHERE Campaña LIKE '%/%'")
    nombre = {c["id"]: c["nombre"] for c in camp}
    actual = nombre.get(id_campania)
    if not actual:
        return {}
    previa = f"{int(actual[:4]) - 1}/{actual[:4]}"
    id_prev = next((k for k, v in nombre.items() if v == previa), None)
    out = {}
    for l in lotes:
        ant = fetch_all("SELECT IdCultivo AS c FROM dbo.PlanAgricola WHERE IdLote = ? AND IdCampaña = ?",
                        (l["lote"], id_prev)) if id_prev else []
        out[l["lote"]] = {"superficie": float(l["sup"] or 0), "antecesores": {a["c"] for a in ant}}
    return out
