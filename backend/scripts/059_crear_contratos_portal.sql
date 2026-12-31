-- Contratos de venta de granos leídos de los portales de los acopiadores (solo lectura, autorización de Sergio 31/12/2026).
-- Resultados del cultivo valúa lo entregado y no liquidado al precio fijado de estos contratos.
IF OBJECT_ID('dbo.ContratosPortal') IS NULL
CREATE TABLE dbo.ContratosPortal (
    IdContratoPortal int IDENTITY(1,1) NOT NULL CONSTRAINT PK_ContratosPortal PRIMARY KEY,
    Acopiador varchar(30) NOT NULL,
    NroContrato varchar(30) NOT NULL,
    FechaContrato date NULL,
    Campania varchar(9) NULL,
    Grano nvarchar(50) NOT NULL,
    Tipo nvarchar(30) NULL,                  -- 'Precio Fijo', 'A Fijar'
    KgTotal decimal(14,0) NULL,
    KgPendiente decimal(14,0) NULL,          -- falta entregar/liquidar según el acopiador
    KgLiquidado decimal(14,0) NULL,
    KgFijado decimal(14,0) NULL,
    KgAFijar decimal(14,0) NULL,
    PrecioTn decimal(14,2) NULL,             -- precio fijado por tonelada
    Moneda varchar(10) NULL,                 -- 'USD' / 'ARS'
    LugarEntrega nvarchar(100) NULL,
    EntregaDesde date NULL,
    EntregaHasta date NULL,
    Estado nvarchar(30) NULL,
    DatosPortal nvarchar(max) NULL,
    FechaLectura datetime2(0) NOT NULL CONSTRAINT DF_ContratosPortal_FechaLectura DEFAULT SYSDATETIME(),
    CONSTRAINT UQ_ContratosPortal UNIQUE (Acopiador, NroContrato)
);
