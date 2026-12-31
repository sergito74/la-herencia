-- 061c: vínculos descartados por Sergio (no se vuelven a proponer ni a vincular solos). Solo WC.
IF OBJECT_ID('dbo.ContactoTelefonosDescartes') IS NULL
CREATE TABLE dbo.ContactoTelefonosDescartes (
    IdDescarte INT IDENTITY(1,1) PRIMARY KEY,
    Telefono VARCHAR(20) NOT NULL,
    IdContacto INT NULL,           -- NULL: este teléfono no se vincula con ningún contacto
    FechaAlta DATETIME NOT NULL DEFAULT GETDATE()
);
