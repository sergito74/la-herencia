import re
from datetime import date

from src.features.integracion_pagos import textos


def test_importes_es_ar():
    assert textos.importe(1312740.02) == "$ 1.312.740,02"
    assert textos.importe(-5, "Dolares") == "-us$ 5,00"


def test_textos_sin_ids_ni_codigos():
    salidas = [
        textos.evento_texto("conciliar-renglon", "galicia", date(2026, 11, 11)),
        textos.efecto_texto("AplicacionesPago", "crear", proveedor="Perez, Claudio", documento="00002-00000735", monto=600),
        textos.efecto_texto("OrdenesPago", "cambiar-estado", proveedor="Perez, Claudio", documento=None, monto=None,
                            estado_nuevo="Pagada"),
        textos.efecto_texto("propuesta:AplicacionesPago", "crear", proveedor="Bayá Casal", documento="A-1", monto=10),
    ]
    assert salidas[0] == "Débito conciliado en el banco Galicia del 11/11/2026"
    assert salidas[2] == "Orden de pago de Perez, Claudio pagada"
    for s in salidas:
        assert not re.search(r"conciliar-renglon|AplicacionesPago|Id[A-Z]|galicia\b", s)
