"""052 T049: permisos por área de los roles Campo y Veterinario; Lectura y Administrador no cambian."""

import pytest
from fastapi.testclient import TestClient

from src.auth import permisos
from src.auth.tokens import crear_token
from src.main import app


def _cliente(rol: str) -> TestClient:
    c = TestClient(app, raise_server_exceptions=False)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol=rol))
    return c


@pytest.mark.parametrize("rol,escritura,ruta,esperado", [
    ("Campo", True, "/api/ganaderia/sanidad/aplicaciones", True),
    ("Campo", True, "/api/ganaderia/recuentos", True),
    ("Campo", True, "/api/stock/existencias/recuento/carga/aplicar", True),
    ("Campo", False, "/api/ganaderia/stock", True),
    ("Campo", False, "/api/ganaderia/establecimientos", True),
    ("Campo", False, "/api/ganaderia/categorias", True),
    ("Campo", True, "/api/ganaderia/establecimientos", False),
    ("Campo", False, "/api/stock/existencias", True),
    ("Campo", True, "/api/ganaderia/movimientos", False),
    ("Campo", True, "/api/stock/existencias/recuento/aplicar", False),  # la planilla sigue siendo de admin
    ("Campo", False, "/api/compras", False),
    ("Campo", True, "/api/compras", False),
    ("Campo", True, "/api/auth/logout", True),
    ("Veterinario", True, "/api/ganaderia/sanidad/trabajos", True),
    ("Veterinario", False, "/api/ganaderia/establecimientos", True),
    ("Veterinario", False, "/api/ganaderia/categorias", True),
    ("Veterinario", True, "/api/ganaderia/establecimientos", False),
    ("Veterinario", False, "/api/ganaderia/stock", False),
    ("Administrador", True, "/api/compras", True),
    ("Lectura", False, "/api/compras", True),
])
def test_permitido(rol, escritura, ruta, esperado):
    assert permisos.permitido(rol, escritura, ruta) is esperado


def test_campo_recibe_403_en_compras():
    r = _cliente("Campo").get("/api/compras")
    assert r.status_code == 403
    assert "no está habilitada" in r.json()["detail"]


def test_lectura_sigue_sin_escribir_y_administrador_no_cambia():
    assert _cliente("Lectura").post("/api/ganaderia/recuentos", json={}).status_code == 403
    # El administrador pasa el middleware: en una ruta inexistente recibe 404, no el 403 de área (sin tocar la base).
    assert _cliente("Administrador").get("/api/no-existe-052").status_code == 404
    assert _cliente("Campo").get("/api/no-existe-052").status_code == 403


def test_post_recuento_hacienda_habilitado_para_campo_y_admin(monkeypatch):
    """052 T083: POST /api/ganaderia/recuentos admite Administrador y Campo; rechaza Lectura y Veterinario."""
    from src.features.ganaderia import controles, router as gan_router, stock

    monkeypatch.setattr(gan_router, "usuario_actual", lambda req: "campo_test")
    monkeypatch.setattr(controles, "invalidar", lambda: None)
    monkeypatch.setattr(stock, "registrar_recuento", lambda d, u: {"id": 9, "diferencias": []})

    body = {"fecha": "2026-11-30", "establecimiento": 1, "origen": "Recuento",
            "detalle": [{"categoria": 11, "cabezas": 50}]}
    assert _cliente("Campo").post("/api/ganaderia/recuentos", json=body).status_code == 201
    assert _cliente("Administrador").post("/api/ganaderia/recuentos", json=body).status_code == 201
    assert _cliente("Lectura").post("/api/ganaderia/recuentos", json=body).status_code == 403
    assert _cliente("Veterinario").post("/api/ganaderia/recuentos", json=body).status_code == 403
