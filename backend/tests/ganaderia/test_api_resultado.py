"""052 T023: contrato de GET /api/ganaderia/resultado y /resultado/detalle (datos simulados, sin base)."""

from collections import defaultdict

from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.features.ganaderia import costos, resultado
from src.main import app

client = TestClient(app)
client.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol="Lectura"))


def _celdas(items):
    c = defaultdict(lambda: {"pesos": 0.0, "usd": 0.0, "detalle": []})
    for (g, r), pesos, det in items:
        c[(g, r)]["pesos"] += pesos
        c[(g, r)]["usd"] += pesos / 1000
        c[(g, r)]["detalle"].append(det)
    return c


def _simular(monkeypatch, con_stock: set[int]):
    """2024 sin ventas ni stock; 2025 con una venta, un costo y stock valuado."""
    det = {"fecha": "2025-06-01", "documento": "Liq 1", "contacto": "J y M", "importe": 1000.0,
           "enlace": "/ventas/hacienda/1/editar"}

    def periodo(anio, vista="ejercicio", fcache=None, establecimiento=None):
        celdas = _celdas([(("Ventas", "Terneros (A)"), 1000.0, det), (("Directos", "Vacunas"), 200.0, det)]
                         if anio == 2025 else [])
        inv = None
        if anio in con_stock:
            v = {"kg": 1000.0, "ev": 10.0, "fecha": "2026-03-31", "items": []}
            inv = {"inicio": v, "cierre": {**v, "kg": 1500.0}}
        return {"celdas": celdas, "kgVendidos": 400.0 if anio == 2025 else 0.0, "cabezasVendidas": 2 if anio == 2025 else 0,
                "kgTraslados": 0.0, "haGanaderas": 100.0, "inventario": inv}

    monkeypatch.setattr(costos, "forrajes", lambda *a, **k: [])
    monkeypatch.setattr(resultado, "periodo", periodo)


def test_forma_de_la_respuesta(monkeypatch):
    _simular(monkeypatch, con_stock={2025})
    r = client.get("/api/ganaderia/resultado", params={"desde": "2024/25", "hasta": "2025/26", "moneda": "ARS"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert {"vista", "moneda", "conversion", "periodos", "grupos", "filas", "indicadores", "avisos"} <= set(d)
    assert d["vista"] == "ejercicio" and d["moneda"] == "ARS"
    assert [p["clave"] for p in d["periodos"]] == ["2024/25", "2025/26"]
    assert d["periodos"][1] == {"clave": "2025/26", "desde": "2025-04-01", "hasta": "2026-03-31", "sinInventario": False,
                                "valuacion": "estimada"}
    fila = next(f for f in d["filas"] if f["rubro"] == "Terneros (A)")
    assert fila["grupo"] == "Ventas" and fila["abreDetalle"] is True
    ind = d["indicadores"]["2025/26"]
    assert ind["margenBruto"] == 800.0 and ind["mbHa"] == 8.0 and ind["kgProducidos"] == 900.0
    assert all({"grupo", "titulo", "signo"} <= set(g) for g in d["grupos"])


def test_null_cuando_no_hay_dato(monkeypatch):
    _simular(monkeypatch, con_stock={2025})
    d = client.get("/api/ganaderia/resultado", params={"desde": "2024/25", "hasta": "2025/26"}).json()
    fila = next(f for f in d["filas"] if f["rubro"] == "Terneros (A)")
    assert fila["valores"]["2024/25"] is None  # sin dato: null, no cero
    ind = d["indicadores"]["2024/25"]
    assert ind["kgProducidos"] is None and ind["costoPorKg"] is None and ind["ev"] is None


def test_periodo_sin_stock_trae_aviso(monkeypatch):
    _simular(monkeypatch, con_stock={2025})
    d = client.get("/api/ganaderia/resultado", params={"desde": "2024/25", "hasta": "2025/26"}).json()
    assert d["periodos"][0]["sinInventario"] is True
    assert [a["periodo"] for a in d["avisos"]] == ["2024/25"]
    assert "margen de caja" in d["avisos"][0]["texto"]


def test_rango_invalido_y_moneda_invalida(monkeypatch):
    _simular(monkeypatch, con_stock=set())
    assert client.get("/api/ganaderia/resultado", params={"desde": "2010/11", "hasta": "2026/27"}).status_code == 422
    assert client.get("/api/ganaderia/resultado", params={"moneda": "EUR"}).status_code == 422


def test_detalle_devuelve_items(monkeypatch):
    _simular(monkeypatch, con_stock={2025})
    r = client.get("/api/ganaderia/resultado/detalle",
                   params={"grupo": "Ventas", "rubro": "Terneros (A)", "periodo": "2025/26"})
    assert r.status_code == 200
    items = r.json()["items"]
    assert items[0]["enlace"] == "/ventas/hacienda/1/editar" and items[0]["importe"] == 1000.0
    vacio = client.get("/api/ganaderia/resultado/detalle", params={"grupo": "Ventas", "rubro": "No existe", "periodo": "2025/26"})
    assert vacio.json()["items"] == []
