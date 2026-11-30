# Quickstart: validación del Módulo Ganadero (etapa 1)

## Requisitos
- El backend y el frontend corriendo (`launcher/LaHerencia.ps1 -Reiniciar -NoBrowser`).
- Un respaldo verificado de WC antes de correr los scripts con `--aplicar`.

## 1. Esquema
```
cd backend
python -m scripts.ganaderia_tablas_20261125            # simula
python -m scripts.ganaderia_tablas_20261125 --aplicar  # crea Gan*, EsGanaderia, semillas de categorías, alias, rubros y calendario
```
Esperado: las tablas creadas, y `Map_CultivoResultado.EsGanaderia = 1` en los 4 cultivos forrajeros del mapa (avena, maíz diferido, pastura y sorgo).

## 2. Forrajes fuera del Resultado de cultivos (SC-005)
- **Antes:** anotar el costo agrícola total de 2023/24 en el Resultado de cultivos.
- **Después:** el costo agrícola baja en un importe X, y `GET /api/ganaderia/resultado?vista=campania` muestra en Alimentación el mismo X, al centavo.
- **Prueba:** `pytest backend/tests/ganaderia/test_forrajes_traspaso.py`.

## 3. Resultado vs planilla (SC-001a)
- `GET /api/ganaderia/resultado?vista=campania&moneda=USD&desde=2018/2019&hasta=2018/2019`
- **Esperado:**
  - Venta total S/IVA = US$ 37.677;
  - Vacunas = 2.270;
  - Inseminación = 1.253;
  - Productos veterinarios = 494.
- **Lo mismo para 2022/23:**
  - Ventas = US$ 91.191;
  - Vacunas = 2.417;
  - Inseminación = 1.736.
  - Las diferencias de productos veterinarios, aranceles, flete y pastaje se listan.

## 4. Ha ganaderas (FR-013)
`GET /api/ganaderia/superficie?periodo=2026/27`: los lotes de pastura y avena del plan 26/27 (1A, 4, 7B1, 7B2, 8B, 9A1, 9B1, 9B2, 10A1, 10B) cuentan 12 meses. Los lotes agrícolas (3B soja 1.ª, etc.) cuentan solo los meses de rastrojo.

## 5. Stock histórico (FR-007, SC-003)
```
python -m scripts.ganaderia_stock_historico_20261125            # simula: lista recuentos y alias sin resolver
python -m scripts.ganaderia_stock_historico_20261125 --aplicar
```
- `GET /api/ganaderia/stock?fecha=2023-10-26` = 248 vacas, 20 toros, 7 toritos, 133 terneros, 96 terneras (La Herencia).
- `GET /api/ganaderia/stock?fecha=2026-10-15&dueno=terceros` = 70 vaquillonas de San Justo.

## 6. Venta → movimiento
Al editar y guardar una venta existente se genera o actualiza un solo movimiento por renglón: la venta 0003-00010318 da 2 vacas y 880 kg. Al borrar la venta se anula el movimiento.

## 7. Controles
`POST /api/ganaderia/controles/correr`: aparecen los grupos Ventas, Consignatarios, Stock, Pastaje e Imputación. Al aceptar un caso con motivo, ese caso desaparece de la lista y queda en "Revisados y aceptados".

## 8. UI
En `/ganaderia/resultado`:
- las cifras usan miles con '.' y decimales con ',';
- un período sin dato muestra "—";
- al hacer clic en una celda se abre el detalle con sus comprobantes;
- en pantalla no aparece ningún id ni código.


---

## Etapa 2: validación (27/11/2026)
**Prerequisitos:**
- Instancia LocalDB privada y vacía: `sqllocaldb create LaHerencia052E2` y luego `start`.
- `$env:LA_HERENCIA_LOCALDB_052 = "LaHerencia052E2"`.

**Comandos** (desde `backend/`):
- `python -m pytest -q tests/ganaderia`
- `python -m pytest -q tests/localdb/test_ganaderia_e2_localdb.py`
- `npm run build` en `frontend/`

Ninguna prueba se conecta a WC.

