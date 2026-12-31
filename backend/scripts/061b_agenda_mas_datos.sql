-- 061b: más datos de la agenda del teléfono (empresa, mail, cargo, notas, dirección). Solo WC.
IF COL_LENGTH('dbo.WhatsappAgenda','Empresa') IS NULL
ALTER TABLE dbo.WhatsappAgenda ADD Empresa NVARCHAR(200) NULL, Email NVARCHAR(200) NULL, Cargo NVARCHAR(200) NULL,
  Notas NVARCHAR(500) NULL, Direccion NVARCHAR(300) NULL;
