"""Tablas de fotos guardadas del estimador de costos de implantación (054, T029).

Idempotente. Nunca corre contra `LaHerencia`. Toma backup verificado antes de escribir
(OK de Sergio 10/12/2026). El DDL no se simula: se confirma aunque haya rollback.

Uso (desde backend/):  python -m scripts.crear_tablas_estimador_054
"""

from __future__ import annotations

import pyodbc

from src.db.connection import CONNECTION_STRING, _assert_target_is_wc
from src.features.vinculos.backup import backup_verificado

DDL = [
    """IF OBJECT_ID('dbo.EstimadorCostoFoto','U') IS NULL
    CREATE TABLE dbo.EstimadorCostoFoto (
        IdFoto int IDENTITY(1,1) NOT NULL CONSTRAINT PK_EstimadorCostoFoto PRIMARY KEY,
        IdCultivo int NOT NULL,
        IdCampania int NOT NULL,
        FechaCorte date NOT NULL,
        Superficie decimal(10,2) NULL,
        BaseSuperficie varchar(12) NULL,
        Cotizacion decimal(12,4) NULL,
        FechaCotizacion date NULL,
        CampaniasReferencia varchar(100) NULL,
        VersionPlantilla varchar(20) NULL,
        IncluyeCondicionales bit NOT NULL CONSTRAINT DF_EstimadorCostoFoto_Cond DEFAULT 1,
        TotalDolares decimal(14,2) NULL,
        Comentario nvarchar(500) NULL,
        Usuario nvarchar(100) NULL,
        FechaGuardado datetime2 NOT NULL CONSTRAINT DF_EstimadorCostoFoto_Fecha DEFAULT sysdatetime(),
        Contenido nvarchar(max) NULL
    )""",
    """IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_EstimadorCostoFoto_Cultivo')
    CREATE INDEX IX_EstimadorCostoFoto_Cultivo ON dbo.EstimadorCostoFoto (IdCultivo, IdCampania, FechaGuardado)""",
    """IF OBJECT_ID('dbo.EstimadorCostoFotoRenglon','U') IS NULL
    CREATE TABLE dbo.EstimadorCostoFotoRenglon (
        IdRenglon int IDENTITY(1,1) NOT NULL CONSTRAINT PK_EstimadorCostoFotoRenglon PRIMARY KEY,
        IdFoto int NOT NULL CONSTRAINT FK_EstimadorCostoFotoRenglon_Foto
            REFERENCES dbo.EstimadorCostoFoto (IdFoto) ON DELETE CASCADE,
        Bloque char(1) NOT NULL,
        Rubro nvarchar(100) NULL,
        Descripcion nvarchar(300) NULL,
        Momento varchar(20) NULL,
        Superficie decimal(10,2) NULL,
        Dolares decimal(14,2) NULL,
        OrigenTipo varchar(12) NULL,
        OrigenTexto nvarchar(300) NULL,
        Manual bit NOT NULL CONSTRAINT DF_EstimadorCostoFotoRenglon_Manual DEFAULT 0
    )""",
]


def main() -> None:
    _assert_target_is_wc()
    print("Backup:", backup_verificado("pre_estimador_054"))
    with pyodbc.connect(CONNECTION_STRING) as conn:
        cur = conn.cursor()
        if cur.execute("SELECT DB_NAME()").fetchone()[0] != "WC":
            raise RuntimeError("Solo WC")
        for sql in DDL:
            cur.execute(sql)
        conn.commit()
        print("Tablas:", [r[0] for r in cur.execute(
            "SELECT name FROM sys.tables WHERE name LIKE 'EstimadorCosto%' ORDER BY name").fetchall()])


if __name__ == "__main__":
    main()
