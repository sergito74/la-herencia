"""052 etapa 2 contra SQL Server real en una instancia PRIVADA de LocalDB (FR-027). Solo datos sintéticos.

Se salta si no se define `LA_HERENCIA_LOCALDB_052`. Antes de cargar el esquema verifica que la instancia sea LocalDB
y que la base `WC` de esa instancia no tenga tablas ajenas a la prueba; usa archivos .mdf propios en %TEMP%.
Nunca se conecta a WC de producción: reemplaza `connection.CONNECTION_STRING` por `(localdb)\\<instancia>`.

    sqllocaldb create LaHerencia052E2 && sqllocaldb start LaHerencia052E2
    $env:LA_HERENCIA_LOCALDB_052 = "LaHerencia052E2"
    python -m pytest -q tests/localdb/test_ganaderia_e2_localdb.py
"""

from __future__ import annotations

import os

import pyodbc
import pytest

INSTANCIA = os.environ.get("LA_HERENCIA_LOCALDB_052")
pytestmark = pytest.mark.skipif(not INSTANCIA, reason="definir LA_HERENCIA_LOCALDB_052 (instancia LocalDB privada)")
DRIVER = "ODBC Driver 17 for SQL Server"

# Tablas que crea esta prueba: lo único que puede haber en la base antes de empezar.
PROPIAS = {"GanCategoria"}


def _cs(base: str) -> str:
    return f"Driver={{{DRIVER}}};Server=(localdb)\\{INSTANCIA};Database={base};Trusted_Connection=Yes"


def _sql(sql: str, params: tuple = ()):
    conn = pyodbc.connect(_cs("WC"), autocommit=True)
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else None
    finally:
        conn.close()


def _tablas() -> set[str]:
    return {r[0] for r in _sql("SELECT name FROM sys.tables")}


@pytest.fixture
def localdb(monkeypatch):
    from scripts import ganaderia_tablas_20261125 as e1
    from scripts import ganaderia_tablas_e2_20261127 as e2
    from src.db import connection

    master = pyodbc.connect(_cs("master"), autocommit=True)
    cur = master.cursor()
    assert cur.execute("SELECT CAST(SERVERPROPERTY('IsLocalDB') AS int)").fetchone()[0] == 1
    if cur.execute("SELECT DB_ID('WC')").fetchone()[0] is None:
        carpeta = os.path.join(os.environ.get("TEMP", "."), f"laherencia-localdb-052-{INSTANCIA}")
        os.makedirs(carpeta, exist_ok=True)
        mdf, ldf = (os.path.join(carpeta, n) for n in ("WC052.mdf", "WC052_log.ldf"))
        cur.execute(f"CREATE DATABASE WC ON (NAME = WC052, FILENAME = '{mdf}') LOG ON (NAME = WC052_log, FILENAME = '{ldf}')")
    master.close()
    ajenas = _tablas() - PROPIAS - set(e2.TABLAS)
    assert not ajenas, f"La base WC de la instancia tiene tablas ajenas a la prueba: {sorted(ajenas)}"
    # Esquema limpio en cada prueba: primero las tablas E2 (dependen de GanCategoria), en orden inverso.
    for t in reversed(list(e2.TABLAS)):
        _sql(f"IF OBJECT_ID('dbo.{t}') IS NOT NULL DROP TABLE dbo.[{t}]")
    _sql("IF OBJECT_ID('dbo.GanCategoria') IS NOT NULL DROP TABLE dbo.GanCategoria")
    _sql(e1.TABLAS["GanCategoria"])
    for nombre, tipo, sexo, ev, kg, orden, _sig, repr_ in e1.CATEGORIAS:
        _sql("INSERT INTO dbo.GanCategoria (Nombre, IdTipoHacienda, Sexo, CoefEV, PesoTipicoKg, Orden, EsReproductor) "
             "VALUES (?, ?, ?, ?, ?, ?, ?)", (nombre, tipo, sexo, ev, kg, orden, repr_))
    monkeypatch.setattr(connection, "CONNECTION_STRING", _cs("WC"))
    assert "(localdb)" in connection.CONNECTION_STRING.lower() and connection.DATABASE == "WC"
    return e2


def _aplicar(e2) -> None:
    conn = pyodbc.connect(_cs("WC"), autocommit=False)
    try:
        e2.aplicar(conn.cursor())
        conn.commit()
    finally:
        conn.close()


def test_t045_ddl_idempotente_dos_corridas(localdb):
    _aplicar(localdb)
    _aplicar(localdb)  # segunda corrida: no falla ni duplica
    assert set(localdb.TABLAS) <= _tablas()
    assert _sql("SELECT COUNT(*) FROM dbo.GanPrecioFuenteMapa")[0][0] == len(localdb.MAPA)


def test_t045_restricciones(localdb):
    _aplicar(localdb)
    with pytest.raises(pyodbc.IntegrityError):  # Estado fuera de la lista
        _sql("INSERT INTO dbo.GanValuacionCierre (Ejercicio, FechaCierre, Estado, Origen) VALUES (2025, '2026-03-31', 'X', 'Calculada')")
    _sql("INSERT INTO dbo.GanValuacionCierre (Ejercicio, FechaCierre, Estado, Origen) VALUES (2025, '2026-03-31', 'Borrador', 'Calculada')")
    with pytest.raises(pyodbc.IntegrityError):  # una sola vigente por ejercicio
        _sql("INSERT INTO dbo.GanValuacionCierre (Ejercicio, FechaCierre, Estado, Origen) VALUES (2025, '2026-03-31', 'Borrador', 'Calculada')")
    _sql("INSERT INTO dbo.GanValuacionCierre (Ejercicio, FechaCierre, Estado, Origen, Vigente) VALUES (2025, '2026-03-31', 'Borrador', 'Calculada', 0)")
    with pytest.raises(pyodbc.IntegrityError):  # misma página leída dos veces
        for _ in range(2):
            _sql("INSERT INTO dbo.GanPrecioCierreFuente (Fuente, FechaDesde, FechaHasta, FechaLectura, Huella, Contenido) "
                 "VALUES ('Cañuelas', '2026-03-01', '2026-03-31', SYSDATETIME(), REPLICATE('a', 64), 0x00)")
