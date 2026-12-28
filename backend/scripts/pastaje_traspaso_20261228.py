"""Pastaje: traspaso de dueño. Agrega PastajeBitacora.IdDetalleVenta (renglón de venta que originó el ingreso) con
índice único filtrado, para que una venta no se traspase dos veces. Idempotente. Simula por defecto; con --aplicar hace
BACKUP DATABASE verificado y aplica.

Uso (desde backend/): python -m scripts.pastaje_traspaso_20261228 [--aplicar]
"""

from __future__ import annotations

import sys

from scripts.ganaderia_tablas_20261125 import _backup
from src.db.connection import fetch_all, get_connection


def _falta() -> bool:
    return not fetch_all("SELECT 1 x FROM sys.columns WHERE object_id=OBJECT_ID('dbo.PastajeBitacora') AND name='IdDetalleVenta'")


def main():
    falta = _falta()
    print("Columna IdDetalleVenta:", "a crear" if falta else "ya existe")
    if not falta or "--aplicar" not in sys.argv:
        return
    print(f"BACKUP_VERIFICADO={_backup()}")
    with get_connection(readonly=False) as cn:
        cur = cn.cursor()
        cur.execute("ALTER TABLE dbo.PastajeBitacora ADD IdDetalleVenta INT NULL")
        cur.execute("CREATE UNIQUE INDEX UX_PastajeBitacora_DetalleVenta ON dbo.PastajeBitacora(IdDetalleVenta) "
                    "WHERE IdDetalleVenta IS NOT NULL AND Estado = 'vigente'")
        cn.commit()
    print("Aplicado")


if __name__ == "__main__":
    main()
