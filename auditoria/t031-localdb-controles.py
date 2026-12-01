"""Ejecutar desde backend después de pytest de T031 en la instancia de auditoría."""

import os
import runpy
from contextlib import closing
from time import monotonic
from unittest.mock import patch

import pyodbc

os.environ["LA_HERENCIA_DSN"] = "AUDITORIA_013_INEXISTENTE"
scope = runpy.run_path("../auditoria/t031-controles.py")
upload = scope["upload"]
from src.db import connection
from src.features.tesoreria import auto_conciliacion, router

cs = (
    r"Driver={ODBC Driver 17 for SQL Server};"
    r"Server=(localdb)\LaHerenciaCodex013_283f852;Database=WC;Trusted_Connection=Yes"
)
with closing(pyodbc.connect(cs, autocommit=True)) as holder:
    cursor = holder.cursor()
    server = cursor.execute("SELECT CONVERT(int, SERVERPROPERTY('IsLocalDB')), DB_NAME()").fetchone()
    assert tuple(server) == (1, "WC")
    tables = ("[Movimientos BNA]", "CargasResumenBancario", "CargasResumenBancario_Movimientos")

    def counts():
        return [cursor.execute(f"SELECT COUNT(*) FROM dbo.{table}").fetchval() for table in tables]

    before = counts()
    cursor.execute(
        "SET NOCOUNT ON; DECLARE @r int; EXEC @r = sys.sp_getapplock "
        "@Resource=N'LaHerencia:carga-resumen:bna', @LockMode='Exclusive', "
        "@LockOwner='Session', @LockTimeout=0; SELECT @r"
    )
    assert cursor.fetchval() == 0
    try:
        with patch.object(connection, "CONNECTION_STRING", cs):
            start = monotonic()
            result = upload("confirmar")
            elapsed = monotonic() - start
        assert result.status_code == 400 and elapsed >= 9.9 and counts() == before
        print(f"Bloqueo real LocalDB: HTTP {result.status_code} en {elapsed:.2f} s; conteos {before} sin cambios.")
    finally:
        cursor.execute("EXEC sys.sp_releaseapplock @Resource=N'LaHerencia:carga-resumen:bna', @LockOwner='Session'")

    with (
        patch.object(connection, "CONNECTION_STRING", cs),
        patch.object(auto_conciliacion, "conciliar_en_segundo_plano"),
        patch.object(router, "_actualizar_listados_en_segundo_plano"),
    ):
        result = upload("confirmar")
        assert result.status_code == 200 and result.json()["insertados"] == 1, result.text
        retry = upload("confirmar")
        assert retry.status_code == 200 and retry.json()["omitidosDuplicado"] == 1, retry.text
    assert counts() == [before[0] + 1, before[1] + 2, before[2] + 1], counts()
    print(f"BNA XLS BIFF sintético con lector real y SQL real: una inserción, una omisión, un vínculo. Conteos {counts()}.")
