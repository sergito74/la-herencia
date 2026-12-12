"""056 T007: transacción de la integración de pagos (lectura + escritura en la misma conexión), con conexión falsa."""

import pytest

from src.db import connection


class Cursor:
    def __init__(self, log):
        self.log, self.description, self.rowcount = log, None, 1

    def execute(self, sql, params=()):
        self.log.append((sql.split()[0] if "sp_getapplock" not in sql else "APPLOCK", params))
        self.description = [("r",)] if ("sp_getapplock" in sql or sql.startswith("SELECT")) else None
        return self

    def nextset(self):
        return False

    def fetchone(self):
        return (0,)

    def fetchall(self):
        return [(1,)]


class Conn:
    def __init__(self, log):
        self.log, self.cerrada = log, False

    def cursor(self):
        return Cursor(self.log)

    def close(self):
        self.cerrada = True


class Registro(list):
    conexiones: list


@pytest.fixture
def log(monkeypatch):
    registro = Registro()
    conexiones: list = []

    def conectar(*a, **k):
        conexiones.append(Conn(registro))
        return conexiones[-1]

    monkeypatch.setattr(connection.pyodbc, "connect", conectar)
    monkeypatch.setattr(connection, "_assert_target_is_wc", lambda: None)
    registro.conexiones = conexiones
    return registro


def test_bloqueos_en_orden_y_lectura_en_la_misma_conexion(log):
    with connection.integracion_pagos_transaction():
        connection.fetch_all("SELECT 1 AS r")
        connection.execute_write("UPDATE dbo.OrdenesPago SET Estado='Pagada' WHERE IdOrdenPago=?", (1,))
    assert len(log.conexiones) == 1
    pasos = [p[0] for p in log]
    assert pasos[:3] == ["BEGIN", "APPLOCK", "APPLOCK"]
    assert [p[1][0] for p in log if p[0] == "APPLOCK"] == ["LaHerencia:conciliacion-documental", "LaHerencia:integracion-pagos"]
    assert pasos[-1] == "COMMIT"


def test_error_revierte_todo(log):
    with pytest.raises(RuntimeError), connection.integracion_pagos_transaction():
        connection.execute_write("UPDATE dbo.OrdenesPago SET Estado='Pagada' WHERE IdOrdenPago=?", (1,))
        raise RuntimeError("falla")
    assert log[-1][0] == "IF" and "COMMIT" not in [p[0] for p in log]


def test_dentro_de_una_conciliacion_se_suma_a_su_transaccion(log):
    with connection.reconciliation_transaction(), connection.integracion_pagos_transaction():
        connection.fetch_one("SELECT 1 AS r")
    assert len(log.conexiones) == 1
    assert [p[0] for p in log].count("BEGIN") == 1
