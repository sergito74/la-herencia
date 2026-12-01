"""Verifica que la baja de stock existente pueda participar de un rollback externo."""

import os
import runpy
from contextlib import closing
from datetime import date

import pyodbc
from pytest import MonkeyPatch

os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_052_SANIDAD_INEXISTENTE'
os.environ['LA_HERENCIA_LOCALDB_052'] = 'LaHerenciaCodex052BajaPrereq'
suite = runpy.run_path('tests/localdb/test_ganaderia_e2_localdb.py')
with closing(pyodbc.connect(suite['_cs']('master'), autocommit=True)) as master:
    assert tuple(master.execute("SELECT CONVERT(int, SERVERPROPERTY('IsLocalDB')), "
                                "(SELECT COUNT(*) FROM sys.databases WHERE database_id > 4)").fetchone()) == (1, 0)

from src.db import connection
from src.features.remitos import stock_repo


class InducedFailure(Exception):
    pass


with MonkeyPatch.context() as patch:
    suite['localdb'].__wrapped__(patch)
    sql = suite['_sql']
    sql('CREATE TABLE dbo.Stock_Bajas (IdBaja int IDENTITY PRIMARY KEY, Fecha date, Motivo nvarchar(60), '
        'Detalle nvarchar(300), IdRubro int, IdCentro int)')
    sql('CREATE TABLE dbo.Stock_Bajas_Detalle (IdBaja int REFERENCES dbo.Stock_Bajas(IdBaja), '
        'IdProducto int, Cantidad decimal(12,3))')
    patch.setattr(stock_repo, 'opciones_bajas', lambda: {'rubros': [{'idRubro': 9}], 'centros': [{'idCentro': 2}]})
    patch.setattr(stock_repo, '_existencia', lambda product: 10)
    patch.setattr(stock_repo.catalogo, 'existe_producto', lambda product: True)
    patch.setattr(stock_repo, 'unidades_base', lambda: {7: 'L'})
    patch.setattr(stock_repo, 'equivalencias', lambda: {(7, 'ENVASE'): 2})
    data = {'fecha': date(2026, 11, 27), 'motivo': 'Deterioro', 'idRubro': 9, 'idCentro': 2,
            'renglones': [{'idProducto': 7, 'cantidad': 1.5, 'unidad': 'ENVASE'}]}

    try:
        with connection.ganaderia_transaction('sanidad'):
            low_id = stock_repo.crear_baja(data)
            own = connection.fetch_one('SELECT Cantidad AS cantidad FROM dbo.Stock_Bajas_Detalle WHERE IdBaja = ?', (low_id,))
            assert own['cantidad'] == 3
            raise InducedFailure
    except InducedFailure:
        pass
    assert sql('SELECT COUNT(*) FROM dbo.Stock_Bajas')[0][0] == 0
    assert sql('SELECT COUNT(*) FROM dbo.Stock_Bajas_Detalle')[0][0] == 0

    with connection.ganaderia_transaction('sanidad'):
        committed = stock_repo.crear_baja(data)
    assert tuple(sql('SELECT b.IdCentro, d.Cantidad FROM dbo.Stock_Bajas b '
                     'JOIN dbo.Stock_Bajas_Detalle d ON b.IdBaja=d.IdBaja WHERE b.IdBaja=?', (committed,))[0]) == (2, 3)
    print('Baja existente: convierte 1,5 envases en 3 unidades base. Rollback externo revierte cabecera y detalle.')
