"""053 Agenda Sanitaria 2027: tablas de la capa de agenda sobre Sanidad (052). Idempotente. Simula por defecto
(no ejecuta DDL: el DDL se confirma aunque haya rollback); con --aplicar hace BACKUP DATABASE verificado y aplica
en una transacción.

Reutiliza las tablas de ejecución del 052 por FK opcional (GanTrabajoVeterinario, GanAplicacionSanitaria,
GanActaVacunacion, GanObservado, GanCampaniaOficial): la agenda NO duplica esos registros, solo los enlaza al
cerrar una tarea (FR-005). No modifica ninguna tabla del 052.

Uso (desde backend/): python -m scripts.ganaderia_agenda_20261201 [--aplicar]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ganaderia_tablas_20261125 import _backup  # noqa: E402
from scripts.ganaderia_tablas_e2_20261127 import _aud, _anula  # noqa: E402
from src.db.connection import fetch_all, get_connection  # noqa: E402

TABLAS = {
    # Cabecera de la tarea prevista. Las FK a los registros de ejecución del 052 son opcionales y UNIQUE (índice
    # filtrado más abajo): un trabajo/aplicación/acta queda enlazado a lo sumo por una tarea (no duplicar, FR-005).
    "GanTarea": f"""CREATE TABLE dbo.GanTarea (
        IdTarea int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanTarea PRIMARY KEY,
        TipoRecorrido nvarchar(12) NOT NULL CONSTRAINT CK_GanTarea_Tipo CHECK (TipoRecorrido IN ('trabajo','aplicacion','campania','destete')),
        SubtipoTrabajo nvarchar(20) NULL CONSTRAINT CK_GanTarea_Subtipo CHECK (SubtipoTrabajo IN ('IATF','Tacto','Ecografía','Sangrado','RevisiónToros')),
        Titulo nvarchar(120) NOT NULL,
        Alcance nvarchar(8) NOT NULL CONSTRAINT CK_GanTarea_Alcance CHECK (Alcance IN ('propia','terceros')),
        IdContactoDueno int NULL,
        IdEstablecimiento int NULL,
        IdCategoria int NULL CONSTRAINT FK_GanTarea_Cat REFERENCES dbo.GanCategoria(IdCategoria),
        Cabezas int NULL,
        Instalaciones nvarchar(120) NULL,
        Ejercicio int NOT NULL,
        VentanaOficialDesde date NULL,
        VentanaOficialHasta date NULL,
        IdCampaniaOficial int NULL CONSTRAINT FK_GanTarea_Campania REFERENCES dbo.GanCampaniaOficial(IdCampaniaOficial),
        FechaProgramada date NULL,
        FechaEfectiva date NULL,
        Responsable nvarchar(60) NOT NULL,
        Estado nvarchar(12) NOT NULL CONSTRAINT CK_GanTarea_Estado CHECK (Estado IN ('prevista','validada','aprobada','hecha','reprogramada','pendiente')),
        RecordatorioDias int NULL,
        IdentificacionElectronica bit NOT NULL CONSTRAINT DF_GanTarea_IdElec DEFAULT 0,
        ConstanciaSigsa nvarchar(200) NULL,
        IdentificacionAdelantada bit NOT NULL CONSTRAINT DF_GanTarea_IdAdel DEFAULT 0,
        FechaIdentificacion date NULL,
        FechaPrimerMovimiento date NULL,
        IdTrabajo int NULL CONSTRAINT FK_GanTarea_Trab REFERENCES dbo.GanTrabajoVeterinario(IdTrabajo),
        IdAplicacion int NULL CONSTRAINT FK_GanTarea_Apl REFERENCES dbo.GanAplicacionSanitaria(IdAplicacion),
        IdActa int NULL CONSTRAINT FK_GanTarea_Acta REFERENCES dbo.GanActaVacunacion(IdActa),
        Nota nvarchar(300) NULL,
        {_aud('GanTarea')},
        {_anula('GanTarea')})""",
    # Historial de estado y reprogramación (FR-002/FR-003). Conserva quién y cuándo; no se borra al anular la tarea.
    "GanTareaEvento": """CREATE TABLE dbo.GanTareaEvento (
        IdEvento int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanTareaEvento PRIMARY KEY,
        IdTarea int NOT NULL CONSTRAINT FK_GanTareaEv_Tarea REFERENCES dbo.GanTarea(IdTarea),
        Tipo nvarchar(16) NOT NULL CONSTRAINT CK_GanTareaEv_Tipo CHECK (Tipo IN ('estado','reprograma','cierre','nota')),
        EstadoAnterior nvarchar(12) NULL,
        EstadoNuevo nvarchar(12) NULL,
        FechaAnterior date NULL,
        FechaNueva date NULL,
        Motivo nvarchar(300) NULL,
        Usuario nvarchar(60) NULL,
        FechaAlta datetime2 NOT NULL CONSTRAINT DF_GanTareaEv_Alta DEFAULT SYSDATETIME())""",
    # Presupuesto previsto de insumos/servicios (FR-012). Es información; NO genera compra ni aviso externo (SC-005).
    "GanTareaNecesidad": f"""CREATE TABLE dbo.GanTareaNecesidad (
        IdNecesidad int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanTareaNecesidad PRIMARY KEY,
        IdTarea int NOT NULL CONSTRAINT FK_GanTareaNec_Tarea REFERENCES dbo.GanTarea(IdTarea),
        Concepto nvarchar(120) NOT NULL,
        CantidadEstimada decimal(12,2) NULL,
        Unidad nvarchar(20) NULL,
        Nota nvarchar(300) NULL,
        {_aud('GanTareaNec')})""",
    # Observados en seguimiento tras la tarea. Reutiliza GanObservado del 052 (no una lista paralela, FR-005).
    "GanTareaSeguimiento": f"""CREATE TABLE dbo.GanTareaSeguimiento (
        IdSeguimiento int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanTareaSeguimiento PRIMARY KEY,
        IdTarea int NOT NULL CONSTRAINT FK_GanTareaSeg_Tarea REFERENCES dbo.GanTarea(IdTarea),
        IdObservado int NOT NULL CONSTRAINT FK_GanTareaSeg_Obs REFERENCES dbo.GanObservado(IdObservado),
        Responsable nvarchar(60) NULL,
        FechaObjetivo date NULL,
        Cerrado bit NOT NULL CONSTRAINT DF_GanTareaSeg_Cerr DEFAULT 0,
        Nota nvarchar(300) NULL,
        {_aud('GanTareaSeg')})""",
}

# Un registro del 052 enlazado a lo sumo por una tarea (índice filtrado: UNIQUE si no es NULL). Y un índice por
# fecha programada para la agenda.
INDICES = [
    "CREATE UNIQUE INDEX UX_GanTarea_Trabajo ON dbo.GanTarea (IdTrabajo) WHERE IdTrabajo IS NOT NULL",
    "CREATE UNIQUE INDEX UX_GanTarea_Aplicacion ON dbo.GanTarea (IdAplicacion) WHERE IdAplicacion IS NOT NULL",
    "CREATE UNIQUE INDEX UX_GanTarea_Acta ON dbo.GanTarea (IdActa) WHERE IdActa IS NOT NULL",
    "CREATE INDEX IX_GanTarea_Programada ON dbo.GanTarea (Ejercicio, FechaProgramada)",
    "CREATE INDEX IX_GanTareaEvento_Tarea ON dbo.GanTareaEvento (IdTarea)",
]


def _existe(cur, tabla: str) -> bool:
    return cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is not None


def aplicar(cur) -> None:
    for nombre, ddl in TABLAS.items():
        if not _existe(cur, nombre):
            cur.execute(ddl)
    for ix in INDICES:
        nombre = ix.split(" INDEX ")[1].split(" ON ")[0]
        if not cur.execute("SELECT 1 FROM sys.indexes WHERE name = ?", (nombre,)).fetchone():
            cur.execute(ix)


def main():
    existentes = [t for t in TABLAS if fetch_all("SELECT OBJECT_ID(?) i", (f"dbo.{t}",))[0]["i"]]
    print(f"Tablas a crear: {len(TABLAS) - len(existentes)} (ya existen: {existentes or 'ninguna'})")
    if "--aplicar" not in sys.argv:
        print("Simulación (usar --aplicar)")
        return
    ruta = _backup()
    print(f"BACKUP_VERIFICADO={ruta}")
    with get_connection(readonly=False) as cn:
        cn.autocommit = False
        cur = cn.cursor()
        try:
            aplicar(cur)
            cn.commit()
        except Exception:
            cn.rollback()
            raise
    print("GanTarea", fetch_all("SELECT COUNT(*) n FROM dbo.GanTarea")[0]["n"])


if __name__ == "__main__":
    main()
