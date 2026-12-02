"""Control independiente del recorrido Excel en LocalDB privada."""

import os
import runpy
from contextlib import closing
from datetime import datetime
from time import monotonic

import pyodbc
from pytest import MonkeyPatch

os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_013_INEXISTENTE'
os.environ.setdefault('LA_HERENCIA_LOCALDB_013', 'LaHerenciaCodexT031FR006')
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
    query("ALTER TABLE dbo.[Movimientos BNA] ADD Contacto nvarchar(200) NULL")
    query("ALTER TABLE dbo.CuentasBancarias ADD NumeroCuenta nvarchar(50) NULL")
    for bank, filename, payload, table in (
        ('galicia', 't031.xlsx', samples['raw'].getvalue(), '[Movimientos Galicia]'),
        ('bna', 't031.xls', samples['bna'], '[Movimientos BNA]'),
    ):
        files = {'archivo': (filename, payload)}
        preview = client.post('/api/tesoreria/excel/previsualizar-confirmacion', files=files)
        assert preview.status_code == 200, preview.text
        assert preview.json()['resumen'] == samples['resumen_esperado'], preview.text
        assert query(f'SELECT COUNT(*) FROM dbo.{table}')[0][0] == 0
        start = monotonic()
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
        assert item['nombreArchivo'] == filename and item['fechaHoraCarga']

        listing = client.get(f'/api/tesoreria/{bank}/movimientos',
                             params={'fechaDesde': '2026-11-29', 'fechaHasta': '2026-11-29'})
        assert listing.status_code == 200, listing.text
        elapsed = monotonic() - start
        assert elapsed < 60
        movement, = listing.json()['items']
        assert movement['idCarga'] == confirmed.json()['idCarga']
        assert query(f'SELECT IdContacto FROM dbo.{table}')[0][0] is None
        id_field = 'idMovimientoBNA' if bank == 'bna' else 'idMovimiento'
        reference = client.get(f'/api/tesoreria/{bank}/movimientos/{movement[id_field]}/referencia')
        assert reference.status_code == 200, reference.text
        assert reference.json() == {'estado': 'sin_coincidencia', 'candidatas': []}

        repeated = client.post('/api/tesoreria/excel/confirmar', files=files)
        assert repeated.status_code == 200, repeated.text
        assert repeated.json()['reprocesado'] is True
        assert repeated.json()['idCarga'] == confirmed.json()['idCarga']
        assert query(f'SELECT COUNT(*) FROM dbo.{table}')[0][0] == 1
        print(f'{bank}: carga, listado en {elapsed:.2f} s, historial, referencia y reintento correctos')

    query("INSERT INTO dbo.[Movimientos Galicia] (Fecha, [Descripción], [Débitos], Saldo) "
          "VALUES ('2026-11-30', 'HISTORICA', 5, 95)")
    overlap = suite['_xlsx_gal_saldo']([
        (datetime(2026, 11, 29), 'ISO', 1, None, 100),
        (datetime(2026, 11, 30), 'HISTORICA', 5, None, 95),
        (datetime(2026, 11, 30), 'NUEVA', 2, None, 93),
    ])
    files = {'archivo': ('superpuesto.xlsx', overlap)}
    preview = client.post('/api/tesoreria/excel/previsualizar-confirmacion', files=files)
    assert preview.status_code == 200, preview.text
    assert preview.json()['resumen'] == {
        'nuevos': 1, 'omitidosDuplicado': 2, 'omitidosIncompletos': 0, 'total': 3,
    }, preview.text
    confirmed = client.post('/api/tesoreria/excel/confirmar', files=files)
    assert confirmed.status_code == 200, confirmed.text
    assert (confirmed.json()['insertados'], confirmed.json()['omitidosDuplicado']) == (1, 2)
    listing = client.get('/api/tesoreria/galicia/movimientos',
                         params={'fechaDesde': '2026-11-30', 'fechaHasta': '2026-11-30'})
    assert listing.status_code == 200, listing.text
    loads = {row['descripcion']: row['idCarga'] for row in listing.json()['items']}
    assert loads == {'HISTORICA': None, 'NUEVA': confirmed.json()['idCarga']}, loads
    print('Galicia: superposición parcial e identificación del movimiento histórico correctas')
