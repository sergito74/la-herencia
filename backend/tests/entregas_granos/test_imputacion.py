"""058: campaña y cultivo de una entrega (research.md R3, decisión P1 = por grano y fecha)."""
from datetime import date

import pytest

from src.features.entregas_granos import imputacion as im

CAT = ({"2025/2026": 24, "2026/2027": 32, "2027/2028": 40},
       {"Trigo": {"idCultivo": 8, "idDestino": 14}, "Soja primera": {"idCultivo": 3, "idDestino": 6},
        "Maiz": {"idCultivo": 1, "idDestino": 8}, "Girasol": {"idCultivo": 6, "idDestino": 9}})


@pytest.mark.parametrize("texto,esperado", [("2026/2027", "2026/2027"), ("26/27", "2026/2027"), ("2627", "2026/2027"),
                                            ("2026/27", "2026/2027")])
def test_campania_del_portal(texto, esperado):
    assert im.normalizar_campania(texto) == esperado


def test_campania_por_fecha_sin_dato_del_portal():
    assert im.normalizar_campania(None, date(2026, 12, 17)) == "2026/2027"   # trigo de diciembre
    assert im.normalizar_campania(None, date(2027, 4, 20)) == "2026/2027"    # soja de abril
    assert im.normalizar_campania(None, date(2026, 5, 12)) == "2025/2026"


def test_campania_por_fecha_segun_cultivo():
    assert im.normalizar_campania(None, date(2027, 1, 10), "Trigo") == "2026/2027"   # trigo de enero
    assert im.normalizar_campania(None, date(2026, 11, 25), "Trigo") == "2026/2027"
    assert im.normalizar_campania(None, date(2026, 8, 5), "Maiz") == "2025/2026"     # maíz tardío
    assert im.normalizar_campania(None, date(2026, 8, 5), "Girasol") == "2026/2027"


def test_trigo_y_soja():
    t = im.imputar("TRIGO PAN", "2026/2027", date(2026, 12, 17), CAT)
    assert (t.id_campania, t.id_destino, t.sin_imputar) == (32, 14, False)
    s = im.imputar("SOJA POROTO", None, date(2027, 4, 20), CAT)
    assert (s.cultivo, s.id_campania, s.id_destino) == ("Soja primera", 32, 6)


def test_grano_sin_cultivo_queda_sin_imputar():
    x = im.imputar("COLZA", "2026/2027", date(2026, 12, 1), CAT)
    assert x.sin_imputar and x.id_campania == 32


def test_alcance_desde_2026_27():
    assert im.en_alcance("2026/2027") and not im.en_alcance("2025/2026") and not im.en_alcance(None)
