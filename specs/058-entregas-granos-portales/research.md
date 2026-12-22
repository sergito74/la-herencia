# Investigación: 058 Entregas de granos

## R1. Dónde exponen las entregas los portales
- **Decisión**: hacer un relevamiento de solo lectura por portal, como primera tarea, guardado en `relevamientos/<portal>.md`. Lo que ya se sabe:
  - Cargill usa la API `api.cglcloud.com` (libro financiero). Hay que buscar el recurso de descargas o certificados.
  - Guazzaroni (siempreenmovimiento) tiene «Comprobantes», «Contratos» y «Fijaciones». El conector no los usa hoy. Hay que buscar descargas o cartas de porte.
  - Bayá Casal y Lartirigoyen: hay que buscar la sección de entregas o romaneos. En Lartirigoyen, el captcha obliga a reusar la sesión abierta.
- **Si un portal no muestra entregas**: se usan los comprobantes de descarga o los certificados de depósito (C1116A) que publique. Si tampoco hay, ese acopiador queda en carga manual y se le avisa a Sergio.
- **Alternativa descartada**: consultar las CTG en ARCA. Requiere autorización aparte (regla de oro de cuentas externas).

## R1. Resultado del relevamiento (22/12/2026)
- **Cargill**: API `movements` completa, con CTG, campaña, bruto, descarga y neto. Ver relevamientos/cargill.md.
- **Guazzaroni**: API `Entregas/listadoConTotales` completa, con CTG, campaña, descarga, mermas y netos; no trae el bruto del camión. Ver relevamientos/guazzaroni.md.
- **Bayá Casal**: no tiene entregas en la extranet; queda en carga manual.
- **Lartirigoyen**: tiene las consultas `EntregasVentas/get`, `getSaldos` y `resumen`, pero vienen vacías desde 2018. El lector queda preparado.
- **Guazzaroni planta 57**: Sergio no sabe qué planta es. Destino = «Guazzaroni planta 57» hasta que se sepa.
- **Datos manuales**: en varios renglones de girasol 2025/26 la Descarga no coincide con la del portal y la Cantidad a Liquidar sí. **El dedup compara la Cantidad a Liquidar, no la Descarga.**
- **Maíz Cargill 19/10/2026** (CTG 332023967042, 25.754 kg): cargado a mano el 22/12 con OK de Sergio, IdDatoCosecha 254.
- **Cambio de diseño**: Cargill y Guazzaroni informan la campaña de cada entrega. Se usa la campaña del portal, y el calendario agrícola (R3) queda para validar y para la carga manual.
- **Dedup contra lo manual**: kilos a liquidar iguales y fecha ±3 días (Cargill registra el 13/05 una entrega que se cargó a mano el 14/05).

## R2. Dónde se graba
- **Decisión**: un renglón en `[Datos Cosecha]` y un rastro en la tabla nueva `EntregasPortal`.
- **Motivo**: así lo decidió Sergio, y Resultado de cultivo y Forrajes ya leen esa tabla. Pero `[Datos Cosecha]` no tiene acopiador, la CTG no entra en `Recibo` (float) de forma confiable y no hay dónde guardar los datos crudos. La tabla lateral resuelve el dedup y la trazabilidad sin tocar la tabla heredada.
- **Alternativa descartada**: agregar columnas a `[Datos Cosecha]` (es tabla de Access, con riesgo en la migración).

## R3. Imputación de campaña y cultivo (decisión P1: A)
- **Decisión**: el grano del portal se traduce a cultivo con `Map_CultivoResultado` (IdGrano → IdCultivo → IdDestino). La campaña es la que corresponde a la fecha de la entrega según el calendario agrícola de ese cultivo (`imputacion/calendario_agricola.py`):
  - para trigo y cebada, una entrega de dic-feb va a la campaña que arrancó en el invierno anterior;
  - para soja y maíz, una entrega de mar-ago va a la campaña del año anterior.
- Si el grano no tiene cultivo sembrado en esa campaña, la entrega queda «sin imputar» en la revisión.

## R4. Dedup contra cargas manuales
- **Decisión**: la clave principal es acopiador + CTG.
- Contra lo cargado a mano se toma como misma entrega un renglón sin rastro que coincida en fecha, en el comprador (normalizado: Cargill, Bayacasal/Bayá Casal, Lartirigoyen, Guazzaroni) y en `Cantidad a Liquidar` al kilo. En ese caso se vincula el renglón existente y no se agrega otro.

## R5. Saldo en acopio
- **Decisión**: el saldo es la suma de `Cantidad a Liquidar` de las entregas del acopiador, menos la suma de `cantidadVendida` de las LPG (`ventas_granos`) del mismo comprador, grano y campaña. Lo que supera lo entregado se marca y no se corrige solo.

## Hallazgo
- Hoy no hay ningún renglón histórico con comprador Guazzaroni, y sí hay renglones de FEDEA. Hay que confirmar con Sergio que FEDEA queda fuera (su cuenta está cerrada definitivamente).

## Revisión del especialista agrícola (22/12/2026, T026)
| # | Hallazgo | Resolución |
|---|---|---|
| 1 | `totalApplied` de Cargill podría no ser el neto a liquidar | Contrastado con datos: en las descargas «SIN APLICAR» trae el neto con mermas, y en 2025/26 coincide al kilo con las cargas manuales y con las LPG. Si viene vacío, se usa la descarga y la entrega se marca en la revisión |
| 2 | `kilosAplicados` como respaldo del neto en Lartirigoyen | Corregido: no se usa |
| 3 | Acopio cruza por claves distintas (Comprador/IdCampaña vs consignatario/Campaña, IdProducto vs IdGrano) | Contrastado: 2025/26 cierra en 0 exacto en maíz, girasol y soja de Cargill. `IdProducto` = `IdGrano` |
| 4 | El acopio no ve canjes, retiros ni transferencias | La pantalla dice «Sin liquidar» y aclara que es el saldo según entregas y liquidaciones cargadas |
| 5 | Campaña por fecha mal para trigo de enero y maíz tardío | Corregido: corte por cultivo (fina en noviembre, maíz y sorgo en octubre, el resto en julio). Solo se usa si el portal no informa la campaña |
| 6 | Dedup por CTG con la carga manual | No aplica: las cargas manuales no tienen CTG (`Recibo` vacío) y su Descarga no es confiable. Se mantiene la Cantidad a Liquidar |
