"""Comprobante de transferencia del pago por socio (14/12/2026): ruta del PDF/imagen en MovimientosCuentaSocio
(sirve también para los pagos viejos registrados como Devolucion de una compra).

Uso desde backend: .venv/Scripts/python.exe -m scripts.agregar_comprobante_pago_socio
Solo WC: backup COPY_ONLY verificado antes del DDL; columna nullable, no toca datos.
"""

from __future__ import annotations

import pyodbc

from src.db.connection import CONNECTION_STRING, _assert_target_is_wc
from src.features.vinculos.backup import backup_verificado


def main() -> None:
    _assert_target_is_wc()
    with pyodbc.connect(CONNECTION_STRING, autocommit=True) as cn:
        if cn.execute("SELECT 1 FROM sys.columns WHERE object_id=OBJECT_ID('dbo.MovimientosCuentaSocio') "
                      "AND name='Comprobante'").fetchone():
            print("ya existe")
            return
    print(backup_verificado("comprobante_pago_socio"))
    with pyodbc.connect(CONNECTION_STRING, autocommit=True) as cn:
        cn.execute("ALTER TABLE dbo.MovimientosCuentaSocio ADD Comprobante nvarchar(400) NULL")
        if cn.execute("SELECT 1 FROM sys.columns WHERE object_id=OBJECT_ID('dbo.PagosSocioProveedor') AND name='Comprobante'").fetchone():
            # primera versión del 14/12/2026 la puso en PagosSocioProveedor: se pasa y se quita
            cn.execute("EXEC('UPDATE m SET Comprobante=p.Comprobante FROM dbo.MovimientosCuentaSocio m JOIN "
                       "dbo.PagosSocioProveedor p ON p.IdMovimientoSocio=m.IdMovimiento WHERE p.Comprobante IS NOT NULL')")
            cn.execute("ALTER TABLE dbo.PagosSocioProveedor DROP COLUMN Comprobante")
    print("columna agregada")


if __name__ == "__main__":
    main()
