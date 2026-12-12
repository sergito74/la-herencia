"""056 T019: avisos en pantalla. Qué se propagó sobre una orden de pago, una factura o la cuenta de un proveedor,
en texto de negocio (sin ids ni códigos a la vista; los ids viajan solo para las acciones)."""

from __future__ import annotations

from src.db.connection import fetch_all, fetch_one
from src.features.integracion_pagos import eventos, textos

FILTROS = {
    "orden": "p.IdOrdenPago = ?",
    "contacto": ("(p.IdOrdenPago IN (SELECT IdOrdenPago FROM dbo.OrdenesPago WHERE IdContacto = ?) "
                 "OR EXISTS (SELECT 1 FROM dbo.IntegracionPropagacionesEfectos e WHERE e.IdPropagacion = p.IdPropagacion "
                 "AND e.IdContacto = ?))"),
    "compra": ("(p.IdOrdenPago IN (SELECT IdOrdenPago FROM dbo.OrdenesPago_Detalle WHERE IdCompra = ?) "
               "OR EXISTS (SELECT 1 FROM dbo.IntegracionPropagacionesEfectos e LEFT JOIN dbo.AplicacionesPago a "
               "ON e.Tabla = 'AplicacionesPago' AND a.IdAplicacion = e.IdRegistro WHERE e.IdPropagacion = p.IdPropagacion "
               "AND (a.IdDocumentoAplicado = ? OR (e.Tabla = 'propuesta:AplicacionesPago' AND e.IdRegistro = ?))))"),
}


def _proveedor(id_contacto):
    r = fetch_one("SELECT [Razon Social] AS n FROM dbo.Contactos WHERE IdContacto=?", (id_contacto,)) if id_contacto else None
    return r["n"] if r else None


def _documento(id_compra):
    r = fetch_one("SELECT RTRIM([Nro Documento]) AS n FROM dbo.Compras WHERE IdDeuda=?", (id_compra,)) if id_compra else None
    return r["n"] if r else None


def _efecto(e: dict, proveedor_orden: str | None) -> dict:
    documento = None
    if e["tabla"] == "AplicacionesPago":
        a = fetch_one("SELECT IdDocumentoAplicado AS d FROM dbo.AplicacionesPago WHERE IdAplicacion=?", (e["idRegistro"],))
        documento = _documento(a["d"]) if a else None
    elif e["tabla"] == "propuesta:AplicacionesPago":
        documento = _documento(e["idRegistro"])
    proveedor = _proveedor(e["idContacto"]) or proveedor_orden
    nuevo = None
    if e["tabla"] == "OrdenesPago" and e["valorAnterior"]:
        import json
        nuevo = json.loads(e["valorAnterior"]).get("EstadoNuevo")
    return {"efectoTexto": textos.efecto_texto(e["tabla"], e["accion"], proveedor=proveedor, documento=documento,
                                               monto=e["importe"], moneda=e["moneda"] or "Pesos", estado_nuevo=nuevo),
            "proveedor": proveedor, "documento": documento, "importe": e["importe"] or 0, "moneda": e["moneda"] or "Pesos"}


_SELECT = ("SELECT p.IdPropagacion AS id, p.Evento AS evento, p.MedioOrigen AS medio, p.IdMovimientoOrigen AS mov, "
           "p.IdOrdenPago AS orden, p.Estado AS estado, p.Motivo AS motivo, p.Revisado AS revisado, p.Fecha AS fecha "
           "FROM dbo.IntegracionPropagaciones p ")
# Orden de la lista de revisión: lo que pide una decisión primero, después lo aplicado sin revisar.
_ORDEN = {"Pendiente": 0, "Propuesta": 1, "Aplicada": 2, "Revertida": 3}


def listar(tipo: str, id_: int) -> list[dict]:
    if tipo not in FILTROS:
        raise ValueError("Tipo de documento no soportado")
    params = (id_,) * FILTROS[tipo].count("?")
    props = fetch_all(_SELECT + f"WHERE {FILTROS[tipo]} ORDER BY p.Fecha DESC, p.IdPropagacion DESC", params)
    return _armar(props)


def listar_revision(*, desde=None, hasta=None, estado: str | None = None, sin_revisar: bool = False) -> dict:
    """Lista de revisión (US4). `porEstado` cuenta sobre el período, sin el filtro de estado, para las pestañas."""
    cond, params = ["1=1"], []
    if desde:
        cond.append("CAST(p.Fecha AS date) >= ?"); params.append(desde)
    if hasta:
        cond.append("CAST(p.Fecha AS date) <= ?"); params.append(hasta)
    if sin_revisar:
        cond.append("p.Revisado = 0")
    base = " AND ".join(cond)
    conteo = fetch_all(f"SELECT p.Estado AS estado, COUNT(*) AS n FROM dbo.IntegracionPropagaciones p WHERE {base} "
                       "GROUP BY p.Estado", tuple(params))
    if estado:
        base += " AND p.Estado = ?"; params.append(estado)
    props = fetch_all(_SELECT + f"WHERE {base} ORDER BY p.Fecha DESC, p.IdPropagacion DESC", tuple(params))
    props.sort(key=lambda p: (_ORDEN.get(p["estado"], 9), bool(p["revisado"])))
    items = _armar(props)
    return {"items": items, "total": len(items), "porEstado": {c["estado"]: c["n"] for c in conteo}}


