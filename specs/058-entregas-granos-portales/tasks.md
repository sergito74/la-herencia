# Tareas: 058 Entregas de granos desde los portales

**Entrada**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/api.md](contracts/api.md)
**Pruebas**: se incluyen, porque la constitución V exige integración probada. Usan fixtures grabados de cada portal.

## Fase 1: Preparación

- [x] T001 Relevar en solo lectura dónde muestra Cargill las entregas (descargas, CTG o certificados en `api.cglcloud.com`) y dejarlo en specs/058-entregas-granos-portales/relevamientos/cargill.md, con una respuesta de ejemplo guardada en backend/tests/entregas_granos/fixtures/cargill.json
- [x] T002 [P] Igual para Guazzaroni (siempreenmovimiento, cuenta 11013): relevamientos/guazzaroni.md + fixtures/guazzaroni.json
- [x] T003 [P] Igual para Bayá Casal: relevamientos/baya_casal.md + fixtures/baya_casal.html|json
- [x] T004 [P] Igual para Lartirigoyen, reusando la sesión abierta (si pide captcha, queda «requiere intervención»): relevamientos/lartirigoyen.md + fixtures/lartirigoyen.json
- [x] T005 Informar a Sergio qué portales muestran entregas. Si alguno no las muestra, ese acopiador queda en carga manual y se anota en research.md R1

## Fase 2: Base (bloquea todo lo demás)

- [x] T006 Backup de WC y crear `dbo.EntregasPortal` en backend/scripts/058_crear_entregas_portal.sql con estos campos: IdEntregaPortal int identity PK; Acopiador varchar(30) ('cargill','guazzaroni','baya_casal','lartirigoyen'); CTG varchar(20), UNIQUE(Acopiador, CTG); NroCartaPorte varchar(30) NULL; Fecha date; Grano nvarchar(50); KgBruto/KgDescarga/KgNeto decimal(14,0) con CHECK KgNeto > 0; Planta nvarchar(100); IdDatoCosecha int NULL FK → [Datos Cosecha]; Estado varchar(15) ('nueva','revisada','quitada','anulada_portal'); DatosPortal nvarchar(max); IdCorrida int NULL; FechaAlta/FechaRevision datetime2
- [x] T007 [P] Sumar el dataclass `EntregaPortal` (acopiador, ctg, nro_carta_porte, fecha, grano, kg_bruto, kg_descarga, kg_neto, planta, crudo) y el método opcional `leer_entregas(sesion, desde)` al Protocol en backend/src/features/boveda/conectores/__init__.py
- [x] T008 [P] Crear la feature backend/src/features/entregas_granos/ (`__init__.py`, schemas.py según contracts/api.md) y registrar el router en backend/src/main.py

## Fase 3: Historia 1 — Traer las entregas a Datos Cosecha (P1) 🎯 MVP

**Prueba independiente**: con los fixtures, cada entrega 2026/27 queda una sola vez en Datos Cosecha, con los kilos del portal.

