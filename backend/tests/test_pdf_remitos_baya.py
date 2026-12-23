from datetime import date

from src.features.boveda import pdf_remitos_baya as m


def test_clave_ignora_ceros_y_espacios():
    assert m.clave("0043- 00040657") == m.clave("0043-00040657") == "43-40657"
    assert m.clave("00003-00154575") == "3-154575"
    assert m.clave("SIN REMITO") is None


def test_ruta_por_ejercicio_fuera_de_compras():
    r = m.ruta_para("0043-00075696", date(2027, 2, 3))
    assert r.parent.name == "04 2026 - 03 2027"
    assert r.parent.parent.name == "Remitos"
    assert r.name == "20270203_BayaCasal_REM 0043-00075696.pdf"
