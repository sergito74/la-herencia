"""Contraste HTTP y SQL de T068. Ejecutar desde backend en la LocalDB privada indicada."""

import os
import runpy
from datetime import date

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

assert os.environ.get('LA_HERENCIA_LOCALDB_052') == 'LaHerenciaCodex052TEC017'
os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_052_SANIDAD_INEXISTENTE'
suite = runpy.run_path('tests/localdb/test_ganaderia_e2_localdb.py')

from src.auth.tokens import crear_token
from src.features.ganaderia import sanidad
from src.main import app

sql = suite['_sql']
prefix = '/api/ganaderia/sanidad/aplicaciones'

with MonkeyPatch.context() as patch:
    migration = suite['localdb'].__wrapped__(patch)
    stock = suite['sanidad_stock'].__wrapped__(migration, patch)
    next(stock)
    try:
        frasco = suite['_producto_y_frasco'](sanidad)
        categoria = suite['_id']('Vacas')
        base = {'fecha': date(2026, 5, 1), 'establecimiento': 1, 'idFrasco': frasco}

        def aplicar(dueno):
            return sanidad.registrar_aplicacion({**base, 'detalle': [
                {'categoria': categoria, 'dueno': dueno, 'cabezas': 10},
            ]}, 'auditoria')['idAplicacion']

        def estado(id_aplicacion):
            return tuple(sql('SELECT a.Anulado, b.Anulada FROM dbo.GanAplicacionSanitaria a '
                             'LEFT JOIN dbo.Stock_Bajas b ON a.IdBaja=b.IdBaja '
                             'WHERE a.IdAplicacion=?', (id_aplicacion,))[0])

        client = TestClient(app, raise_server_exceptions=False)
        client.cookies.set('la_herencia_session', crear_token(id_usuario=0, rol='Administrador'))
        propia = aplicar('propio')
        externa = aplicar('tercero')
        url = f'{prefix}/{propia}/anular'
        assert estado(propia) == (False, False)
        assert sanidad._dosis_aplicadas()[frasco] == 10
        client.cookies.set('la_herencia_session', crear_token(id_usuario=0, rol='Campo'))
        assert client.post(url, json={'motivo': 'Control de permisos'}).status_code == 403
        assert estado(propia) == (False, False)
        client.cookies.set('la_herencia_session', crear_token(id_usuario=0, rol='Administrador'))
        assert client.post(url, json={'motivo': '   '}).status_code == 422
        assert client.post(url, json={'motivo': 'X' * 256}).status_code == 422

        sql("CREATE TRIGGER dbo.AuditoriaFalloAnulacion ON dbo.GanAplicacionSanitaria AFTER UPDATE AS "
            "IF EXISTS (SELECT 1 FROM inserted WHERE Anulado=1) THROW 50001, 'Fallo sintetico', 1")
        try:
            response = client.post(url, json={'motivo': 'Control de reversión'})
            assert response.status_code == 500, response.text
            assert estado(propia) == (False, False)
            assert sanidad._dosis_aplicadas()[frasco] == 10
        finally:
            sql('DROP TRIGGER dbo.AuditoriaFalloAnulacion')

        response = client.post(url, json={'motivo': 'Corrección de registro'})
        assert response.status_code in (200, 204), response.text
        assert estado(propia) == (True, True)
        assert sanidad._dosis_aplicadas().get(frasco, 0) == 0
        response = client.post(url, json={'motivo': 'Segundo motivo'})
        assert response.status_code in (200, 204, 409, 422), response.text
        assert sql('SELECT MotivoAnulacion FROM dbo.Stock_Bajas')[0][0] == 'Corrección de registro'
        response = client.post(f'{prefix}/{externa}/anular', json={'motivo': 'Tercero'})
        assert response.status_code in (200, 204), response.text
        assert estado(externa) == (True, None)
        assert sql('SELECT COUNT(*) FROM dbo.GanAplicacionDetalle')[0][0] == 2
        assert sql('SELECT COUNT(*) FROM dbo.Stock_Bajas_Detalle')[0][0] == 1
        print('T068: rollback, anulación conjunta, recuperación de dosis, historial, reintento y tercero sin baja.')

        vinculada = aplicar('propio')
        id_baja = sql('SELECT IdBaja FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion=?', (vinculada,))[0][0]
        response = client.post(f'/api/stock/bajas/{id_baja}/anular', json={'motivo': 'Control vía Stock'})
        if os.environ.get('AUDIT_052_ANULACION_LEGADO') == '1':
            assert response.status_code == 204 and estado(vinculada) == (False, True), response.text
            print('Vía Stock anterior: anuló la baja y dejó activa la aplicación sanitaria.')
        else:
            assert response.status_code == 400 and 'Sanidad' in response.text, response.text
            assert estado(vinculada) == (False, False)
            response = client.post(f'{prefix}/{vinculada}/anular', json={'motivo': 'Anulación desde Sanidad'})
            assert response.status_code in (200, 204) and estado(vinculada) == (True, True), response.text
            ordinaria = sql("INSERT INTO dbo.Stock_Bajas (Fecha, Motivo, IdRubro, IdCentro) "
                            "OUTPUT INSERTED.IdBaja VALUES (?, N'Deterioro', 1, 2)", (base['fecha'],))[0][0]
            response = client.post(f'/api/stock/bajas/{ordinaria}/anular', json={'motivo': 'Baja ordinaria'})
            assert response.status_code == 204, response.text
            assert tuple(sql('SELECT Anulada, MotivoAnulacion FROM dbo.Stock_Bajas WHERE IdBaja=?',
                             (ordinaria,))[0]) == (True, 'Baja ordinaria')
            previa = aplicar('propio')
            baja_previa = sql('SELECT IdBaja FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion=?', (previa,))[0][0]
            sql("UPDATE dbo.Stock_Bajas SET Anulada=1, MotivoAnulacion=N'Motivo previo' WHERE IdBaja=?", (baja_previa,))
            response = client.post(f'{prefix}/{previa}/anular', json={'motivo': 'Regularización explícita'})
            assert response.status_code == 200 and response.json()['bajaYaAnulada'] is True, response.text
            assert estado(previa) == (True, True)
            assert sql('SELECT MotivoAnulacion FROM dbo.Stock_Bajas WHERE IdBaja=?', (baja_previa,))[0][0] == 'Motivo previo'
            print('Stock: la baja sanitaria se anula desde Sanidad y la ordinaria mantiene su recorrido.')
    finally:
        stock.close()
