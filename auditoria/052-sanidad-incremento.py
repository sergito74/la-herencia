"""Contrastes sintéticos de Sanidad. Ejecutar desde backend con una LocalDB privada de auditoría."""

import os
import runpy
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from time import sleep

from pytest import MonkeyPatch

assert os.environ.get('LA_HERENCIA_LOCALDB_052') in {'LaHerenciaCodex052SanidadFinal', 'LaHerenciaCodex052TEC017'}
os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_052_SANIDAD_INEXISTENTE'
suite = runpy.run_path('tests/localdb/test_ganaderia_e2_localdb.py')

from src.features.ganaderia import sanidad
from src.features.remitos import stock_repo


with MonkeyPatch.context() as patch:
    localdb = suite['localdb'].__wrapped__(patch)
    with_stock = suite['sanidad_stock'].__wrapped__(localdb, patch)
    next(with_stock)
    try:
        sql = suite['_sql']
        frasco = suite['_producto_y_frasco'](sanidad, dosis_iniciales=100)
        categoria = suite['_id']('Vacas')
        fecha = date(2026, 5, 1)
        base = {'fecha': fecha, 'establecimiento': 1, 'idFrasco': frasco}

        def aplicar(dueno, propia, confirmar=False):
            return sanidad.registrar_aplicacion({**base, 'detalle': [
                {'categoria': categoria, 'dueno': dueno, 'cabezas': 10, 'dosisPropia': propia},
            ]}, 'auditoria', confirmar=confirmar)

        externa = aplicar('tercero', False)
        assert not externa['bajaStock'] and not externa['recuperoAFacturar']
        assert sql('SELECT COUNT(*) FROM dbo.Stock_Bajas')[0][0] == 0
        recupero = aplicar('tercero', True)
        assert recupero['bajaStock'] and recupero['recuperoAFacturar']
        assert tuple(sql('SELECT SUM(Dosis), SUM(CAST(DosisPropia AS int)) FROM dbo.GanAplicacionDetalle')[0]) == (20, 1)
        print('Terceros: producto externo sin baja; producto propio con baja y recupero identificable.')

        arranque = Barrier(2, timeout=10)
        lectura = Barrier(2, timeout=10)
        corregido = os.environ.get('AUDIT_052_ESPERAR_CORRECCION') == '1'

        def existencia(producto):
            usado = sql('SELECT SUM(Cantidad) FROM dbo.Stock_Bajas_Detalle WHERE IdProducto = ?', (producto,))[0][0]
            if corregido:
                sleep(0.25)
            else:
                lectura.wait()
            return 20 - usado

        patch.setattr(stock_repo, '_existencia', existencia)
        patch.setattr(stock_repo, 'opciones_bajas', lambda: {'rubros': [{'idRubro': 1}], 'centros': [{'idCentro': 2}]})
        ordinaria = {'fecha': fecha, 'motivo': 'Deterioro', 'idRubro': 1, 'idCentro': 2,
                     'renglones': [{'idProducto': 5000, 'cantidad': 10, 'unidad': 'ml'}]}
        def intentar(accion, *args):
            arranque.wait()
            try:
                accion(*args)
            except (sanidad.SinStockOConfirmar, stock_repo.RequiereConfirmacion):
                return 'requiere confirmación'
            return 'guardado'

        patch.setattr(stock_repo, '_productos_por_id', lambda _: {5000: {'producto': 'Insumo sintético'}})
        with ThreadPoolExecutor(max_workers=2) as workers:
            sanitaria = workers.submit(intentar, aplicar, 'propio', True)
            baja = workers.submit(intentar, stock_repo.crear_baja, ordinaria)
            estados = sorted((sanitaria.result(timeout=15), baja.result(timeout=15)))
        total = sql('SELECT SUM(Cantidad) FROM dbo.Stock_Bajas_Detalle')[0][0]
        if corregido:
            assert estados == ['guardado', 'requiere confirmación'] and total == 20, (estados, total)
            print('Baja ordinaria y sanitaria concurrentes: una baja y un pedido de confirmación; saldo cero.')
            if sanitaria.result() == 'requiere confirmación':
                assert aplicar('propio', True, confirmar=True)['bajaStock']
            else:
                assert stock_repo.crear_baja(ordinaria, confirmar=True)
            assert sql('SELECT SUM(Cantidad) FROM dbo.Stock_Bajas_Detalle')[0][0] == 30
            print('Con confirmación explícita se permite la baja pendiente.')
        else:
            assert estados == ['guardado', 'guardado'] and total == 30, (estados, total)
            print('Baja ordinaria y sanitaria concurrentes: dos bajas de 10 sobre 10 disponibles, saldo -10 sin confirmar.')
    finally:
        with_stock.close()
