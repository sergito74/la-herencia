"""053 Tablero de Sanidad · TB05 (Corte 2): tablas aditivas de jornadas operativas,
intervenciones vinculadas, ejecuciones parciales y cierre documental con acta.

Idempotente y 100 % aditivo: no altera `dbo.GanTarea` ni ninguna tabla del 052/053.
Simula por defecto (sin `--aplicar`, no ejecuta DDL). Con `--aplicar` toma un
`BACKUP DATABASE` verificado (`RESTORE VERIFYONLY WITH CHECKSUM`) antes de crear
las cuatro tablas en una transacción única. Con `--revertir` revierte las cuatro
tablas solo si no contienen datos operativos (orden inverso de FKs).

Prerequisito: `scripts.ganaderia_agenda_20261201` ya aplicado (`dbo.GanTarea`).
Uso (desde backend/):
    python -m scripts.ganaderia_tablero_jornadas_20261202 [--aplicar | --revertir]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ganaderia_tablas_20261125 import _backup  # noqa: E402
from scripts.ganaderia_tablas_e2_20261127 import _anula, _aud  # noqa: E402
from src.db.connection import fetch_all, get_connection  # noqa: E402

TABLAS = {
    "GanJornada": f"""CREATE TABLE dbo.GanJornada (
        IdJornada int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanJornada PRIMARY KEY,
        IdEstablecimiento int NULL,
        Actividad nvarchar(60) NOT NULL,
        Titulo nvarchar(120) NOT NULL,
        IdCampaniaOficial int NULL CONSTRAINT FK_GanJornada_Campania REFERENCES dbo.GanCampaniaOficial(IdCampaniaOficial),
        IdTareaCampania int NULL CONSTRAINT FK_GanJornada_TareaCampania REFERENCES dbo.GanTarea(IdTarea),
        Alcance nvarchar(8) NOT NULL CONSTRAINT CK_GanJornada_Alcance CHECK (Alcance IN ('propia','terceros')),
        IdContactoDueno int NULL,
        Ejercicio int NOT NULL,
        EjercicioGanadero nvarchar(9) NULL,
        FechaTentativa date NULL,
        Certeza nvarchar(10) NOT NULL CONSTRAINT CK_GanJornada_Certeza CHECK (Certeza IN ('tentativo','oficial','confirmado')),
        EstadoJornada nvarchar(20) NOT NULL CONSTRAINT CK_GanJornada_Estado CHECK (EstadoJornada IN ('planificada','preparada','ejecutada_parcial','ejecutada','cerrada_con_acta')),
        Responsable nvarchar(60) NOT NULL,
        Instalaciones nvarchar(120) NULL,
        CabezasPrevistas int NULL CONSTRAINT CK_GanJornada_CabPrev CHECK (CabezasPrevistas IS NULL OR CabezasPrevistas > 0),
        CabezasPreparadas int NULL CONSTRAINT CK_GanJornada_CabPrep CHECK (CabezasPreparadas IS NULL OR CabezasPreparadas >= 0),
        CabezasEjecutadas int NOT NULL CONSTRAINT DF_GanJornada_CabEjec DEFAULT 0 CONSTRAINT CK_GanJornada_CabEjec CHECK (CabezasEjecutadas >= 0),
        ActaPendiente bit NOT NULL CONSTRAINT DF_GanJornada_ActaPend DEFAULT 0,
        Nota nvarchar(300) NULL,
        {_aud('GanJornada')},
        {_anula('GanJornada')})""",
    "GanJornadaTarea": f"""CREATE TABLE dbo.GanJornadaTarea (
        IdJornadaTarea int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanJornadaTarea PRIMARY KEY,
        IdJornada int NOT NULL CONSTRAINT FK_GanJT_Jornada REFERENCES dbo.GanJornada(IdJornada),
        IdTarea int NOT NULL CONSTRAINT FK_GanJT_Tarea REFERENCES dbo.GanTarea(IdTarea),
        Orden int NOT NULL CONSTRAINT DF_GanJT_Orden DEFAULT 1,
        CabezasPrevistas int NULL CONSTRAINT CK_GanJT_CabPrev CHECK (CabezasPrevistas IS NULL OR CabezasPrevistas > 0),
        CabezasPreparadas int NULL CONSTRAINT CK_GanJT_CabPrep CHECK (CabezasPreparadas IS NULL OR CabezasPreparadas >= 0),
        Nota nvarchar(300) NULL,
        {_aud('GanJT')},
        {_anula('GanJT')})""",
    "GanJornadaEjecucion": f"""CREATE TABLE dbo.GanJornadaEjecucion (
        IdEjecucion int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanJornadaEjecucion PRIMARY KEY,
        IdJornada int NOT NULL CONSTRAINT FK_GanJE_Jornada REFERENCES dbo.GanJornada(IdJornada),
        IdTarea int NULL CONSTRAINT FK_GanJE_Tarea REFERENCES dbo.GanTarea(IdTarea),
        FechaEjecucion date NOT NULL,
        CabezasEjecutadas int NOT NULL CONSTRAINT CK_GanJE_CabEjec CHECK (CabezasEjecutadas > 0),
        EsParcial bit NOT NULL CONSTRAINT DF_GanJE_Parcial DEFAULT 0,
        IdTrabajo int NULL CONSTRAINT FK_GanJE_Trabajo REFERENCES dbo.GanTrabajoVeterinario(IdTrabajo),
        IdAplicacion int NULL CONSTRAINT FK_GanJE_Aplicacion REFERENCES dbo.GanAplicacionSanitaria(IdAplicacion),
        ClaveIdempotencia nvarchar(64) NOT NULL,
        Nota nvarchar(300) NULL,
        {_aud('GanJE')},
        {_anula('GanJE')})""",
    "GanJornadaActa": f"""CREATE TABLE dbo.GanJornadaActa (
        IdJornadaActa int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanJornadaActa PRIMARY KEY,
        IdJornada int NULL CONSTRAINT FK_GanJA_Jornada REFERENCES dbo.GanJornada(IdJornada),
        IdTareaCampania int NULL CONSTRAINT FK_GanJA_TareaCampania REFERENCES dbo.GanTarea(IdTarea),
        IdActa int NOT NULL CONSTRAINT FK_GanJA_Acta REFERENCES dbo.GanActaVacunacion(IdActa),
        CabezasActa int NOT NULL CONSTRAINT CK_GanJA_CabActa CHECK (CabezasActa >= 0),
        DiferenciaContraPrevistas int NULL,
        DiferenciaContraEjecutadas int NULL,
        ClaveIdempotencia nvarchar(64) NOT NULL,
        Nota nvarchar(300) NULL,
        {_aud('GanJA')},
        {_anula('GanJA')},
        CONSTRAINT CK_GanJA_Destino CHECK (IdJornada IS NOT NULL OR IdTareaCampania IS NOT NULL))""",
}

ORDEN_REVERSION = (
    "GanJornadaActa",
    "GanJornadaEjecucion",
    "GanJornadaTarea",
    "GanJornada",
)

INDICES = [
    "CREATE INDEX IX_GanJornada_Fecha ON dbo.GanJornada (Ejercicio, FechaTentativa) WHERE Anulado = 0",
    "CREATE INDEX IX_GanJornada_Campania ON dbo.GanJornada (IdTareaCampania) WHERE IdTareaCampania IS NOT NULL AND Anulado = 0",
    "CREATE UNIQUE INDEX UX_GanJornadaTarea_Par ON dbo.GanJornadaTarea (IdJornada, IdTarea) WHERE Anulado = 0",
    "CREATE INDEX IX_GanJornadaTarea_Tarea ON dbo.GanJornadaTarea (IdTarea)",
    "CREATE UNIQUE INDEX UX_GanJE_Idempotencia ON dbo.GanJornadaEjecucion (ClaveIdempotencia)",
    "CREATE UNIQUE INDEX UX_GanJE_Trabajo ON dbo.GanJornadaEjecucion (IdTrabajo) WHERE IdTrabajo IS NOT NULL AND Anulado = 0",
    "CREATE UNIQUE INDEX UX_GanJE_Aplicacion ON dbo.GanJornadaEjecucion (IdAplicacion) WHERE IdAplicacion IS NOT NULL AND Anulado = 0",
    "CREATE INDEX IX_GanJE_Jornada ON dbo.GanJornadaEjecucion (IdJornada, Anulado)",
    "CREATE UNIQUE INDEX UX_GanJA_Idempotencia ON dbo.GanJornadaActa (ClaveIdempotencia)",
    "CREATE UNIQUE INDEX UX_GanJA_Acta ON dbo.GanJornadaActa (IdActa) WHERE Anulado = 0",
]


def _existe(cur, tabla: str) -> bool:
    return cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is not None


def aplicar(cur) -> None:
    """Crea las 4 tablas e índices de TB05 de forma idempotente (sin tocar GanTarea ni 052)."""
    if not _existe(cur, "GanTarea"):
        raise RuntimeError("Falta dbo.GanTarea (prerequisito 053: scripts.ganaderia_agenda_20261201).")
    for nombre, ddl in TABLAS.items():
        if not _existe(cur, nombre):
            cur.execute(ddl)
    for ix in INDICES:
        nombre = ix.split(" INDEX ")[1].split(" ON ")[0]
        if not cur.execute("SELECT 1 FROM sys.indexes WHERE name = ?", (nombre,)).fetchone():
            cur.execute(ix)


def revertir(cur, *, permitir_con_datos: bool = False) -> None:
    """Revierte las 4 tablas aditivas en orden inverso de FKs.

    Por defecto rechaza revertir si hay filas cargadas en cualquiera de las 4 tablas
    (plan-tablero.md §2.2). No toca `GanTarea` ni ninguna tabla del 052.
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
                "Congelá la escritura o restaurá respaldo verificado."
            )
    for tabla in ORDEN_REVERSION:
        cur.execute(f"DROP TABLE IF EXISTS dbo.{tabla}")


def main() -> None:
    existentes = [t for t in TABLAS if fetch_all("SELECT OBJECT_ID(?) i", (f"dbo.{t}",))[0]["i"]]
    print(f"Tablas TB05 existentes: {existentes or 'ninguna'} (total previstas: {len(TABLAS)})")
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
