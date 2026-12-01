"""Mercado Pago como banco: conducto y pagos propios en LocalDB."""

import pytest
from src.features.tesoreria import repository


@pytest.fixture
def movimientos(monkeypatch, consulta_vista_cuenta):
    def fetch_one(sql, params):
        fila, = consulta_vista_cuenta(sql, params)
        return fila

    monkeypatch.setattr(repository, "fetch_one", fetch_one)
    monkeypatch.setattr(repository, "fetch_all", consulta_vista_cuenta)
    filas, total = repository.get_movimientos("mercado-libre", None, None, 1, 10)
    assert total == len(filas) == 4
    return filas


def test_conducto_son_pares_con_ingreso_de_dinero(movimientos):
    con = [m for m in movimientos if m["esConducto"]]
    assert {m["idMovimiento"] for m in con} == {3, 4}
    assert all(m["idOperacionPar"] == m["idOperacion"] for m in con)
    assert sum(m["importe"] for m in con) == 0  # cada par se anula


def test_pago_propio_suma_a_la_cuenta(movimientos, consulta_vista_cuenta):
    pago = [m for m in movimientos if m["idOperacion"] == 1]
    assert pago and not any(m["esConducto"] for m in pago)
    filas = consulta_vista_cuenta("SELECT Fecha, Deuda, Credito FROM dbo.vw_MovimientosCuenta_Base WHERE IdContacto = 315 AND Origen = 'Mercado Pago'")
    assert [(f["Deuda"], f["Credito"]) for f in filas] == [(0, 20)]


def test_la_vista_no_toma_los_conductos(movimientos, consulta_vista_cuenta):
    ids = {m["idMovimiento"] for m in movimientos if m["esConducto"]}
    en_vista = {f["IdOrigen"] for f in consulta_vista_cuenta("SELECT IdOrigen FROM dbo.vw_MovimientosCuenta_Base WHERE Origen = 'Mercado Pago'")}
    assert not (ids & en_vista)


def test_saldo_de_la_billetera(movimientos):
    ultimo = sorted(movimientos, key=lambda m: (m["fecha"], m["idMovimiento"]))[-1]
    assert ultimo["saldo"] == 300
