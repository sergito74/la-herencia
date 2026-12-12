"""056 T006 · DDL de integración de pagos contra SQL Server real en una instancia PRIVADA de LocalDB.

Solo datos sintéticos; nunca toca `WC` de producción. Se salta si no se define `LA_HERENCIA_LOCALDB_056`.

    sqllocaldb create LaHerenciaClaude056 && sqllocaldb start LaHerenciaClaude056
    $env:LA_HERENCIA_LOCALDB_056 = "LaHerenciaClaude056"
    python -m pytest -q tests/localdb/test_integracion_pagos_ddl_localdb.py
"""

from __future__ import annotations

import os

import pyodbc
import pytest

from scripts.crear_tablas_integracion_pagos import SENTENCIAS

INSTANCIA = os.environ.get("LA_HERENCIA_LOCALDB_056")
pytestmark = pytest.mark.skipif(not INSTANCIA, reason="definir LA_HERENCIA_LOCALDB_056 (instancia LocalDB privada)")

BASE = "Prueba056"
PREVIAS = [
    "CREATE TABLE dbo.OrdenesPago_Medios (IdMedio int IDENTITY PRIMARY KEY, IdOrdenPago int, Medio nvarchar(30), "
    "Cuenta nvarchar(60), Importe decimal(18,2), Fecha date)",
    "CREATE TABLE dbo.AplicacionesPago (IdAplicacion int IDENTITY PRIMARY KEY, OrigenMovimiento varchar(30), "
    "IdMovimientoOrigen int, TipoDocumento varchar(30), IdDocumentoAplicado int, ImporteAplicado decimal(18,2), "
    "Anulada bit NOT NULL DEFAULT 0)",
]


@pytest.fixture
def cur():
    maestro = pyodbc.connect(f"Driver={{ODBC Driver 17 for SQL Server}};Server=(localdb)\\{INSTANCIA};"
                             "Database=master;Trusted_Connection=Yes", autocommit=True)
    maestro.execute(f"IF DB_ID('{BASE}') IS NOT NULL BEGIN ALTER DATABASE [{BASE}] SET SINGLE_USER WITH ROLLBACK "
                    f"IMMEDIATE; DROP DATABASE [{BASE}] END")
    maestro.execute(f"CREATE DATABASE [{BASE}]")
    conn = pyodbc.connect(f"Driver={{ODBC Driver 17 for SQL Server}};Server=(localdb)\\{INSTANCIA};"
                          f"Database={BASE};Trusted_Connection=Yes", autocommit=True)
    c = conn.cursor()
    for s in PREVIAS + SENTENCIAS + SENTENCIAS:  # dos veces: idempotente
        c.execute(s)
    yield c
    conn.close()
    maestro.execute(f"ALTER DATABASE [{BASE}] SET SINGLE_USER WITH ROLLBACK IMMEDIATE; DROP DATABASE [{BASE}]")
    maestro.close()


def _prop(c, estado="Aplicada", mov=10):
    c.execute("INSERT INTO dbo.IntegracionPropagaciones (Evento, MedioOrigen, IdMovimientoOrigen, Estado) "
              "VALUES ('conciliar-renglon', 'galicia', ?, ?)", (mov, estado))


def test_una_sola_propagacion_aplicada_por_evento_y_movimiento(cur):
    _prop(cur)
    with pytest.raises(pyodbc.IntegrityError):
        _prop(cur)
    _prop(cur, "Revertida")  # las revertidas o pendientes no cuentan
    _prop(cur, "Pendiente")
    _prop(cur, mov=11)


def test_estados_y_acciones_validos(cur):
    with pytest.raises(pyodbc.IntegrityError):
        _prop(cur, "Cuadrada")
    _prop(cur)
    with pytest.raises(pyodbc.IntegrityError):
        cur.execute("INSERT INTO dbo.IntegracionPropagacionesEfectos (IdPropagacion, Modulo, Accion, Tabla, IdRegistro) "
                    "VALUES (1, 'cuenta-corriente', 'borrar', 'AplicacionesPago', 1)")


def test_aplicaciones_partidas_siguen_permitidas(cur):
    for _ in range(2):  # sin índice único: imputaciones partidas legítimas (duplicados-vigentes.md)
        cur.execute("INSERT INTO dbo.AplicacionesPago (OrigenMovimiento, IdMovimientoOrigen, TipoDocumento, "
                    "IdDocumentoAplicado, ImporteAplicado) VALUES ('bna', 1, 'CompraDeuda', 5, 10)")
    assert cur.execute("SELECT COUNT(*) FROM dbo.AplicacionesPago").fetchone()[0] == 2
