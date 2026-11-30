"""052 T031: existencia por eventos (funciones puras de stock.py)."""

from datetime import date

import pytest

from src.features.ganaderia import stock

VACAS, TERNEROS, TERNERAS, VAQ = 11, 2, 1, 5
SAN_JUSTO = 5671


def _rec(fecha, detalle, est=1, i=1):
    return {"id": i, "fecha": fecha, "establecimiento": est, "origen": "Recuento",
            "detalle": [{"categoria": c, "dueno": du, "cabezas": n} for c, du, n in detalle]}


def _mov(fecha, tipo, cat, cab, est=1, **kw):
    return {"fecha": fecha, "tipo": tipo, "categoria": cat, "cabezas": cab, "establecimiento": est, "dueno": None, **kw}


def test_recuento_mas_venta_y_nacimiento():
    rec = [_rec(date(2026, 4, 1), [(VACAS, None, 100), (TERNEROS, None, 10)])]
    movs = [_mov(date(2026, 5, 1), "Venta", VACAS, 2), _mov(date(2026, 9, 1), "Nacimiento", TERNEROS, 30),
            _mov(date(2027, 1, 1), "Venta", VACAS, 50)]
    st = stock.existencia(rec, movs, date(2026, 10, 1), [1])[1]["stock"]
    assert st[(None, VACAS)] == 98 and st[(None, TERNEROS)] == 40


def test_movimientos_anteriores_al_recuento_no_cuentan():
    rec = [_rec(date(2026, 4, 1), [(VACAS, None, 100)])]
    movs = [_mov(date(2026, 3, 1), "Venta", VACAS, 5), _mov(date(2026, 4, 1), "Muerte", VACAS, 1)]
    assert stock.existencia(rec, movs, date(2026, 5, 1), [1])[1]["stock"][(None, VACAS)] == 100


def test_diferencia_entre_recuentos_queda_sin_explicar():
    rec = [_rec(date(2026, 4, 1), [(VACAS, None, 100)]), _rec(date(2026, 10, 1), [(VACAS, None, 95)], i=2)]
    movs = [_mov(date(2026, 5, 1), "Venta", VACAS, 2)]
    r = stock.existencia(rec, movs, date(2026, 10, 2), [1])[1]
    assert r["stock"][(None, VACAS)] == 95
    assert r["sinExplicar"] == {(None, VACAS): -3}


def test_terceros_separados_de_la_propia():
    rec = [_rec(date(2026, 10, 15), [(VAQ, None, 30), (VAQ, SAN_JUSTO, 70)])]
    st = stock.existencia(rec, [], date(2026, 11, 1), [1])[1]["stock"]
    assert st[(None, VAQ)] == 30 and st[(SAN_JUSTO, VAQ)] == 70


def test_cambio_de_categoria_y_traslado():
    rec = [_rec(date(2026, 4, 1), [(TERNERAS, None, 50)]), _rec(date(2026, 4, 1), [], est=2, i=2)]
    movs = [_mov(date(2026, 6, 1), "CambioCategoria", TERNERAS, 20, categoriaDestino=VAQ),
            _mov(date(2026, 7, 1), "Traslado", VAQ, 5, establecimientoDestino=2)]
    r = stock.existencia(rec, movs, date(2026, 8, 1), [1, 2])
    assert r[1]["stock"][(None, TERNERAS)] == 30 and r[1]["stock"][(None, VAQ)] == 15
    assert r[2]["stock"][(None, VAQ)] == 5


def test_salida_que_deja_negativo_se_detecta():
    rec = [_rec(date(2026, 4, 1), [(VACAS, None, 3)])]
    nuevo = _mov(date(2026, 5, 1), "Muerte", VACAS, 4)
    assert stock.faltantes(rec, [], nuevo)[0]["existencia"] == -1
    assert stock.faltantes(rec, [], _mov(date(2026, 5, 1), "Muerte", VACAS, 3)) == []


def test_salida_que_deja_negativo_un_movimiento_posterior():
    rec = [_rec(date(2026, 4, 1), [(VACAS, None, 10)])]
    movs = [_mov(date(2026, 9, 1), "Venta", VACAS, 8)]
    assert stock.faltantes(rec, movs, _mov(date(2026, 5, 1), "Muerte", VACAS, 3))


def test_ajuste_sin_motivo_es_rechazado():
    with pytest.raises(stock.MotivoFaltante):
        stock.registrar_movimiento({"tipo": "AjusteRecuento", "cabezas": -2, "categoria": VACAS, "fecha": date.today(),
                                    "establecimiento": 1, "motivo": "  "}, None)


