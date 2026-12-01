"""Controles de persistencia de PDF con datos sintéticos en LocalDB privada."""

import hashlib
import os
import runpy
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier

import pyodbc
from pytest import MonkeyPatch

os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_013_INEXISTENTE'
os.environ['LA_HERENCIA_LOCALDB_013'] = os.environ.get('T039_INSTANCIA', 'LaHerenciaCodexT039PDF')
suite = runpy.run_path('tests/localdb/test_carga_resumenes_013_localdb.py')
with closing(pyodbc.connect(suite['_cs']('master'), autocommit=True)) as master:
    assert tuple(master.execute("SELECT CONVERT(int, SERVERPROPERTY('IsLocalDB')), "
                                "(SELECT COUNT(*) FROM sys.databases WHERE database_id > 4)").fetchone()) == (1, 0)

sql = suite['_sql']
scalar = suite['_escalar']
confirm = suite['_pdf_tx']
fingerprint = hashlib.sha256(b'T039 synthetic PDF').hexdigest()


def counts():
    return tuple(scalar(f'SELECT COUNT(*) FROM dbo.{table}') for table in (
        '[Movimientos Galicia]', 'CargasResumenBancario', 'CargasResumenBancario_Movimientos',
    ))


with MonkeyPatch.context() as patch:
    suite['db'].__wrapped__(patch)
    suite['sin_canjes'].__wrapped__(patch)
    movements = [suite['_mov_gal_pdf'](20, 100, 5000, 'AUDITORIA PDF')]
    barrier = Barrier(2, timeout=15)

    def concurrent_confirm(name):
        barrier.wait()
        return confirm('galicia', name, movements, fingerprint)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(concurrent_confirm, ('original.pdf', 'renombrado.pdf')))
    original, replay = sorted(results, key=lambda result: result['reprocesado'])
    assert original['reprocesado'] is False
    assert replay == {**original, 'reprocesado': True}
    assert counts() == (1, 1, 1)
    print('PDF concurrente renombrado: una carga, un movimiento y un vínculo.')

with MonkeyPatch.context() as patch:
    suite['db'].__wrapped__(patch)
    suite['sin_canjes'].__wrapped__(patch)
    sql("ALTER TABLE dbo.CargasResumenBancario_Movimientos ADD CONSTRAINT CK_T039_Bloqueo "
        "CHECK (Banco <> 'Galicia')")
    try:
        confirm('galicia', 'original.pdf', movements, fingerprint)
    except pyodbc.IntegrityError as error:
        assert 'CK_T039_Bloqueo' in str(error), error
    else:
        raise AssertionError('La restricción de prueba debió impedir el vínculo')
    assert counts() == (0, 0, 0)
    sql('ALTER TABLE dbo.CargasResumenBancario_Movimientos DROP CONSTRAINT CK_T039_Bloqueo')
    original = confirm('galicia', 'reintento.pdf', movements, fingerprint)
    assert original['reprocesado'] is False and original['grabados'] == 1
    assert counts() == (1, 1, 1)
    assert confirm('galicia', 'otra-vez.pdf', movements, fingerprint) == {**original, 'reprocesado': True}
    assert counts() == (1, 1, 1)
    print('PDF tras reversión: el reintento completó una carga; la repetición no escribió.')

with MonkeyPatch.context() as patch:
    suite['db'].__wrapped__(patch)
    suite['sin_canjes'].__wrapped__(patch)
    from datetime import date
    from src.features.tesoreria import confirmacion_carga

    confirm('galicia', 'previo.pdf', [suite['_mov_gal_pdf'](20, 100, None, 'HISTORICO')], fingerprint)
    xlsx = suite['_xlsx_gal_saldo']([(date(2026, 11, 20), 'AUDITORIA XLSX', 100, None, 5000)])
    barrier = Barrier(2, timeout=15)

    def concurrent_excel(name):
        barrier.wait()
        return confirmacion_carga.confirmar_carga('galicia', name, xlsx)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(concurrent_excel, ('original.xlsx', 'renombrado.xlsx')))
    original, replay = sorted(results, key=lambda result: result['reprocesado'])
    assert not original['reprocesado'] and original['insertados'] == 1
    assert replay == {**original, 'reprocesado': True}
    assert counts() == (2, 2, 2)
    assert scalar('SELECT Fundamento FROM dbo.CargasResumenBancario_Movimientos WHERE IdCarga = ?', (original['idCarga'],))
    print('XLSX concurrente renombrado: una carga nueva con fundamento y un vínculo.')
