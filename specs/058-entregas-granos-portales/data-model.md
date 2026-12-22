# Modelo de datos: 058

## dbo.[Datos Cosecha] (existente, sin cambios de estructura)
Esta feature graba en: Fecha, Bruto, Descarga, [Cantidad a Liquidar], Destino (planta), Comprador (acopiador normalizado), IdDestino, IdCampaña. `Recibo` queda vacío porque la CTG va al rastro.

## dbo.EntregasPortal (nueva)
| Campo | Tipo | Regla |
|---|---|---|
| IdEntregaPortal | int identity PK | |
| Acopiador | varchar(30) | cargill / guazzaroni / baya_casal / lartirigoyen |
| CTG | varchar(20) | único junto con Acopiador |
| NroCartaPorte | varchar(30) null | |
| Fecha | date | ≥ inicio de la campaña 2026/27 |
| Grano | nvarchar(50) | texto del portal |
| KgBruto, KgDescarga, KgNeto | decimal(14,0) | KgNeto > 0 |
| Planta | nvarchar(100) | |
| Campania | varchar(9) null | campaña que informa el portal |
| IdDatoCosecha | int null (sin FK: tabla heredada; lo controla el código) | null si se quitó en la revisión |
| Vinculada | bit | 1 = coincidió con un renglón manual existente |
| Estado | varchar(15) | nueva → revisada / quitada / anulada_portal |
| DatosPortal | nvarchar(max) | JSON crudo |
| IdCorrida | int null | corrida de la bóveda que la trajo |
| FechaAlta, FechaRevision | datetime2 | |

**Transiciones**:
- `nueva` → `revisada`, cuando Sergio la confirma o corrige.
- `nueva` → `quitada`, cuando Sergio la quita: se borra el renglón de cosecha.
- Cualquier estado → `anulada_portal`, cuando la CTG desaparece o se anula en el portal: se borra el renglón y se avisa en la revisión.
