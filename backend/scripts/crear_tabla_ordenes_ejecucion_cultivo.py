"""Crea `dbo.OrdenesTrabajoEjecucionCultivo` en `WC` (055-ejecucion-parcial-ordenes, Sergio 11/12/2026).

Una fila por orden de trabajo × cultivo/campaña:
- FechaEjecucion: cuándo se ejecutó ese cultivo de la orden (NULL = pendiente). La orden queda "Ejecutada" cuando
  todos sus cultivos tienen fecha; mientras tanto es una ejecución parcial.
- SuperficieFacturada: hectáreas sembradas según las facturas vinculadas (solo se registra y se muestra; no cambia
  el reparto de insumos entre lotes).

Idempotente: si la tabla ya existe no hace nada. Nunca corre contra `LaHerencia`. Tabla nueva, sin datos previos:
se revierte con DROP TABLE.
Uso (desde backend/):  .venv\\Scripts\\python.exe -m scripts.crear_tabla_ordenes_ejecucion_cultivo
"""

import pyodbc

from src.db.connection import CONNECTION_STRING, DATABASE, _assert_target_is_wc

DDL = """
IF OBJECT_ID('dbo.OrdenesTrabajoEjecucionCultivo', 'U') IS NULL
CREATE TABLE dbo.OrdenesTrabajoEjecucionCultivo (
    IdOrdenTrabajo      int            NOT NULL,
    IdCultivo           int            NOT NULL,
    IdCampania          int            NOT NULL,
    FechaEjecucion      date           NULL,
    SuperficieFacturada decimal(12, 2) NULL,
    Usuario             nvarchar(100)  NULL,
    FechaRegistro       datetime2      NOT NULL CONSTRAINT DF_OTEjecCultivo_Fecha DEFAULT SYSUTCDATETIME(),
    CONSTRAINT PK_OrdenesTrabajoEjecucionCultivo PRIMARY KEY (IdOrdenTrabajo, IdCultivo, IdCampania)
)
"""


def main() -> None:
    _assert_target_is_wc()
    conn = pyodbc.connect(CONNECTION_STRING, autocommit=True)
    try:
        conn.cursor().execute(DDL)
    finally:
        conn.close()
    print(f"OK: dbo.OrdenesTrabajoEjecucionCultivo lista en {DATABASE}.")


if __name__ == "__main__":
    main()
