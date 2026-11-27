"""052 T059: contrato de /api/ganaderia/cierre/* (datos simulados, sin base)."""

from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.db import connection
from src.features.ganaderia import precios_cierre, valuacion
from src.main import app


def _cliente(rol="Administrador"):
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol=rol))
    return c


BORRADOR = {"categorias": [{"idCategoria": 11, "categoria": "Vacas", "cabezas": 10, "kgCab": 480.0, "precioKg": 290.0,
                            "valorNeto": 1322400.0}], "faltanPrecios": [], "pctGastosVenta": 0.05, "tcBna": 200.0,
            "valorBruto": 1392000.0, "valorNeto": 1322400.0, "valorUSD": 6612.0, "produccionUSD": None,
            "tenenciaUSD": None, "huellaStock": "h1", "ejercicio": 2025, "fechaCierre": "2026-03-31",
            "estado": "Borrador", "origen": "Calculada", "avisos": []}


@pytest.fixture(autouse=True)
def simulado(monkeypatch):
    @contextmanager
    def tx(op, ejercicio=None):
        yield

    monkeypatch.setattr(connection, "ganaderia_transaction", tx)
    monkeypatch.setattr(valuacion, "borrador_cierre", lambda e: dict(BORRADOR))
    monkeypatch.setattr(valuacion, "valuacion_confirmada", lambda f: None)


def test_get_cierre_devuelve_borrador_con_etiqueta():
    r = _cliente("Lectura").get("/api/ganaderia/cierre/2025")
    assert r.status_code == 200
    d = r.json()
    assert d["ejercicio"] == "2025/26" and d["huellaStock"] == "h1" and d["vigente"] is None
    assert {"categorias", "faltanPrecios", "valorNeto", "produccionUSD", "tenenciaUSD", "avisos"} <= set(d)


def test_confirmar_respuestas(monkeypatch):
    c = _cliente()
    monkeypatch.setattr(valuacion, "confirmar_cierre", lambda e, h, u: {"idValuacion": 1, "estado": "Confirmada"})
    assert c.post("/api/ganaderia/cierre/2025/confirmar", json={"huellaStock": "h1"}).status_code == 200

    def desact(e, h, u):
        raise valuacion.CierreDesactualizado([{"categoria": "Vacas", "cabezas": 9}])

    monkeypatch.setattr(valuacion, "confirmar_cierre", desact)
    r = c.post("/api/ganaderia/cierre/2025/confirmar", json={"huellaStock": "vieja"})
    assert r.status_code == 409 and r.json()["detail"]["diferencias"] == [{"categoria": "Vacas", "cabezas": 9}]

    def ya(e, h, u):
        raise valuacion.YaConfirmada("La valuación de este cierre ya está confirmada.")

    monkeypatch.setattr(valuacion, "confirmar_cierre", ya)
    assert c.post("/api/ganaderia/cierre/2025/confirmar", json={"huellaStock": "h1"}).status_code == 409

    def falta(e, h, u):
        raise ValueError("Falta el precio con su fuente de: Toros.")

    monkeypatch.setattr(valuacion, "confirmar_cierre", falta)
    r = c.post("/api/ganaderia/cierre/2025/confirmar", json={"huellaStock": "h1"})
    assert r.status_code == 422 and "Toros" in r.json()["detail"]


def test_precio_manual_sin_motivo_es_422(monkeypatch):
    def corregir(*a, **k):
        raise ValueError("Para corregir un precio leído de la página, indicá el motivo.")

    monkeypatch.setattr(precios_cierre, "corregir_precio", corregir)
    r = _cliente().put("/api/ganaderia/cierre/2025/precios/11", json={"precioKg": 300, "fechaDato": "2026-03-31"})
    assert r.status_code == 422 and "motivo" in r.json()["detail"]


def test_leer_precios_informa_no_leidos(monkeypatch):
    monkeypatch.setattr("src.features.ganaderia.stock.stock", lambda *a, **k: {"categorias": [], "bases": []})
    monkeypatch.setattr(connection, "fetch_all", lambda *a, **k: [])
    monkeypatch.setattr(precios_cierre, "mapas_vigentes", lambda: [])
    monkeypatch.setattr(precios_cierre, "leer", lambda *a, **k: {"noLeidos": [{"categoria": "Toros", "mensaje": "x"}]})
    monkeypatch.setattr(precios_cierre, "guardar_lectura", lambda e, l, u: {"leidos": [], "noLeidos": l["noLeidos"]})
    r = _cliente().post("/api/ganaderia/cierre/2025/precios/leer")
    assert r.status_code == 200 and r.json()["noLeidos"][0]["categoria"] == "Toros"


@pytest.mark.parametrize("rol", ["Lectura", "Campo"])
def test_confirmar_solo_administrador(rol):
    assert _cliente(rol).post("/api/ganaderia/cierre/2025/confirmar", json={"huellaStock": "h"}).status_code == 403


def test_ejercicio_invalido():
    assert _cliente("Lectura").get("/api/ganaderia/cierre/1800").status_code == 422
    assert _cliente("Lectura").get("/api/ganaderia/cierre/abc").status_code == 422
