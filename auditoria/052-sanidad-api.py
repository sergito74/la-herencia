"""Comprueba productos, frascos y aplicación HTTP con SQL y catálogo sintéticos."""

import os
import runpy

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

assert os.environ.get('LA_HERENCIA_LOCALDB_052') in {
    'LaHerenciaCodex052SanidadFinal', 'LaHerenciaCodex052TEC017', 'LaHerenciaCodex052CierreSanidad',
}
os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_052_SANIDAD_INEXISTENTE'
suite = runpy.run_path('tests/localdb/test_ganaderia_e2_localdb.py')

from src.auth.tokens import crear_token
from src.features.ganaderia import sanidad
from src.features.remitos import stock_repo
from src.main import app

convertir = stock_repo._convertir_a_base
resolver_rubro = sanidad._rubro_baja_sanitaria
sql = suite['_sql']
prefix = '/api/ganaderia/sanidad'

with MonkeyPatch.context() as patch:
    migration = suite['localdb'].__wrapped__(patch)
    stock = suite['sanidad_stock'].__wrapped__(migration, patch)
    next(stock)
    sql("CREATE VIEW dbo.vw_ProductosBase AS SELECT 5000 AS IdProducto, 'Producto de prueba' AS Producto")
    sql("CREATE TABLE dbo.Rubros (IdRubro int PRIMARY KEY, Rubro nvarchar(100) NOT NULL)")
    try:
        patch.setattr(sanidad, '_rubro_baja_sanitaria', resolver_rubro)
        sql("INSERT INTO dbo.Rubros VALUES (7, N'Sanidad vegetal'), (9, N'Sanidad animal'), (11, N'Pérdidas y bajas de insumos')")
        patch.setattr(stock_repo, '_convertir_a_base', convertir)
        patch.setattr(stock_repo, 'unidades_base', lambda: {5000: 'L'})
        patch.setattr(stock_repo, 'equivalencias', lambda: {(5000, 'ENVASE'): 2})
        client = TestClient(app)
        client.cookies.set('la_herencia_session', crear_token(id_usuario=0, rol='Administrador'))
        producto = {'idProducto': 5000, 'tipo': 'vacuna', 'dosisPorCabeza': 1.5, 'unidadDosis': 'ENVASE'}
        ruta = prefix + '/productos'
        ruta_edicion = ruta + '/5000'
        response = client.put(ruta_edicion, json=producto)
        assert response.status_code == 200, response.text
        assert client.get(ruta).json()['items'][0]['sinCarencia'] is True
        assert client.put(ruta_edicion, json={**producto, 'carenciaDias': 0}).status_code == 422
        assert client.put(ruta_edicion, json={**producto, 'carenciaDias': -1, 'fuenteCarencia': 'Rótulo'}).status_code == 422
        assert client.get(ruta).json()['items'][0]['sinCarencia'] is True
        assert client.put(ruta_edicion, json={**producto, 'carenciaDias': 0, 'fuenteCarencia': 'Rótulo'}).status_code == 200
        assert client.get(ruta).json()['items'][0]['sinCarencia'] is False
        response = client.post(prefix + '/frascos', json={'idProducto': 5000, 'serie': 'AUD1',
                               'nroSenasa': 'S1', 'vencimiento': '2026-05-01', 'dosisIniciales': 15})
        assert response.status_code == 201, response.text
        id_frasco = response.json()['idFrasco']
        items = client.get(prefix + '/frascos').json()['items']
        assert items[0]['dosisDisponibles'] == 15 and items[0]['idRemitoDetalle'] is None
        body = {'fecha': '2026-05-02', 'establecimiento': 1, 'idFrasco': id_frasco,
                'detalle': [{'categoria': suite['_id']('Vacas'), 'dueno': 'propio', 'cabezas': 2}]}
        assert client.post(prefix + '/aplicaciones', json=body).status_code == 422
        assert sql('SELECT COUNT(*) FROM dbo.Stock_Bajas')[0][0] == 0
        response = client.post(prefix + '/aplicaciones', json={**body, 'motivoVencido': 'Control sintético'})
        assert response.status_code == 201 and response.json()['dosis'] == 3, response.text
        items = client.get(prefix + '/frascos').json()['items']
        assert items[0]['dosisDisponibles'] == 12
        assert tuple(sql('SELECT b.IdCentro, d.Cantidad FROM dbo.Stock_Bajas b '
                         'JOIN dbo.Stock_Bajas_Detalle d ON b.IdBaja=d.IdBaja')[0]) == (2, 6)
        legado = os.environ.get('AUDIT_052_RUBRO_LEGADO') == '1'
        assert sql('SELECT IdRubro FROM dbo.Stock_Bajas')[0][0] == (7 if legado else 9)
        sql('DELETE FROM dbo.Rubros WHERE IdRubro = 9')
        response = client.post(prefix + '/aplicaciones', json={**body, 'motivoVencido': 'Control del rubro alternativo'})
        if legado:
            assert response.status_code == 201, response.text
            assert [row[0] for row in sql('SELECT IdRubro FROM dbo.Stock_Bajas ORDER BY IdBaja')] == [7, 7]
            sql('DELETE FROM dbo.Rubros WHERE IdRubro = 7')
            assert resolver_rubro() == 11
            print('Rubro anterior: registró Sanidad vegetal y podía recurrir a Pérdidas.')
        else:
            assert response.status_code in (409, 422) and 'Sanidad animal' in response.text, response.text
            assert sql('SELECT COUNT(*) FROM dbo.GanAplicacionSanitaria')[0][0] == 1
            assert sql('SELECT COUNT(*) FROM dbo.GanAplicacionDetalle')[0][0] == 1
            assert sql('SELECT COUNT(*) FROM dbo.Stock_Bajas')[0][0] == 1
            assert sql('SELECT COUNT(*) FROM dbo.Stock_Bajas_Detalle')[0][0] == 1
            response = client.post(prefix + '/aplicaciones', json={**body, 'motivoVencido': 'Producto de tercero',
                                   'detalle': [{**body['detalle'][0], 'dueno': 'tercero'}]})
            assert response.status_code == 201 and response.json()['bajaStock'] is False, response.text
            assert sql('SELECT COUNT(*) FROM dbo.Stock_Bajas')[0][0] == 1
            sql("INSERT INTO dbo.Rubros VALUES (9, N'Sanidad animal'), (10, N'Sanidad animal')")
            response = client.post(prefix + '/aplicaciones', json={**body, 'motivoVencido': 'Rubro duplicado'})
            assert response.status_code in (409, 422) and 'Sanidad animal' in response.text, response.text
            assert sql('SELECT COUNT(*) FROM dbo.GanAplicacionSanitaria')[0][0] == 2
            assert sql('SELECT COUNT(*) FROM dbo.GanAplicacionDetalle')[0][0] == 2
            assert sql('SELECT COUNT(*) FROM dbo.Stock_Bajas')[0][0] == 1
            assert sql('SELECT COUNT(*) FROM dbo.Stock_Bajas_Detalle')[0][0] == 1
            print('Rubro: Sanidad animal exacto. Sin ese rubro no se guarda la baja ni la aplicación propia.')
        print('HTTP: alta y edición de producto, carencia nula y cero, frasco de 15 a 12, vencimiento 422, baja de 6 L en Ganadería.')
    finally:
        sql('DROP TABLE dbo.Rubros')
        sql('DROP VIEW dbo.vw_ProductosBase')
        stock.close()
