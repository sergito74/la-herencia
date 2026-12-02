"""053 Tablero de Sanidad · TB07: tabla aditiva de trazabilidad diagnóstica
(tubo de muestra ↔ caravana ↔ resultado ↔ seguimiento dentro de la jornada).

100 % aditivo: no altera tablas del 052, 053, TB05 ni TB06.
Reutiliza `GanJornada`, `GanTarea`, `GanTrabajoVeterinario`, `GanObservado` y
`GanTareaSeguimiento`. Garantiza unicidad del número de tubo DENTRO de cada jornada
(`UX_GanMuestra_JornadaTubo`), permitiendo repetir numeración de tubos en campañas o
jornadas distintas sin mezclar resultados (FR-T15 / R4 / PA-13).

Simula por defecto (sin `--aplicar` ni `--revertir`, no ejecuta DDL). Con `--aplicar`
toma un `BACKUP DATABASE` verificado antes de crear la tabla en una transacción única.
Con `--revertir` revierte solo si no hay datos cargados.

Prerequisitos: 053 (`GanTarea`) y TB05 (`GanJornada`).
Uso (desde backend/):
    python -m scripts.ganaderia_tablero_muestras_20261202 [--aplicar | --revertir]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ganaderia_tablas_20261125 import _backup  # noqa: E402
from scripts.ganaderia_tablas_e2_20261127 import _anula, _aud  # noqa: E402
from src.db.connection import fetch_all, get_connection  # noqa: E402

TABLAS = {
    "GanMuestraDiagnostica": f"""CREATE TABLE dbo.GanMuestraDiagnostica (
        IdMuestra int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanMuestraDiagnostica PRIMARY KEY,
        IdJornada int NOT NULL CONSTRAINT FK_GanMuestra_Jornada REFERENCES dbo.GanJornada(IdJornada),
        IdTarea int NULL CONSTRAINT FK_GanMuestra_Tarea REFERENCES dbo.GanTarea(IdTarea),
        IdTrabajo int NULL CONSTRAINT FK_GanMuestra_Trabajo REFERENCES dbo.GanTrabajoVeterinario(IdTrabajo),
        TipoMuestreo nvarchar(20) NOT NULL CONSTRAINT CK_GanMuestra_Tipo CHECK (TipoMuestreo IN ('sangrado','raspaje','tacto','otro')),
        NumeroTubo nvarchar(40) NOT NULL,
        Caravana nvarchar(40) NOT NULL,
        Cuig nvarchar(40) NULL,
        FechaToma date NOT NULL,
        FechaLimiteResultado date NULL,
        EstadoResultado nvarchar(16) NOT NULL CONSTRAINT DF_GanMuestra_Est DEFAULT N'pendiente'
            CONSTRAINT CK_GanMuestra_Estado CHECK (EstadoResultado IN ('pendiente','negativo','positivo','sospechoso','invalido')),
        ResultadoDetalle nvarchar(300) NULL,
        FechaResultado date NULL,
        RevisadoPor nvarchar(60) NULL,
        FechaRevision datetime2 NULL,
        DestinatarioAviso nvarchar(60) NULL,
        IdObservado int NULL CONSTRAINT FK_GanMuestra_Obs REFERENCES dbo.GanObservado(IdObservado),
        IdSeguimiento int NULL CONSTRAINT FK_GanMuestra_Seg REFERENCES dbo.GanTareaSeguimiento(IdSeguimiento),
        Nota nvarchar(300) NULL,
        {_aud('GanMuestra')},
        {_anula('GanMuestra')})""",
}

INDICES = [
    "CREATE UNIQUE INDEX UX_GanMuestra_JornadaTubo ON dbo.GanMuestraDiagnostica (IdJornada, NumeroTubo) WHERE Anulado = 0",
    "CREATE UNIQUE INDEX UX_GanMuestra_JornadaCaravana ON dbo.GanMuestraDiagnostica (IdJornada, Caravana) WHERE Anulado = 0",
    "CREATE INDEX IX_GanMuestra_Pendientes ON dbo.GanMuestraDiagnostica (EstadoResultado, RevisadoPor) WHERE Anulado = 0",
]


def _existe(cur, tabla: str) -> bool:
    return cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is not None


def aplicar(cur) -> None:
    if not _existe(cur, "GanJornada") or not _existe(cur, "GanTarea"):
        raise RuntimeError("Faltan tablas prerequisito (dbo.GanTarea del 053 y dbo.GanJornada de TB05).")
    for nombre, ddl in TABLAS.items():
        if not _existe(cur, nombre):
            cur.execute(ddl)
    for ix in INDICES:
        nombre = ix.split(" INDEX ")[1].split(" ON ")[0]
        if not cur.execute("SELECT 1 FROM sys.indexes WHERE name = ?", (nombre,)).fetchone():
            cur.execute(ix)


def revertir(cur, *, permitir_con_datos: bool = False) -> None:
    if not permitir_con_datos and _existe(cur, "GanMuestraDiagnostica"):
        n = cur.execute("SELECT COUNT(*) FROM dbo.GanMuestraDiagnostica").fetchone()[0]
        if n > 0:
            raise RuntimeError(
                f"No se revierte con datos operativos cargados (GanMuestraDiagnostica={n}). "
                "Congelá la escritura o restaurá respaldo verificado."
            )
    cur.execute("DROP TABLE IF EXISTS dbo.GanMuestraDiagnostica")


def main() -> None:
    existentes = [t for t in TABLAS if fetch_all("SELECT OBJECT_ID(?) i", (f"dbo.{t}",))[0]["i"]]
    print(f"Tablas TB07 existentes: {existentes or 'ninguna'} (total previstas: {len(TABLAS)})")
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
