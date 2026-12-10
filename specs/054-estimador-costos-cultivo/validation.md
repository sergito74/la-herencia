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

## 10/12/2026 tarde

- Alcance: solo cultivos en curso (campaña vigente y sin cosecha). Campañas viejas o cosechadas: no aparecen y la API responde 422. Las fotos guardadas se reabren igual.
- Tests: `test_estimador_costos_base.py` + `test_estimador_costos_wc.py` (avance, foto, girasol, condicionales, PDF/Excel, guardar/reabrir/borrar): 21 OK, sin datos de prueba remanentes.
- Recorrido en navegador (Playwright, puerto 3000): selector de cultivos (Sorgo "no se asegura"), campaña 2026/27 elegida sola, informe en pestaña sin menú, descarga de PDF; sin errores de página.
- Revisión agente 05, aplicada:
  - Presiembra no hecha con la ventana ya vencida → "No se hizo", sin pendiente.
  - Orden repasada sobre lotes ya tratados dentro de la ventana → se suma a la etapa (Girasol orden 167).
  - Barbecho largo de maíz, sorgo y girasol desde −180 días.
  - Siembra pendiente descuenta la semilla y el fertilizante ya comprados.
  - Aviso cuando las campañas de referencia son muy distintas entre sí.
  - Totales al 10/12: Maíz 550, Maíz diferido 353 (las referencias de siembra no tienen semilla imputada: revisar), Girasol 387, Sorgo 420, Trigo 472, Soja 1ª 373 us$/ha.
- Revisión agente 11: sus propuestas esperan la decisión de Sergio.
  - Excluir el seguimiento y las labores de protección del capital asegurable.
  - Agregar un bloque "Datos del riesgo".
  - Hacer una versión "para aseguradora" sin datos internos.

## 10/12/2026 noche: versión para aseguradora y pasadas vencidas

- Regla general (Sergio): toda etapa no condicional que no se hizo y cuyo momento ya pasó → "No se hizo", sin pendiente (no solo barbechos).
- Tabla nueva `dbo.LotesCoordenadas` (IdLote, Latitud, Longitud, Fuente). Backup previo: `WC_pre_lotes_coordenadas_054_20261210_184547_151827.bak`.
  Carga desde los planos de seguros con `backend/scripts/crear_lotes_coordenadas_054.py` (re-corrible, el plano más nuevo manda): 16 lotes.
  Sin coordenadas (nunca asegurados): 1A, 3A, 4, 5A, 5B, 7B, 8B, 9B, 10B y subdivisiones.
- `GET /aseguradora.pdf`: formato del plano del girasol 26/27. Suma asegurada = us$/ha estimado redondeado hacia arriba de a 50, con tope del 5 % sobre el costo y sin centavos (Sergio 10/12).
  Cobertura: Girasol "Granizo y viento", resto "Granizo". Lotes prorrateados a la superficie sembrada.
  Girasol 26/27 reproduce el plano al centavo: 70 ha, USD 400/ha, USD 28.000. Sin el dibujo del campo.
- Tests: 23 OK.
- Plano en la versión para aseguradora: tabla `dbo.LotesPlano` (19 contornos georreferenciados) con `backend/scripts/crear_lotes_plano_054.py`.
  Backup previo: `WC_pre_lotes_plano_054_20261210_190134_625717.bak`. Fuente: imagen ubicada de `Planos/LH Plano Lotes.kmz` + dibujo vectorial del plano del girasol 26/27.
  Control: superficies ≈ las del plano; los lotes quedan a 50–160 m de los puntos ya usados en cotizaciones.
  Se completaron con el centro del contorno las coordenadas de 22 lotes que no tenían.
  Las subdivisiones (3AL, 10B1…) pintan el lote madre con el nombre de la subdivisión.

## Control por productos (10/12/2026, pedido de Sergio)

- Las etapas de presiembra llevan `control`: los barbechos exigen herbicida **residual** y la presiembra exige herbicida **quemante**. Se mira el principio activo del producto (`vw_ProductosBase.IngredienteActivo`).
- **Asignación:**
  - Una orden sin el activo de la etapa solo la toma si no hay otra mejor.
  - Una orden con residual va primero a la etapa con residual.
  - Antes de la siembra solo se asignan etapas de presiembra; después, solo las posteriores.
  - La presiembra se cierra con la siembra.
- **Si la orden asignada no tiene el activo:** estado "A revisar".
- **Hallazgo:** en soja 1ª y girasol, la orden 153 (19/09: glifosato + cletodim, sin residual) estaba como "barbecho con residual".
  - Ahora el barbecho con residual es la orden 162 (25/10: S-metolacloro, flumioxazin/sulfentrazone + paraquat).
  - La 153 queda fuera de plantilla; su costo sigue en lo hecho.
  - Soja: la presiembra/quemado queda "No se hizo".

## Etapa graminicida (10/12/2026)

Sergio: la orden 153 (19/09, glifosato + cletodim) es el graminicida para lotes con gramíneas del ciclo anterior.
Se agregó la etapa condicional "Graminicida (lote con gramíneas)" (control por cletodim/haloxifop/quizalofop/fluazifop)
en soja primera (SJ1-10) y girasol (GI-09), ventana −100 a −20 días. Resultado: 153 cumplida en ambos, nada fuera de
plantilla; totales sin cambio (soja 32.832,79; girasol 27.113,79). Tests: 24 passed.
