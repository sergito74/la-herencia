# Validación 054 — 10/12/2026

- Backup previo al DDL: `C:\Program Files\Microsoft SQL Server\MSSQL17.SQLEXPRESS\MSSQL\Backup\WC_pre_estimador_054_20261210_175013_002964.bak`.
- Tablas creadas: `EstimadorCostoFoto` (con columna extra `Contenido nvarchar(max)`: guarda la foto completa para reabrirla igual) y `EstimadorCostoFotoRenglon`.
- T009: todos los `Ordenes_Trabajo_Distrib.IdCampania` existen en `Campañas`; las campañas de un solo año son de pastura.
- Caso de referencia Soja primera 2026/27 al 10/12: A 27.211,26 + B 710,79 + C 4.914,23 = **us$ 32.836,28 (373,14/ha)**.
  La estimación manual daba 32.489 (+1,07%). La diferencia: la manual contaba una pasada de herbicida de 2023/24 como protección; la plantilla no.
  SC-001 queda a confirmar por Sergio.
- Endpoints probados con sesión real: cultivos, avance, foto, informe, pdf, xlsx, fecha futura 422, pastura 404, guardar/reabrir/borrar foto (sin datos de prueba remanentes).
- Bug corregido: insumo aplicado sin factura valuado a precio por tonelada × kilos (Girasol 26/27 B daba us$ 2,2 M). Ahora se convierte la unidad
  (sin conversión posible → "sin valuar") y el insumo se considera cubierto si la orden ya tiene costo del mismo tipo de producto (otra marca).
- Siembra de una orden planificada sin factura (maíz, sorgo 26/27): se ancla en la fecha del pedido o en la de la foto, como no real.
- Tiempos: primera foto ~10-11 s (cada campaña de referencia ~2,6 s); con caché ~2,8 s. Objetivo de 3 s solo con caché.
- Tests: `tests/test_estimador_costos_base.py` 13 OK. `npm run build` OK.
- Pendiente de revisar: maíz 26/27, orden 150 (pulverización 24/06) queda fuera de plantilla por estar a más de 30 días de la ventana de barbecho; Trigo 26/27 todo cumplido.
