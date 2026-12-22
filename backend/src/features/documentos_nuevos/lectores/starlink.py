"""Lector de facturas de Starlink Argentina S.R.L. (contacto 567), que llegan por mail (22/12/2026).

Como se cargan a mano desde 11/2026: factura B (a nombre de Sergio, gasto de Giamigli), un renglón con el servicio
impreso (ej. "Residential - Max") por el total, sin IVA discriminado, rubro y destino del último renglón cargado.
Solo facturas con un único servicio; cualquier otra cosa queda para cargar a mano.
"""

from __future__ import annotations

import io
import re
from datetime import date
from decimal import Decimal

from src.db.connection import fetch_one
from src.features.boveda.conectores import DatosCompra, DocumentoPortal
from src.features.boveda.conectores.chrome_comun import _cabecera

ID_CONTACTO = 567
RUBRO_DEFECTO = 2047893486
_NUMERO = re.compile(r"Punto de Venta:\s*(\d+)\s+Comp Nro:\s*(\d+)")
_FECHA = re.compile(r"FECHA EMISI.N:\s*(\d{2})/(\d{2})/(\d{4})")
_RENGLON = re.compile(r"^DESCRIPCI.N CANTIDAD PRECIO TOTAL\n(.+?) (\d+) ([\d.]+) ([\d.]+)$", re.M)
_TOTAL = re.compile(r"^IMPORTE TOTAL ([\d.]+,\d{2})$", re.M)


def _texto(pdf: bytes) -> str:
    import pdfplumber

    with pdfplumber.open(io.BytesIO(pdf)) as d:
        return "\n".join(p.extract_text() or "" for p in d.pages)


def _imputacion() -> tuple[int, int, int, str]:
    fila = fetch_one(
        "SELECT TOP 1 dc.IdRubro AS r, dc.IdCentroCostos AS c, dc.IdDestino AS d, dc.Campaña AS k "
        "FROM dbo.Det_Compras dc JOIN dbo.Compras c ON c.IdDeuda = dc.IdCompra "
        "WHERE c.IdContacto = ? AND dc.IdRubro IS NOT NULL ORDER BY c.Fecha DESC, dc.IdDetalleCompra DESC",
        (ID_CONTACTO,))
    if fila:
        return fila["r"], fila["c"] or 3, fila["d"] or 1, fila["k"] or "No Aplica"
    return RUBRO_DEFECTO, 3, 1, "No Aplica"


class LectorStarlink:
    codigo = "starlink"
    nombre = "Starlink"
    tiene_estado_cuenta = False
    tiene_carga_compras = True
    mapeo_proveedores: dict = {}

    def leer_comprobante(self, documento: DocumentoPortal, pdf: bytes) -> DatosCompra | None:
        t = _texto(pdf)
        if not re.search(r"^B\nFACTURA$", t, re.M) or "Starlink Argentina" not in t:
            return None
        n, f, r, total = _NUMERO.search(t), _FECHA.search(t), _RENGLON.search(t), _TOTAL.search(t)
        if not (n and f and r and total):
            return None
        numero = f"{int(n.group(1)):05d}-{int(n.group(2)):08d}"
        fecha = date(int(f.group(3)), int(f.group(2)), int(f.group(1)))
        importe = Decimal(total.group(1).replace(".", "").replace(",", "."))
        rubro, centro, destino, campania = _imputacion()
        linea = {"productoServicio": r.group(1).strip()[:50], "cantidad": 1.0, "precioUnitario": float(importe),
                 "iva": 0.0, "unidad": "unidad", "idCentroCosto": centro, "idDestino": destino, "idRubro": rubro,
                 "campaña": campania, "ajusteFinanciero": False}
        cabecera = _cabecera(ID_CONTACTO, fecha, numero)
        cabecera["tipo"] = "B"
        return DatosCompra(cabecera=cabecera, lineas=[linea], numero=numero, total_impreso=importe)
