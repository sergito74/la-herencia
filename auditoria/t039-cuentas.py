"""Verifica la identidad del archivo al cambiar la cuenta BNA en LocalDB privada."""

import os
import runpy
from contextlib import closing

import pyodbc
from pytest import MonkeyPatch

os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_013_INEXISTENTE'
os.environ['LA_HERENCIA_LOCALDB_013'] = 'LaHerenciaCodexT039Cuentas'
suite = runpy.run_path('tests/localdb/test_carga_resumenes_013_localdb.py')
with closing(pyodbc.connect(suite['_cs']('master'), autocommit=True)) as master:
    assert tuple(master.execute("SELECT CONVERT(int, SERVERPROPERTY('IsLocalDB')), "
                                "(SELECT COUNT(*) FROM sys.databases WHERE database_id > 4)").fetchone()) == (1, 0)

for formato in ('excel', 'pdf'):
    with MonkeyPatch.context() as patch:
        suite['db'].__wrapped__(patch)
        suite['lector_bna'].__wrapped__(patch)
        suite['sin_canjes'].__wrapped__(patch)
        from src.features.tesoreria import confirmacion_carga

        rows = [dict(suite['_mov'](25, -12, 'AUDITORIA T039', '42'), idContacto=None)]
        if formato == 'excel':
            for name in ('original.xls', 'renombrado.xls'):
                suite['ARCHIVOS_BNA'][name] = rows

            def confirmar(nombre):
                return confirmacion_carga.confirmar_carga('bna', nombre + '.xls', b'T039 cuentas')

        else:
            def confirmar(nombre):
                return suite['_pdf_tx']('bna', nombre + '.pdf', rows, 'a' * 64)

        first = confirmar('original')
        sql = suite['_sql']
        sql("UPDATE dbo.CuentasBancarias SET FechaBaja = '2026-11-26' WHERE IdCuentaBancaria = 7")
        sql("INSERT dbo.CuentasBancarias VALUES (8, 'BNA', NULL)")
        second = confirmar('renombrado')
        retry = confirmar('original')
        assert not first['reprocesado'] and not second['reprocesado']
        assert first['idCarga'] != second['idCarga']
        assert retry == {**second, 'reprocesado': True}
        assert [tuple(row) for row in sql('SELECT Cuenta, CantidadCargados FROM dbo.CargasResumenBancario ORDER BY Cuenta')] == [('7', 1), ('8', 1)]
        assert [row[0] for row in sql('SELECT IdCuentaBancaria FROM dbo.[Movimientos BNA] ORDER BY IdCuentaBancaria')] == [7, 8]
        assert suite['_escalar']('SELECT COUNT(*) FROM dbo.CargasResumenBancario_Movimientos') == 2
        print(f'{formato}: dos cuentas, dos cargas y dos vínculos. El reintento reutilizó solo su propia carga.')
