"""Cheques entregados (eCheqs emitidos, endosos y cheques en papel) — 056 US3, paso 1 de Valores propios.

Una sola rutina lee la carpeta Cuentas a pagar: actualiza los comprobantes de pagos en camino (transferencias y eCheqs,
`comprobantes_emitidos`) y la tabla de cheques entregados (`dbo.ChequesEntregados`, la misma que cargaba el script
035). Corre después de cada carga de extracto y una vez por día. Solo relee si cambió algo en la carpeta o si hay
débitos nuevos en Galicia para cruzar.
"""
from __future__ import annotations

import logging
import re
import threading
from datetime import date, datetime
from pathlib import Path

from src.db.connection import execute_write_transaction, fetch_all, fetch_one
from src.features.auditoria_cuentas import echeqs

RAIZ = Path.home() / "Documents" / "La Herencia" / "Administracion y gestion" / "Cuentas a pagar" / "Cheques electronicos"
PLANILLA = RAIZ / "Pagos Cheques Diferidos.xlsx"
_log = logging.getLogger(__name__)
_lock = threading.Lock()
_firma_previa: tuple | None = None


def _movimientos_galicia() -> list[dict]:
    return [{"id": f["id"], "fecha": f["fecha"].date() if isinstance(f["fecha"], datetime) else f["fecha"],
             "descripcion": f["d"], "debito": f["deb"]}
            for f in fetch_all("SELECT IdMovimiento AS id, Fecha AS fecha, [Descripción] AS d, [Débitos] AS deb "
                               "FROM dbo.[Movimientos Galicia] WHERE [Débitos] IS NOT NULL AND [Débitos] > 0")]


def armar(raiz: Path = RAIZ, planilla: Path = PLANILLA) -> tuple[list[dict], list[str], dict[int, dict]]:
    pdfs, ilegibles = echeqs.leer_carpeta(raiz)
    cheques = echeqs.fusionar(pdfs, echeqs.leer_planilla(planilla) if planilla.exists() else [])
    return cheques, ilegibles, echeqs.cruzar_con_galicia(cheques, _movimientos_galicia())


def filas_para_grabar(cheques: list[dict], cruces: dict[int, dict]) -> list[tuple]:
    filas = []
    for i, c in enumerate(cheques):
        m = cruces.get(i)
        filas.append((
            c["tipo"], (c.get("numero") or "")[:20] or None, c["importe"], c.get("fechaEntrega"),
            1 if c.get("fechaEstimada") else 0, c.get("fechaPago"), (c.get("beneficiario") or "")[:150] or None,
            (c.get("cuitBeneficiario") or "")[:20] or None, (c.get("descripcion") or "")[:250] or None,
            (c.get("documento") or "")[:100] or None, c.get("importeUsd"), c.get("tcEmision"),
            (c.get("estado") or "")[:40] or None, c["fuente"], (c.get("archivo") or "")[:300] or None,
            "galicia" if m else None, m["id"] if m else None))
    return filas


def grabar(filas: list[tuple]) -> None:
    """Reemplaza la tabla en una transacción: es un reflejo de la carpeta, nada se escribe a mano en ella."""
    execute_write_transaction(
        [("DELETE FROM dbo.ChequesEntregados", ())] + [(
            "INSERT INTO dbo.ChequesEntregados (Tipo, Numero, Importe, FechaEntrega, FechaEntregaEstimada, FechaPago, "
            "Beneficiario, CuitBeneficiario, Descripcion, Documento, ImporteUsd, TcEmision, Estado, Fuente, Archivo, "
            "MedioMovimiento, IdMovimiento) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", f) for f in filas])


def _firma(raiz: Path) -> tuple:
    archivos = [p.stat() for p in raiz.rglob("*") if p.is_file()]
    ult = fetch_one("SELECT MAX(IdMovimiento) AS m FROM dbo.[Movimientos Galicia]")
    return (len(archivos), max((s.st_mtime for s in archivos), default=0), ult["m"] if ult else None)


def actualizar(forzar: bool = False) -> dict | None:
    """Lee la carpeta y deja al día cheques entregados y pagos en camino. None si la carpeta no está (otra PC)."""
    global _firma_previa
    if not RAIZ.exists():
        return None
    with _lock:
        firma = _firma(RAIZ)
        if not forzar and firma == _firma_previa:
            return {"sinCambios": True}
        cheques, ilegibles, cruces = armar()
        if not cheques:  # una lectura vacía no borra lo cargado
            return {"cheques": 0, "ilegibles": len(ilegibles)}
        grabar(filas_para_grabar(cheques, cruces))
        from src.features.ordenes_pago import comprobantes_emitidos

        comprobantes_emitidos.sincronizar()  # también confirma contra el extracto y paga órdenes con eCheq
        _firma_previa = firma
        return {"cheques": len(cheques), "debitados": len(cruces), "ilegibles": len(ilegibles)}


