"""Contratos de venta de granos leídos de los portales de los acopiadores (059, solo lectura; autorización de Sergio
31/12/2026). Resultados del cultivo valúa lo entregado y todavía no liquidado al precio fijado de estos contratos."""
from __future__ import annotations

import json
import unicodedata
from datetime import date

from src.db.connection import execute_write, fetch_all, fetch_one

DESDE = date(2025, 1, 1)


def desde_corrida(conector, sesion) -> str:
    contratos = conector.leer_contratos(sesion, DESDE)
    n = guardar(conector.codigo, contratos)
    return f"Contratos leídos: {n}" if n else ""


def guardar(acopiador: str, contratos: list[dict]) -> int:
    for c in contratos:
        valores = (c.get("fecha"), c.get("campania"), c["grano"], c.get("tipo"), c.get("kgTotal"), c.get("kgPendiente"),
                   c.get("kgLiquidado"), c.get("kgFijado"), c.get("kgAFijar"), c.get("precioTn"), c.get("moneda"),
                   c.get("lugar"), c.get("desde"), c.get("hasta"), c.get("estado"),
                   json.dumps(c.get("datos"), ensure_ascii=False, default=str))
        existe = fetch_one("SELECT IdContratoPortal AS id FROM dbo.ContratosPortal WHERE Acopiador = ? AND NroContrato = ?",
                           (acopiador, c["nro"]))
        if existe:
            execute_write(
                "UPDATE dbo.ContratosPortal SET FechaContrato = ?, Campania = ?, Grano = ?, Tipo = ?, KgTotal = ?, KgPendiente = ?, "
                "KgLiquidado = ?, KgFijado = ?, KgAFijar = ?, PrecioTn = ?, Moneda = ?, LugarEntrega = ?, EntregaDesde = ?, "
                "EntregaHasta = ?, Estado = ?, DatosPortal = ?, FechaLectura = SYSDATETIME() WHERE IdContratoPortal = ?",
                (*valores, existe["id"]))
        else:
            execute_write(
                "INSERT INTO dbo.ContratosPortal (FechaContrato, Campania, Grano, Tipo, KgTotal, KgPendiente, KgLiquidado, KgFijado, "
                "KgAFijar, PrecioTn, Moneda, LugarEntrega, EntregaDesde, EntregaHasta, Estado, DatosPortal, Acopiador, NroContrato) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (*valores, acopiador, c["nro"]))
    return len(contratos)


def _llano(t: str) -> str:
    return "".join(ch for ch in unicodedata.normalize("NFD", t or "") if unicodedata.category(ch) != "Mn").lower()


def precio_fijado_pendiente(cultivo: str, campania: str) -> list[dict]:
    """Contratos del cultivo y campaña con precio fijado y kilos todavía sin liquidar (el grano del contrato empieza
    como el cultivo: TRIGO PAN → Trigo, SOJA POROTO → Soja primera)."""
    primera = _llano(cultivo).split(" ")[0]
    filas = fetch_all(
        "SELECT Acopiador AS acopiador, NroContrato AS nro, Grano AS grano, PrecioTn AS precioTn, Moneda AS moneda, "
        "KgPendiente AS kgPendiente, KgFijado AS kgFijado, KgLiquidado AS kgLiquidado, LugarEntrega AS lugar, "
        "EntregaHasta AS hasta FROM dbo.ContratosPortal WHERE Campania = ? AND PrecioTn > 0 AND KgPendiente > 0 "
        "ORDER BY EntregaHasta, NroContrato", (campania,))
    salida = []
    for f in filas:
        if _llano(f["grano"]).split(" ")[0] != primera:
            continue
        kg = min(float(f["kgPendiente"] or 0), float(f["kgFijado"] or 0) - float(f["kgLiquidado"] or 0))
        if kg > 0:
            salida.append({**f, "precioTn": float(f["precioTn"]), "kg": kg})
    return salida
