"""Lectura de las fotos de órdenes de Matías (30/12/2026): partes puras."""
from src.features.ordenes import fotos_matias as F
from src.features.ordenes.planilla_matias import PRODUCTOS, OTROS_NOMBRES, potreros_a_lotes

LOTES = ["1B1", "2A", "2B", "3AB", "3AL", "3B", "3C", "6", "6A", "6B", "6C", "7B1", "8A", "9B", "9B1", "10B"]
VALIDO = lambda v: bool(potreros_a_lotes(v, LOTES))  # noqa: E731
CONOCIDOS = list(PRODUCTOS) + OTROS_NOMBRES


def test_parte_derecha_separa_dosis_total_y_momento():
    r = F.parte_derecha("17,5 ACTIVATE TOTAL MIX 0,25 4, 375 SI Grami".split())
    assert (r["sup"], r["producto"], r["dosis"], r["total"], r["momento"]) == (17.5, "ACTIVATE TOTAL MIX", 0.25, 4.375, "SI Grami")
    r = F.parte_derecha("55,0 ATRAZINA 90 1,00 55 SI Resid 1".split())
    assert (r["producto"], r["dosis"], r["total"], r["momento"]) == ("ATRAZINA 90", 1.0, 55.0, "SI Resid 1")
    assert F.parte_derecha("13,0 LAMBDA 0, 06 0,78 T Prem".split())["dosis"] == 0.06
    assert F.parte_derecha("240 ESTER ETILHEXIL 1,00 9 G".split())["sup"] is None  # "24D" mal leído no es superficie


def test_corregir_potrero_con_los_lotes_del_plan():
    assert F.corregir_potrero("28", VALIDO) == "2B"
    assert F.corregir_potrero("781", VALIDO) == "7B1"
    assert F.corregir_potrero("IOB", VALIDO) == "10B"
    assert F.corregir_potrero("68C", VALIDO) == "6BC"
    assert F.corregir_potrero("3A Lorna", VALIDO) == "3A LOMA"
    assert F.corregir_potrero("XYZ", VALIDO) is None


def test_corregir_producto_cortado_en_la_foto():
    assert F.corregir_producto("ACEITE VEGETAL METII", CONOCIDOS) == "ACEITE VEGETAL METILADO"
    assert F.corregir_producto("240 ESTER ETILHEXIL", CONOCIDOS) == "24D ESTER ETILHEXIL"
    assert F.corregir_producto("GLIFOSATO PANZER G", CONOCIDOS) == "GLIFOSATO PANZER GC"
    assert F.corregir_producto("LAMBDA", CONOCIDOS) == "LAMBDA"


def _r(foto, pot, prod, sup, dosis, total, cul="Sj", mom="S1 Grami"):
    return {"foto": foto, "fecha": "2026-12-20", "potrero": pot, "cultivo": cul, "producto": prod, "sup": sup, "dosis": dosis,
            "total": total, "momento": mom}


def test_bloque_completa_potrero_y_corrige_superficie_mal_leida():
    crudos = [_r("a", "", "PULV", 17.5, 1.0, 17.5), _r("a", "2A", "GLIFOSATO", 11.5, 2.0, 35.0), _r("a", "", "CLETODIM", 17.5, 1.0, 17.5),
              _r("a", "", "PULV", 15.0, 1.0, 15.0), _r("a", "28", "CLETODIM", 15.0, 1.0, 15.0, cul="")]
    filas, avisos = F.armar_filas(crudos, VALIDO, CONOCIDOS)
    assert avisos == []
    assert [(f["potrero"], f["sup"]) for f in filas] == [("2A", 17.5), ("2A", 17.5), ("2A", 17.5), ("2B", 15.0), ("2B", 15.0)]
    assert filas[-1]["cultivo"] == "SJ"


def test_bloque_sin_potrero_queda_para_revisar_y_foto_repetida_no_duplica():
    filas, avisos = F.armar_filas([_r("a", "", "PULV", 17.5, 1.0, 17.5)], VALIDO, CONOCIDOS)
    assert filas == [] and avisos
    filas, _ = F.armar_filas([_r("a", "2A", "PULV", 17.5, 1.0, 17.5), _r("b", "2A", "PULV", 17.5, 1.0, 17.5)], VALIDO, CONOCIDOS)
    assert len(filas) == 1
