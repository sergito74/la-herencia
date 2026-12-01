"""Control HTTP de T069 con SQL privado y existencias de hacienda sintéticas."""

import os
import runpy
from datetime import date, timedelta

from fastapi.testclient import TestClient
from pytest import MonkeyPatch

assert os.environ.get('LA_HERENCIA_LOCALDB_052') == 'LaHerenciaCodex052TEC017'
os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_052_SANIDAD_INEXISTENTE'
suite = runpy.run_path('tests/localdb/test_ganaderia_e2_localdb.py')

from src.auth.tokens import crear_token
from src.features.ganaderia import periodos, sanidad, stock
from src.main import app

sql = suite['_sql']
hoy = date.today()
ejercicio = periodos.anio_inicio(hoy)
inicio, fin = hoy + timedelta(days=5), hoy + timedelta(days=12)

with MonkeyPatch.context() as patch:
    migracion = suite['localdb'].__wrapped__(patch)
    bajas = suite['sanidad_stock'].__wrapped__(migracion, patch)
    next(bajas)
    sql("CREATE VIEW dbo.vw_ProductosBase AS SELECT 5000 AS IdProducto, 'Producto de prueba' AS Producto")
    try:
        vacas, toros = suite['_id']('Vacas'), suite['_id']('Toros')
        frasco = suite['_producto_y_frasco'](sanidad, dosis_iniciales=16, vencimiento=fin + timedelta(days=10))

        def crear_frasco(serie, cantidad, vencimiento):
            return sql('INSERT INTO dbo.GanFrasco (IdProducto, Serie, Vencimiento, DosisIniciales) '
                       'OUTPUT INSERTED.IdFrasco VALUES (5000, ?, ?, ?)', (serie, vencimiento, cantidad))[0][0]

        por_vencer = crear_frasco('Antes de campaña', 7, inicio - timedelta(days=1))
        vencido = crear_frasco('Vencido', 100, hoy - timedelta(days=1))
        deficitario = crear_frasco('Uso excepcional', 2, fin + timedelta(days=40))

        def aplicar(id_frasco, dueno, cabezas, propia, confirmar=False):
            return sanidad.registrar_aplicacion({'fecha': hoy, 'establecimiento': 1, 'idFrasco': id_frasco,
                'detalle': [{'categoria': vacas, 'dueno': dueno, 'cabezas': cabezas, 'dosisPropia': propia}]},
                'auditoria', confirmar=confirmar)['idAplicacion']

        recupero = aplicar(frasco, 'tercero', 2, True)
        aplicar(frasco, 'tercero', 4, False)
        anulado = aplicar(frasco, 'tercero', 3, True)
        sanidad.anular_aplicacion(anulado, 'Control sintético')
        aplicar(deficitario, 'propio', 5, True, confirmar=True)
        sanidad.guardar_plan(ejercicio, {'renglones': [
            {'idCategoria': vacas, 'idProducto': 5000, 'mes': inicio.month, 'dosisPorCabeza': 2},
            {'idCategoria': toros, 'idProducto': 5000, 'mes': inicio.month, 'dosisPorCabeza': 1},
        ], 'campanias': [
            {'periodo': 'primavera', 'desde': inicio, 'hasta': fin},
            {'periodo': 'otoño', 'desde': hoy - timedelta(days=60), 'hasta': hoy - timedelta(days=35)},
        ]}, 'auditoria')

        def existencias(corte, establecimiento=None, dueno='todos'):
            assert corte == hoy and dueno == 'propia'
            return {'categorias': [{'idCategoria': vacas, 'cabezas': 6}, {'idCategoria': vacas, 'cabezas': 4},
                                   {'idCategoria': toros, 'cabezas': 5}]}

        patch.setattr(stock, 'stock', existencias)
        client = TestClient(app)
        client.cookies.set('la_herencia_session', crear_token(id_usuario=0, rol='Administrador'))
        base = '/api/ganaderia/sanidad'
        response = client.get(base + '/requerimiento', params={'ejercicio': ejercicio, 'campania': 'primavera'})
        assert response.status_code == 200, response.text
        row, = response.json()['renglones']
        assert row['dosisNecesarias'] == 25 and row['unidadDosis'] == 'ml', row
        if os.environ.get('AUDIT_052_REQUERIMIENTO_LEGADO') == '1':
            assert row['dosisDisponibles'] == 18 and row['faltante'] == 7, row
            print('Anterior: contaba 7 dosis que vencen antes y restaba 3 por un frasco deficitario.')
        else:
            assert row['dosisDisponibles'] == 14 and row['faltante'] == 11, row
            automatico = client.get(base + '/requerimiento', params={'ejercicio': ejercicio})
            assert automatico.status_code == 200 and automatico.json() == response.json(), automatico.text
            al_inicio = crear_frasco('Vence al comenzar', 4, inicio)
            limite = client.get(base + '/requerimiento', params={'ejercicio': ejercicio, 'campania': 'primavera'})
            assert limite.status_code == 200, limite.text
            assert limite.json()['renglones'][0]['dosisDisponibles'] == 18
            sql('DELETE FROM dbo.GanFrasco WHERE IdFrasco = ?', (al_inicio,))
            print('Campaña: 25 necesarias, 14 disponibles y 11 faltantes.')

        response = client.get(base + '/avisos', params={'ejercicio': ejercicio})
        assert response.status_code == 200, response.text
        avisos = response.json()['avisos']
        assert any(a['tipo'] == 'frasco_por_vencer' and a['idFrasco'] == por_vencer for a in avisos)
        assert any(a['tipo'] == 'frasco_vencido' and a['idFrasco'] == vencido for a in avisos)
        assert {a['idAplicacion'] for a in avisos if a['tipo'] == 'recupero_a_facturar'} == {recupero}
        assert {'campania_proxima', 'campania_atrasada', 'producto_sin_carencia'} <= {a['tipo'] for a in avisos}
        print('Avisos: vencido, por vencer, campañas, carencia y recupero propio vigente.')
        if os.environ.get('AUDIT_052_REQUERIMIENTO_LEGADO') != '1':
            terminado, = [a for a in avisos if a['tipo'] == 'campania_atrasada']
            assert 'revis' in terminado['texto'].lower() and 'sin cerr' not in terminado['texto'].lower(), terminado
            sql('DELETE FROM dbo.GanCampaniaOficial WHERE Ejercicio = ?', (ejercicio,))
            sin_campania = client.get(base + '/requerimiento', params={'ejercicio': ejercicio})
            assert 'campaña' in sin_campania.text.lower(), sin_campania.text
            if sin_campania.is_success:
                assert sin_campania.json()['renglones'] == [], sin_campania.text
    finally:
        sql('DROP VIEW dbo.vw_ProductosBase')
        bajas.close()
