from fastapi.testclient import TestClient

from src.features.sistema import apagado


def test_apagar_exige_la_clave_local(tmp_path, monkeypatch):
    from src.main import app
    monkeypatch.setattr(apagado, "ARCHIVO_CLAVE", tmp_path / "apagar.clave")
    llamado = []
    monkeypatch.setattr(apagado, "apagar", lambda: llamado.append(1))
    apagado.crear_clave()
    c = TestClient(app)
    assert c.post("/api/sesion/apagar").status_code == 403
    assert c.post("/api/sesion/apagar", headers={"X-Clave-Apagado": "otra"}).status_code == 403
    clave = (tmp_path / "apagar.clave").read_text()
    assert c.post("/api/sesion/apagar", headers={"X-Clave-Apagado": clave}).status_code == 202
    assert llamado == [1]


def test_sin_archivo_nadie_apaga(tmp_path, monkeypatch):
    monkeypatch.setattr(apagado, "ARCHIVO_CLAVE", tmp_path / "no-existe")
    assert not apagado.clave_valida("x")
