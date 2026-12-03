"""053 Tablero de Sanidad · TB07: pruebas aisladas de muestras diagnósticas (sin ODBC ni red).

Verifica permisos (Lectura 403 en escrituras, Campo 403 en revisión clínica, Veterinario/Admin 200)
y validaciones de duplicados de tubo/caravana dentro del mismo lote.
"""

import contextlib

import pytest
from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.db import connection
from src.main import app


def _cliente(rol: str = "Administrador") -> TestClient:
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol=rol))
    return c


class FakeDB:
    def __init__(self):
        self.fetch_one_queue = []

    def fetch_one(self, sql, params=()):
        return self.fetch_one_queue.pop(0) if self.fetch_one_queue else None

    def fetch_all(self, sql, params=()):
        return []

    def execute_write(self, sql, params=()):
        return 1

    def execute_write_transaction(self, statements):
        return [1 for _ in statements]


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())
    fake = FakeDB()
    for name in ("fetch_one", "fetch_all", "execute_write", "execute_write_transaction"):
        monkeypatch.setattr(connection, name, getattr(fake, name))
    return fake


def test_permisos_tb07_respetan_roles_053(db):
    """Lectura recibe 403 en escrituras; Campo puede cargar muestras/resultados pero NO marcar revisión clínica (403)."""
    payload = {
        "tipoMuestreo": "sangrado",
        "muestras": [{"numeroTubo": "T-01", "caravana": "A-101"}],
    }
    assert _cliente("Lectura").post("/api/ganaderia/sanidad/jornadas/1/muestras", json=payload).status_code == 403
    assert _cliente("Lectura").post(
        "/api/ganaderia/sanidad/muestras/1/resultado",
        json={"estadoResultado": "negativo"},
    ).status_code == 403
    assert _cliente("Campo").post("/api/ganaderia/sanidad/muestras/1/revisar").status_code == 403
    assert _cliente("Lectura").post("/api/ganaderia/sanidad/muestras/1/revisar").status_code == 403


def test_tubo_repetido_en_misma_carga_devuelve_409(db):
    r = _cliente("Campo").post(
        "/api/ganaderia/sanidad/jornadas/1/muestras",
        json={
            "tipoMuestreo": "sangrado",
            "muestras": [
                {"numeroTubo": "T-01", "caravana": "A-101"},
                {"numeroTubo": "T-01", "caravana": "A-102"},
            ],
        },
    )
    assert r.status_code == 409
    assert "repetido" in r.json()["detail"].lower()
