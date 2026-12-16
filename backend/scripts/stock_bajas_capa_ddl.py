"""16/12/2026 (Sergio): una baja de stock puede indicar de qué remito sale (IdDetalleRemito). Ej.: la semilla de soja
DM 40R21 que perdió PG era el sobrante de Bayá Casal, no la semilla propia que tomaba el FIFO. Solo WC. Re-corrible;
deja copia previa del detalle de bajas."""

from __future__ import annotations

import pyodbc

from src.db.connection import CONNECTION_STRING, _assert_target_is_wc


def main() -> None:
    _assert_target_is_wc()
    with pyodbc.connect(CONNECTION_STRING) as conn:
        cur = conn.cursor()
        if cur.execute("SELECT DB_NAME()").fetchone()[0] != "WC":
            raise RuntimeError("Solo WC")
        cur.execute("""IF OBJECT_ID('dbo.Stock_Bajas_Detalle_bk20261216') IS NULL
            SELECT * INTO dbo.Stock_Bajas_Detalle_bk20261216 FROM dbo.Stock_Bajas_Detalle""")
        cur.execute("""IF COL_LENGTH('dbo.Stock_Bajas_Detalle', 'IdDetalleRemito') IS NULL
            ALTER TABLE dbo.Stock_Bajas_Detalle ADD IdDetalleRemito int NULL""")
        conn.commit()
        print("ok")


if __name__ == "__main__":
    main()
