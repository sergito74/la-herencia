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

    for summary_id, label, amounts in (
        (3, 'Pagos individuales A→B', (100, 100)),
        (4, 'Pagos individuales B→A', (100, 100)),
        (5, 'Pares A→B', (60, 40, 70, 30)),
        (6, 'Pares B→A', (60, 40, 70, 30)),
        (7, 'Par único', (60, 40)),
    ):
        card_id = summary_id + 2
        contact_id = summary_id + 53
        sql('INSERT dbo.Tarjetas_Resumenes VALUES (?,?,?)', (summary_id, card_id, day))
        sql('INSERT dbo.TarjetasContacto VALUES (?,?)', (card_id, contact_id))
        candidates = []
        for amount in amounts:
            movement_id = suite['_escalar'](
                'INSERT dbo.[Movimientos BNA] ([Fecha / Hora Mov#], Concepto, Importe) '
                'OUTPUT INSERTED.IdMovimientoBNA VALUES (?,?,?)', (day, 'AUDITORIA', -amount))
            candidates.append({'fecha': day, 'importe': amount, 'origen': 'BNA', 'idMovimiento': movement_id})
        if summary_id in (4, 6):
            candidates.reverse()
        patch.setattr(cards, 'get_pagos_candidatos', lambda requested_card: candidates if requested_card == card_id else [])
        response = client.get(f'/api/tarjetas-resumenes/{summary_id}')
        assert response.status_code == 200, response.text
        payments = [row[0] for row in sql(
            'SELECT IdMovimientoOrigen FROM dbo.Tarjetas_Resumenes_Pagos WHERE IdResumen = ? ORDER BY IdPago',
            (summary_id,))]
        contacts = [suite['_escalar']('SELECT IdContacto FROM dbo.[Movimientos BNA] WHERE IdMovimientoBNA = ?',
                                      (c['idMovimiento'],)) for c in candidates]
        assert [payment['idMovimientoOrigen'] for payment in response.json()['pagos']] == payments
        assert contacts == [contact_id if c['idMovimiento'] in payments else None for c in candidates]
        print(f'{label}: candidatos={[c["idMovimiento"] for c in candidates]}, pagos={payments}, contactos={contacts}, '
              f'saldo={response.json()["saldoPendiente"]}')
        if summary_id == 7:
            assert payments == [c['idMovimiento'] for c in candidates]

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
