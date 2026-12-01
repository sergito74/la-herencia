"""Controles HTTP y SQL independientes de la valuación ganadera E2."""

import os
import runpy
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from threading import Barrier
from unittest.mock import patch as mock

import pyodbc
from pytest import MonkeyPatch

os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_052_INEXISTENTE'
os.environ['LA_HERENCIA_LOCALDB_052'] = os.environ.get('AUDIT_052_INSTANCIA', 'LaHerenciaCodex052HTTP')
suite = runpy.run_path('tests/localdb/test_ganaderia_e2_localdb.py')
with closing(pyodbc.connect(suite['_cs']('master'), autocommit=True)) as master:
    assert tuple(master.execute("SELECT CONVERT(int, SERVERPROPERTY('IsLocalDB')), "
                                "(SELECT COUNT(*) FROM sys.databases WHERE database_id > 4)").fetchone()) == (1, 0)

from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.db import connection
from src.features.ganaderia import controles, costos, precios_cierre, stock, valuacion
from src.main import app

sql = suite['_sql']
path = '/api/ganaderia/cierre/2022'


def client(role='Administrador'):
    c = TestClient(app)
    c.cookies.set('la_herencia_session', crear_token(id_usuario=0, rol=role))
    return c


with MonkeyPatch.context() as patch, mock('urllib.request.urlopen', side_effect=AssertionError('Sin red')) as network:
    migration = suite['localdb'].__wrapped__(patch)
    suite['_aplicar'](migration)
    suite['_aplicar'](migration)
    cat = suite['_id']('Vacas')
    toros = suite['_id']('Toros')
    patch.setattr(valuacion, 'borrador_cierre', lambda year: suite['_borrador']())
    patch.setattr(stock, 'stock', lambda *args: {'categorias': [{'idCategoria': cat, 'categoria': 'Vacas',
        'orden': 41, 'cabezas': 10, 'kg': 4800, 'kgEstimado': False}]})
    fixture_prices = suite['_lectura_2023']()
    patch.setattr(precios_cierre, 'leer', lambda *args: fixture_prices)

    def counts():
        return tuple(sql(f'SELECT COUNT(*) FROM dbo.{table}')[0][0] for table in (
            'GanValuacionCierre', 'GanPrecioCierre', 'GanPrecioCierreFuente', 'GanImportacion',
        ))

    admin = client()
    before = counts()
    draft = admin.get(path)
    assert draft.status_code == 200, draft.text
    assert counts() == before == (0, 0, 0, 0)
    first = admin.post(path + '/precios/leer')
    assert first.status_code == 400, first.text
    try:
        precios_cierre.mapas_vigentes()
    except ValueError as error:
        assert "'ALTER'" in str(error), error
    else:
        raise AssertionError('Se esperaba el rechazo del SELECT por las columnas Alternativa')
    assert counts() == before
    print('La lectura HTTP falla antes de procesar precios: el guard SQL confunde Alternativa con ALTER.')
    patch.setattr(precios_cierre, 'mapas_vigentes', lambda: [])
    first = admin.post(path + '/precios/leer')
    assert first.status_code == 200, first.text
    assert counts() == (0, 2, 2, 0)
    repeated = admin.post(path + '/precios/leer')
    assert repeated.status_code == 200, repeated.text
    assert counts() == (0, 4, 2, 0), counts()
    print('Precios: respaldo igual no se duplica, pero la relectura crea dos filas de precio y no registra importación.')

    manual = {'precioKg': 450, 'fechaDato': '2023-03-31', 'motivo': 'Control sintético'}
    no_backup = admin.put(path + f'/precios/{toros}', json={**manual, 'respaldo': 'adjunto-sintetico'})
    assert no_backup.status_code == 422 and 'respaldo' in no_backup.json()['detail'], no_backup.text
    invalid_date = admin.put(path + f'/precios/{cat}', json={**manual, 'fechaDato': '2023-03-31T15:00:00'})
    assert invalid_date.status_code == 422, invalid_date.text
    corrected = admin.put(path + f'/precios/{cat}', json=manual)
    assert corrected.status_code == 200, corrected.text
    assert admin.post(path + '/precios/leer').json()['conservadosManuales'] == 1
    assert tuple(sql('SELECT PrecioKg, CorregidoAMano FROM dbo.GanPrecioCierre WHERE IdCategoria=? AND Vigente=1', (cat,))[0]) == (450, True)
    print('Corrección de precio leído preservada. Alta sin lectura: la API no permite aportar respaldo.')

    real_transaction = connection.ganaderia_transaction
    barrier = Barrier(2, timeout=15)
    post_commit = []

    @contextmanager
    def synchronized(op, year):
        barrier.wait()
        with real_transaction(op, year):
            yield

    def verify_commit():
        status = sql('SELECT Estado FROM dbo.GanValuacionCierre WHERE Vigente=1')
        assert status and status[0][0] == 'Confirmada'
        post_commit.append(True)

    patch.setattr(connection, 'ganaderia_transaction', synchronized)
    patch.setattr(controles, 'invalidar', verify_commit)
    patch.setattr(costos, 'invalidar', verify_commit)

    def confirm(_):
        return client().post(path + '/confirmar', json={'huellaStock': draft.json()['huellaStock']})

    with ThreadPoolExecutor(max_workers=2) as executor:
        responses = sorted(executor.map(confirm, range(2)), key=lambda r: r.status_code)
    assert [r.status_code for r in responses] == [200, 409], [r.text for r in responses]
    assert 'ya está confirmada' in responses[1].json()['detail']['mensaje']
    assert len(post_commit) == 2 and counts()[0] == 1
    network.assert_not_called()
    print('Dos confirmaciones HTTP: 200 y 409; ambas invalidaciones vieron el cierre confirmado desde otra sesión.')
