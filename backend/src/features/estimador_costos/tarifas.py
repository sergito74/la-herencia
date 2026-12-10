"""Última tarifa facturada por contratista y labor (054, research R3)."""

from __future__ import annotations

from datetime import date

from src.db.connection import fetch_all

# Tipo de labor de la orden → rubro de la factura del contratista
RUBRO_LABOR = {1: "Fumigacion", 2: "Fumigacion", 3: "Siembra", 4: "Fertilizacion", 5: "Disqueado"}

_SQL = (
    "SELECT TOP 1 C.Fecha AS fecha, C.Moneda AS moneda, C.[Tipo de Cambio] AS tc, CT.[Razon Social] AS proveedor, "
    "C.[Nro Documento] AS nro, D.[Precio Unitario] AS precio "
    "FROM dbo.Det_Compras D JOIN dbo.Compras C ON C.IdDeuda = D.IdCompra "
    "JOIN dbo.Rubros R ON R.IdRubro = D.IdRubro LEFT JOIN dbo.Contactos CT ON CT.IdContacto = C.IdContacto "
    "WHERE R.Rubro = ? AND C.Fecha <= ? AND D.[Precio Unitario] > 0 AND ISNULL(C.[Ajusta Tipo Cambio], 0) = 0 {extra} "
    "ORDER BY C.Fecha DESC, C.IdDeuda DESC"
)


def _fila(r: dict, otra: bool) -> dict:
    f = r["fecha"]
    return {"precioHa": float(r["precio"]), "moneda": "USD" if str(r["moneda"]).lower().startswith("d") else "ARS",
            "tc": float(r["tc"] or 0), "comprobante": f"{(r['proveedor'] or '').strip()} {r['nro']}".strip(),
            "fecha": f.date() if hasattr(f, "date") else f, "otraTarifa": otra}


def tarifa(rubro: str, hasta: date, id_contratista: int | None = None) -> dict | None:
    """Tarifa del contratista para el rubro; si no tiene, la última de cualquiera (otraTarifa=True)."""
    if id_contratista:
        r = fetch_all(_SQL.format(extra="AND C.IdContacto = ?"), (rubro, hasta, id_contratista))
        if r:
            return _fila(r[0], False)
    r = fetch_all(_SQL.format(extra=""), (rubro, hasta))
    return _fila(r[0], bool(id_contratista)) if r else None


def a_dolares(t: dict, cot: float | None) -> float | None:
    """Precio por ha de la tarifa en US$: pesos al BNA vigente; dólares tal cual."""
    if t["moneda"] == "USD":
        return t["precioHa"]
    return t["precioHa"] / cot if cot else None
