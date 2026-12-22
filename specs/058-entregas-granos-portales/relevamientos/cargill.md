# Relevamiento Cargill (22/12/2026, solo lectura)

**Pantalla**: menú «Descargas» (`/cascsa/es/pages/movements`).
**API**: `GET {API}/movements?sortBy=loadUnloadDate&sort=desc&source=JDEAR&role=DXP_GPS_Role_Client&customerId=35192801&movementType=ALL&limit=100&offset=0&isSummary=true&originId=ALL&destinationId=ALL&deliveryFromDate=MM/DD/AAAA&deliveryToDate=MM/DD/AAAA`
Usa el mismo token que el conector actual y se pagina con `metadata.totalCount`. Fixture en `backend/tests/features/entregas_granos/fixtures/cargill.json`, sin datos de choferes.

## Campos → Datos Cosecha
| Portal | Destino |
|---|---|
| `transportationId` (12 dígitos) | CTG |
| `legalDocument` | NroCartaPorte |
| `deliveryDate` (dd/mm/aaaa) | Fecha |
| `cropSeason` («2026/2027») | Campaña: **la da el portal** (se usa la del portal; el calendario agrícola queda solo para validar) |
| `productName` (TRIGO PAN, SOJA POROTO, MAIZ DURO, GIRASOL SEMILLA) | Grano |
| `grossWeight` | Bruto |
| `netWeight` | Descarga |
| `totalApplied` | Cantidad a Liquidar (neto con merma por humedad o calidad) |
| `destination` («CARGILL SACI (IBARRA)») | Destino → «Ibarra» |
| `movementType` | Se toman «Recepcion Deposito», «Recepcion Aplicada» y «Recepcion sin aplicar». Se ignora «Despacho» (retiro de insumos) |
| `contractNumber` | Contrato, o «SIN APLICAR» si todavía no está aplicado (dato para el saldo en acopio) |

## Verificación con lo cargado a mano
- La CTG 332022755412 (bruto 27.480, neto 11.780, a liquidar 11.367) coincide al kilo con el renglón manual 250. La fecha difiere: 13/05 en el portal y 14/05 a mano. **El dedup contra lo manual usa kilos iguales y fecha ±3 días.**
- 2026/27: ya hay 3 camiones de trigo del 17/12/2026, por 58.461 kg a liquidar. No están en Datos Cosecha.
- El maíz 2025/26 del 19/10/2026 (CTG 332023967042, 25.754 kg) tampoco está en Datos Cosecha. Queda fuera del alcance (anterior a 2026/27), pero hay que avisarle a Sergio.
