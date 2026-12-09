"""Crea `dbo.PlanAgricolaSeguimiento` en `WC` (043, Fideicomiso La Esperanza, 09/12/2026).

Marca qué renglones del plan agrícola (lote + cultivo + campaña) cubre el servicio de seguimiento de cultivos de un
asesor. Sergio (09/12/2026): el seguimiento cubre "solo los lotes que indique"; la factura mensual se reparte por la
superficie de esos lotes. Tabla nueva, no toca `PlanAgricola` (heredada).

Idempotente. Nunca corre contra `LaHerencia`.
Uso (desde backend/):  .venv\\Scripts\\python.exe -m scripts.crear_tabla_plan_agricola_seguimiento
"""

import pyodbc

from src.db.connection import CONNECTION_STRING, DATABASE, _assert_target_is_wc

DDL = """
IF OBJECT_ID('dbo.PlanAgricolaSeguimiento', 'U') IS NULL
CREATE TABLE dbo.PlanAgricolaSeguimiento (
    IdPlanAgricola int      NOT NULL,
    IdContacto     int      NOT NULL,
    FechaAlta      datetime2 NOT NULL DEFAULT SYSDATETIME(),
    CONSTRAINT PK_PlanAgricolaSeguimiento PRIMARY KEY (IdPlanAgricola, IdContacto)
)
"""


def main() -> None:
    _assert_target_is_wc()
    conn = pyodbc.connect(CONNECTION_STRING, autocommit=False)
    try:
        conn.cursor().execute(DDL)
        conn.commit()
        print(f"dbo.PlanAgricolaSeguimiento lista en {DATABASE}")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
