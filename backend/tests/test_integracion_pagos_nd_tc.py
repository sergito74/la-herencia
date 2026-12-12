"""056 T018 / FR-020: la ND/NC de diferencia de cambio sigue el cultivo de su factura en pesos y no suma US$."""
import pytest

from src.features.integracion_pagos import nd_tc
from src.features.resultado_cultivo import costos


def test_regla_usd_no_suma_dolares_si_ajusta_tc():
    sql = costos._USD_SQL
    assert "Ajusta Tipo Cambio" in sql and sql.rstrip().endswith("ELSE 0 END")


class Base:
    def __init__(self, nota, facturas, relacionadas=()):
        self.nota, self.facturas, self.rel, self.escrito = nota, facturas, set(relacionadas), []

    def fetch_one(self, sql, p):
        return self.nota

    def fetch_all(self, sql, p):
        if "CompraDocumentosRelacionados" in sql:
            return [{"id": i} for i in self.rel]
        return [{"id": i} for i in p[:-1] if i in self.facturas]

    def execute_write(self, sql, p):
        self.escrito.append(sql.split()[0])
        if sql.startswith("INSERT"):
            self.rel.add(p[1])


@pytest.fixture
def base(monkeypatch):
    def armar(**k):
        b = Base(**k)
        for n in ("fetch_one", "fetch_all", "execute_write"):
            monkeypatch.setattr(nd_tc, n, getattr(b, n))
        return b
    return armar


def test_confirmar_marca_y_relaciona(base):
    b = base(nota={"c": 226, "tipo": "Nota de Débito", "ajusta": 1}, facturas={10, 11})
    assert nd_tc.confirmar(1, [10, 11]) == []
    assert b.escrito == ["UPDATE", "INSERT", "INSERT"] and b.rel == {10, 11}


def test_no_relaciona_facturas_de_otro_proveedor(base):
    b = base(nota={"c": 226, "tipo": "Nota de Débito"}, facturas={10})
    with pytest.raises(ValueError, match="mismo proveedor"):
        nd_tc.confirmar(1, [10, 99])
    assert b.escrito == []


def test_sin_relacion_se_informa(base):
    base(nota={"tipo": "Nota de Crédito", "ajusta": 1}, facturas=set())
    assert any("no puede seguir su reparto" in f for f in nd_tc.faltantes(1))