- [x] T009 [P] [US1] Pruebas de los lectores de los 4 conectores contra sus fixtures en backend/tests/entregas_granos/test_conectores.py
- [x] T010 [P] [US1] Pruebas de alta y dedup en backend/tests/entregas_granos/test_repository.py: CTG repetida, coincidencia manual (fecha + comprador normalizado + Cantidad a Liquidar al kilo), fecha anterior a 2026/27, CTG anulada en el portal
- [x] T011 [P] [US1] Pruebas de imputación en backend/tests/entregas_granos/test_imputacion.py: trigo de diciembre va a la campaña de ese invierno, soja de abril va a la del año anterior, grano sin cultivo sembrado queda sin imputar
- [x] T012 [P] [US1] `leer_entregas` en backend/src/features/boveda/conectores/cargill.py, según relevamientos/cargill.md
- [x] T013 [P] [US1] `leer_entregas` en backend/src/features/boveda/conectores/guazzaroni.py
- [x] T014 [P] [US1] `leer_entregas` en backend/src/features/boveda/conectores/baya_casal.py
- [x] T015 [P] [US1] `leer_entregas` en backend/src/features/boveda/conectores/lartirigoyen.py
- [x] T016 [US1] backend/src/features/entregas_granos/imputacion.py: grano → IdCultivo/IdDestino con `Map_CultivoResultado`; IdCampaña según la fecha y el calendario de backend/src/features/imputacion/calendario_agricola.py
- [x] T017 [US1] backend/src/features/entregas_granos/repository.py: alta en una transacción (renglón de [Datos Cosecha] con Fecha, Bruto, Descarga, [Cantidad a Liquidar]=KgNeto, Destino=Planta, Comprador normalizado, IdDestino, IdCampaña, y rastro en EntregasPortal con Estado 'nueva'); dedup por (Acopiador, CTG) y vinculación a renglón manual coincidente; solo Fecha ≥ inicio 2026/27; si la CTG fue anulada en el portal, borrar el renglón y pasar a 'anulada_portal'
- [x] T018 [US1] `POST /api/entregas-granos/lecturas` en backend/src/features/entregas_granos/router.py: lee los acopiadores pedidos y, si un portal falla, no graba nada parcial de ese portal
- [x] T019 [US1] Sumar la lectura de entregas a la rutina de documentos nuevos (043) en backend/src/features/documentos_nuevos/

## Fase 4: Historia 2 — Revisar las entregas nuevas (P1)

**Prueba independiente**: después de una lectura, la lista muestra exactamente las entregas nuevas, y cada corrección se ve en Resultado de cultivo.

- [x] T020 [P] [US2] Pruebas de revisar, corregir y quitar en backend/tests/entregas_granos/test_revision.py
- [x] T021 [US2] `GET /revision`, `PATCH /entregas/{id}`, `POST /entregas/{id}/confirmar` y `POST /entregas/{id}/quitar` en router.py y repository.py. Quitar borra el renglón de cosecha y deja Estado 'quitada'. Rol SoloLectura: solo los GET
- [x] T022 [US2] Pantalla «Entregas de granos» en frontend/src/app/produccion/entregas-granos/page.tsx, en el menú Producción: botón «Leer portales», lista con campaña y cultivo editables y marca de sin imputar. Números con los helpers de formato; nada interno en pantalla

## Fase 5: Historia 3 — Grano en acopio (P2)

**Prueba independiente**: saldo = entregas − kilos de LPG del mismo acopiador, grano y campaña.

- [x] T023 [P] [US3] Pruebas en backend/tests/entregas_granos/test_acopio.py, incluido el caso de LPG mayor que lo entregado
- [x] T024 [US3] backend/src/features/entregas_granos/acopio.py: cruce con las ventas de granos (cantidadVendida de backend/src/features/ventas_granos/repository.py), y `GET /acopio` + `GET /acopio/detalle`
- [x] T025 [US3] Pantalla frontend/src/app/produccion/entregas-granos (vista Grano en acopio): tabla por acopiador y grano, con detalle por carta de porte y por LPG, y el exceso marcado

## Fase 6: Cierre

- [x] T026 Revisión del especialista agrícola (.github/agents) sobre imputación y saldos
- [x] T027 Correr quickstart.md completo, con reinicio por LaHerencia.ps1 -Reiniciar -NoBrowser y comparación de kilos con cada portal (SC-002)
- [x] T028 (lectura real 22/12: 4 entregas de trigo confirmadas; Sergio pidió que las entregas sin dudas se confirmen solas) Primera lectura real de 2026/27 y revisión con Sergio; sin dejar datos de prueba en WC

## Dependencias

- Fase 1 → Fase 2 → US1 → US2. US3 depende de US1 (necesita entregas) y es independiente de US2.
- Dentro de US1: T012–T015 dependen de su relevamiento (T001–T004); T017 depende de T006 y T016.

## Paralelo

- T002–T004 entre sí; T007 y T008; T009–T015 (archivos distintos); T020 y T023.

## Estrategia

MVP = Fases 1–3 (las entregas llegan a Datos Cosecha y a Resultado de cultivo). Después la revisión (US2) y por último el grano en acopio (US3).
