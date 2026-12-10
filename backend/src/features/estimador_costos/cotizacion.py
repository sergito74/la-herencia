"""Cotización BNA vendedor divisa para lo no facturado (054, research R7)."""

from __future__ import annotations

from datetime import date, timedelta

from src.features.flujo_caja import cotizacion as _cot


def bna(fecha: date) -> dict | None:
    """BNA del día o la última anterior disponible (hasta 30 días), con su fecha."""
    serie = _cot.cargar_serie(fecha - timedelta(days=30), fecha)
    if not serie:
        return None
    previas = [d for d in serie if d <= fecha]
    if not previas:
        return None
    d = max(previas)
    return {"valor": serie[d], "fecha": d}
