"""Efectos de consultar un resumen con candidatos sintéticos y SQL aislado."""

import os
import runpy
from collections import defaultdict
from contextlib import closing
from datetime import date

import pyodbc
from pytest import MonkeyPatch

os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_008_INEXISTENTE'
os.environ['LA_HERENCIA_LOCALDB_013'] = os.environ.get('TARJETAS_008_INSTANCIA', 'LaHerenciaCodexTarjetas008')
suite = runpy.run_path('tests/localdb/test_carga_resumenes_013_localdb.py')
with closing(pyodbc.connect(suite['_cs']('master'), autocommit=True)) as master:
    assert tuple(master.execute("SELECT CONVERT(int, SERVERPROPERTY('IsLocalDB')), "
                                "(SELECT COUNT(*) FROM sys.databases WHERE database_id > 4)").fetchone()) == (1, 0)

from src.features.tarjetas import repository as cards
from src.features.tarjetas_resumenes import repository as summaries

with MonkeyPatch.context() as patch:
    suite['db'].__wrapped__(patch)
    client = suite['client'].__wrapped__(patch)
    sql = suite['_sql']
    sql('CREATE TABLE dbo.Tarjetas_Resumenes (IdResumen int PRIMARY KEY, IdTarjeta int, FechaVencimiento date)')
    sql('CREATE TABLE dbo.TarjetasContacto (IdTarjeta int, IdContacto int)')
    sql('CREATE TABLE dbo.Tarjetas_Resumenes_Pagos (IdPago int IDENTITY PRIMARY KEY, IdResumen int, '
        'Fecha date, Importe money, Origen varchar(15), IdMovimientoOrigen int)')
    sql("INSERT dbo.Tarjetas_Resumenes VALUES (1,3,'2026-11-20'), (2,4,'2026-11-20')")
    sql('INSERT dbo.TarjetasContacto VALUES (3,55)')
    sql("INSERT dbo.[Movimientos BNA] ([Fecha / Hora Mov#], Concepto, Importe) VALUES ('2026-11-20','AUDITORIA',-100)")
    day = date(2026, 11, 20)

    def header(summary_id):
        return {**dict.fromkeys(summaries._CARGOS, 0), 'idTarjeta': summary_id + 2,
                'codigo': 'AUDITORIA', 'fechaCierre': day, 'fechaVencimiento': day,
                'impuestoSellos': 100}

    def compensation(card_id):
        paid = sum(row['importe'] for row in summaries.get_pagos(card_id - 2))
        return defaultdict(lambda: {'saldoPendiente': 100 - paid, 'creditoAplicado': 0})

    for repo in (cards, summaries):
        patch.setattr(repo, 'get_resumen_detalle', header)
        patch.setattr(repo, 'get_lineas', lambda summary_id: [])
        patch.setattr(repo, 'get_compensaciones', compensation)
    patch.setattr(cards, 'get_pagos_candidatos', lambda card_id: [
        {'fecha': day, 'importe': 100, 'origen': 'BNA', 'idMovimiento': 1},
    ] if card_id == 3 else [])

    for summary_id, expected in ((2, (100, 0)), (1, (0, 1)), (1, (0, 1))):
        response = client.get(f'/api/tarjetas-resumenes/{summary_id}')
        assert response.status_code == 200, response.text
        body = response.json()
        assert (body['saldoPendiente'], len(body['pagos'])) == expected, body
    assert suite['_escalar']('SELECT COUNT(*) FROM dbo.Tarjetas_Resumenes_Pagos') == 1
    assert suite['_escalar']('SELECT IdContacto FROM dbo.[Movimientos BNA]') == 55
    print('Sin candidato: 100 pendiente. Con candidato: 0, un pago y contacto bancario asignado. Repetición: un pago.')

    sql("INSERT dbo.Tarjetas_Resumenes VALUES (3,5,'2026-11-20')")
    sql('INSERT dbo.TarjetasContacto VALUES (5,56)')
    sql("INSERT dbo.[Movimientos BNA] ([Fecha / Hora Mov#], Concepto, Importe) "
        "VALUES ('2026-11-20','CANDIDATO 2',-100), ('2026-11-20','CANDIDATO 3',-100)")
    patch.setattr(cards, 'get_pagos_candidatos', lambda card_id: [
        {'fecha': day, 'importe': 100, 'origen': 'BNA', 'idMovimiento': movement_id}
        for movement_id in (3, 2)
    ])
    response = client.get('/api/tarjetas-resumenes/3')
    assert response.status_code == 200, response.text
    assert [payment['idMovimientoOrigen'] for payment in response.json()['pagos']] == [3]
    assert tuple(sql('SELECT IdContacto FROM dbo.[Movimientos BNA] WHERE IdMovimientoBNA > 1 '
                     'ORDER BY IdMovimientoBNA')[i][0] for i in range(2)) == (None, 56)
    print('Dos pagos exactos: la consulta registra el primero que devuelve el buscador.')

    writes = []
    patch.setattr(summaries, 'get_lineas', lambda summary_id: [{
        'idLineaConsumo': 90, 'fechaCompra': day, 'detalle': 'AUDITORIA COMPRA', 'importe': 80,
        'idContacto': 57, 'nroDocumento': 'F-90',
    }])
    patch.setattr(summaries, 'vincular_compra', lambda *args: writes.append(args))
    fetch_all = summaries.fetch_all
    candidates = []

    def search(query, params=()):
        if 'FROM dbo.Compras' in query:
            assert params == (57, 'F-90')
            return candidates
        return fetch_all(query, params)

    patch.setattr(summaries, 'fetch_all', search)
    for candidate_ids, expected_writes in (([], []), ([91, 92], []), ([91], [(90, 91, 80)])):
        candidates[:] = [{'IdDeuda': candidate_id} for candidate_id in candidate_ids]
        result = client.get('/api/tarjetas-resumenes/1')
        assert result.status_code == 200, result.text
        assert writes == expected_writes
    print('Compras: la consulta pide vincular solo cuando hay una candidata exacta.')
