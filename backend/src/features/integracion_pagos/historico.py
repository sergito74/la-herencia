"""056 T037–T039: reproceso histórico. Solo agrega vínculos faltantes: imputa a facturas los débitos ya conciliados con
un proveedor que nunca se imputaron, con las mismas reglas que la operación diaria, en orden cronológico.

No toca imputaciones vigentes ni reactiva anuladas. Excluye (por las reglas): cuentas cerradas a la fecha del débito,
proveedores cuyo resumen o portal manda, cuentas en dólares y socios/consignatarios. Solo aplica las decisiones
"aplicar"; propuestas y pendientes no se tocan. Una transacción por cuenta: si el saldo de la cuenta cambia, se
revierte esa cuenta y queda "a verificar". Backup verificado antes de cada tanda.
"""
from __future__ import annotations

import time
from collections import Counter, defaultdict
from decimal import Decimal

from src.db.connection import fetch_all, fetch_one, integracion_pagos_transaction
from src.features.integracion_pagos import eventos, propagacion, reglas

MEDIOS = {
    "galicia": "SELECT IdMovimiento AS id FROM dbo.[Movimientos Galicia] WHERE [Débitos] > 0 AND FORMAT(Fecha,'yyyy-MM')=?",
    "bna": "SELECT IdMovimientoBNA AS id FROM dbo.[Movimientos BNA] WHERE Importe < 0 AND FORMAT([Fecha / Hora Mov#],'yyyy-MM')=?",
    "mercado-libre": "SELECT IdMovimiento AS id FROM dbo.[Movimientos Mercado Libre] WHERE Importe < 0 AND FORMAT(Fecha,'yyyy-MM')=?",
}


FECHAS = {
    "galicia": "SELECT Fecha FROM dbo.[Movimientos Galicia] WHERE IdMovimiento=?",
    "bna": "SELECT [Fecha / Hora Mov#] AS Fecha FROM dbo.[Movimientos BNA] WHERE IdMovimientoBNA=?",
    "mercado-libre": "SELECT Fecha FROM dbo.[Movimientos Mercado Libre] WHERE IdMovimiento=?",
}


def planificar(desde: str, hasta: str | None = None) -> dict:
    """Simula los débitos de los meses pedidos en orden cronológico (todos los bancos juntos). Lo que una imputación
    simulada consume de una factura ya no está disponible para los débitos siguientes, como pasaría de verdad."""
    import dataclasses

    hasta = hasta or desde
    meses = sorted({m for m in [desde, hasta]})
    renglones = []
    for medio, sql in MEDIOS.items():
        for mes in _meses(desde, hasta):
            for r in fetch_all(sql, (mes,)):
                f = fetch_all(FECHAS[medio], (r["id"],))[0]["Fecha"]
                renglones.append((str(f)[:19], medio, r["id"]))
    renglones.sort()
    consumido: dict[int, float] = defaultdict(float)
    original = eventos.facturas_pendientes

    def pendientes(id_contacto):
        out = []
        for f in original(id_contacto):
            resto = float(f.saldo) - consumido[f.id_compra]
            if resto > 0.004:
                out.append(dataclasses.replace(f, saldo=type(f.saldo)(str(round(resto, 2)))))
        return out

    eventos.facturas_pendientes = pendientes
    res = {"desde": desde, "hasta": hasta, "medios": {}, "casos": []}
    tiempos, cuentas, debitos = defaultdict(float), defaultdict(Counter), Counter()
    try:
        for fecha, medio, i in renglones:
            t0 = time.perf_counter()
            try:
                r = eventos.al_conciliar_renglon(medio, i, "simulacion", simular=True)
                estado = r["estado"]
                if estado == "Aplicada":
                    estado = "Aplicada (imputa facturas)" if r.get("imputaciones") else "Aplicada (solo vincula orden)"
                for c, x in r.get("imputaciones") or []:
                    consumido[c] += float(x)
            except Exception as e:  # noqa: BLE001
                estado, r = "Error", {"motivo": str(e)[:200]}
            tiempos[medio] += time.perf_counter() - t0
            debitos[medio] += 1
            cuentas[medio][estado] += 1
            if estado == "SinEfecto":
                cuentas[medio][f"  sin efecto: {r.get('motivo')}"] += 1
            else:
                res["casos"].append({"fecha": fecha[:10], "medio": medio, "id": i, "estado": estado,
                                     "motivo": r.get("motivo"), "orden": r.get("idOrdenPago"), "idMedio": r.get("idMedio"), "otrosMedios": r.get("otrosMedios") or [],
                                     "imputaciones": [[c, float(x)] for c, x in (r.get("imputaciones") or [])]})
    finally:
        eventos.facturas_pendientes = original
    for medio in MEDIOS:
        res["medios"][medio] = {"debitos": debitos[medio], "segundos": round(tiempos[medio], 2),
                                "resultado": dict(cuentas[medio])}
    return res


def _meses(desde: str, hasta: str) -> list[str]:
    a, m = map(int, desde.split("-"))
    out = []
    while f"{a:04d}-{m:02d}" <= hasta:
        out.append(f"{a:04d}-{m:02d}")
        a, m = (a + 1, 1) if m == 12 else (a, m + 1)
    return out




class SaldoCambio(Exception):
    pass


def _saldo(id_contacto: int) -> Decimal:
    r = fetch_one("SELECT SUM(Deuda) - SUM(Credito) AS s FROM dbo.vw_MovimientosCuenta_Base WHERE IdContacto=?",
                  (id_contacto,))
    return Decimal(str(round(r["s"] or 0, 2)))


def _contacto(medio: str, id_mov: int) -> int | None:
    return eventos.contexto_renglon(medio, id_mov)[1]


def aplicar(plan: dict, usuario: str, *, contactos: set[int] | None = None, etiqueta: str = "tanda") -> dict:
    """Aplica las decisiones "aplicar" del plan, agrupadas por cuenta, en orden cronológico dentro de cada cuenta."""
    from src.features.vinculos.backup import backup_verificado

    por_cuenta: dict[int, list[dict]] = defaultdict(list)
    for c in plan["casos"]:
        if not c["estado"].startswith("Aplicada") or not (c["imputaciones"] or c.get("idMedio")):
            continue
        idc = _contacto(c["medio"], c["id"])
        if idc and (contactos is None or idc in contactos):
            por_cuenta[idc].append(c)
    if not por_cuenta:
        return {"cuentas": 0}
    respaldo = backup_verificado(f"antes_056_historico_{etiqueta}")
    hechas, a_verificar = [], []
    for idc, casos in por_cuenta.items():
        try:
            with integracion_pagos_transaction():
                antes = _saldo(idc)
                for c in casos:
                    origen = propagacion.Origen("historico", c["medio"], c["id"], None, idc)
                    decision = reglas.Decision("aplicar", None, [(cid, Decimal(str(x))) for cid, x in c["imputaciones"]],
                                               c.get("orden"), c.get("idMedio"),
                                               [tuple(x) for x in c.get("otrosMedios") or []])
                    propagacion.registrar(origen, decision, usuario)
                despues = _saldo(idc)
                if antes != despues:
                    raise SaldoCambio(f"{antes} -> {despues}")
            hechas.append({"idContacto": idc, "debitos": len(casos),
                                          "importe": float(sum(x for c in casos for _, x in c["imputaciones"]))})
        except Exception as e:  # noqa: BLE001 — la cuenta se revierte entera y queda a verificar
            a_verificar.append({"idContacto": idc, "motivo": str(e)[:200]})
    return {"respaldo": respaldo, "hechas": hechas, "aVerificar": a_verificar}
