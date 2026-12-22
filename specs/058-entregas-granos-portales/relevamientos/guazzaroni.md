# Relevamiento Guazzaroni (22/12/2026, solo lectura)

**Pantalla**: menú «Entregas/RT» → «Mis Entregas».
**API**: `POST https://api.silohub.ag/api/entregasyventas/DigitalEntregasYVentas-1.0-SNAPSHOT/api/Entregas/listadoConTotales`
Cuerpo: `{"cuenta":"11013","fechaDesde":null,"fechaHasta":null,"especies":[],"cosechas":[],"aplicado":null,"facturado":null,"paginado":true,"pagina":1,"cantPorPagina":100}`
Usa el mismo token y los mismos headers que el conector actual (`cuenta_erp`), y se pagina con `numeroUltimaPagina`. Para listar las campañas disponibles: `GET .../cosechas/filtrosCosechas`. Fixture en `backend/tests/features/entregas_granos/fixtures/guazzaroni.json`.

## Campos → Datos Cosecha
| Portal | Destino |
|---|---|
| `numeroComprobanteExterno` | CTG |
| `cartaPorte` («00000-00000096») | NroCartaPorte |
| `fecha` | Fecha |
| `cosecha` («26/27») | Campaña: la da el portal |
| `especie` / `especieDescripcion` | Grano |
| no viene | Bruto: queda vacío, porque el portal no informa el peso del camión cargado |
| `kilosBrutos` | Descarga |
| `kilosNetos` | Cantidad a Liquidar (descuenta las mermas `kgMermaHumedad`, `kgMermaZarandeo` y `kgMermaVolatil`) |
| `planta` (código 57) | Destino: hay que confirmar con Sergio el nombre de la planta 57 |

## Estado
- 2026/27: 1 entrega de trigo del 17/12/2026, con CTG 10136905590, 29.280 kg descargados y 28.632 kg netos. No está en Datos Cosecha.
- Ventas: `Ventas/listadoReciente` muestra un contrato de trigo 26/27 por 30.000 kg a US$ 21,5/qq. Sirve como dato para el saldo en acopio.
