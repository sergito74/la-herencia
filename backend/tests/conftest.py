"""Fixtures SQL sintéticas para pruebas de la vista de cuentas corrientes."""
import os
import re
from contextlib import closing
from pathlib import Path

import pyodbc
import pytest


ESQUEMA = Path(__file__).with_name("localdb") / "vista_cuenta_tarjetas_fixture.sql"
VISTA = ESQUEMA.parents[2] / "scripts" / "vista_base_anterior_usd_20261021.sql"


@pytest.fixture
def consulta_vista_cuenta():
    instancia = os.environ.get("LA_HERENCIA_LOCALDB_034")
    if not instancia:
        pytest.skip("definir LA_HERENCIA_LOCALDB_034 con una instancia LocalDB privada")
    assert re.fullmatch(r"LaHerencia[\w-]+", instancia, flags=re.ASCII)
    cadena = (
        f"Driver={{ODBC Driver 17 for SQL Server}};Server=(localdb)\\{instancia};"
        "Database=tempdb;Trusted_Connection=Yes"
    )
    with closing(pyodbc.connect(cadena, autocommit=False)) as conexion:
        cursor = conexion.cursor()
        try:
            assert tuple(cursor.execute(
                "SELECT CAST(SERVERPROPERTY('IsLocalDB') AS int), DB_NAME()"
            ).fetchone()) == (1, "tempdb")
            cursor.execute(ESQUEMA.read_text(encoding="utf-8-sig"))
            cursor.execute(VISTA.read_text(encoding="utf-8-sig"))

            def ejecutar(sql, params=()):
                cursor.execute(sql, params)
                if cursor.description is None:
                    return []
                columnas = [columna[0] for columna in cursor.description]
                return [dict(zip(columnas, fila)) for fila in cursor.fetchall()]

            yield ejecutar
        finally:
            conexion.rollback()


