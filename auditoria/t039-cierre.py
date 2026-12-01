"""Contraste de concurrencia y trazabilidad HTTP de T039 en LocalDB privada."""

import os
import runpy
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from datetime import date
from threading import Barrier

import pyodbc
from pytest import MonkeyPatch

os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_013_INEXISTENTE'
os.environ['LA_HERENCIA_LOCALDB_013'] = 'LaHerenciaCodexT039CierreFinal'
suite = runpy.run_path('tests/localdb/test_carga_resumenes_013_localdb.py')
with closing(pyodbc.connect(suite['_cs']('master'), autocommit=True)) as master:
    assert tuple(master.execute("SELECT CONVERT(int, SERVERPROPERTY('IsLocalDB')), "
                                "(SELECT COUNT(*) FROM sys.databases WHERE database_id > 4)").fetchone()) == (1, 0)

from src.features.tesoreria import confirmacion_carga, extractos_pdf

with MonkeyPatch.context() as patch:
    db = suite['db'].__wrapped__(patch)
    reader = suite['lector_bna'].__wrapped__(patch)
    pdf_fixture = suite['sin_canjes'].__wrapped__(patch)
    suite['test_t039_excel_y_pdf_en_paralelo_mismo_movimiento'](db, reader, pdf_fixture)
    rows = suite['_sql']('SELECT CantidadCargados, CantidadOmitidosDuplicado '
                         'FROM dbo.CargasResumenBancario ORDER BY CantidadCargados')
    assert [tuple(row) for row in rows] == [(0, 1), (1, 0)]
    assert suite['_escalar']('SELECT COUNT(*) FROM dbo.CargasResumenBancario_Movimientos') == 1
    print('Control positivo: con bloqueo, un movimiento y un vínculo, dos historiales.')

with MonkeyPatch.context() as patch:
    suite['db'].__wrapped__(patch)
    suite['sin_canjes'].__wrapped__(patch)
    barrier = Barrier(2, timeout=15)
    original = confirmacion_carga.emparejar

    def after_read(*args, **kwargs):
        result = original(*args, **kwargs)
        barrier.wait()
        return result

    patch.setattr(confirmacion_carga, 'emparejar', after_read)
    patch.setattr(confirmacion_carga, 'bank_statement_import_transaction', lambda banco: nullcontext())
    xlsx = suite['_xlsx_gal_saldo']([(date(2026, 11, 20), 'Transferencia', 100, None, 5000)])
    pdf = [suite['_mov_gal_pdf'](20, 100, 5000, 'Transferencia')]
    with ThreadPoolExecutor(max_workers=2) as executor:
        excel_future = executor.submit(confirmacion_carga.confirmar_carga, 'galicia', 'auditoria.xlsx', xlsx)
        pdf_future = executor.submit(extractos_pdf._confirmar_pdf_en_transaccion,
                                     'galicia', 'auditoria.pdf', pdf, 'b' * 64)
        assert excel_future.result(timeout=25)['insertados'] == 1
        assert pdf_future.result(timeout=25)['grabados'] == 1
    assert suite['_escalar']('SELECT COUNT(*) FROM dbo.[Movimientos Galicia]') == 2
    assert suite['_escalar']('SELECT COUNT(*) FROM dbo.CargasResumenBancario_Movimientos') == 2
    print('Control negativo: sin bloqueo, ambas vías insertaron el mismo movimiento.')

with MonkeyPatch.context() as patch:
    suite['db'].__wrapped__(patch)
    suite['sin_canjes'].__wrapped__(patch)
    client = suite['client'].__wrapped__(patch)
    suite['_sql']("INSERT dbo.[Movimientos Galicia] (Fecha, [Descripción], [Débitos], Saldo) "
                  "VALUES ('2026-11-20','Historico',100,NULL)")
    pdf = [suite['_mov_gal_pdf'](20, 100, None, 'IMPORTADO T039')]
    result = suite['_pdf_tx']('galicia', 'auditoria.pdf', pdf, 'c' * 64)
    assert result['nuevos'][0]['fundamento']
    history = client.get('/api/tesoreria/galicia/cargas')
    listed = client.get('/api/tesoreria/galicia/movimientos', params={
        'fechaDesde': '2026-11-20', 'fechaHasta': '2026-11-20',
    })
    assert history.status_code == listed.status_code == 200, (history.text, listed.text)
    load, = history.json()['items']
    assert load['idCarga'] == result['idCarga'] and load['origen'] == 'pdf', load
    items = listed.json()['items']
    imported, = (item for item in items if item['descripcion'] == 'IMPORTADO T039')
    historic, = (item for item in items if item['descripcion'] == 'Historico')
    assert imported['idCarga'] == result['idCarga']
    assert imported['fundamento'] == result['nuevos'][0]['fundamento']
    assert historic['idCarga'] is None and historic['fundamento'] is None
    print('HTTP: historial y listado conservan origen, vínculo y fundamento de la carga PDF.')
