"""Tabla de reasignaciones del recuento entre cultivos de una orden (22/12/2026, pedido de Sergio).

Un cultivo de la orden que todavía no se sembró no puede tener asignados más kilos de los que quedan en el depósito:
al confirmar un recuento, el exceso pasa a los cultivos ya sembrados de esa orden. Se registra cada renglón del reparto
(Ordenes_Trabajo_Distrib) con la cantidad anterior y la nueva, para mostrarlo y revertirlo si se anula el recuento.

Idempotente; hace un respaldo verificado antes de crear.
Uso (desde backend/):  python -m scripts.crear_tabla_reasignacion_recuento
"""

import pyodbc

from src.db.connection import CONNECTION_STRING, _assert_target_is_wc

TABLAS = [
    """
    IF OBJECT_ID('dbo.Ordenes_Trabajo_ReasignacionRecuento', 'U') IS NULL
    CREATE TABLE dbo.Ordenes_Trabajo_ReasignacionRecuento (
        IdReasignacion    int IDENTITY(1,1) PRIMARY KEY,
        IdRecuentoDetalle int           NOT NULL,
        IdDistrib         int           NOT NULL,
        CantidadAnterior  decimal(18,4) NOT NULL,
        CantidadNueva     decimal(18,4) NOT NULL,
        FechaAlta         datetime2     NOT NULL DEFAULT SYSDATETIME()
    )
    """,
    """
    IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_OT_ReasignacionRecuento_Detalle')
    CREATE INDEX IX_OT_ReasignacionRecuento_Detalle ON dbo.Ordenes_Trabajo_ReasignacionRecuento (IdRecuentoDetalle)
    """,
]


def main() -> None:
    _assert_target_is_wc()
    from src.features.vinculos.backup import backup_verificado

    print(f"Respaldo verificado: {backup_verificado('reasignacion-recuento')}")
    with pyodbc.connect(CONNECTION_STRING, autocommit=True) as conn:
        cur = conn.cursor()
        for sql in TABLAS:
            cur.execute(sql)
    print("Tabla de reasignaciones lista.")


if __name__ == "__main__":
    main()