def test_venta_no_se_carga_a_mano():
    with pytest.raises(ValueError):
        stock.registrar_movimiento({"tipo": "Venta", "cabezas": 2, "categoria": VACAS, "fecha": date.today(),
                                    "establecimiento": 1}, None)


ORIGEN = {12: [11], 8: [4, 2], 4: [2]}  # vacas preñadas ← vacas; novillos ← novillitos ← terneros


def test_venta_de_subcategoria_sale_de_la_categoria_contada():
    rec = [_rec(date(2026, 4, 1), [(VACAS, None, 100), (TERNEROS, None, 50)])]
    movs = [_mov(date(2026, 5, 1), "Venta", 12, 40), _mov(date(2026, 6, 1), "Venta", 8, 30)]
    st = stock.existencia(rec, movs, date(2026, 7, 1), [1], ORIGEN)[1]["stock"]
    assert st[(None, VACAS)] == 60 and st[(None, TERNEROS)] == 20
    assert st.get((None, 12), 0) == 0 and st.get((None, 8), 0) == 0


def test_sin_recuento_no_hay_existencia():
    movs = [_mov(date(2015, 5, 1), "Venta", VACAS, 40)]
    assert stock.existencia([], movs, date(2015, 7, 1), [1])[1]["stock"] == {}


def test_recuento_posterior_cercano_manda():
    rec = [_rec(date(2025, 4, 5), [(VACAS, None, 100)]), _rec(date(2026, 4, 9), [(VACAS, None, 120)], i=2)]
    movs = [_mov(date(2026, 4, 2), "Venta", VACAS, 3)]
    st = stock.existencia(rec, movs, date(2026, 3, 31), [1])[1]["stock"]
    assert st[(None, VACAS)] == 123  # 120 contadas + las 3 vendidas después del cierre


def test_stock_y_recuento_preservan_duenos_terceros_distintos_misma_categoria(monkeypatch):
    """052 T083 / TEC-028: stock() expone idDueno por cada dueño de terceros y registrar_recuento guarda
    por separado 12 propias, 5 de un cliente y 3 de otro en la misma categoría, sin asumir un contacto fijo."""
    from src.db import connection

    cats = {VACAS: {"id": VACAS, "nombre": "Vacas", "peso": 480.0, "ev": 1.0, "orden": 10, "sexo": "H"}}
    ests = {2: "Campo Sur"}
    recs = [_rec(date(2026, 10, 1), [(VACAS, None, 12), (VACAS, 81, 5), (VACAS, 82, 3)], est=2)]

    monkeypatch.setattr(stock, "_catalogos", lambda: (cats, ests))
    monkeypatch.setattr(stock, "_recuentos_db", lambda: recs)
    monkeypatch.setattr(stock, "_movimientos_db", lambda incluir_anulados=False: [])
    monkeypatch.setattr(stock, "_nombres_contactos", lambda ids: {81: "Cliente Norte", 82: "Cliente Sur"})

    res = stock.stock(date(2026, 11, 1), establecimiento=2, dueno="todos")
    filas = [(f["idCategoria"], f["dueno"], f["idDueno"], f["duenoNombre"], f["cabezas"]) for f in res["categorias"]]
    assert filas == [
        (VACAS, "De terceros", 81, "Cliente Norte", 5),
        (VACAS, "De terceros", 82, "Cliente Sur", 3),
        (VACAS, "Propia", None, None, 12),
    ]

    capturados = []

    def fake_tx(stmts):
        resultados = [99]
        for s in stmts[1:]:
            sql, params = s(resultados)
            capturados.append((sql, params))
            resultados.append(1)
        return resultados

    monkeypatch.setattr(connection, "execute_write_transaction", fake_tx)
    guardado = stock.registrar_recuento(
        {
            "fecha": date(2026, 11, 1),
            "establecimiento": 2,
            "origen": "Recuento",
            "detalle": [
                {"categoria": VACAS, "dueno": None, "cabezas": 12},
                {"categoria": VACAS, "dueno": 81, "cabezas": 5},
                {"categoria": VACAS, "dueno": 82, "cabezas": 3},
            ],
        },
        "campo_test",
    )
    assert guardado == {"id": 99, "diferencias": []}
    insertados = [(params[1], params[2], params[3]) for _, params in capturados]
    assert insertados == [(VACAS, None, 12), (VACAS, 81, 5), (VACAS, 82, 3)]
