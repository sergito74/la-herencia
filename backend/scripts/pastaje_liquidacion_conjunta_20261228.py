"""Pastaje: liquidación conjunta por cliente. Agrega PastajeLiquidacionTramos.IdContratoPastaje (contrato del renglón).
Idempotente. Simula por defecto; con --aplicar hace BACKUP DATABASE verificado y aplica.

Uso (desde backend/): python -m scripts.pastaje_liquidacion_conjunta_20261228 [--aplicar]
"""

from __future__ import annotations

import sys

from scripts.ganaderia_tablas_20261125 import _backup
from src.db.connection import fetch_all, get_connection


def main():
    falta = not fetch_all("SELECT 1 x FROM sys.columns WHERE object_id=OBJECT_ID('dbo.PastajeLiquidacionTramos') "
                          "AND name='IdContratoPastaje'")
    print("Columna IdContratoPastaje en tramos:", "a crear" if falta else "ya existe")
    if not falta or "--aplicar" not in sys.argv:
        return
    print(f"BACKUP_VERIFICADO={_backup()}")
    with get_connection(readonly=False) as cn:
        cur = cn.cursor()
        cur.execute("ALTER TABLE dbo.PastajeLiquidacionTramos ADD IdContratoPastaje INT NULL")
        cn.commit()
        cur.execute("UPDATE t SET IdContratoPastaje = l.IdContratoPastaje FROM dbo.PastajeLiquidacionTramos t "
                    "JOIN dbo.PastajeLiquidaciones l ON l.IdLiquidacion = t.IdLiquidacion")
        cn.commit()
    print("Aplicado")


if __name__ == "__main__":
    main()
