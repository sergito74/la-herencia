"""Contrasta la API de Cuentas Corrientes con un mayor sintético independiente."""

import os
import runpy
from contextlib import closing
from datetime import date
from decimal import Decimal

import pyodbc
from pytest import MonkeyPatch

os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_004_INEXISTENTE'
os.environ['LA_HERENCIA_LOCALDB_013'] = os.environ.get('CC004_INSTANCIA', 'LaHerenciaCodexCC004')
suite = runpy.run_path('tests/localdb/test_carga_resumenes_013_localdb.py')
with closing(pyodbc.connect(suite['_cs']('master'), autocommit=True)) as master:
    assert tuple(master.execute("SELECT CONVERT(int, SERVERPROPERTY('IsLocalDB')), "
                                "(SELECT COUNT(*) FROM sys.databases WHERE database_id > 4)").fetchone()) == (1, 0)

from src.features.auditoria_cuentas import bimonetaria

issue, paid = date(2026, 11, 20), date(2026, 11, 26)
rows = [
    {'Fecha': issue, 'Documento': 'Factura', 'Nro Documento': 'F-AUD', 'Deuda': 100,
     'Credito': 0, 'Origen': 'Compras', 'IdOrigen': 81},
    {'Fecha': paid, 'Documento': 'Pago', 'Nro Documento': 'P-AUD', 'Deuda': 0,
     'Credito': 4000, 'Origen': 'Galicia', 'IdOrigen': 1},
]
invoice_usd, exchange, payment_ars = map(Decimal, ('100', '100', '4000'))
expected_ars = float(payment_ars - invoice_usd * exchange)

with MonkeyPatch.context() as patch:
    suite['db'].__wrapped__(patch)
    client = suite['client'].__wrapped__(patch)
    sql = suite['_sql']
    sql('CREATE TABLE dbo.Compras (IdDeuda int PRIMARY KEY, IdContacto int, [Nro Documento] varchar(30))')
    sql("INSERT dbo.Contactos VALUES (1,'Proveedor sintetico')")
    sql("INSERT dbo.Compras VALUES (81,1,'F-AUD')")
    sql("INSERT dbo.[Movimientos Galicia] (Fecha,[Descripción],[Débitos]) VALUES ('2026-11-26','P-AUD',4000)")
    patch.setattr(bimonetaria, '_vista_en_memoria', lambda refrescar=False: (
        {1: rows}, {81: {'moneda': 'Dolares', 'tc': 100}}, {},
    ))
    patch.setattr(bimonetaria, 'cuentas_con_tc_pactado', lambda: set())
    patch.setattr(bimonetaria, 'cuentas_usd_tc_comprobante', lambda: set())
    base = '/api/cuentas-corrientes/contactos/1'
    for payment_rate in (100, 125):
        quote = bimonetaria.CotizacionBNA({date(2026, 11, 25): payment_rate})
        patch.setattr(bimonetaria, 'cotizacion_bna', lambda: quote)
        expected_usd = float(payment_ars / Decimal(payment_rate) - invoice_usd)
        summary, ledger = (client.get(base + endpoint) for endpoint in ('/saldo', '/movimientos'))
        assert summary.status_code == ledger.status_code == 200, (summary.text, ledger.text)
        assert (summary.json()['saldoParcial'], summary.json()['saldoDolares']) == (expected_ars, expected_usd)
        invoice, payment = ledger.json()['items']
        assert (invoice['saldoParcial'], invoice['saldoDolares']) == (-10000, -100)
        assert (payment['saldoParcial'], payment['saldoDolares']) == (expected_ars, expected_usd)
        assert (invoice['importeOriginal'], invoice['tipoCambio']) == (100, 100)
        assert (invoice['origen']['idCompra'], invoice['origen']['numeroDocumento']) == (81, 'F-AUD')
        assert (payment['origen']['medio'], payment['origen']['idMovimiento']) == ('galicia', 1)
        filtered = client.get(base + '/movimientos', params={'fechaDesde': paid.isoformat(), 'pageSize': 1})
        assert filtered.status_code == 200, filtered.text
        assert filtered.json()['items'] == [payment] and filtered.json()['total'] == 1
        print(f'Cotización {payment_rate}: ARS {expected_ars}, USD {expected_usd}; orígenes en SQL.')
