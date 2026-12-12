"""056 T003 (solo lectura): aplicaciones vigentes repetidas que impedirían el índice único filtrado."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.db.connection import fetch_all  # noqa: E402


def main() -> None:
    tipo = fetch_all("SELECT DATA_TYPE t, IS_NULLABLE n FROM INFORMATION_SCHEMA.COLUMNS "
                     "WHERE TABLE_NAME='AplicacionesPago' AND COLUMN_NAME='Anulada'")
    print("Anulada:", tipo)
    filas = fetch_all(
        "SELECT OrigenMovimiento, IdMovimientoOrigen, TipoDocumento, IdDocumentoAplicado, COUNT(*) AS n, "
        "SUM(ImporteAplicado) AS total, MIN(IdAplicacion) AS primera, MAX(IdAplicacion) AS ultima "
        "FROM dbo.AplicacionesPago WHERE Anulada = 0 "
        "GROUP BY OrigenMovimiento, IdMovimientoOrigen, TipoDocumento, IdDocumentoAplicado HAVING COUNT(*) > 1 "
        "ORDER BY OrigenMovimiento, IdMovimientoOrigen")
    print(f"Grupos duplicados vigentes: {len(filas)}")
    for f in filas:
        print(f)


if __name__ == "__main__":
    main()
