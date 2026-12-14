"""Lector de resúmenes de la tarjeta Corporativa Nación (BNA), cuenta 0004363327 de Giamigli.

Mismo criterio que `visa_galicia`: solo se acepta si los consumos suman el "TOTAL CONSUMOS DEL MES" y consumos +
cargos dan el saldo del resumen (SALDO ACTUAL − SALDO PENDIENTE) al centavo. El código del resumen es el "Numero de
Liquidacion" sin ceros a la izquierda, como en los resúmenes cargados a mano. Validado contra los 28 resúmenes
2023-2026 ya cargados.

Las cuotas quedan en el detalle ("COTO DIGITAL SUCURSAL 2/3"), como en las cargas a mano. El contacto sale de la
tabla de comercios ya confirmados; Mercado Libre y Mercado Pago YPF tuvieron varios contactos, quedan sin contacto.
Resúmenes con saldo en dólares no se leen (nunca hubo): quedan para cargar a mano.
"""

from __future__ import annotations

import re
import sys
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

ID_TARJETA = 2  # Corporativa Nacion
CONTACTOS = [
    ("APPYPF 00695", 504), ("APPYPF 02908", 30), ("CARREFOUR", 273), ("COTO", 465), ("CATYCAN", 507),
    ("CONTROLREMOTO", 591), ("COOPELECBOLIV", 23), ("FRAVEGA", 561),
]
# fecha, comercio, cupón (4), cuota opcional, comprobante (12) opcional, importe con "-" final si es crédito
LINEA = re.compile(r"^(\d\d/\d\d/\d{4}) (.+?) \d{4}(?: (\d{1,2}/\d{1,2}))?(?: \d{12})? ([\d.]+,\d\d)(-?)$")
IMPORTE = r"(-?[\d.]+,\d\d)"
CENTAVO = Decimal("0.01")


def _num(s: str) -> Decimal:
    return Decimal(s.replace(".", "").replace(",", "."))


def es_bna_corporativa(texto: str) -> bool:
    return "Corp Naci" in texto and "Numero de Liquidacion" in texto and "GIAMIGLI" in texto.upper()


def leer(texto: str) -> dict | None:
    codigo = re.search(r"Numero de Liquidacion: (\d+)", texto)
    cierre = re.search(r"Estado de Cuenta al: (\d\d/\d\d/\d{4})", texto)
    vto = re.search(r"Vencimiento Actual: (\d\d/\d\d/\d{4})", texto)
    saldo = re.search(r"^SALDO ACTUAL ([\d.]+,\d\d) ([\d.]+,\d\d)$", texto, re.M)
    if not (codigo and cierre and vto and saldo) or _num(saldo.group(2)):
        return None

    def tomar(patron):
        m = re.search(patron, texto, re.M)
        return _num(m.group(1)) if m else Decimal(0)

    lineas, en_detalle = [], False
    for renglon in texto.splitlines():
        renglon = renglon.strip()
        if renglon.startswith("FECHA OPER."):
            en_detalle = True
            continue
        m = LINEA.match(renglon) if en_detalle else None
        if not m:
            continue
        comercio, cuota = m.group(2).strip(), m.group(3)
        importe = _num(m.group(4)) * (-1 if m.group(5) == "-" else 1)
        lineas.append({"fechaCompra": datetime.strptime(m.group(1), "%d/%m/%Y"),
                       "detalle": (f"{comercio} {cuota}" if cuota else comercio)[:255],
                       "importe": importe, "cuota": cuota})

    cargos = {
        "ImpuestoSellos": tomar(r"^IMPUESTO SELLOS ([\d.]+,\d\d)"),
        "MantCuenta": tomar(r"^COMISI\S+ ADMINIST\. DE CUENTA ([\d.]+,\d\d)"),
        "RenovAnual": tomar(r"^COMISI\S+ POR SERVICIO ANUAL ([\d.]+,\d\d)"),
        "IVA21": tomar(r"^IMPORTE IVA 21,00% .* ([\d.]+,\d\d)$"),
        "PercepIIBB": tomar(r"^PERCEPCION ING\.BRUTOS ([\d.]+,\d\d)"),
    }
    return {"codigo": str(int(codigo.group(1))), "cierre": datetime.strptime(cierre.group(1), "%d/%m/%Y"),
            "vencimiento": datetime.strptime(vto.group(1), "%d/%m/%Y"), "lineas": lineas, "cargos": cargos,
            "totalConsumos": tomar(r"^TOTAL CONSUMOS DEL MES ([\d.]+,\d\d)"),
            "totalPagar": _num(saldo.group(1)) - tomar(r"^SALDO PENDIENTE ([\d.]+,\d\d)")}


def contacto_de(detalle: str) -> int | None:
    for frag, c in CONTACTOS:
        if frag.lower() in detalle.lower():
            return c
    return None


def total_calculado(r: dict) -> Decimal:
    consumos = sum((l["importe"] for l in r["lineas"]), Decimal(0))
    if consumos.quantize(CENTAVO) != r["totalConsumos"].quantize(CENTAVO):
        return Decimal("-1")  # algún consumo no se leyó: nunca cierra
    return (consumos + sum(r["cargos"].values())).quantize(CENTAVO, ROUND_HALF_UP)


def cargar(pdf: bytes, ruta: str) -> dict:
    from src.features.documentos_nuevos.lectores import resumen_tarjeta

    return resumen_tarjeta.cargar(sys.modules[__name__], pdf, ruta)