def _origen(medio, mov) -> dict | None:
    if not (medio and mov):
        return None
    from src.features.aplicaciones_pago.sugerencia import _contacto_fecha_importe

    _, fecha, importe = _contacto_fecha_importe(medio, mov)
    dia = eventos._dia(fecha)
    return {"banco": textos.BANCOS.get(medio, ""), "fecha": dia.isoformat() if dia else None,
            "importe": float(importe) if importe is not None else None}


def _armar(props: list[dict]) -> list[dict]:
    out = []
    for p in props:
        orden = fetch_one("SELECT IdContacto AS c FROM dbo.OrdenesPago WHERE IdOrdenPago=?", (p["orden"],)) if p["orden"] else None
        prov = _proveedor(orden["c"]) if orden else None
        efectos = fetch_all("SELECT Tabla AS tabla, Accion AS accion, IdRegistro AS idRegistro, ValorAnterior AS valorAnterior, "
                            "IdContacto AS idContacto, Importe AS importe, Moneda AS moneda FROM dbo.IntegracionPropagacionesEfectos "
                            "WHERE IdPropagacion=? ORDER BY IdEfecto", (p["id"],))
        origen = _origen(p["medio"], p["mov"])
        fecha_mov = eventos._dia(origen["fecha"]) if origen else None
        out.append({"idPropagacion": p["id"], "fecha": str(p["fecha"])[:10], "origen": origen,
                    "eventoTexto": textos.evento_texto(p["evento"], p["medio"], fecha_mov),
                    "estado": p["estado"], "motivo": p["motivo"], "revisado": bool(p["revisado"]),
                    "efectos": [_efecto(e, prov) for e in efectos]})
    return out


def marcar_revisado(id_prop: int, usuario: str) -> None:
    from src.db.connection import execute_write

    if not fetch_one("SELECT 1 AS x FROM dbo.IntegracionPropagaciones WHERE IdPropagacion=?", (id_prop,)):
        raise LookupError("No existe")
    execute_write("UPDATE dbo.IntegracionPropagaciones SET Revisado=1 WHERE IdPropagacion=?", (id_prop,))


def _propagacion(id_prop: int) -> dict:
    p = fetch_one("SELECT IdPropagacion AS id, Evento AS evento, MedioOrigen AS medio, IdMovimientoOrigen AS mov, "
                  "IdOrdenPago AS orden, Estado AS estado FROM dbo.IntegracionPropagaciones WHERE IdPropagacion=?", (id_prop,))
    if not p:
        raise LookupError("No existe")
    return p


def reintentar(id_prop: int, usuario: str) -> dict:
    """Pendiente: vuelve a evaluar las reglas después de corregir el dato (la nueva evaluación la reemplaza)."""
    p = _propagacion(id_prop)
    if p["estado"] != "Pendiente":
        raise ValueError("Solo se reintenta lo que quedó pendiente")
    r = eventos.propagar_conciliacion(p["medio"], p["mov"], usuario)
    return {"estado": (r or {}).get("estado", "SinEfecto"), "motivo": (r or {}).get("motivo")}


def confirmar(id_prop: int, usuario: str) -> dict:
    """Propuesta: aplica las imputaciones propuestas tal como están, en una transacción (un doble clic no duplica)."""
    from decimal import Decimal

    from src.db.connection import execute_write, integracion_pagos_transaction
    from src.features.integracion_pagos import propagacion

    with integracion_pagos_transaction():
        p = _propagacion(id_prop)
        if p["estado"] != "Propuesta":
            raise ValueError("Solo se confirman propuestas")
        if not fetch_one("SELECT 1 AS x FROM dbo.ConciliacionesTesoreria WHERE Medio=? AND IdMovimiento=?", (p["medio"], p["mov"])):
            raise ValueError("El movimiento ya no está conciliado")
        efectos = fetch_all("SELECT IdRegistro AS c, Importe AS i, IdContacto AS contacto FROM dbo.IntegracionPropagacionesEfectos "
                            "WHERE IdPropagacion=? AND Tabla='propuesta:AplicacionesPago'", (id_prop,))
        decision = propagacion.Decision("aplicar", None, [(e["c"], Decimal(str(e["i"]))) for e in efectos], p["orden"], None)
        origen = propagacion.Origen(p["evento"], p["medio"], p["mov"], None, efectos[0]["contacto"] if efectos else None)
        execute_write("UPDATE dbo.IntegracionPropagaciones SET Estado='Aplicada', Revisado=1 WHERE IdPropagacion=? "
                      "AND Estado='Propuesta'", (id_prop,))
        execute_write("DELETE FROM dbo.IntegracionPropagacionesEfectos WHERE IdPropagacion=? AND Tabla='propuesta:AplicacionesPago'",
                      (id_prop,))
        propagacion._aplicar(id_prop, origen, decision, usuario)
    return {"estado": "Aplicada"}


def para_decidir(medio: str) -> list[dict]:
    """Casos que esperan una decisión del usuario, para mostrarlos en el renglón del extracto que los generó."""
    props = fetch_all(_SELECT + "WHERE p.MedioOrigen=? AND p.Estado IN ('Pendiente','Propuesta') ORDER BY p.IdPropagacion",
                      (medio,))
    return [{**i, "idMovimiento": p["mov"]} for p, i in zip(props, _armar(props), strict=True)]
