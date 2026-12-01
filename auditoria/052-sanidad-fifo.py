"""Une la baja sanitaria SQL real al cálculo FIFO sobre dos remitos sintéticos."""

import os
import runpy
from datetime import date

from pytest import MonkeyPatch

assert os.environ.get('LA_HERENCIA_LOCALDB_052') == 'LaHerenciaCodex052CierreSanidad'
os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_052_SANIDAD_INEXISTENTE'
suite = runpy.run_path('tests/localdb/test_ganaderia_e2_localdb.py')

from src.db import connection
from src.features.ganaderia import sanidad
from src.features.remitos import stock_datos, stock_repo

existencia_real = stock_repo._existencia
convertir_real = stock_repo._convertir_a_base
recepciones = [
    {'idDetalle': 1, 'idRemito': 1, 'fecha': date(2026, 1, 1), 'nroRemito': 'A', 'idProducto': 5000,
     'cantidad': 3, 'unidad': 'ML'},
    {'idDetalle': 2, 'idRemito': 2, 'fecha': date(2026, 2, 1), 'nroRemito': 'B', 'idProducto': 5000,
     'cantidad': 8, 'unidad': 'ML'},
]


def datos(consulta, parametros=()):
    if 'FROM dbo.Stock_Bajas_Detalle' in consulta:
        return connection.fetch_all(consulta, parametros)
    if 'FROM dbo.Remitos_Detalles' in consulta:
        return recepciones
    if 'FROM dbo.RemitoValorProveedor' in consulta:
        return [{'id': 1, 'p': 2, 'tc': 1}, {'id': 2, 'p': 5, 'tc': 1}]
    return []


with MonkeyPatch.context() as patch:
    migracion = suite['localdb'].__wrapped__(patch)
    bajas = suite['sanidad_stock'].__wrapped__(migracion, patch)
    next(bajas)
    try:
        patch.setattr(stock_datos, 'fetch_all', datos)
        patch.setattr(stock_datos, 'unidades_base', lambda: {5000: 'ML'})
        patch.setattr(stock_datos, 'equivalencias', lambda: {})
        patch.setattr(stock_repo, 'unidades_base', stock_datos.unidades_base)
        patch.setattr(stock_repo, 'equivalencias', stock_datos.equivalencias)
        patch.setattr(stock_repo, '_existencia', existencia_real)
        patch.setattr(stock_repo, '_convertir_a_base', convertir_real)
        patch.setattr(stock_datos.capas_factura, 'renglones_sin_remito', lambda *_: [])

        frasco = suite['_producto_y_frasco'](sanidad)
        categoria = suite['_id']('Vacas')
        assert stock_datos.calcular_stock(5000)[5000]['existencia'] == 11
        salida = sanidad.registrar_aplicacion({'fecha': date(2026, 5, 1), 'establecimiento': 1, 'idFrasco': frasco,
            'detalle': [{'categoria': categoria, 'dueno': 'propio', 'cabezas': 5}]}, 'auditoria')
        despues = stock_datos.calcular_stock(5000)[5000]
        (clave, consumo), = despues['consumos'].items()
        assert [(r['capa'], r['cantidad']) for r in consumo['items']] == [('R1', 3), ('R2', 2)]
        assert despues['existencia'] == 6 and consumo['costo'] == 16
        assert despues['salidaMeta'][clave]['idCentro'] == 2
        sanidad.anular_aplicacion(salida['idAplicacion'], 'Control de restitución')
        restaurado = stock_datos.calcular_stock(5000)[5000]
        assert restaurado['existencia'] == 11 and not restaurado['consumos']
        print('FIFO: 5 unidades consumieron 3 del remito anterior y 2 del siguiente; la anulación restituyó las 11.')
    finally:
        bajas.close()
