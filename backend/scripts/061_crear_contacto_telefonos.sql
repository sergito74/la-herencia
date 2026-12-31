-- 061: teléfonos de los contactos (vinculados desde la agenda del teléfono). Solo WC.
IF OBJECT_ID('dbo.ContactoTelefonos') IS NULL
BEGIN
    CREATE TABLE dbo.ContactoTelefonos (
        IdContactoTelefono INT IDENTITY(1,1) PRIMARY KEY,
        IdContacto INT NOT NULL,
        Telefono VARCHAR(20) NOT NULL,
        Ultimos8 VARCHAR(8) NOT NULL,
        NombreAgenda NVARCHAR(120) NULL,
        FechaAlta DATETIME NOT NULL DEFAULT GETDATE(),
        CONSTRAINT UQ_ContactoTelefonos UNIQUE (IdContacto, Telefono)
    );
    CREATE INDEX IX_ContactoTelefonos_Ultimos8 ON dbo.ContactoTelefonos (Ultimos8);
END
