"""Verifica T066 por HTTP, con una planilla y un catálogo sintéticos en LocalDB privada."""

import os
import runpy
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import Workbook
from pytest import MonkeyPatch

assert os.environ.get('LA_HERENCIA_LOCALDB_052') in {'LaHerenciaCodex052TEC017', 'LaHerenciaCodex052CierreSanidad'}
os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_052_SANIDAD_INEXISTENTE'
suite = runpy.run_path('tests/localdb/test_ganaderia_e2_localdb.py')

from scripts import ganaderia_tablas_20261125 as e1
from src.auth.tokens import crear_token
from src.main import app

book = Workbook()
plan = book.active
plan.title = 'PlanAplicacionSanitario'
plan.append(['Producto', 'IdProducto', 'MesNum', 'Categoria', 'AplicacionesMes', 'Referencia'])
plan.append(['Producto de prueba', 1, 11, 'Vacas', 2, 'Campaña vacunacion'])
plan.append(['Servicio de prueba', 2, 11, 'Vacas', 1, 'Tacto'])
dosis = book.create_sheet('DosisPorCategoria')
dosis.append(['Producto', 'IdProducto', 'Categoria', 'DosisPorAnimal'])
dosis.append(['Producto de prueba', 1, 'Vacas', 3])
dosis.append(['Servicio de prueba', 2, 'Vacas', 1])
productos = book.create_sheet('ProductosSanitarios')
productos.append(['IdProducto', 'Producto', 'NombreComercial', 'Unidad', 'PrincipioActivo',
                  'UsoSanitario', 'TipoConcepto', 'PrecioUSD'])
productos.append([1, 'Producto de prueba', 'Producto de prueba', 'ml', None, None, 'Producto', None])
productos.append([2, 'Servicio de prueba', 'Servicio de prueba', None, None, None, 'Servicio', None])
buf = BytesIO()
book.save(buf)
contenido = buf.getvalue()

