# API — Estimador de costos de implantación (054)

Prefijo: `/api/estimador-costos`. Todos los montos en dólares. Los endpoints de lectura no escriben nada.

## GET /foto
Query: `idCultivo` (req), `idCampania` (req), `fechaCorte` (opcional, por defecto hoy), `referencias` (opcional, ids separados por coma).

200:
```json
{
  "cultivo": "Soja primera", "campania": "2026/2027", "fechaCorte": "2026-12-10",
  "superficie": 88.0, "baseSuperficie": "sembrada",
  "cotizacion": {"valor": 1621.0, "fecha": "2026-12-07"},
  "campaniasReferencia": [{"idCampania": 24, "campania": "2025/2026"}, {"idCampania": 19, "campania": "2023/2024"}, {"idCampania": 17, "campania": "2022/2023"}],
  "bloques": {"A": {"dolares": 27211, "dolaresHa": 309.2}, "B": {"dolares": 711, "dolaresHa": 8.1}, "C": {"dolares": 4567, "dolaresHa": 51.9}},
  "total": 32489, "totalHa": 369.2,
  "renglones": [
    {"bloque": "B", "rubro": "Fumigacion", "descripcion": "Pulverización post-emergente", "momento": "post_emergente",
     "superficie": 33.8, "dolares": 271.1, "dolaresHa": 8.02,
     "origen": {"tipo": "tarifa", "texto": "Orden 167 del 04/12/2026 · tarifa Pérez, Claudio 0002-00000740 $13.000/ha"}, "editable": false},
    {"bloque": "C", "rubro": "Fungicidas/Insecticidas", "descripcion": "Fungicida + insecticida (protección)", "momento": "proteccion",
     "superficie": 88.0, "dolares": 3223, "dolaresHa": 36.6,
     "origen": {"tipo": "campanias", "texto": "Promedio 2025/2026, 2023/2024, 2022/2023 + labor a tarifa vigente"},
     "detalleReferencia": [{"campania": "2025/2026", "dolaresHa": 28.9}, {"campania": "2023/2024", "dolaresHa": 20.7}, {"campania": "2022/2023", "dolaresHa": 36.2}],
     "editable": true}
  ],
  "avisos": ["Cotización BNA del 07/12/2026 (última disponible)"]
}
```
Errores: 404 si el cultivo o la campaña no existen; 422 si la fecha de corte es futura.

## GET /resumen-campania
Query: `idCampania`, `fechaCorte`. 200: `{ "filas": [{cultivo, idCultivo, superficie, total, totalHa}], "total": n }`.

## POST /fotos
Body: la foto de `GET /foto` con los renglones C ajustados (`manual: true` en los agregados o editados) y un `comentario`. Requiere permiso de escritura (no SoloLectura). 201: `{ "idFoto": n }`.

## GET /fotos
Query: `idCultivo?`, `idCampania?`. 200: lista `{idFoto, cultivo, campania, fechaCorte, total, totalHa, comentario, usuario, fechaGuardado}`. En pantalla no se muestra el idFoto.

## GET /fotos/{idFoto}
200: la foto guardada, igual que `/foto`, sin recalcular.

## DELETE /fotos/{idFoto}
Borra la foto entera. 204.

## GET /avance
Query: igual que `/foto`. 200: `{ "plantilla": {"cultivo","version"}, "siembra": {"fecha","fuente"}, "etapas": [{codigo, nombre, momento, ventana, tipo, estado, haHechas, haFaltantes, evidencias:[{orden, fecha, superficie, insumos, comprobante}], costoHecho, costoPendiente}], "fueraDePlantilla": [{orden, fecha, labor, insumos, costo}] }`.
`/foto` incluye este mismo bloque como `avance`, y se le agrega el parámetro `incluirCondicionales` (bool, **por defecto true**: se asegura el escenario completo).

## GET /informe
Query: `idFoto` (foto guardada), o los parámetros de `/foto`. 200: el objeto `Informe` (encabezado, resumen, avance, costos, pendiente, notas). La página `/informes/estimador-costos` lo usa en la pestaña nueva.

## GET /informe.pdf · GET /informe.xlsx
Mismos parámetros que `/informe`. Se generan en el servidor desde el mismo `Informe`.
- `Content-Disposition: attachment; filename="Costo implantación – Soja primera 2026-2027 – 2026-12-10.pdf"`.
- El PDF es A4 vertical, con encabezado y pie con fecha de emisión y número de página.
- El Excel tiene las hojas Resumen, Avance, Costos y Pendiente, con valores numéricos y formato us$.
