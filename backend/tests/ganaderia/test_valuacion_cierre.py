"""052 T055/T056/T058: valuación de cierre (cálculo puro y confirmación con huella), sin base."""

from contextlib import contextmanager

import pytest

from src.features.ganaderia import valuacion as v

# Stock y precios del mail al Estudio del 10/08/2023 (31/03/2023), kg/cab del propio mail.
STOCK_2023 = [
    {"idCategoria": 11, "categoria": "Vacas", "orden": 41, "cabezas": 260, "kg": 260 * 480, "kgEstimado": False},
    {"idCategoria": 5, "categoria": "Vaquillonas 1-2", "orden": 30, "cabezas": 57, "kg": 57 * 330, "kgEstimado": False},
    {"idCategoria": 1, "categoria": "Terneras", "orden": 10, "cabezas": 69, "kg": 69 * 190, "kgEstimado": True},
    {"idCategoria": 2, "categoria": "Terneros", "orden": 11, "cabezas": 59, "kg": 59 * 200, "kgEstimado": True},
    {"idCategoria": 9, "categoria": "Toritos", "orden": 34, "cabezas": 8, "kg": 8 * 367, "kgEstimado": False},
    {"idCategoria": 14, "categoria": "Toros", "orden": 44, "cabezas": 16, "kg": 16 * 500, "kgEstimado": False},
]
PRECIOS_2023 = {11: 290.0, 5: 490.0, 1: 87800 / 190, 2: 101000 / 200, 9: 445.0, 14: 450.0}


def _precios(d):
    return {k: {"precioKg": p, "idPrecio": k * 10, "fuente": "Cañuelas"} for k, p in d.items()}


def test_sin_gastos_reproduce_el_total_informado_al_estudio():
    r = v.armar_cierre(STOCK_2023, _precios(PRECIOS_2023), 0.0, 20.0, None)
    # Mail: $ 62.332.500. Toritos 445 x 367 kg = $ 163.315 por cabeza, que Sergio redondeó a $ 163.300 (8 x $ 15 = $ 120).
    assert r["faltanPrecios"] == [] and round(r["valorNeto"]) == 62_332_620


def test_descuenta_los_gastos_de_venta_en_todas_las_categorias():
    r = v.armar_cierre(STOCK_2023, _precios(PRECIOS_2023), 0.05, 200.0, None)
    assert round(r["valorNeto"], 2) == round(62_332_620 * 0.95, 2)
    vacas = next(c for c in r["categorias"] if c["categoria"] == "Vacas")
    assert vacas["valorBruto"] == 36_192_000.0 and vacas["valorNeto"] == 34_382_400.0
    assert vacas["valorUSD"] == round(34_382_400 / 200, 2)


def test_falta_precio_se_informa_y_no_abre_produccion():
    precios = _precios({k: p for k, p in PRECIOS_2023.items() if k != 14})
    r = v.armar_cierre(STOCK_2023, precios, 0.05, 200.0, {11: {"kg": 100.0, "precioKgUSD": 1.0}})
    assert r["faltanPrecios"] == ["Toros"] and r["produccionUSD"] is None


def test_produccion_mas_tenencia_igual_diferencia_de_inventario():
    stock = [{"idCategoria": 11, "categoria": "Vacas", "orden": 41, "cabezas": 100, "kg": 48000.0, "kgEstimado": False},
             {"idCategoria": 1, "categoria": "Terneras", "orden": 10, "cabezas": 50, "kg": 9500.0, "kgEstimado": False}]
    apertura = {11: {"kg": 45000.0, "precioKgUSD": 1.20}, 14: {"kg": 7500.0, "precioKgUSD": 1.0}}  # toros vendidos
    r = v.armar_cierre(stock, _precios({11: 290.0, 1: 450.0}), 0.06, 200.0, apertura)
    valor_apertura = 45000 * 1.20 + 7500 * 1.0
    assert round(r["produccionUSD"] + r["tenenciaUSD"], 2) == round(r["valorUSD"] - valor_apertura, 2)
    assert r["tenenciaUSD"] == round(45000 * (290 * 0.94 / 200 - 1.20), 2)


def test_huella_cambia_si_cambian_las_cabezas():
    h = v.huella_stock(STOCK_2023)
    otro = [dict(STOCK_2023[0], cabezas=259)] + STOCK_2023[1:]
    assert h == v.huella_stock(list(reversed(STOCK_2023))) and h != v.huella_stock(otro)


def test_agrupar_stock_suma_campos():
    filas = [{"idCategoria": 11, "categoria": "Vacas", "orden": 41, "cabezas": 10, "kg": 4800, "kgEstimado": False},
             {"idCategoria": 11, "categoria": "Vacas", "orden": 41, "cabezas": 5, "kg": 2250, "kgEstimado": True}]
    assert v.agrupar_stock(filas) == [{"idCategoria": 11, "categoria": "Vacas", "orden": 41, "cabezas": 15,
                                       "kg": 7050.0, "kgEstimado": True}]


@pytest.fixture
def sin_bloqueo_real(monkeypatch):
    from src.db import connection

    escritos = []

    @contextmanager
    def tx(op, ejercicio=None):
        yield

    monkeypatch.setattr(connection, "ganaderia_transaction", tx)
    monkeypatch.setattr(connection, "execute_write_transaction", lambda st: escritos.append(st) or [1, 99])
    monkeypatch.setattr(connection, "fetch_one", lambda *a, **k: None)  # sin valuación vigente
    return escritos


def test_confirmar_con_huella_vieja_responde_desactualizado(sin_bloqueo_real):
    b = v.armar_cierre(STOCK_2023, _precios(PRECIOS_2023), 0.05, 200.0, None)
    b.update({"fechaCierre": "2023-03-31"})
    with pytest.raises(v.CierreDesactualizado):
        v.confirmar_cierre(2022, "otra-huella", "sergio", borrador_fn=lambda e: b)
    assert sin_bloqueo_real == []


def test_confirmar_sin_precio_no_graba(sin_bloqueo_real):
    b = v.armar_cierre(STOCK_2023, _precios({11: 290.0}), 0.05, 200.0, None)
    b.update({"fechaCierre": "2023-03-31"})
    with pytest.raises(ValueError, match="Falta el precio"):
        v.confirmar_cierre(2022, b["huellaStock"], "sergio", borrador_fn=lambda e: b)
    assert sin_bloqueo_real == []


def test_confirmar_graba_cabecera_y_detalle(sin_bloqueo_real):
    b = v.armar_cierre(STOCK_2023, _precios(PRECIOS_2023), 0.05, 200.0, None)
    b.update({"fechaCierre": "2023-03-31"})
    r = v.confirmar_cierre(2022, b["huellaStock"], "sergio", borrador_fn=lambda e: b)
    assert r["idValuacion"] == 99 and r["categorias"] == 6
    assert len(sin_bloqueo_real[0]) == 2 + 6  # baja la anterior, cabecera y 6 renglones


def test_no_confirma_dos_veces_el_mismo_cierre(sin_bloqueo_real, monkeypatch):
    from src.db import connection

    monkeypatch.setattr(connection, "fetch_one", lambda *a, **k: {"estado": "Confirmada"})
    with pytest.raises(v.YaConfirmada):
        v.confirmar_cierre(2022, "h", "sergio", borrador_fn=lambda e: pytest.fail("no debe recalcular"))
    assert sin_bloqueo_real == []
