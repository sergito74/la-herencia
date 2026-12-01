"""Cálculo de compras particulares sobre filas sintéticas en LocalDB privada."""
from contextlib import closing
import os
import re

import pyodbc
import pytest

from src.features.compras import particular


@pytest.fixture
def compras_sinteticas(monkeypatch):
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
            cursor.execute("""
                CREATE TABLE dbo.vw_Compras_ImporteDocumento (IdDeuda int, ImporteDocumento money);
                CREATE TABLE dbo.Det_Compras (
                    IdCompra int, Cantidad decimal(18,4), [Precio Unitario] money,
                    IVA decimal(8,4), [Producto/Servicio] varchar(50)
                );
                INSERT dbo.vw_Compras_ImporteDocumento VALUES (1, 0), (2, 0), (3, 600), (4, 200), (5, 300);
                INSERT dbo.Det_Compras VALUES
                    (1, -1, 1000, 21, 'Compra particular'),
                    (2, 1, -1000, 21, 'Compra particular'),
                    (3, -2, 300, NULL, 'Compra particular'),
                    (4, 1, -400, 21, 'Bonificacion comercial'),
                    (5, 1, 300, NULL, 'Compra particular');
            """)

            def fetch_one(sql, params):
                fila = cursor.execute(sql, params).fetchone()
                return dict(zip((col[0] for col in cursor.description), fila)) if fila else None

            monkeypatch.setattr(particular, "fetch_one", fetch_one)
            yield
        finally:
            conexion.rollback()


@pytest.mark.parametrize(("id_compra", "bruto", "personal"), [
    (1, 1210, 1210),
    (2, 1210, 1210),
    (3, 1200, 600),
    (4, None, None),
    (5, None, None),
    (6, None, None),
])
def test_importes_de_compra_particular(compras_sinteticas, id_compra, bruto, personal):
    assert particular.importe_bruto_compra_particular(id_compra) == bruto
    assert particular.importe_personal_compra_particular(id_compra) == personal
