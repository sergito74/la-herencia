"""Control independiente de vista previa, confirmación e historial de FR-006."""

import os
import runpy
from contextlib import closing

import pyodbc
from pytest import MonkeyPatch

os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_013_INEXISTENTE'
os.environ['LA_HERENCIA_LOCALDB_013'] = 'LaHerenciaCodexT031FR006'
os.environ['T031_CORREGIDO'] = '1'
suite = runpy.run_path('tests/localdb/test_carga_resumenes_013_localdb.py')
with closing(pyodbc.connect(suite['_cs']('master'), autocommit=True)) as master:
    assert tuple(master.execute("SELECT CONVERT(int, SERVERPROPERTY('IsLocalDB')), "
                                "(SELECT COUNT(*) FROM sys.databases WHERE database_id > 4)").fetchone()) == (1, 0)

samples = runpy.run_path('../auditoria/t031-controles.py')
with MonkeyPatch.context() as patch:
    suite['db'].__wrapped__(patch)
    client = suite['client'].__wrapped__(patch)
    query = suite['_sql']
    for bank, filename, payload, table in (
        ('galicia', 't031.xlsx', samples['raw'].getvalue(), '[Movimientos Galicia]'),
        ('bna', 't031.xls', samples['bna'], '[Movimientos BNA]'),
    ):
        files = {'archivo': (filename, payload)}
        preview = client.post('/api/tesoreria/excel/previsualizar-confirmacion', files=files)
        assert preview.status_code == 200, preview.text
        assert preview.json()['resumen'] == samples['resumen_esperado'], preview.text
        assert query(f'SELECT COUNT(*) FROM dbo.{table}')[0][0] == 0
        confirmed = client.post('/api/tesoreria/excel/confirmar', files=files)
        assert confirmed.status_code == 200, confirmed.text
        expected = {'insertados': 1, 'omitidosDuplicado': 0, 'omitidosIncompletos': 2}
        assert {key: confirmed.json()[key] for key in expected} == expected, confirmed.text
        history = client.get(f'/api/tesoreria/{bank}/cargas')
        assert history.status_code == 200, history.text
        item, = history.json()['items']
        assert {key: item[key] for key in expected} == expected, item
        assert query(f'SELECT COUNT(*) FROM dbo.{table}')[0][0] == 1
        assert query('SELECT COUNT(*) FROM dbo.CargasResumenBancario_Movimientos '
                     'WHERE Banco = ?', (bank,))[0][0] == 1
        print(f'{bank}: vista previa, confirmación, historial y persistencia correctos')
