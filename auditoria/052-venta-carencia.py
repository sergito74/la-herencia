"""Verifica retiro sanitario en el alta y edición de ventas con SQL sintético privado."""

import os
import runpy
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from threading import Event

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

assert os.environ.get('LA_HERENCIA_LOCALDB_052') in {'LaHerenciaCodex052TEC017', 'LaHerenciaCodex052CierreSanidad'}
os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_052_SANIDAD_INEXISTENTE'
suite = runpy.run_path('tests/localdb/test_ganaderia_e2_localdb.py')

from scripts import ganaderia_tablas_20261125 as e1
from src.auth.tokens import crear_token
from src.db import connection
from src.features.ventas_hacienda import repository, repository_locks
from src.main import app

sql = suite['_sql']
base = '/api/ventas-hacienda'
fecha = date(2026, 11, 1)
importes = ('Porc Comision', 'Vis Municipal', 'Balanza', 'Gs Vs No Gravados', 'AlicuotaIVA',
            'Retencion Ganancias', 'Retencion IVA', 'Ingresos Brutos', 'Ley de Sellos', 'Flete',
            'Gastos Varios', 'Complemento')
ddl = {
    'Tipo Hacienda': 'IdTipoHacienda int PRIMARY KEY, [Tipo de Hacienda] nvarchar(80)',
    'Contactos': 'IdContacto int PRIMARY KEY, [Razon Social] nvarchar(80)',
    'Venta Hacienda': ('IdVenta int IDENTITY PRIMARY KEY, IdConsignatario int, IdEstableciemiento int, '
                       'IdTipoDocumento int, [Nro documento] nvarchar(50), Fecha date, [Documento Original] nvarchar(50), '
                       + ', '.join(f'[{col}] decimal(18,3)' for col in importes)),
    'Det_Ventas Hacienda': ('IdDetalleVenta int IDENTITY PRIMARY KEY, IdVenta int, IdComprador int, IdTipoProducto int, '
                           'Cantidad float, [Unidad de medida] nvarchar(15), [Peso Total] float, '
                           '[Precio unitario (A)] float, [Precio unitario (B)] float'),
    'Vencimientos Ventas': 'IdVencimientoVenta int IDENTITY PRIMARY KEY, IdVenta int, Fecha date, Importe decimal(18,3)',
}