sql = suite['_sql']
with MonkeyPatch.context() as patch:
    migration = suite['localdb'].__wrapped__(patch)
    suite['_aplicar'](migration)
    sql(e1.TABLAS['GanCategoriaAlias'])
    sql("CREATE VIEW dbo.vw_ProductosBase AS SELECT 5000 AS IdProducto, N'Producto de prueba' AS Producto")
    try:
        sql("INSERT INTO dbo.GanProductoSanitario (IdProducto, Tipo, DosisPorCabeza, UnidadDosis) "
            "VALUES (5000, 'otro', 3, 'ml')")
        client = TestClient(app, raise_server_exceptions=False)
        client.cookies.set('la_herencia_session', crear_token(id_usuario=0, rol='Administrador'))
        ruta = '/api/ganaderia/sanidad/plan/2026'
        campanias = [{'periodo': 'primavera', 'desde': '2026-11-12', 'hasta': '2026-12-04'}]
        assert client.get(ruta).json()['campanias'] == []
        assert client.put(ruta, json={'renglones': [], 'campanias': campanias}).status_code == 200
        invalida = [{'periodo': 'primavera', 'desde': '2026-12-04', 'hasta': '2026-11-12'}]
        assert client.put(ruta, json={'renglones': [], 'campanias': invalida}).status_code == 422
        vigentes = client.get(ruta).json()['campanias']
        assert [(r['periodo'], r['desde'], r['hasta']) for r in vigentes] == [('primavera', '2026-11-12', '2026-12-04')]

        def enviar(nombre, confirmar, datos=contenido, ejercicio=2026):
            return client.post(f'/api/ganaderia/sanidad/plan/{ejercicio}/importar', files={'archivo': (nombre, datos)},
                               data={'confirmar': str(confirmar).lower()})

        def conteos():
            return (sql('SELECT COUNT(*) FROM dbo.GanPlanSanitario')[0][0],
                    sql('SELECT COUNT(*) FROM dbo.GanImportacion')[0][0])

        previo = enviar('plan.xlsx', False)
        assert previo.status_code == 200 and conteos() == (0, 0), previo.text
        assert previo.json()['conteos']['nuevos'] == 1, previo.text
        assert len(previo.json()['filas']) == 2
        primera = enviar('plan.xlsx', True)
        assert primera.status_code == 200 and conteos() == (1, 1), primera.text
        repetida = enviar('plan-renombrado.xlsx', True)
        assert repetida.json() == {**primera.json(), 'reprocesado': True}, repetida.text
        assert conteos() == (1, 1)
        assert tuple(sql('SELECT IdProducto, Mes, DosisPorCabeza, Obligatoria FROM dbo.GanPlanSanitario')[0]) == (5000, 11, 6, False)
        invalido = enviar('invalido.xlsx', True, b'no es un libro')
        assert invalido.status_code == 422, (invalido.status_code, invalido.text)
        assert conteos() == (1, 1)
        otro_ejercicio = enviar('plan.xlsx', True, ejercicio=2027)
        assert otro_ejercicio.status_code == 200 and otro_ejercicio.json()['ejercicio'] == 2027, otro_ejercicio.text
        assert conteos() == (2, 2) and not otro_ejercicio.json()['reprocesado']
        plan['E2'] = 1
        distinto = BytesIO()
        book.save(distinto)
        conflicto = enviar('distinto.xlsx', False, distinto.getvalue())
        assert conflicto.status_code == 200 and conflicto.json()['filas'][0]['estado'] == 'incompleta', conflicto.text
        assert 'otra dosis' in conflicto.json()['filas'][0]['fundamento']

        sql("INSERT INTO dbo.GanProductoSanitario (IdProducto, Tipo, DosisPorCabeza, UnidadDosis) "
            "VALUES (5001, 'otro', 3, 'ml')")
        sql("ALTER VIEW dbo.vw_ProductosBase AS SELECT 5000 AS IdProducto, N'Producto de prueba' AS Producto "
            "UNION ALL SELECT 5001, N'Producto de prueba'")
        ambiguo = enviar('distinto.xlsx', False, distinto.getvalue())
        assert ambiguo.status_code == 200 and ambiguo.json()['filas'][0]['idProducto'] is None, ambiguo.text
        assert conteos() == (2, 2)
        print('T066: fechas explícitas, ausencia de escrituras en vista previa, frecuencia, reintento y conflictos.')

        sql("ALTER VIEW dbo.vw_ProductosBase AS SELECT 5000 AS IdProducto, N'Producto de prueba' AS Producto")
        plan['E2'] = 2
        productos['D2'] = 'dosis'
        otra_unidad = BytesIO()
        book.save(otra_unidad)
        previo_unidad = enviar('otra-unidad.xlsx', False, otra_unidad.getvalue(), ejercicio=2028)
        assert previo_unidad.status_code == 200, previo_unidad.text
        fila, _ = previo_unidad.json()['filas']
        if os.environ.get('AUDIT_052_UNIDADES_LEGADO') == '1':
            assert fila['estado'] == 'nueva', fila
            print('Anterior: marcó lista una fila en dosis para un producto configurado en ml.')
        else:
            assert fila['estado'] == 'incompleta' and 'unidad' in fila['fundamento'].lower(), fila
            productos['D2'] = None
            sin_unidad = BytesIO()
            book.save(sin_unidad)
            pendiente = enviar('sin-unidad.xlsx', False, sin_unidad.getvalue(), ejercicio=2028)
            assert pendiente.status_code == 200 and conteos() == (2, 2), pendiente.text
            fila = pendiente.json()['filas'][0]
            assert fila['estado'] == 'incompleta' and 'unidad' in fila['fundamento'].lower(), fila
    finally:
        sql('DROP VIEW dbo.vw_ProductosBase')
        sql('DROP TABLE dbo.GanCategoriaAlias')
