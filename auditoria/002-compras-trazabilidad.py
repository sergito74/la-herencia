"""Comprueba la trazabilidad inversa de Compras con identificadores sintéticos."""

import os
import runpy
from contextlib import closing

import pyodbc
from pytest import MonkeyPatch

os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_002_INEXISTENTE'
os.environ['LA_HERENCIA_LOCALDB_013'] = 'LaHerenciaCodexCompras002'
suite = runpy.run_path('tests/localdb/test_carga_resumenes_013_localdb.py')
with closing(pyodbc.connect(suite['_cs']('master'), autocommit=True)) as master:
    assert tuple(master.execute("SELECT CONVERT(int, SERVERPROPERTY('IsLocalDB')), "
                                "(SELECT COUNT(*) FROM sys.databases WHERE database_id > 4)").fetchone()) == (1, 0)

with MonkeyPatch.context() as patch:
    suite['db'].__wrapped__(patch)
    client = suite['client'].__wrapped__(patch)
    sql = suite['_sql']
    sql('CREATE TABLE dbo.MayorSintetico (Origen varchar(30), IdOrigen int, Documento varchar(30), '
        'Fecha date, Deuda money, Credito money)')
    sql('CREATE VIEW dbo.vw_MovimientosCuenta_Base AS SELECT * FROM dbo.MayorSintetico')
    sql("INSERT dbo.MayorSintetico VALUES ('Compras',81,'F-AUD','2026-11-20',10000,0), "
        "('Galicia',81,'PAGO-AJENO','2026-11-26',0,4000), "
        "('Galicia',82,'SIN-COMPRA','2026-11-26',0,500)")
    for purchase_id, expected_documents in ((81, ['F-AUD', 'PAGO-AJENO']), (82, ['SIN-COMPRA']), (83, [])):
        response = client.get(f'/api/compras/{purchase_id}/trazabilidad')
        assert response.status_code == 200, response.text
        assert response.json()['idCompra'] == purchase_id
        documents = [row['documento'] for row in response.json()['movimientos']]
        assert documents == expected_documents, response.text
        print(f'Compra {purchase_id}: {documents}')