DIAS_DEBITO = 7  # mismo margen que el cruce de comprobantes con el débito
DIAS_DEMORA_REVISAR = 60
ESTADOS = {"emitido": "Entregado", "endoso": "Endosado", "papel": "Cheque en papel"}


def _cuits() -> dict[str, dict]:
    res = {}
    for r in fetch_all("SELECT IdContacto AS id, [Razon Social] AS n, [CUIT/CUIL] AS cuit FROM dbo.Contactos "
                       "WHERE [CUIT/CUIL] IS NOT NULL"):
        c = re.sub(r"\D", "", str(r["cuit"]))
        if len(c) == 11:
            res.setdefault(c, r)
    return res


def _d(v):
    if isinstance(v, str):
        return date.fromisoformat(v[:10]) if v else None
    return v.date() if isinstance(v, datetime) else v


def listar(desde: date | None = None, hasta: date | None = None, pendientes: bool = False) -> dict:
    """Cheques entregados desde 2021 para la pantalla de Valores propios, en palabras de negocio."""
    cond, params = ["1=1"], []
    if desde:
        cond.append("COALESCE(c.FechaEntrega, c.FechaPago) >= ?"); params.append(desde)
    if hasta:
        cond.append("COALESCE(c.FechaEntrega, c.FechaPago) <= ?"); params.append(hasta)
    filas = fetch_all(
        "SELECT c.Tipo AS tipo, c.Numero AS numero, c.Importe AS importe, c.FechaEntrega AS fechaEntrega, "
        "c.FechaEntregaEstimada AS estimada, c.FechaPago AS fechaPago, c.Beneficiario AS beneficiario, "
        "c.CuitBeneficiario AS cuit, c.Descripcion AS descripcion, c.Documento AS documento, c.ImporteUsd AS importeUsd, "
        "c.Estado AS estadoBanco, c.IdMovimiento AS mov, g.Fecha AS fechaDebito FROM dbo.ChequesEntregados c "
        "LEFT JOIN dbo.[Movimientos Galicia] g ON c.MedioMovimiento = 'galicia' AND g.IdMovimiento = c.IdMovimiento "
        f"WHERE {' AND '.join(cond)} ORDER BY COALESCE(c.FechaPago, c.FechaEntrega) DESC", tuple(params))
    cuits, hoy, items = _cuits(), date.today(), []
    for f in filas:
        contacto = cuits.get(re.sub(r"\D", "", f["cuit"] or ""))
        anulado = (f["estadoBanco"] or "").lower().startswith("anulad")
        if anulado:
            estado = "Anulado"
        elif f["mov"]:
            estado = "Debitado"
        elif f["tipo"] == "endoso":
            estado = "Endosado"
        elif f["fechaPago"] and (hoy - _d(f["fechaPago"])).days <= DIAS_DEBITO:
            estado = "A debitar"  # todavía puede no estar en el extracto cargado
        elif f["fechaPago"] and (hoy - _d(f["fechaPago"])).days <= DIAS_DEMORA_REVISAR:
            estado = "Demorado"  # ya debería estar en el extracto y no aparece: hay que mirarlo
        else:
            estado = "Sin débito identificado"  # histórico: cuentas ya revisadas, no es alarma
        if pendientes and estado not in ("A debitar", "Demorado"):
            continue
        items.append({
            "tipo": ESTADOS.get(f["tipo"], f["tipo"]), "numero": f["numero"], "importe": float(f["importe"] or 0),
            "importeUsd": float(f["importeUsd"]) if f["importeUsd"] is not None else None,
            "fechaEntrega": str(_d(f["fechaEntrega"])) if f["fechaEntrega"] else None, "fechaEstimada": bool(f["estimada"]),
            "fechaPago": str(_d(f["fechaPago"])) if f["fechaPago"] else None,
            "fechaDebito": str(_d(f["fechaDebito"])) if f["fechaDebito"] else None,
            "idContacto": contacto["id"] if contacto else None,
            "proveedor": (contacto["n"] if contacto else None) or f["beneficiario"],
            "detalle": f["documento"] or f["descripcion"], "estado": estado})
    a_debitar = [i for i in items if i["estado"] == "A debitar"]
    return {"items": items, "total": len(items), "aDebitar": sum(i["importe"] for i in a_debitar),
            "cantidadADebitar": len(a_debitar)}
