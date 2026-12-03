"""053 Plan Sanitario 2027 · Catálogo sanitario propio y vínculo con rubros de Compras.

100 % aditivo: NO altera `dbo.GanProductoSanitario`, `dbo.vw_ProductosBase`, `dbo.Rubros`
ni tablas del 052/053/TB05/TB06.

Crea dos tablas aditivas:
- `dbo.GanProductoSanitarioCatalogo` (1:1 con `GanProductoSanitario`): conserva el nombre,
  la clave natural única (`UX_GanProdSanCat_Clave`), la marca de referencia, la fuente
  verificable, el estado de definición (`aprobado` / `a_confirmar`) y el indicador
  `AjustadoManual` para preservar ediciones manuales en cargas repetidas.
- `dbo.GanProductoSanitarioRubro` (N:M con `dbo.Rubros`, N:1 para el rubro principal):
  vincula cada producto sanitario con los rubros aprobados de Compras (`Vacunas`,
  `Productos Veterinarios`, `Inseminacion`), impidiendo vínculos duplicados
  (`UX_GanProdSanRub_Unico`) y garantizando a lo sumo un rubro principal por producto
  (`UX_GanProdSanRub_Principal`).

Simula por defecto (no ejecuta DDL). Con `--aplicar` toma un `BACKUP DATABASE` verificado
antes de crear las tablas en una transacción única. Con `--revertir` revierte en orden
inverso de FKs solo si no hay datos cargados.

Uso (desde backend/):
    python -m scripts.ganaderia_catalogo_sanitario_20261203 [--aplicar | --revertir]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ganaderia_tablas_20261125 import _backup  # noqa: E402
from scripts.ganaderia_tablas_e2_20261127 import _anula, _aud  # noqa: E402
from src.db.connection import fetch_all, get_connection  # noqa: E402

TABLAS = {
    "GanProductoSanitarioCatalogo": f"""CREATE TABLE dbo.GanProductoSanitarioCatalogo (
        IdProducto int NOT NULL CONSTRAINT PK_GanProdSanCat PRIMARY KEY
            CONSTRAINT FK_GanProdSanCat_Prod REFERENCES dbo.GanProductoSanitario(IdProducto),
        ClaveSanitaria nvarchar(60) NOT NULL,
        Nombre nvarchar(120) NOT NULL,
        MarcaReferencia nvarchar(120) NULL,
        FuenteVerificable nvarchar(300) NOT NULL,
        EstadoDefinicion nvarchar(20) NOT NULL
            CONSTRAINT CK_GanProdSanCat_Est CHECK (EstadoDefinicion IN ('aprobado','a_confirmar')),
        NotaClinica nvarchar(300) NULL,
        AjustadoManual bit NOT NULL CONSTRAINT DF_GanProdSanCat_Man DEFAULT 0,
        {_aud('GanProdSanCat')},
        {_anula('GanProdSanCat')})""",
    "GanProductoSanitarioRubro": f"""CREATE TABLE dbo.GanProductoSanitarioRubro (
        IdVinculo int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanProdSanRub PRIMARY KEY,
        IdProducto int NOT NULL
            CONSTRAINT FK_GanProdSanRub_Prod REFERENCES dbo.GanProductoSanitario(IdProducto),
        IdRubro int NOT NULL
            CONSTRAINT FK_GanProdSanRub_Rubro REFERENCES dbo.Rubros(IdRubro),
        EsPrincipal bit NOT NULL CONSTRAINT DF_GanProdSanRub_Prin DEFAULT 1,
        Nota nvarchar(200) NULL,
        {_aud('GanProdSanRub')},
        {_anula('GanProdSanRub')})""",
}

ORDEN_REVERSION = (
    "GanProductoSanitarioRubro",
    "GanProductoSanitarioCatalogo",
)

INDICES = [
    "CREATE UNIQUE INDEX UX_GanProdSanCat_Clave ON dbo.GanProductoSanitarioCatalogo (ClaveSanitaria) WHERE Anulado = 0",
    "CREATE UNIQUE INDEX UX_GanProdSanRub_Unico ON dbo.GanProductoSanitarioRubro (IdProducto, IdRubro) WHERE Anulado = 0",
    "CREATE UNIQUE INDEX UX_GanProdSanRub_Principal ON dbo.GanProductoSanitarioRubro (IdProducto) WHERE EsPrincipal = 1 AND Anulado = 0",
]


def _existe(cur, tabla: str) -> bool:
    return cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is not None


def aplicar(cur) -> None:
    """Crea las 2 tablas e índices del catálogo sanitario propio de forma idempotente."""
    if not _existe(cur, "GanProductoSanitario") or not _existe(cur, "Rubros"):
        raise RuntimeError(
            "Faltan tablas prerequisito (dbo.GanProductoSanitario del 052 y dbo.Rubros)."
        )
    for nombre, ddl in TABLAS.items():
        if not _existe(cur, nombre):
            cur.execute(ddl)
    for ix in INDICES:
        nombre = ix.split(" INDEX ")[1].split(" ON ")[0]
        if not cur.execute("SELECT 1 FROM sys.indexes WHERE name = ?", (nombre,)).fetchone():
            cur.execute(ix)


def revertir(cur, *, permitir_con_datos: bool = False) -> None:
    """Revierte las 2 tablas aditivas en orden inverso de FKs solo si no hay datos cargados."""
    if not permitir_con_datos:
        con_datos = []
        for tabla in ORDEN_REVERSION:
            if _existe(cur, tabla):
                n = cur.execute(f"SELECT COUNT(*) FROM dbo.{tabla}").fetchone()[0]
                if n > 0:
                    con_datos.append(f"{tabla}={n}")
        if con_datos:
            raise RuntimeError(
                f"No se revierte con datos cargados ({', '.join(con_datos)}). "
                "Eliminá los vínculos/registros de prueba o restaurá respaldo verificado."
            )
    for tabla in ORDEN_REVERSION:
        cur.execute(f"DROP TABLE IF EXISTS dbo.{tabla}")


def main() -> None:
    existentes = [t for t in TABLAS if fetch_all("SELECT OBJECT_ID(?) i", (f"dbo.{t}",))[0]["i"]]
    print(f"Tablas catálogo sanitario propio existentes: {existentes or 'ninguna'} (previstas: {len(TABLAS)})")
    aplicar_flag = "--aplicar" in sys.argv
    revertir_flag = "--revertir" in sys.argv
    if aplicar_flag and revertir_flag:
        raise SystemExit("Usá solo uno: --aplicar o --revertir.")
    if not aplicar_flag and not revertir_flag:
        print("Simulación (usar --aplicar o --revertir)")
        return
    ruta = _backup()
    print(f"BACKUP_VERIFICADO={ruta}")
    with get_connection(readonly=False) as cn:
        cn.autocommit = False
        cur = cn.cursor()
        try:
            if aplicar_flag:
                aplicar(cur)
            else:
                revertir(cur)
            cn.commit()
        except Exception:
            cn.rollback()
            raise
    for t in TABLAS:
        existe = fetch_all("SELECT OBJECT_ID(?) i", (f"dbo.{t}",))[0]["i"] is not None
        print(f"{t}: {'OK' if existe else 'ELIMINADA'}")


if __name__ == "__main__":
    main()
