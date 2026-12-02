"""053 Tablero de Sanidad · TB06 (Corte 3): tablas aditivas de plantilla anual
versionada por establecimiento e historial idempotente de generación mensual.

100 % aditivo: no altera `dbo.GanTarea`, `dbo.GanJornada*` ni tablas del 052/053.
Simula por defecto (sin `--aplicar` ni `--revertir`, no ejecuta DDL). Con `--aplicar`
toma un `BACKUP DATABASE` verificado antes de crear las 3 tablas en una transacción
única. Con `--revertir` revierte en orden inverso de FKs solo si no hay datos cargados.

Prerequisitos: `scripts.ganaderia_agenda_20261201` (053) y
`scripts.ganaderia_tablero_jornadas_20261202` (TB05).
Uso (desde backend/):
    python -m scripts.ganaderia_tablero_plantilla_20261202 [--aplicar | --revertir]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ganaderia_tablas_20261125 import _backup  # noqa: E402
from scripts.ganaderia_tablas_e2_20261127 import _anula, _aud  # noqa: E402
from src.db.connection import fetch_all, get_connection  # noqa: E402

TABLAS = {
    "GanPlantillaSanitaria": f"""CREATE TABLE dbo.GanPlantillaSanitaria (
        IdPlantilla int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanPlantillaSanitaria PRIMARY KEY,
        IdEstablecimiento int NOT NULL,
        Nombre nvarchar(120) NOT NULL,
        Version int NOT NULL CONSTRAINT CK_GanPSan_Version CHECK (Version >= 1),
        Estado nvarchar(12) NOT NULL CONSTRAINT CK_GanPSan_Estado CHECK (Estado IN ('borrador','publicada','archivada')),
        Nota nvarchar(300) NULL,
        {_aud('GanPSan')},
        {_anula('GanPSan')})""",
    "GanPlantillaItem": f"""CREATE TABLE dbo.GanPlantillaItem (
        IdPlantillaItem int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanPlantillaItem PRIMARY KEY,
        IdPlantilla int NOT NULL CONSTRAINT FK_GanPItem_Plantilla REFERENCES dbo.GanPlantillaSanitaria(IdPlantilla),
        ClaveActividad nvarchar(60) NOT NULL,
        Actividad nvarchar(60) NOT NULL,
        Titulo nvarchar(120) NOT NULL,
        TipoRecorrido nvarchar(12) NOT NULL CONSTRAINT CK_GanPItem_Tipo CHECK (TipoRecorrido IN ('trabajo','aplicacion','campania','destete')),
        SubtipoTrabajo nvarchar(20) NULL CONSTRAINT CK_GanPItem_Subtipo CHECK (SubtipoTrabajo IN ('IATF','Tacto','Ecografía','Sangrado','RevisiónToros')),
        Alcance nvarchar(8) NOT NULL CONSTRAINT CK_GanPItem_Alcance CHECK (Alcance IN ('propia','terceros')),
        IdCategoria int NULL CONSTRAINT FK_GanPItem_Cat REFERENCES dbo.GanCategoria(IdCategoria),
        MesDesde tinyint NOT NULL CONSTRAINT CK_GanPItem_MesD CHECK (MesDesde BETWEEN 1 AND 12),
        MesHasta tinyint NOT NULL CONSTRAINT CK_GanPItem_MesH CHECK (MesHasta BETWEEN 1 AND 12),
        DiaTentativo tinyint NULL CONSTRAINT CK_GanPItem_Dia CHECK (DiaTentativo IS NULL OR DiaTentativo BETWEEN 1 AND 28),
        CertezaInicial nvarchar(10) NOT NULL CONSTRAINT CK_GanPItem_Certeza CHECK (CertezaInicial IN ('tentativo','oficial','confirmado')),
        Responsable nvarchar(60) NOT NULL,
        RecordatorioDias int NOT NULL CONSTRAINT DF_GanPItem_Rec DEFAULT 15,
        GenerarJornada bit NOT NULL CONSTRAINT DF_GanPItem_GenJ DEFAULT 1,
        DosisClinica nvarchar(80) NOT NULL CONSTRAINT DF_GanPItem_Dosis DEFAULT N'A confirmar',
        FechaClinicaEstado nvarchar(40) NOT NULL CONSTRAINT DF_GanPItem_FClin DEFAULT N'A confirmar',
        FuentePlan nvarchar(200) NOT NULL,
        EstadoConsenso nvarchar(30) NOT NULL CONSTRAINT CK_GanPItem_Consenso CHECK (EstadoConsenso IN ('confirmado','pendiente_miguel','pendiente_oficial')),
        Nota nvarchar(300) NULL,
        {_aud('GanPItem')},
        {_anula('GanPItem')},
        CONSTRAINT CK_GanPItem_Meses CHECK (MesDesde <= MesHasta))""",
    "GanPlantillaGeneracion": f"""CREATE TABLE dbo.GanPlantillaGeneracion (
        IdGeneracion int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanPlantillaGeneracion PRIMARY KEY,
        IdEstablecimiento int NOT NULL,
        Anio int NOT NULL,
        Mes tinyint NOT NULL CONSTRAINT CK_GanPGen_Mes CHECK (Mes BETWEEN 1 AND 12),
        ClaveActividad nvarchar(60) NOT NULL,
        IdPlantilla int NOT NULL CONSTRAINT FK_GanPGen_Plantilla REFERENCES dbo.GanPlantillaSanitaria(IdPlantilla),
        VersionPlantilla int NOT NULL,
        IdPlantillaItem int NOT NULL CONSTRAINT FK_GanPGen_Item REFERENCES dbo.GanPlantillaItem(IdPlantillaItem),
        IdTarea int NOT NULL CONSTRAINT FK_GanPGen_Tarea REFERENCES dbo.GanTarea(IdTarea),
        IdJornada int NULL CONSTRAINT FK_GanPGen_Jornada REFERENCES dbo.GanJornada(IdJornada),
        {_aud('GanPGen')})""",
}

ORDEN_REVERSION = (
    "GanPlantillaGeneracion",
    "GanPlantillaItem",
    "GanPlantillaSanitaria",
)

INDICES = [
    "CREATE UNIQUE INDEX UX_GanPSan_EstVersion ON dbo.GanPlantillaSanitaria (IdEstablecimiento, Version) WHERE Anulado = 0",
    "CREATE UNIQUE INDEX UX_GanPSan_EstPublicada ON dbo.GanPlantillaSanitaria (IdEstablecimiento) WHERE Estado = 'publicada' AND Anulado = 0",
    "CREATE UNIQUE INDEX UX_GanPItem_PlantillaClave ON dbo.GanPlantillaItem (IdPlantilla, ClaveActividad) WHERE Anulado = 0",
    "CREATE UNIQUE INDEX UX_GanPGen_Unico ON dbo.GanPlantillaGeneracion (IdEstablecimiento, Anio, Mes, ClaveActividad)",
    "CREATE INDEX IX_GanPGen_Plantilla ON dbo.GanPlantillaGeneracion (IdPlantilla, Anio, Mes)",
]


def _existe(cur, tabla: str) -> bool:
    return cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is not None


def aplicar(cur) -> None:
    """Crea las 3 tablas e índices de TB06 de forma idempotente (sin tocar GanTarea ni GanJornada)."""
    if not _existe(cur, "GanTarea") or not _existe(cur, "GanJornada"):
        raise RuntimeError(
            "Faltan tablas prerequisito (dbo.GanTarea del 053 y dbo.GanJornada de TB05)."
        )
    for nombre, ddl in TABLAS.items():
        if not _existe(cur, nombre):
            cur.execute(ddl)
    for ix in INDICES:
        nombre = ix.split(" INDEX ")[1].split(" ON ")[0]
        if not cur.execute("SELECT 1 FROM sys.indexes WHERE name = ?", (nombre,)).fetchone():
            cur.execute(ix)


def revertir(cur, *, permitir_con_datos: bool = False) -> None:
    """Revierte las 3 tablas aditivas en orden inverso de FKs.

    Rechaza revertir si existen datos cargados salvo que `permitir_con_datos=True`.
    No toca `GanTarea`, `GanJornada*` ni tablas del 052.
    """
    if not permitir_con_datos:
        con_datos = []
        for tabla in ORDEN_REVERSION:
            if _existe(cur, tabla):
                n = cur.execute(f"SELECT COUNT(*) FROM dbo.{tabla}").fetchone()[0]
                if n > 0:
                    con_datos.append(f"{tabla}={n}")
        if con_datos:
            raise RuntimeError(
                f"No se revierte con datos operativos cargados ({', '.join(con_datos)}). "
                "Congelá la generación o restaurá respaldo verificado."
            )
    for tabla in ORDEN_REVERSION:
        cur.execute(f"DROP TABLE IF EXISTS dbo.{tabla}")


def main() -> None:
    existentes = [t for t in TABLAS if fetch_all("SELECT OBJECT_ID(?) i", (f"dbo.{t}",))[0]["i"]]
    print(f"Tablas TB06 existentes: {existentes or 'ninguna'} (total previstas: {len(TABLAS)})")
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
