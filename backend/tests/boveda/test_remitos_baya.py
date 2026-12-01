"""Remitos de Bayá Casal desde la bóveda (01/12/2026): lectura de la tabla del portal y emparejamiento con lo cargado."""

from datetime import date

from src.features.boveda import remitos_baya as R


def test_filas_a_renglones_toma_solo_renglones_de_remito():
    filas = [
        ["Remito", "Fecha", "Art.", "Descripción", "Cant.", "Pend.", "TC", "Precio", "Total"],
        ["74657", "30/11/2026", "8394", "ATRAZINA 90% EBC x 10 KG", "40,00", "40,00", "1605", "5,77", "230,76"],
        ["74258", "24/11/2026", "1452", "SOJA DM 46 E 25 Trat. STANDAR - BIG BAG", "6.400,00", "6.400,00", "1580", "1,04", "6.628,48"],
        ["No se encontraron resultados."],
    ]
    rs = R.filas_a_renglones(filas)
    assert [r.nro for r in rs] == ["0043-00074657", "0043-00074258"]
    assert rs[0].fecha == date(2026, 11, 30) and rs[0].articulo == "8394"
    assert rs[1].cantidad == 6400.0 and rs[1].tc == 1580.0
    assert round(rs[1].cantidad * rs[1].precio, 2) == 6628.48  # total del portal, no 6.656 del precio redondeado


def _r(desc: str, q: float = 40.0) -> R.RenglonPortal:
    return R.RenglonPortal(remito="00074657", fecha=None, articulo="8394", descripcion=desc, cantidad=q, tc=0, precio=0)


def test_unico_desempata_por_nombre_solo_si_la_diferencia_es_clara():
    metilado = {"producto": "METILADO ARN EBC"}
    atrazina = {"producto": "ATRAZINA 90 % EBC"}
    assert R._unico(_r("ATRAZINA 90% EBC x 10 KG"), [metilado, atrazina]) is atrazina
    assert R._unico(_r("X"), [{"producto": "A"}, {"producto": "B"}]) is None
    assert R._unico(_r("X"), []) is None


def test_lista_formatea_cantidad_sin_tocar_la_descripcion():
    assert R._lista([_r("SOJA DM 46 E 25 Trat. STANDAR", 6400.5)]) == "SOJA DM 46 E 25 Trat. STANDAR (6400,5)"


def test_pedido_pendiente_de_remitir_no_entra():
    """Caso real del 17/11/2026: 61626 figuraba remitido y pendiente de remitir a la vez (era un pedido)."""
    remitido = [
        ["61626", "16/11/2026", "1770", "ORQUESTA ULTRA", "15,00", "15,00", "1543,5", "28,02", "420,26"],
        ["68476", "22/06/2026", "1979", "GLIFOSATO 54% POWER PLUS II x 20 L", "840,00", "840,00", "1461", "5,42", "4.552,46"],
    ]
    por_remitir = [["61626", "16/11/2026", "1770", "ORQUESTA ULTRA", "15,00", "15,00", "1543,5", "28,02", "420,26"]]
    rs = R.sin_pedidos(R.filas_a_renglones(remitido), R.filas_a_renglones(por_remitir))
    assert [r.remito for r in rs] == ["00068476"]
