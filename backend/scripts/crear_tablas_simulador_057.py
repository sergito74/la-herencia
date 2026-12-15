"""057 Simulador del negocio: tablas propias Sim* (escenarios, parámetros, eventos, líneas de crédito, corridas).

Uso desde backend: .venv/Scripts/python.exe -m scripts.crear_tablas_simulador_057
Solo WC: backup COPY_ONLY verificado antes del DDL. Solo crea tablas nuevas; no toca ningún dato existente.
Re-corrible: si las tablas ya existen, no hace nada.
"""

from __future__ import annotations

import pyodbc

from src.db.connection import CONNECTION_STRING, _assert_target_is_wc
from src.features.vinculos.backup import backup_verificado

DDL = [
    """CREATE TABLE dbo.SimEscenario (
        IdEscenario int IDENTITY(1,1) NOT NULL CONSTRAINT PK_SimEscenario PRIMARY KEY,
        Nombre nvarchar(100) NOT NULL,
        IdEscenarioPadre int NULL CONSTRAINT FK_SimEscenario_Padre REFERENCES dbo.SimEscenario(IdEscenario),
        EsBase bit NOT NULL CONSTRAINT DF_SimEscenario_EsBase DEFAULT 0,
        Descripcion nvarchar(500) NULL,
        CampaniaInicio char(9) NOT NULL,
        Campanias tinyint NOT NULL CONSTRAINT DF_SimEscenario_Campanias DEFAULT 5,
        Creado datetime2 NOT NULL CONSTRAINT DF_SimEscenario_Creado DEFAULT SYSDATETIME(),
        Modificado datetime2 NOT NULL CONSTRAINT DF_SimEscenario_Modificado DEFAULT SYSDATETIME(),
        Activo bit NOT NULL CONSTRAINT DF_SimEscenario_Activo DEFAULT 1
    )""",
    "CREATE UNIQUE INDEX UX_SimEscenario_Nombre ON dbo.SimEscenario(Nombre) WHERE Activo = 1",
    "CREATE UNIQUE INDEX UX_SimEscenario_Base ON dbo.SimEscenario(EsBase) WHERE EsBase = 1 AND Activo = 1",
    """CREATE TABLE dbo.SimParametro (
        IdParametro int IDENTITY(1,1) NOT NULL CONSTRAINT PK_SimParametro PRIMARY KEY,
        IdEscenario int NOT NULL CONSTRAINT FK_SimParametro_Escenario REFERENCES dbo.SimEscenario(IdEscenario),
        Clave varchar(80) NOT NULL,
        Ambito nvarchar(120) NOT NULL CONSTRAINT DF_SimParametro_Ambito DEFAULT '',
        Campania char(9) NOT NULL CONSTRAINT DF_SimParametro_Campania DEFAULT '',  -- '' = todas
        Periodo char(7) NOT NULL CONSTRAINT DF_SimParametro_Periodo DEFAULT '',   -- '' = sin mes
        Valor decimal(19,6) NULL,
        ValorHistorico decimal(19,6) NULL,  -- para 'Volver al histórico'
        ValorTexto nvarchar(200) NULL,
        Unidad varchar(20) NOT NULL,
        Origen varchar(20) NOT NULL CONSTRAINT CK_SimParametro_Origen CHECK (Origen IN ('historico','usuario','mercado','a_completar')),
        Casos int NULL,
        Modificado datetime2 NOT NULL CONSTRAINT DF_SimParametro_Modificado DEFAULT SYSDATETIME()
    )""",
    "CREATE UNIQUE INDEX UX_SimParametro ON dbo.SimParametro(IdEscenario, Clave, Ambito, Campania, Periodo)",
    """CREATE TABLE dbo.SimEvento (
        IdEvento int IDENTITY(1,1) NOT NULL CONSTRAINT PK_SimEvento PRIMARY KEY,
        IdEscenario int NOT NULL CONSTRAINT FK_SimEvento_Escenario REFERENCES dbo.SimEscenario(IdEscenario),
        Tipo varchar(20) NOT NULL CONSTRAINT CK_SimEvento_Tipo CHECK (Tipo IN ('granizo','sequia','inundacion','inversion','palanca')),
        Campania char(9) NULL,
        Fecha date NULL,
        Ambito nvarchar(120) NOT NULL CONSTRAINT DF_SimEvento_Ambito DEFAULT '',
        Porcentaje decimal(9,4) NULL,
        ImporteUSD decimal(19,2) NULL,
        Detalle nvarchar(max) NULL
    )""",
    """CREATE TABLE dbo.SimLineaCredito (
        IdLinea int IDENTITY(1,1) NOT NULL CONSTRAINT PK_SimLineaCredito PRIMARY KEY,
        Tipo varchar(20) NOT NULL,
        Entidad nvarchar(100) NOT NULL,
        TopeARS decimal(19,2) NULL,
        TopeUSD decimal(19,2) NULL,
        Moneda char(3) NOT NULL CONSTRAINT CK_SimLineaCredito_Moneda CHECK (Moneda IN ('ARS','USD')),
        TasaAnual decimal(9,4) NOT NULL,
        PlazoDias int NOT NULL,
        UsadoARS decimal(19,2) NULL,
        UsadoUSD decimal(19,2) NULL,
        VigenciaHasta date NULL,
        Vigente bit NOT NULL CONSTRAINT DF_SimLineaCredito_Vigente DEFAULT 1
    )""",
    """CREATE TABLE dbo.SimPoliza (
        IdPoliza int IDENTITY(1,1) NOT NULL CONSTRAINT PK_SimPoliza PRIMARY KEY,
        IdEscenario int NOT NULL CONSTRAINT FK_SimPoliza_Escenario REFERENCES dbo.SimEscenario(IdEscenario),
        Campania char(9) NOT NULL,
        Cultivo nvarchar(50) NOT NULL,
        Lotes nvarchar(400) NOT NULL,
        SumaHaUSD decimal(19,2) NULL,  -- NULL = la del informe a la aseguradora
        TasaPct decimal(9,4) NOT NULL,
        FranquiciaPct decimal(9,4) NOT NULL CONSTRAINT DF_SimPoliza_Franquicia DEFAULT 0,
        FormaPago varchar(20) NOT NULL CONSTRAINT CK_SimPoliza_FormaPago CHECK (FormaPago IN ('contado','cosecha','canje')),
        FechaPago date NULL,
        DiasIndemnizacion int NOT NULL CONSTRAINT DF_SimPoliza_Dias DEFAULT 45
    )""",
    """CREATE TABLE dbo.SimCorrida (
        IdCorrida int IDENTITY(1,1) NOT NULL CONSTRAINT PK_SimCorrida PRIMARY KEY,
        IdEscenario int NOT NULL CONSTRAINT FK_SimCorrida_Escenario REFERENCES dbo.SimEscenario(IdEscenario),
        FechaCorte date NOT NULL,
        Ejecutada datetime2 NOT NULL CONSTRAINT DF_SimCorrida_Ejecutada DEFAULT SYSDATETIME(),
        ParametrosJSON nvarchar(max) NOT NULL,
        FechaSaldoInicial date NOT NULL,
        SaldoInicialARS decimal(19,2) NOT NULL,
        SaldoInicialUSD decimal(19,2) NOT NULL,
        SaldoMinimoUSD decimal(19,2) NOT NULL,
        SaldoMinimoARS decimal(19,2) NOT NULL,
        ColchonUSD decimal(19,2) NOT NULL,
        FechaPrimerQuiebre date NULL,
        FaltanteQuiebreUSD decimal(19,2) NULL,
        FaltanteQuiebreARS decimal(19,2) NULL,
        DetalleGz varbinary(max) NULL,  -- líneas en JSON comprimido (gzip)
        EsBacktest bit NOT NULL CONSTRAINT DF_SimCorrida_EsBacktest DEFAULT 0
    )""",
    """CREATE TABLE dbo.SimCorridaResumen (
        IdCorrida int NOT NULL CONSTRAINT FK_SimCorridaResumen_Corrida REFERENCES dbo.SimCorrida(IdCorrida),
        Periodo char(10) NOT NULL,
        Actividad varchar(20) NOT NULL,
        Rubro nvarchar(80) NOT NULL,
        Capa char(1) NOT NULL CONSTRAINT CK_SimCorridaResumen_Capa CHECK (Capa IN ('R','C','S','T')),  -- T = fila total con saldo
        IngresoUSD decimal(19,2) NOT NULL,
        EgresoUSD decimal(19,2) NOT NULL,
        SaldoUSD decimal(19,2) NULL,
        CONSTRAINT PK_SimCorridaResumen PRIMARY KEY (IdCorrida, Periodo, Actividad, Rubro, Capa)
    )""",
    "CREATE INDEX IX_SimCorrida_Escenario ON dbo.SimCorrida(IdEscenario, Ejecutada DESC)",
]


def main() -> None:
    _assert_target_is_wc()
    with pyodbc.connect(CONNECTION_STRING, autocommit=True) as cn:
        if cn.execute("SELECT 1 FROM sys.tables WHERE name='SimEscenario'").fetchone():
            print("ya existen")
            return
    print(backup_verificado("simulador_057"))
    with pyodbc.connect(CONNECTION_STRING, autocommit=True) as cn:
        for sentencia in DDL:
            cn.execute(sentencia)
    print("tablas Sim* creadas")


if __name__ == "__main__":
    main()