1. **Precios:**
   - Con los HTML/PDF guardados de Cañuelas y ESyC, la lectura carga precio, fecha y fuente por categoría.
   - Releer la misma página no duplica el respaldo.
   - Una página con formato cambiado aparece en "no leídos" y permite la carga manual con respaldo.
2. **Valuación:**
   - Con los datos del 31/03/2023 se reproducen los valores del mail al Estudio (US3).
   - Producción + tenencia = diferencia de inventario.
   - Confirmar con una huella vieja → 409 con las diferencias.
3. **Concurrencia de la valuación:** dos confirmaciones simultáneas del mismo ejercicio, sincronizadas antes del bloqueo, dejan 1 valuación confirmada y responden 409 a la otra. Sin el bloqueo (control negativo) quedan 2.
4. **Aplicación sanitaria (`/ganaderia/sanidad` y `/ganaderia/sanidad/aplicar`):**
   - Al confirmar, se crean la aplicación (persistiendo `CarenciaDias` y `FuenteCarencia` del producto al momento de aplicar, TEC-030) y la baja FIFO con centro Ganadería y rubro exacto «Sanidad animal» (TEC-017); las dosis del frasco bajan.
   - Hacienda de terceros con producto propio del dueño: sin baja. Con dosis nuestra: baja + aviso «recupero a facturar».
   - Frasco vencido sin motivo → 422. Fallo inducido en la baja revierte la aplicación. Dos aplicaciones simultáneas (o aplicación + baja ordinaria, TEC-016) que agotan el stock se serializan bajo `LaHerencia:ganaderia:sanidad`.
   - En la solapa **Aplicaciones**, **solo Administrador** consulta el listado con plazo/fuente, filtra «Solo sin plazo de retiro», corrige un plazo existente con fuente y motivo obligatorios (`PUT /api/ganaderia/sanidad/aplicaciones/{id}/carencia`) y revisa el historial de cambios con fechas; **Campo** conserva su carga.
5. **Carencia en ventas (`/ventas/hacienda`):** una salida real de animales de una categoría con aplicación vigente según su plazo histórico (`GanAplicacionSanitaria.CarenciaDias`) o con plazo histórico desconocido (`carencia_desconocida`, sin imputar el catálogo) devuelve 409, muestra el aviso adaptado en pantalla y exige `motivoCarencia` explícito para confirmar. Ajustes en pesos o importes negativos no disparan el aviso (TEC-021).
6. **Actas (`/ganaderia/sanidad`, solapa Actas):** soporta Excel (encabezado «Categoría» con o sin tilde) y vía manual para escaneados PDF/JPEG conservando los bytes originales descargables (TEC-024). La vista previa no escribe e invalida «Confirmar» ante cambios de datos. Confirmar dos veces el mismo archivo renombrado devuelve la carga original con `idActa` y `reprocesado: true`.
7. **Conciliación (`/ganaderia/resultado`, solapa «Conciliación con el flujo»):** el cuadro muestra las 6 partidas en ARS o USD y la diferencia visible sin ajuste, rotulada «Reparto aproximado». Créditos restringidos a hacienda y pastaje con cobros vinculados (TEC-026); deudas medidas como saldo real impago a cada corte (incluidas vencidas) según pagos efectivos y NC vinculadas, con `desgloseDeudas` por vencimiento y declaración de vínculos faltantes en `avisos` (TEC-027).
8. **Roles:** `Campo` escribe solo en `/api/ganaderia/sanidad/*`, `/api/ganaderia/recuentos` y `/api/stock/existencias/recuento/carga/*`, y recibe 403 en Compras y en rutas administrativas de Sanidad (plan, productos, actas, corrección de carencia, anulaciones). `Lectura` y `Administrador` conservan su comportamiento.
9. **Celular (360 px):** sin scroll horizontal en `/ganaderia/sanidad/aplicar`, `/ganaderia/stock/recuento` (dueños de terceros separados por nombre y `idDueno` real, TEC-028) y `/produccion/stock/recuento` (vista previa congelada e invalidación de respuestas tardías, TEC-029; mismo reparto entre órdenes que la planilla).
10. **Pantalla:** sin términos ni ids internos (FR-015), y números con formato local (`lib/format.ts`).
