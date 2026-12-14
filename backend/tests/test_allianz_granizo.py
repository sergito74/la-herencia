from src.features.boveda.conectores.chrome_comun import leer_frente_granizo

FRENTE = """Item N° 1 Fin de vigencia del item 30/04/2027
Ubicación de riesgo
Cultivo GR GIRASOL Condiciones Particulares 002, 366, 367
Cobertura GR GRANIZO TRADICIONAL Y VIENTOS 20%"""


def test_cultivo_y_campania_del_frente():
    assert leer_frente_granizo(FRENTE) == ("GIRASOL", "2026/2027")


def test_sin_cultivo_no_se_adivina():
    assert leer_frente_granizo("Fin de vigencia del item 30/04/2027") is None
