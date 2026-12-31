-- Agenda del teléfono de Sergio (archivo .vcf exportado a la carpeta de WhatsApp en Drive), para poner nombre a los
-- números de los chats (31/12/2026). Se reemplaza entera cada vez que se importa un .vcf más nuevo.
IF OBJECT_ID('dbo.WhatsappAgenda') IS NULL
CREATE TABLE dbo.WhatsappAgenda (
    IdAgenda int IDENTITY(1,1) NOT NULL CONSTRAINT PK_WhatsappAgenda PRIMARY KEY,
    Nombre nvarchar(200) NOT NULL,
    Telefono varchar(40) NOT NULL,          -- como está en la agenda, solo dígitos
    Ultimos8 char(8) NOT NULL,              -- para cruzar con el número de WhatsApp (549 + característica + número)
    Archivo nvarchar(200) NULL,
    FechaImportacion datetime2(0) NOT NULL CONSTRAINT DF_WhatsappAgenda_Fecha DEFAULT SYSDATETIME()
);
IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_WhatsappAgenda_Ultimos8')
CREATE INDEX IX_WhatsappAgenda_Ultimos8 ON dbo.WhatsappAgenda (Ultimos8);
