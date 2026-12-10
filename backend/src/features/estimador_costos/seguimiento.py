"""Seguimiento agrícola (Fideicomiso La Esperanza): 12 cuotas por ciclo sep–ago (054, research R6).

La factura mensual ya viene repartida entre cultivos (incluido el 50/50 trigo/soja segunda del doble
cultivo): las cuotas futuras se valúan a la última cuota imputada a este cultivo."""

from __future__ import annotations

from datetime import date

CUOTAS = 12
RUBRO = "Seguimiento cultivos"


def ciclo(campania: str) -> tuple[date, date]:
    anio = int(str(campania)[:4])
    if "/" not in str(campania):
        anio -= 1
    return date(anio, 9, 1), date(anio + 1, 8, 31)


def resumen(lineas: list[dict], campania: str) -> dict:
    desde, hasta = ciclo(campania)
    por: dict = {}
    for l in lineas:
        if l.get("rubroNombre") != RUBRO or not l.get("idCompra"):
            continue
        f = l.get("fecha")
        if f and not (desde <= f <= hasta):
            continue
        x = por.setdefault(l["idCompra"], {"usd": 0.0, "fecha": f, "texto": l.get("comprobante")})
        x["usd"] += float(l.get("montoDolares") or 0)
    cuotas = sorted(por.values(), key=lambda x: (x["fecha"] or date.min))
    n = len(cuotas)
    ultima = cuotas[-1]["usd"] if cuotas else 0.0
    pendientes = max(0, CUOTAS - n)
    return {"facturadas": n, "total": CUOTAS, "pendientes": pendientes, "hechoUsd": sum(c["usd"] for c in cuotas),
            "ultimaCuotaUsd": ultima, "ultimaCuota": cuotas[-1]["texto"] if cuotas else None,
            "pendientesUsd": pendientes * ultima, "ciclo": (desde, hasta)}
