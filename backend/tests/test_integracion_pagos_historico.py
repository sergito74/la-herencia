"""056 T038: el histórico aplica por cuenta y revierte la cuenta si su saldo cambia."""
from contextlib import contextmanager
from decimal import Decimal as D

import pytest

from src.features.integracion_pagos import historico as h


@pytest.fixture
def base(monkeypatch):
    estado = {"registrados": [], "saldos": {}}

    @contextmanager
    def tx():
        yield

    monkeypatch.setattr(h, "integracion_pagos_transaction", tx)
    monkeypatch.setattr(h, "_contacto", lambda m, i: 10 if i < 100 else 20)
    monkeypatch.setattr(h.propagacion, "registrar", lambda o, d, u: estado["registrados"].append((o.id_movimiento, d)))
    import src.features.vinculos.backup as b
    monkeypatch.setattr(b, "backup_verificado", lambda n: "respaldo.bak")
    return estado


def _plan(*casos):
    return {"casos": [{"medio": "galicia", "id": i, "estado": e, "imputaciones": imp, "orden": None, "idMedio": None}
                      for i, e, imp in casos]}


def test_solo_aplica_decisiones_aplicar(base, monkeypatch):
    monkeypatch.setattr(h, "_saldo", lambda c: D("5"))
    r = h.aplicar(_plan((1, "Aplicada (imputa facturas)", [[7, 10.0]]), (2, "Propuesta", [[8, 5.0]]),
                       (3, "Pendiente", [])), "Sergio")
    assert [m for m, _ in base["registrados"]] == [1] and r["hechas"][0]["importe"] == 10.0


def test_cuenta_que_cambia_de_saldo_queda_a_verificar(base, monkeypatch):
    saldos = iter([D("5"), D("6"), D("1"), D("1")])
    monkeypatch.setattr(h, "_saldo", lambda c: next(saldos))
    r = h.aplicar(_plan((1, "Aplicada (imputa facturas)", [[7, 10.0]]), (150, "Aplicada (imputa facturas)", [[9, 3.0]])),
                  "Sergio")
    assert [x["idContacto"] for x in r["aVerificar"]] == [10] and [x["idContacto"] for x in r["hechas"]] == [20]
