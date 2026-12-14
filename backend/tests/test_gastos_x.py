"""Gastos sin factura de la carpeta Gastos X (14/12/2026)."""
from decimal import Decimal
from pathlib import Path

from src.features.documentos_nuevos.lectores import gastos_x as gx

OCR = """HONORARIOS ADMINISTRACION GIAMIGLI DE BOLIVAR SA
SALARIO PEON UNICO NOVIEMBRE - DICIEMBRE
$1.267.289,73
PORCENTAJE %
3,00
"""


def test_honorarios_es_sueldo_por_porcentaje():
    assert gx.leer_planilla(OCR) == (Decimal("38018.69"), "noviembre")
    assert gx.leer_planilla(OCR.replace("1.267.289,73", "1.233.808,89"))[0] == Decimal("37014.27")


def test_formato_desconocido_no_se_adivina():
    assert gx.leer_planilla("TICKET\n$ 1.000,00") is None


def test_lee_fecha_proveedor_y_descripcion(monkeypatch):
    monkeypatch.setattr(gx, "contacto_de_nombre", lambda n: 233 if n == "VaninaSilva" else None)
    g = gx.leer(Path("20261214_VaninaSilva.jpeg"), OCR)
    assert (g.fecha.isoformat(), g.id_contacto, g.total, g.descripcion) == ("2026-12-14", 233, Decimal("38018.69"),
                                                                          "Honorarios noviembre 2026")
    assert gx.leer(Path("20261214_Nadie.jpeg"), OCR).motivo.startswith("No hay un contacto")


def test_pago_solo_con_pagador_en_el_nombre(monkeypatch):
    from src.features.cuentas_socios import repository as socios
    llamadas = []
    monkeypatch.setattr(gx, "pagador", lambda t: (1, "ICBC") if t == "Sergio-ICBC" else None)
    monkeypatch.setattr(socios, "registrar_pago_proveedor", lambda *a, **k: llamadas.append(a) or {"idMovimiento": 9})
    monkeypatch.setattr(gx, "contacto_de_nombre", lambda n: 233)
    g = gx.leer(Path("20261214_VaninaSilva_Sergio-ICBC.jpeg"), OCR)
    assert gx.registrar_pago(g, 555) == 9
    socio, contacto, importe, fecha, medio, motivo, _usuario, aplic = llamadas[0]
    assert (socio, contacto, importe, fecha.isoformat(), medio) == (1, 233, 38018.69, "2026-12-14", "ICBC")
    assert aplic == [{"tipoDocumento": "CompraDeuda", "idDocumento": 555, "importe": 38018.69}]


def test_sin_pagador_en_el_nombre_no_supone_nada(monkeypatch):
    monkeypatch.setattr(gx, "contacto_de_nombre", lambda n: 233)
    assert gx.registrar_pago(gx.leer(Path("20261214_VaninaSilva.jpeg"), OCR), 555) is None
