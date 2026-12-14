"""Crea `dbo.CargasResumenBancario` y `dbo.CargasResumenBancario_Movimientos` en
`WC` (013-carga-resumenes-excel).

Idempotente y transaccional. En producción, ejecutar después de verificar el respaldo.
Nunca corre contra `LaHerencia`.
Uso (desde backend/):  .venv\\Scripts\\python.exe -m scripts.crear_tablas_carga_resumenes
"""

import pyodbc

from src.db.connection import CONNECTION_STRING, DATABASE, _assert_target_is_wc

DDL_CARGAS = """
IF OBJECT_ID('dbo.CargasResumenBancario', 'U') IS NULL
CREATE TABLE dbo.CargasResumenBancario (
    IdCarga                  int           NOT NULL IDENTITY PRIMARY KEY,
    Banco                    varchar(20)   NOT NULL,  -- 'BNA' | 'Galicia'
    NombreArchivo             nvarchar(260) NOT NULL,
    FechaHoraCarga            datetime2     NOT NULL DEFAULT SYSUTCDATETIME(),
    CantidadCargados          int           NOT NULL,
    CantidadOmitidosDuplicado int           NOT NULL,
    CantidadOmitidosIncompletos int         NOT NULL
)
"""

# `CantidadInsertados` (nombre original) contiene la subcadena "INSERT", que
# el guard de solo-lectura de connection.py (`_assert_read_only`) rechaza en
# cualquier SELECT que la mencione — cualquier consulta futura contra esta
# tabla quedaría rota. Si la tabla ya existe con el nombre viejo (de una
# corrida anterior de este mismo script, antes de este fix), se renombra.
RENAME_COLUMNA_LEGACY = """
IF COL_LENGTH('dbo.CargasResumenBancario', 'CantidadInsertados') IS NOT NULL
EXEC sp_rename 'dbo.CargasResumenBancario.CantidadInsertados', 'CantidadCargados', 'COLUMN'
"""

DDL_MOVIMIENTOS = """
IF OBJECT_ID('dbo.CargasResumenBancario_Movimientos', 'U') IS NULL
CREATE TABLE dbo.CargasResumenBancario_Movimientos (
    IdCarga      int         NOT NULL REFERENCES dbo.CargasResumenBancario(IdCarga),
    Banco        varchar(20) NOT NULL,
    IdMovimiento int         NOT NULL,
    CONSTRAINT PK_CargasResumenBancario_Movimientos PRIMARY KEY (Banco, IdMovimiento)
)
"""

# TEC-007 (26/11/2026): la vía PDF pasa a registrar su carga en el mismo
# historial (Origen), la identidad de los bytes originales permite devolver el
# resultado original ante un reintento (Cuenta + Origen + HuellaSha256), y las
# filas importadas sin poder confirmar una coincidencia guardan el porqué
# (Fundamento). Todo con ALTER idempotente (IF COL_LENGTH(...) IS NULL), sin
# tocar datos existentes (data-model.md).
MIGRACION_TEC007 = [
    "IF COL_LENGTH('dbo.CargasResumenBancario', 'Origen') IS NULL "
    "ALTER TABLE dbo.CargasResumenBancario ADD Origen varchar(10) NULL",
    "IF COL_LENGTH('dbo.CargasResumenBancario', 'Cuenta') IS NULL "
    "ALTER TABLE dbo.CargasResumenBancario ADD Cuenta varchar(50) NULL",
    "IF COL_LENGTH('dbo.CargasResumenBancario', 'HuellaSha256') IS NULL "
    "ALTER TABLE dbo.CargasResumenBancario ADD HuellaSha256 char(64) NULL",
    "IF COL_LENGTH('dbo.CargasResumenBancario_Movimientos', 'Fundamento') IS NULL "
    "ALTER TABLE dbo.CargasResumenBancario_Movimientos ADD Fundamento nvarchar(400) NULL",
    # FR-020: el resultado original de la carga PDF (nuevos con fundamentos,
    # yaCargados, grabados, canjesVinculados) se guarda serializado para
    # devolverlo intacto ante un reintento del mismo archivo, sin reconstruir
    # la lista ni reconsultar contactos. NULL en las cargas previas y en la vía
    # Excel, que reconstruye sus conteos.
    "IF COL_LENGTH('dbo.CargasResumenBancario', 'ResultadoJson') IS NULL "
    "ALTER TABLE dbo.CargasResumenBancario ADD ResultadoJson nvarchar(max) NULL",
    # Las cargas ya registradas antes de TEC-007 eran todas de la vía Excel (la
    # única que registraba historial), así que se asumen 'excel'.
    "UPDATE dbo.CargasResumenBancario SET Origen = 'excel' WHERE Origen IS NULL",
    # Identidad única por banco + cuenta + formato + huella: el reintento del
    # mismo archivo (aunque se renombre) reusa la carga original (FR-020). Un
    # índice filtrado permite que las cargas históricas sin huella convivan.
    "IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'UX_CargasResumenBancario_Identidad') "
    "CREATE UNIQUE INDEX UX_CargasResumenBancario_Identidad "
    "ON dbo.CargasResumenBancario (Banco, Cuenta, Origen, HuellaSha256) "
    "WHERE HuellaSha256 IS NOT NULL",
]


def main() -> None:
    _assert_target_is_wc()
    conn = pyodbc.connect(CONNECTION_STRING, autocommit=False)
    try:
        cursor = conn.cursor()
        cursor.execute(DDL_CARGAS)
        cursor.execute(RENAME_COLUMNA_LEGACY)
        cursor.execute(DDL_MOVIMIENTOS)
        for stmt in MIGRACION_TEC007:
            cursor.execute(stmt)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print(
        "OK: dbo.CargasResumenBancario y dbo.CargasResumenBancario_Movimientos "
        f"listas en {DATABASE}."
    )


if __name__ == "__main__":
    main()
