"""18/12/2026: la sincronización de cuentas cortada se retoma con las cuentas que faltaron."""
from datetime import datetime, timedelta

from src.features.documentos_nuevos import rutina


def test_retoma_solo_las_que_faltaron(monkeypatch):
    ahora = rutina.ARRANQUE + timedelta(minutes=10)
    monkeypatch.setattr(rutina, "_tomar_pedido", lambda: None)
    monkeypatch.setattr(rutina.repository, "ultima_corrida",
                        lambda a=None: {"estado": "incompleta", "inicio": datetime(2026, 12, 16, 12, 0)})
    monkeypatch.setattr(rutina.repository, "portales_sin_terminar", lambda d: [1, 6])
    llamadas = []
    monkeypatch.setattr(rutina, "correr", lambda o, a, solo=None: llamadas.append((a, solo)))
    assert rutina.tick(ahora)
    assert llamadas == [("portales", {1, 6})]


def test_no_retoma_apenas_arranca(monkeypatch):
    monkeypatch.setattr(rutina.repository, "ultima_corrida", lambda a=None: {"estado": "incompleta", "inicio": None})
    assert rutina._retomar(rutina.ARRANQUE + timedelta(minutes=1)) is None


def test_corrida_completa_no_retoma(monkeypatch):
    monkeypatch.setattr(rutina.repository, "ultima_corrida", lambda a=None: {"estado": "ok", "inicio": None})
    assert rutina._retomar(rutina.ARRANQUE + timedelta(hours=1)) is None
