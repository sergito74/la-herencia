from src.features.boveda.conectores import cargar_conectores
from src.features.boveda.conectores.lartirigoyen import TIPOS, _numero


def test_numero_y_tipos():
    assert _numero("FC 0149 00012612") == ("FC", "0149-00012612")
    assert _numero("RR") is None
    assert set(TIPOS) == {"FC", "NC", "ND"}


def test_registrado_sin_carga_automatica():
    c = cargar_conectores()["lartirigoyen"]
    assert c.tiene_estado_cuenta and not c.tiene_carga_compras
