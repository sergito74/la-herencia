"""Remitos de Bayá Casal desde la bóveda (01/12/2026). Re-corrible.

1. dbo.BayaArticuloProducto: código de artículo del portal de Bayá Casal → producto y unidad del sistema. Se siembra
   con la historia (renglones de factura con su remito de origen, backups/baya-origen-remitos.json, cruzados con los
   remitos cargados) y la bóveda la sigue aprendiendo en cada pasada (gana el uso más reciente).
2. DocumentosNuevos admite el módulo 'remitos' (avisos de remitos cargados solos o para cargar a mano).

DDL: se confirma aunque falle lo demás. Es aditivo (tabla nueva + CHECK ampliado); el CHECK anterior queda en el log.
Uso (desde backend/): python -m scripts.crear_esquema_remitos_portal_baya
"""

from __future__ import annotations

import json
from pathlib import Path

import pyodbc

from src.db.connection import CONNECTION_STRING, _assert_target_is_wc, fetch_all
from src.features.boveda import remitos_baya

ORIGEN = Path(__file__).resolve().parents[2] / "backups" / "baya-origen-remitos.json"
MODULOS = ("pagos", "sin_clasificar", "cuentas_corrientes", "tesoreria", "granos", "ventas", "impuestos", "compras", "remitos")


def _ddl(sql: str) -> None:
    _assert_target_is_wc()
    with pyodbc.connect(CONNECTION_STRING) as conn:
        cur = conn.cursor()
        if cur.execute("SELECT DB_NAME()").fetchone()[0] != "WC":
            raise RuntimeError("Solo WC")
        cur.execute(sql)
        conn.commit()


def main() -> None:
    _ddl("""
        IF OBJECT_ID('dbo.BayaArticuloProducto') IS NULL
        CREATE TABLE dbo.BayaArticuloProducto (
            CodigoArticulo nvarchar(20) NOT NULL CONSTRAINT PK_BayaArticuloProducto PRIMARY KEY,
            Descripcion nvarchar(200) NULL,
            IdFormulado int NOT NULL,
            Unidad nvarchar(20) NOT NULL,
            FechaUso datetime2 NULL,
            Actualizado datetime2 NOT NULL CONSTRAINT DF_BayaArticuloProducto_Act DEFAULT SYSDATETIME()
        )""")
    previo = fetch_all("SELECT definition AS d FROM sys.check_constraints WHERE name = 'CK_DocumentosNuevos_Modulo'")
    print("CHECK anterior:", previo[0]["d"] if previo else None)
    if not previo or "'remitos'" not in previo[0]["d"]:
        lista = ", ".join(f"'{m}'" for m in MODULOS)
        _ddl("ALTER TABLE dbo.DocumentosNuevos DROP CONSTRAINT CK_DocumentosNuevos_Modulo")
        _ddl(f"ALTER TABLE dbo.DocumentosNuevos ADD CONSTRAINT CK_DocumentosNuevos_Modulo CHECK (Modulo IN ({lista}))")
    renglones = []
    if ORIGEN.exists():
        for v in json.loads(ORIGEN.read_text(encoding="utf-8")).values():
            for r in v.get("renglones", []):
                renglones.append(remitos_baya.RenglonPortal(
                    remito=r["remito"][-8:], fecha=None, articulo=r["articulo"], descripcion=r["descripcion"],
                    cantidad=r["cantidad"], tc=0.0, precio=0.0))
    print("artículos aprendidos de la historia:", remitos_baya.aprender(renglones))


if __name__ == "__main__":
    main()
