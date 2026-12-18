"""17/12/2026: facturas de Corresur y Corredores Viales que ofrece TelePASE."""
from src.features.descarga_peajes import lectores, portales

TEXTO = """A FACTURA ORIGINAL
N° 0002-01572093
RUTAS SUR ATLÁNTICO S.A.
Fecha de Emisión: 14/11/2026
CUIT: 30-71945419-0 | IIBB: 30-71945419-0
CANT. DESCRIPCIÓN DEL SERVICIO BONIF. NETO GRAV. IVA 21% SUBTOTAL
2 PASOS URIBELARREA - RN 205 KM 81 — $ 5.964,03 $ 1.252,45 $ 7.216,48
RÉGIMEN DE TRANSPARENCIA FISCAL Importe Neto Gravado: $ 5.964,03
IVA 21%: $ 1.252,45
IVA Contenido (21%): $ 1.252,45
Otros Impuestos Nacionales Indirectos: $ 0,00
Emitido por cuenta y orden — TLPP (Telepeaje Plus) IMPORTE TOTAL $ 7.216,48
"""


def test_corresur_por_cuenta_y_orden():
    l = lectores.leer("Rutas Sur Atlantico S.A.", TEXTO)
    assert l.numero == "0002-01572093"
    assert str(l.fecha) == "2026-11-14"
    assert l.total_impreso == 7216.48
    assert len(l.renglones) == 1 and l.renglones[0]["cantidad"] == 2


def test_numero_desde_listado_telepase():
    assert portales.numero_telepase("CORRESUR", "FAC-A-0002-01572093") == "0002-01572093"
    assert portales.numero_telepase("CORREDORES VIALES", "3230490") == "00700-03230490"
    assert portales.numero_telepase("AU. DEL MERCOSUR", "123") is None
    assert portales.NOMBRES_TS["CORRESUR"] == "Rutas Sur Atlantico S.A."