with MonkeyPatch.context() as patch:
    migracion = suite['localdb'].__wrapped__(patch)
    suite['_aplicar'](migracion)
    tablas = []
    try:
        sql(e1.TABLAS['GanCategoriaAlias'])
        tablas.append('GanCategoriaAlias')
        for tabla, columnas in ddl.items():
            sql(f'CREATE TABLE dbo.[{tabla}] ({columnas})')
            tablas.append(tabla)
        sql("CREATE VIEW dbo.vw_ProductosBase AS SELECT 5000 AS IdProducto, N'Producto sintético' AS Producto")
        sql("INSERT INTO dbo.[Tipo Hacienda] VALUES (6, N'Vacas'), (5, N'Toros')")
        vacas = suite['_id']('Vacas')
        sql("INSERT INTO dbo.GanCategoriaAlias (Texto, IdCategoria, EsTerceros) VALUES (N'Vacas', ?, 0)", (vacas,))
        sql("INSERT INTO dbo.GanProductoSanitario (IdProducto, Tipo, DosisPorCabeza, UnidadDosis, CarenciaDias) "
            "VALUES (5000, 'otro', 1, 'ml', 10)")
        frasco = sql("INSERT INTO dbo.GanFrasco (IdProducto, Serie, Vencimiento, DosisIniciales) "
                     "OUTPUT INSERTED.IdFrasco VALUES (5000, 'AUD', '2027-01-01', 100)")[0][0]
        id_apl = sql('INSERT INTO dbo.GanAplicacionSanitaria (Fecha, IdEstablecimiento, IdFrasco) '
                     'OUTPUT INSERTED.IdAplicacion VALUES (?, 1, ?)', (fecha, frasco))[0][0]
        sql("INSERT INTO dbo.GanAplicacionDetalle (IdAplicacion, IdCategoria, Dueno, Cabezas, Dosis, DosisPropia) "
            "VALUES (?, ?, 'propio', 10, 10, 1)", (id_apl, vacas))
        patch.setattr(repository, 'validar_venta', lambda *args: [])
        patch.setattr(repository, '_sincronizar_stock', lambda *args: None)
        patch.setattr(repository_locks, 'verificar_lock', lambda *args: True)

        app_client = TestClient(app, raise_server_exceptions=False)
        app_client.cookies.set('la_herencia_session', crear_token(id_usuario=0, rol='Administrador'))
        body = {'idConsignatario': 1, 'idEstablecimiento': 1, 'idTipoDocumento': 1, 'numeroDocumento': 'AUD-001',
                'fecha': (fecha + timedelta(days=1)).isoformat(), 'lineas': [
                    {'idComprador': 2, 'idTipoProducto': 6, 'cantidad': 4, 'unidadMedida': 'Cabezas',
                     'pesoTotal': 1200, 'precioUnitarioA': 100},
                ]}

        def ventas():
            return sql('SELECT COUNT(*) FROM dbo.[Venta Hacienda]')[0][0]

        bloqueada = app_client.post(base, json=body)
        assert bloqueada.status_code == 409 and 'carencia' in bloqueada.text, (bloqueada.status_code, bloqueada.text)
        assert ventas() == 0
        alta = app_client.post(base, json={**body, 'motivoCarencia': 'Autorización sintética'})
        assert alta.status_code == 201, (alta.status_code, alta.text)
        id_venta = alta.json()['idVenta']
        assert sql('SELECT Motivo FROM dbo.GanVentaCarenciaMotivo WHERE IdVenta=?',
                   (id_venta,))[0][0] == 'Autorización sintética'
        respuesta = app_client.put(f'{base}/{id_venta}', json={**body, 'numeroDocumento': 'AUD-EDIT'},
                                    headers={'x-lock-token': 'fixture'})
        assert respuesta.status_code == 409, (respuesta.status_code, respuesta.text)
        assert sql('SELECT [Nro documento] FROM dbo.[Venta Hacienda] WHERE IdVenta=?', (id_venta,))[0][0] == 'AUD-001'
        respuesta = app_client.put(f'{base}/{id_venta}', json={**body, 'numeroDocumento': 'AUD-EDIT',
                                                               'motivoCarencia': 'Edición sintética'},
                                    headers={'x-lock-token': 'fixture'})
        assert respuesta.status_code == 200, (respuesta.status_code, respuesta.text)
        assert sql('SELECT Motivo FROM dbo.GanVentaCarenciaMotivo WHERE IdVenta=?',
                   (id_venta,))[0][0] == 'Edición sintética'
        ajuste = app_client.post(base, json={**body, 'numeroDocumento': 'AUD-PESOS',
                                  'lineas': [{**body['lineas'][0], 'unidadMedida': 'Pesos'}]})
        legado = os.environ.get('AUDIT_052_CARENCIA_LEGADO') == '1'
        assert ajuste.status_code == (409 if legado else 201), (ajuste.status_code, ajuste.text)
        if legado:
            print('Anterior: un renglón exclusivamente en pesos pidió motivo de retiro.')
        else:
            nota = app_client.post(base, json={**body, 'numeroDocumento': 'AUD-REVERSO',
                                    'lineas': [{**body['lineas'][0], 'precioUnitarioA': -100}]})
            assert nota.status_code == 201, (nota.status_code, nota.text)
        ventas_previas = ventas()
        sql("CREATE TRIGGER dbo.AuditoriaFalloMotivo ON dbo.GanVentaCarenciaMotivo AFTER INSERT AS "
            "IF EXISTS (SELECT 1 FROM inserted WHERE Motivo = N'Fallo inducido') THROW 50001, 'Fallo sintetico', 1")
        try:
            fallida = app_client.post(base, json={**body, 'numeroDocumento': 'AUD-FALLO',
                                                 'motivoCarencia': 'Fallo inducido'})
            assert fallida.status_code == 500 and ventas() == ventas_previas, fallida.text
            assert sql('SELECT COUNT(*) FROM dbo.[Det_Ventas Hacienda]')[0][0] == ventas_previas
            fallida = app_client.put(f'{base}/{id_venta}',
                                     json={**body, 'numeroDocumento': 'AUD-FALLO', 'motivoCarencia': 'Fallo inducido'},
                                     headers={'x-lock-token': 'fixture'})
            assert fallida.status_code == 500, fallida.text
            assert sql('SELECT [Nro documento] FROM dbo.[Venta Hacienda] WHERE IdVenta=?', (id_venta,))[0][0] == 'AUD-EDIT'
            assert sql('SELECT Motivo FROM dbo.GanVentaCarenciaMotivo WHERE IdVenta=?',
                       (id_venta,))[0][0] == 'Edición sintética'
        finally:
            sql('DROP TRIGGER dbo.AuditoriaFalloMotivo')
        fuera = app_client.post(base, json={**body, 'numeroDocumento': 'AUD-002',
                                          'fecha': (fecha + timedelta(days=10)).isoformat()})
        assert fuera.status_code == 201, (fuera.status_code, fuera.text)
        sql('UPDATE dbo.GanAplicacionSanitaria SET Anulado=1 WHERE IdAplicacion=?', (id_apl,))
        anulada = app_client.post(base, json={**body, 'numeroDocumento': 'AUD-003'})
        assert anulada.status_code == 201, (anulada.status_code, anulada.text)
        assert ventas() == ventas_previas + 2
        print('T070: alta y edición con carencia, motivo obligatorio, límite de fecha y aplicación anulada.')

        if os.environ.get('AUDIT_052_CARENCIA_CONCURRENCIA') == '1':
            verificado, intento, aplicada = Event(), Event(), Event()
            anterior = os.environ.get('AUDIT_052_CARENCIA_CONCURRENCIA_LEGADO') == '1'
            revisar_real = repository.avisos_carencia

            def revisar(*args):
                aviso = revisar_real(*args)
                assert aviso == []
                verificado.set()
                assert intento.wait(5)
                assert aplicada.wait(1.0) == anterior, 'La aplicación debe esperar si la venta ya tomó el bloqueo.'
                return aviso

            def aplicar_concurrente():
                assert verificado.wait(5)
                intento.set()
                with connection.ganaderia_transaction('sanidad'):
                    nueva = connection.execute_insert_returning_id(
                        'INSERT INTO dbo.GanAplicacionSanitaria (Fecha, IdEstablecimiento, IdFrasco) '
                        'OUTPUT INSERTED.IdAplicacion VALUES (?, 1, ?)', (fecha, frasco))
                    connection.execute_write(
                        "INSERT INTO dbo.GanAplicacionDetalle (IdAplicacion, IdCategoria, Dueno, Cabezas, Dosis, DosisPropia) "
                        "VALUES (?, ?, 'propio', 10, 10, 1)", (nueva, vacas))
                aplicada.set()

            with MonkeyPatch.context() as carrera, ThreadPoolExecutor(max_workers=1) as sesion:
                carrera.setattr(repository, 'avisos_carencia', revisar)
                futura = sesion.submit(aplicar_concurrente)
                durante = app_client.post(base, json={**body, 'numeroDocumento': 'AUD-CONCURRENCIA'})
                assert durante.status_code == 201, (durante.status_code, durante.text)
                futura.result(timeout=10)
            posterior = app_client.post(base, json={**body, 'numeroDocumento': 'AUD-DESPUES'})
            assert posterior.status_code == 409, posterior.text
            print('Concurrencia: aplicación intercalada antes del guardado.' if anterior else
                  'Concurrencia: control y venta serializados con la aplicación posterior.')
    finally:
        sql("IF OBJECT_ID('dbo.vw_ProductosBase', 'V') IS NOT NULL DROP VIEW dbo.vw_ProductosBase")
        for tabla in reversed(tablas):
            sql(f'DROP TABLE dbo.[{tabla}]')
