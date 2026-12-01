"""Reverifica la API real de precios con SQL privado y fuentes sin red."""

import os
import runpy
from copy import deepcopy
from contextlib import closing
from unittest.mock import patch as mock

import pyodbc
from pytest import MonkeyPatch

os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_052_INEXISTENTE'
os.environ['LA_HERENCIA_LOCALDB_052'] = os.environ.get('AUDIT_052_INSTANCIA', 'LaHerenciaCodex052Fix')
suite = runpy.run_path('tests/localdb/test_ganaderia_e2_localdb.py')
with closing(pyodbc.connect(suite['_cs']('master'), autocommit=True)) as master:
    assert tuple(master.execute("SELECT CONVERT(int, SERVERPROPERTY('IsLocalDB')), "
                                "(SELECT COUNT(*) FROM sys.databases WHERE database_id > 4)").fetchone()) == (1, 0)

from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.features.ganaderia import importaciones, precios_cierre, stock
from src.main import app

sql = suite['_sql']
path = '/api/ganaderia/cierre/2022/precios'

with MonkeyPatch.context() as patch, mock('urllib.request.urlopen', side_effect=AssertionError('Sin red')) as network:
    migration = suite['localdb'].__wrapped__(patch)
    suite['_aplicar'](migration)
    cat = suite['_id']('Vacas')
    toros = suite['_id']('Toros')
    fixture = suite['_lectura_2023']()
    stock_kg = [4800]
    patch.setattr(stock, 'stock', lambda *args: {'categorias': [{'idCategoria': cat, 'categoria': 'Vacas',
        'orden': 41, 'cabezas': 10, 'kg': stock_kg[0], 'kgEstimado': False}]})
    patch.setattr(precios_cierre, 'leer', lambda *args: fixture)
    client = TestClient(app)
    client.cookies.set('la_herencia_session', crear_token(id_usuario=0, rol='Administrador'))

    def counts():
        return tuple(sql(f'SELECT COUNT(*) FROM dbo.{table}')[0][0] for table in (
            'GanPrecioCierre', 'GanPrecioCierreFuente', 'GanImportacion',
        ))

    first = client.post(path + '/leer')
    assert first.status_code == 200, first.text
    assert counts() == (2, 2, 1), counts()
    second = client.post(path + '/leer')
    assert second.status_code == 200 and counts() == (2, 2, 1), second.text
    assert first.json()['reprocesado'] is False
    assert second.json() == {**first.json(), 'reprocesado': True}, second.text
    print('Lectura HTTP con mapeos reales y relectura inmediata: sin filas ni respaldos nuevos.')

    data = {'precioKg': '450', 'fechaDato': '2023-03-31'}
    missing = client.put(path + f'/{toros}', data=data)
    assert missing.status_code == 422 and 'respaldo' in str(missing.json()), missing.text
    oversized = client.put(path + f'/{toros}', data=data, files={
        'respaldo': ('grande.pdf', b'x' * (10 * 1024 * 1024 + 1), 'application/pdf'),
    })
    assert oversized.status_code in (413, 422) and counts() == (2, 2, 1), oversized.text
    stored = client.put(path + f'/{toros}', data=data, files={
        'respaldo': ('precio.pdf', b'%PDF respaldo sintetico', 'application/pdf'),
    })
    assert stored.status_code == 200, stored.text
    row = sql('SELECT f.Contenido FROM dbo.GanPrecioCierre p JOIN dbo.GanPrecioCierreFuente f '
              'ON f.IdFuente=p.IdFuente WHERE p.IdCategoria=? AND p.Vigente=1', (toros,))[0]
    assert bytes(row[0]) == b'%PDF respaldo sintetico'
    assert client.put(path + f'/{cat}', data=data).status_code == 422
    assert client.put(path + f'/{cat}', data={**data, 'motivo': 'Prueba'}).status_code == 200

    before = counts()
    replay = client.post(path + '/leer')
    assert replay.status_code == 200 and counts() == before, (replay.text, counts())
    assert float(sql('SELECT PrecioKg FROM dbo.GanPrecioCierre WHERE IdCategoria=? AND Vigente=1', (cat,))[0][0]) == 450
    assert replay.json() == {**first.json(), 'reprocesado': True}, replay.text

    other = deepcopy(fixture)
    source = next(item for item in other['fuentes'] if item['fuente'] == 'ESyC')
    source['contenido'] += b'<!-- B -->'
    source['huella'] = importaciones.huella(source['contenido'])
    next(item for item in other['precios'] if item['categoria'] == 'Terneras')['precioKg'] = 500
    patch.setattr(precios_cierre, 'leer', lambda *args: other)
    updated = client.post(path + '/leer')
    assert updated.status_code == 200 and not updated.json()['reprocesado'], updated.text
    assert updated.json()['idImportacion'] != first.json()['idImportacion']
    before = counts()
    patch.setattr(precios_cierre, 'leer', lambda *args: fixture)
    replay_old = client.post(path + '/leer')
    assert replay_old.json() == {**first.json(), 'reprocesado': True}
    assert counts() == before
    assert float(sql('SELECT PrecioKg FROM dbo.GanPrecioCierre WHERE IdCategoria=? AND Vigente=1',
                     (suite['_id']('Terneras'),))[0][0]) == 500
    print('A → B → A: se devolvió la respuesta original de A y el precio B siguió vigente.')

    def changed(*args):
        stock_kg[0] = 5000
        return fixture

    patch.setattr(precios_cierre, 'leer', changed)
    stale = client.post(path + '/leer')
    assert stale.status_code == 409 and counts() == before, stale.text
    network.assert_not_called()
    print('Alta manual respaldada y corrección leída preservadas. Cambio de stock durante descarga: 409, sin escrituras.')
