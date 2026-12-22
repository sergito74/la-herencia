-- 058 Entregas de granos desde los portales: rastro de cada entrega leída de un acopiador.
-- Cada fila apunta al renglón de dbo.[Datos Cosecha] que generó (o al manual que coincidió).
IF OBJECT_ID('dbo.EntregasPortal') IS NULL
CREATE TABLE dbo.EntregasPortal (
    IdEntregaPortal int IDENTITY(1,1) NOT NULL CONSTRAINT PK_EntregasPortal PRIMARY KEY,
    Acopiador varchar(30) NOT NULL
        CONSTRAINT CK_EntregasPortal_Acopiador CHECK (Acopiador IN ('cargill','guazzaroni','baya_casal','lartirigoyen')),
    CTG varchar(20) NOT NULL,
    NroCartaPorte varchar(30) NULL,
    Fecha date NOT NULL,
    Campania varchar(9) NULL,          -- campaña informada por el portal ('2026/2027')
    Grano nvarchar(50) NOT NULL,
    KgBruto decimal(14,0) NULL,         -- Guazzaroni no lo informa
    KgDescarga decimal(14,0) NULL,
    KgNeto decimal(14,0) NOT NULL CONSTRAINT CK_EntregasPortal_KgNeto CHECK (KgNeto > 0),
    Planta nvarchar(100) NULL,
    IdDatoCosecha int NULL,
    Vinculada bit NOT NULL CONSTRAINT DF_EntregasPortal_Vinculada DEFAULT 0,  -- 1 = coincidió con un renglón manual existente
    Estado varchar(15) NOT NULL CONSTRAINT DF_EntregasPortal_Estado DEFAULT 'nueva'
        CONSTRAINT CK_EntregasPortal_Estado CHECK (Estado IN ('nueva','revisada','quitada','anulada_portal')),
    DatosPortal nvarchar(max) NULL,
    IdCorrida int NULL,
    FechaAlta datetime2(0) NOT NULL CONSTRAINT DF_EntregasPortal_FechaAlta DEFAULT SYSDATETIME(),
    FechaRevision datetime2(0) NULL,
    CONSTRAINT UQ_EntregasPortal_Acopiador_CTG UNIQUE (Acopiador, CTG)
);
