# Tasks: Módulo Ganadero (052): etapa 1

**Input:** [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/api-ganaderia.md](contracts/api-ganaderia.md), [quickstart.md](quickstart.md)
**Tests:** las pide la Constitución (V): una verificación puntual por regla, con datos simulados. Ninguna prueba escribe en WC.
**Reglas para todas las tareas:**
- **Base y datos:** respaldo verificado antes de cualquier DDL o escritura masiva. Los scripts simulan y solo escriben con `--aplicar`. El saldo de las cuentas es el mismo antes y después.
- **Pantalla:** nada interno en pantalla. Números con los helpers de `lib/format.ts`.
- **Después de cada cambio:** reiniciar con `launcher/LaHerencia.ps1 -Reiniciar -NoBrowser`.

Etiquetas de historia:
- **[US1]** resultado
- **[US2]** stock
- **[US5]** controles base
- **[USD]** dólar único (FR-016), que es transversal y va primero

## Phase 1: Setup
- [x] T001 Crear el paquete `backend/src/features/ganaderia/__init__.py` y registrar el router `/api/ganaderia` en `backend/src/main.py`, siguiendo el patrón de `resultado_cultivo`.
- [x] T002 [P] Crear la carpeta `backend/tests/ganaderia/` con un `conftest.py` de datos simulados, igual al de `backend/tests/documentos_nuevos/conftest.py`. Revisado 27/11/2026: la carpeta existe con 11 archivos de prueba (50 pasan); no hay `conftest.py` porque cada prueba simula sus datos con `monkeypatch` y no hizo falta compartirlos.
- [x] T003 [P] Crear las rutas vacías `frontend/src/app/ganaderia/{resultado,stock,controles,configuracion}/page.tsx` y el menú "Ganadería" de primer nivel en `frontend/src/components/layout/NavHeader.tsx`, con enlaces a `/ventas/hacienda`, `/ventas/pastaje` y al flujo de caja filtrado. Las pantallas sin implementar muestran "Próximamente".

## Phase 2: Foundational. Dólar único (FR-016), va primero
- [x] T004 [USD] Auditar todos los lugares que pasan a US$: buscar `Comp_Divisa`, `TC_CompDivisa`, `Prom_billete`, `Vend_Divisa`, `[Tipo de Cambio]` y `vw_CnsComprasDolarBNA` en `backend/src` y en las vistas SQL de WC. Clasificar cada uno en costo/resultado (se unifica), cuenta corriente (TC del comprobante, se deja) o proyección del flujo (vendedor, se deja y se documenta). Guardar el resultado en `specs/052-modulo-ganadero/auditoria-dolar-20261125.md`.
- [x] T005 [USD] Crear `backend/src/features/cotizaciones/dolar_gestion.py` con la regla única y un fragmento SQL reutilizable:
  - comprobante en US$ → su `[Tipo de Cambio]`;
  - comprobante en pesos → `[Dolar BNA].Comp_Divisa` de la fecha (último ≤ fecha);
  - "Ajusta TC" → 0.

  Exponer `usd(importe_pesos, fecha, moneda, tc, ajusta)` y `SQL_USD`.
- [x] T006 [USD] Reemplazar `_USD_SQL` en `backend/src/features/resultado_cultivo/costos.py` y las fórmulas equivalentes que la auditoría T004 haya marcado como "costo/resultado" por `dolar_gestion`, sin cambiar el resultado de los casos que ya usan esta regla.
- [x] T007 [P] [USD] Prueba `backend/tests/ganaderia/test_dolar_gestion.py`: comprobante en US$, en pesos con fecha sin cotización (toma la anterior), y "Ajusta TC" = 0.
- [x] T008 [USD] Verificación antes y después en el Resultado de cultivos, campañas 2023/24 a 2025/26: listar en `auditoria-dolar-20261125.md` las diferencias en US$ por cultivo que deje la unificación. Si hay diferencias, mostrárselas a Sergio antes de hacer commit.

## Phase 2b: Foundational. Esquema y forrajes
- [x] T009 Crear el script `backend/scripts/ganaderia_tablas_20261125.py` (simula, y con `--aplicar` hace respaldo y DDL). Debe crear:
  - las tablas `GanCategoria`, `GanCategoriaAlias`, `GanMovimiento`, `GanRecuento`, `GanRecuentoDetalle`, `GanRubroMapa`, `GanForrajeRegla`, `GanCalendarioCultivo`, `GanSuperficieAjuste`, `GanReserva`, `GanReservaConsumo`, `GanReparto` y `GanControlAceptado`, según [data-model.md](data-model.md);
  - en `GanMovimiento.Tipo`, el CHECK con "Nacimiento, Compra, Venta, Muerte, Consumo, CambioCategoria, PastajeEntrada, PastajeSalida, Traslado, AjusteRecuento";
  - `GanMovimiento.IdDetalleVenta` UNIQUE cuando no es NULL;
  - en `GanRecuento.Origen`, el CHECK con "Recuento, Acta, Cierre, Planilla";
  - en `GanForrajeRegla.Tratamiento`, el CHECK con "Consumo, Amortiza".
- [x] T010 En el mismo script, agregar `Map_CultivoResultado.EsGanaderia bit NOT NULL DEFAULT 0` y ponerlo en 1 para Sorgo, Maíz diferido, Avena, Pastura, Rye grass y Verdeos. Cargar los datos iniciales:
  - `GanCategoria` con los coeficientes EV de data-model;
  - los alias de la planilla y de las actas, incluida "Terneras Miguel";
  - `GanForrajeRegla`, con el desfase campaña → ejercicio: Avena del año N → ejercicio abr-N/mar-N+1; Maíz diferido N-1/N → abr-N/mar-N+1; Pastura Amortiza 4;
  - `GanCalendarioCultivo` (R3);
  - `GanReparto`, Personal permanente 70/20/10;
  - `GanRubroMapa` con los rubros de la planilla, con administración, honorarios y movilidad como Estructura.
- [x] T011 Excluir los cultivos con `EsGanaderia=1` en `backend/src/features/resultado_cultivo/resultado.py` (`_cultivos_con_datos`, alrededor de la línea 207) y en la constante VERDEOS de `formularios_access.py`. El silo deja de restarse "al vacío": `_costo_silo` sigue calculando, y su importe se expone para Ganadería.
- [x] T012 [P] Prueba `backend/tests/ganaderia/test_forrajes_traspaso.py` (SC-005): en un escenario simulado, el costo agrícola antes menos el costo agrícola después es igual al costo forrajero más el silo en Ganadería, al centavo.
- [x] T013 Crear la vista `vw_Gan_Costos` en el script T009. Fuentes:
  - las fracciones `VIGENTE_050` de ganadería o de cultivo `EsGanaderia`;
  - el tamiz con destino Ganadería;
  - el centro 2 fuera del alcance de 050.

  Netas de IVA y de `factor_particular`, con US$ calculado con `dolar_gestion`. Se agrega el personal permanente por `GanReparto`.
- [x] T014 Ejecutar T009–T013 con `--aplicar` después del respaldo, y registrar el respaldo y los conteos en `specs/052-modulo-ganadero/registro-aplicacion.md`.

## Phase 3: User Story 1. Resultado ganadero por ejercicio (P1) 🎯 MVP
**Objetivo:** el cuadro con la estructura de la planilla y el estándar del sector (FR-002/003/004/005/012/013/020/021/022).
**Prueba independiente:** quickstart §3 (2018/19 y 2022/23 contra la planilla, en pesos y con la diferencia de TC aparte) y §4 (ha efectivas 26/27).
- [x] T015 [US1] `backend/src/features/ganaderia/superficie.py`: ha efectivas por lote y mes.
  - Fuentes: `PlanAgricola` y las órdenes; siembra y cosecha reales (`Datos Cosecha`), o el calendario si faltan.
  - Pastura viva hasta su baja; rastrojo = ganadero sin costo; lote picado = ganadero desde el picado.
  - Ajuste por `GanSuperficieAjuste`.
- [x] T016 [P] [US1] Prueba `test_superficie.py`: lote de soja 1.ª (nov–abr fuera), pastura con baja anticipada y lote sin plan (12 meses).
- [x] T017 [US1] `backend/src/features/ganaderia/categorias.py`: regla R4 de unidad de medida → cabezas y kg, con `KgEstimado`, y pares de anulación/refactura neteados.
- [x] T018 [P] [US1] Prueba `test_categorias.py`: Kilos (0003-00010318 → 2 cabezas y 880 kg), Unidades, Pesos (sin hacienda) y el par 00002-00005483/5484.
- [x] T019 [US1] `backend/src/features/ganaderia/forrajes.py`: **completada 27/11/2026**: (a) pastura por lote (`PlanAgricola` + `Lotes.Superficie`), cuota desde el primer pastoreo = año de la campaña + `DesfaseEjercicios` de la regla (no hay fechas reales de pastoreo), baja anticipada con las cuotas pendientes en el año del primer cultivo agrícola del lote; sin lotes en el plan, por campaña como antes. (b) Venta de un cultivo ganadero = ingreso de Ganadería ("Venta de forraje o grano", grupo Ventas, período de su costo); el destino propio ya entraba como reserva o forraje. Control nuevo "cosecha de un cultivo ganadero sin destino registrado" (Forrajes). Verificado en WC (solo lectura): el total de pastura no cambia ($ 27.615.397,09 antes y después); sin bajas anticipadas en los datos reales; aparecen 3 ventas que el Resultado de cultivos había dejado de mostrar y ningún grupo tomaba: maíz diferido 2020/21 $ 684.405,85, sorgo 2013/14 $ 6.088,00 y avena 2011 $ 13.156,30; 0 cosechas sin destino. Antes: se implementó en `costos.py::forrajes` y `reservas.py`, no en un `forrajes.py`. Hecho: desfase por `GanForrajeRegla`, pastura amortizada en 4 años desde su campaña, reservas con consumo y saldo al 31/03. **Falta:** (a) la amortización por lote desde el primer pastoreo y la baja anticipada cuando aparece un cultivo agrícola en el lote (hoy es por campaña, sin lote); (b) la cosecha de un cultivo ganadero según su destino en `Datos Cosecha` (destino propio → reserva o forraje; venta → ingreso ganadero). Lo pedido:
  - costo forrajero por ejercicio de consumo con el desfase de `GanForrajeRegla`;
  - amortización de la pastura desde el primer pastoreo, por lote, en 4 años, con baja anticipada si aparece un cultivo agrícola;
  - cosecha de un cultivo ganadero: el costo sigue en Ganadería; según el destino en `Datos Cosecha`, el destino propio pasa a reserva o forraje, y la venta es ingreso de Ganadería;
  - reservas (`GanReserva`), cuyo consumo pasa a costo promedio y cuyo saldo al 31/03 es inventario.
- [x] T020 [P] [US1] Prueba `test_forrajes.py`: **completada 27/11/2026** (11 casos: los cuatro pedidos más reparto por superficie, vida útil cumplida, desfase de primer pastoreo, sin lotes e ingreso por período). Antes: `test_reservas.py` cubre el silo con consumo parcial y sin consumo; `test_forrajes_traspaso.py`, el invariante del costo total. Faltan los cuatro casos de forrajes (avena de marzo, pastura rota en el año 2, sorgo para silo y avena vendida como semilla), que dependen de lo que falta en T019. Lo pedido: avena de marzo en el ejercicio siguiente, pastura rota en el año 2, sorgo cosechado para silo (sigue en Ganadería) y avena cosechada y vendida como semilla (ingreso ganadero), silo con consumo parcial (el saldo queda como inventario) y silo sin consumo (queda en stock y genera aviso).
- [x] T021 [US1] `backend/src/features/ganaderia/resultado.py`: el cuadro por ejercicio (abr–mar) y por campaña (jul–jun, "margen de caja, sin variación de inventario"). Contenido:
  - ventas por categoría A/B/total, comercialización y pastaje (`PastajeLiquidaciones`);
  - directos por `GanRubroMapa` y alimentación (forrajes + silo + reservas consumidas);
  - **ingreso neto** con diferencia de inventario estimada: cabezas del stock × `PesoTipicoKg` × precio de cierre cargado a mano (por ahora "estimada");
  - margen bruto, estructura sin repartir y resultado operativo consolidado;
  - indicadores: kg producidos (vendidos + consumo + final − inicial − comprados; sin terceros), costo directo por kg y por ha, ha efectivas, MB/ha, EV y EV/ha (con terceros);
  - columna "como planilla" para SC-001.
- [x] T022 [US1] `GET /api/ganaderia/resultado`, `/resultado/detalle` y `/superficie` en `backend/src/features/ganaderia/router.py`, con `schemas.py`, según [contracts/api-ganaderia.md](contracts/api-ganaderia.md).
- [x] T023 [P] [US1] Prueba de contrato `test_api_resultado.py`: **completada 27/11/2026** (5 casos: forma, null sin dato, aviso sin stock, rango y moneda inválidos, detalle). El contrato del detalle se corrigió a `{items: [...]}`, que es lo que devuelve el código. Antes: no hay ninguna prueba de los endpoints `/api/ganaderia/*`. Lo pedido: forma de la respuesta, `null` cuando no hay dato, período sin stock con su aviso.
- [x] T024 [US1] Pantalla `frontend/src/app/ganaderia/resultado/page.tsx` y `frontend/src/components/ganaderia/CuadroResultado.tsx`:
  - fila 1 con PageHeader y Segmentos; fila 2 con ejercicio/campaña, $/us$, rango y campo;
  - rubros plegables × períodos, con primera columna y encabezado fijos y `CeldaNumerica`;
  - "—" cuando no hay dato;
  - clic en una celda → `SideDrawer` con comprobantes y enlaces (patrón de `DetalleCostosPanel.tsx`);
  - exportar a Excel.
- [x] T025 [US1] Pantalla `frontend/src/app/ganaderia/configuracion/page.tsx`: categorías (EV, peso típico), mapa de rubros, reglas de forraje, calendario, reparto de personal, ajustes de superficie y precio de cierre estimado. Todo por nombre, sin ids. Hecho 26/11/2026: 9 secciones (categorías, nombres, rubros, forrajes, calendario, reparto, superficie, ajustes por lote, precio de cierre); categorías solo se editan; borrar solo en nombres, ajustes y reglas de valuación.
- [x] T026 [US1] Carga de reservas: `POST /api/ganaderia/reservas` y `/reservas/{id}/consumos`, más un bloque "Reservas forrajeras" en la pantalla de Stock. La confección se precarga desde `_costo_silo` del maíz picado. Hecho 26/11/2026: silos de maíz desde las facturas de confección; consumo registrado en % por fecha (Sergio: sin regla fija); sin registro = estimado al ejercicio siguiente, rotulado; último silo 20 % al 26/11/2026.
- [x] T027 [US1] Verificación SC-001a contra la planilla (2018/19 y 2022/23) y SC-001b (forrajes por valor contra las solapas fuente). Guardar el informe en `specs/052-modulo-ganadero/verificacion-planilla.md`, con cada diferencia y su comprobante. Hecho 26/11/2026: ventas al peso las 8 campañas; 107 diferencias de costos clasificadas (80 cargas posteriores, 9 reimputadas a cultivos por 050, 2 con otro número, 1 sin cargar, 16 importes distintos); forrajes listados sin ajustar.

## Phase 4: User Story 2. Stock de hacienda (P1)
**Objetivo:** existencia por categoría, dueño y campo, armada por eventos (FR-006/007/009).
**Prueba independiente:** quickstart §5 y §6.
- [x] T028 [US2] `backend/src/features/ganaderia/stock.py`: existencia a una fecha = último recuento ≤ fecha ± movimientos posteriores no anulados, por establecimiento y dueño. La diferencia entre recuentos va como "sin explicar". El 409 si un movimiento dejaría la existencia negativa sin `confirmar`; el 422 si un AjusteRecuento no trae motivo.
- [x] T029 [US2] Endpoints `GET /stock`, `GET` y `POST /movimientos`, `POST /movimientos/{id}/anular`, `GET` y `POST /recuentos` en `router.py`.
- [x] T030 [US2] Hook en `backend/src/features/ventas_hacienda/repository.py`: el alta, la edición y la baja de una venta crean, actualizan o anulan un movimiento "Venta" por renglón (regla R4, uno por `IdDetalleVenta`).
- [x] T031 [P] [US2] Prueba `test_stock.py`: recuento + venta + nacimiento, existencia negativa (409), ajuste sin motivo (422), terceros separados de la propia, y venta editada que actualiza su movimiento sin duplicarlo.
- [x] T032 [US2] Script `backend/scripts/ganaderia_stock_historico_20261125.py` (simula / `--aplicar` con respaldo). Importa:
  - la solapa "Stock Hacienda" de la planilla, 23 recuentos con origen Planilla;
  - los stocks al 31/03 de 2021 y 2023 de los mails al Estudio, con origen Cierre;
  - la planilla Req Vacunas Oct 26, con origen Acta, y las 70 "Terneras Miguel" como terceros de San Justo (contacto 5671);
  - los movimientos de Venta de todas las ventas históricas.

  Lista los alias sin resolver antes de aplicar. Abre los Excel en solo lectura.
- [x] T033 [US2] Ejecutar T032 `--aplicar` después de revisar la simulación. Verificar quickstart §5 (26/10/2023 = 248 vacas, 20 toros, 7 toritos, 133 terneros, 96 terneras) y registrar el resultado en `registro-aplicacion.md`.
- [x] T034 [US2] Pantalla `frontend/src/app/ganaderia/stock/page.tsx` con:
  - la existencia a una fecha (categoría × cabezas, kg, dueño Propia/De terceros con su nombre, campo);
  - los movimientos en `DataTable`;
  - "Registrar movimiento" en `SideDrawer`;
  - el recuento rápido apto para celular (`/ganaderia/stock/recuento`, con `NumberInput` y `inputMode="decimal"` y motivo obligatorio cuando hay diferencia).

## Phase 5: User Story 5. Controles base (P2, entra en la etapa 1)
**Objetivo:** FR-011 en los grupos Ventas, Consignatarios, Stock, Pastaje, Imputación y Forrajes.
- [x] T035 Extraer `frontend/src/components/ui/MarcaRevisado.tsx` de `components/stock/ControlCierre.tsx`, con `SideDrawer` y motivo (sin `window.prompt`), y que ControlCierre lo use.
- [x] T036 [US5] `backend/src/features/ganaderia/controles.py`, con estos controles:
  - **Ventas:**
    - venta sin cabezas o sin kg;
    - kg por cabeza fuera de rango;
    - renglones idénticos en un mismo documento (solo aviso: "verificar con el PDF de la liquidación");
    - negativo sin su par.
  - **Consignatario:**
    - saldo ≠ 0 a 30 días de la venta;
    - Complemento sin cobro.
  - **Stock:**
    - existencia negativa;
    - teórica vs recuento.
  - **Pastaje:** facturado vs cabezas × días, meses sin liquidar.
  - **Imputación:**
    - Σ fracciones = renglón;
    - **Σ centros = total de compras** (SC-008);
    - centro y destino contradictorios;
    - compra de Ganadería sin imputar.
  - **Forrajes:**
    - reserva sin consumo registrado;
    - cosecha de un cultivo ganadero sin destino registrado;
    - pastura sin primer pastoreo.

  Las aceptaciones se guardan en `GanControlAceptado`.
  Hecho 26/11/2026. Sin dato en el sistema (no implementados): cosecha de cultivo ganadero sin destino y pastura sin primer pastoreo. "Complemento sin cobro" va dentro del saldo del consignatario. "Compra de Ganadería sin imputar" desde 01/04/2025. Corrida: al abrir la pantalla si pasaron 6 h, al guardar ventas/movimientos/recuentos/consumos de reservas, o con el botón.
- [x] T037 [US5] Endpoints `GET /controles`, `POST /controles/correr`, `POST /controles/aceptar` y `POST /controles/aceptados/{id}/quitar`. Corrida automática al guardar ventas, movimientos y reservas, y corrida diaria en la rutina existente.
- [x] T038 [P] [US5] Prueba `test_controles.py`: cada control con un caso positivo y uno negativo, y que la aceptación oculte el caso.
- [x] T039 [US5] Pantalla `frontend/src/app/ganaderia/controles/page.tsx`: grupos con contador, "Correr controles ahora", hora del último control y lista de aceptados con "Quitar la marca".

## Phase 6: Polish
- [x] T040 [P] `GET /api/flujo-caja/por-rubro` con `centroCosto` opcional en `backend/src/features/flujo_caja/router.py` y en la exportación, y el enlace desde el menú Ganadería. Rotular "reparto aproximado". Hecho 26/11/2026: `centroCosto` en por-rubro y exportación; ingresos por rubro de venta (hacienda/pastaje → Ganadería); sin saldos de cuentas; menú Ganadería → "Flujo de caja (reparto aproximado)".
- [x] T041 [P] `NuevosParaRevisar` con un módulo "ganaderia" en Resultado, más el aviso de documentos nuevos del veterinario. Hecho 26/11/2026: vista "ganaderia" de documentos nuevos (liquidaciones + proveedores con ≥ 50 % de renglones en Ganadería desde 2020, incluye al veterinario); aviso en Resultado ganadero.
- [x] T042 Correr `pytest backend/tests/ganaderia backend/tests/resultado_cultivo` y `npm run build` en `frontend/`, recorrer quickstart §1–§8, reiniciar con el launcher y actualizar `tasks.md` y la memoria. Hecho 26/11/2026: 1.656 tests pasan; build OK; quickstart §1–§7 verificado por datos (§1: 4 cultivos forrajeros en el mapa, no 6; §3 difiere solo por TC; §8 sin recorrido logueado); sistema reiniciado.

## Fases posteriores (sin detallar)
- **Etapa 2:** detallada al final de este archivo (Phases 7–13, T043–T090, 27/11/2026). Reparto de estructura: no se hace (Sergio, 27/11/2026).
- **Etapa 3:**
  - Indicadores de cría.
  - Amortización de toros y mejoras.
  - Interés al capital y renta de la tierra (resultado económico).
  - Apertura cría/recría/invernada.
  - EV por peso.

## Dependencies
- T004–T008 (dólar único) → todo lo demás.
- T009–T014 (esquema) → US1, US2 y US5.
- US1 usa el stock de US2 para la diferencia de inventario y los kg producidos. Se pueden hacer en paralelo, pero T021 se cierra después de T033.
- US5 va después de US1 y US2.

## Parallel examples
- Pruebas T007, T012, T016, T018, T020, T023, T031 y T038 (archivos distintos).
- T003 (frontend) en paralelo con T004–T006 (backend).

## Implementation strategy
1. Dólar único y verificación con Sergio (T004–T008).
2. Esquema y forrajes fuera del Resultado de cultivos (T009–T014).
3. US1 (MVP visible: el cuadro de resultado).
4. US2 (stock e histórico).
5. US5 (controles).
6. Polish.

Hay un commit y un push por cada bloque verificado.


---

# Etapa 2: tareas (27/11/2026)

**Input**: plan.md, research R10 a R18, data-model.md, contracts/api-ganaderia.md y quickstart.md, todos en su sección "Etapa 2". Las aclaraciones de spec.md son las de la sesión 2026-11-27.

**Reglas que valen para todas las tareas** (FR-024 a FR-027):
- **Escrituras:** toda escritura que decide va en `_applock_transaction` con un recurso fijo, de lista permitida, tomado antes de leer. Los trabajos en segundo plano arrancan después del `COMMIT`.
- **Fechas:** se guardan como día; los rangos son `>=` inicio y `<` la medianoche siguiente, y 31/12/9999 es "sin límite".
- **Importaciones:** con huella SHA-256 y fundamento por fila. La vista previa no escribe.
- **Pruebas:** nunca contra WC. En LocalDB privada, verificada vacía.
- **Cierre de cada parte:** un commit local, sin push, con `validation.md` actualizado, y queda abierta la tarea de verificación de Codex.

## Phase 7: Setup E2
- [x] T043 Crear `specs/052-modulo-ganadero/validation.md` (si no existe) con una sección "Etapa 2" y la plantilla de evidencia: commit, comandos, resultados, limitaciones y cobertura por requisito con denominador explícito (FR-027).
- [x] T044 Crear `backend/tests/localdb/test_ganaderia_e2_localdb.py`. Lleva la fixture de LocalDB privada (se salta sin `LA_HERENCIA_LOCALDB_052`; verifica que la base esté vacía antes de cargar el esquema; usa archivos `.mdf` propios en `%TEMP%`; reemplaza `connection.CONNECTION_STRING` por `(localdb)\<instancia>`) y el esquema sintético mínimo de las tablas que se usan. Mismo patrón que `backend/tests/localdb/test_carga_resumenes_013_localdb.py`.

## Phase 8: Foundational E2 (bloquea US3, US4 y FR-023)
- [x] T045 Script `backend/scripts/ganaderia_tablas_e2_20261127.py`:
  - crea el DDL de las tablas de data-model "Etapa 2": `GanPrecioCierreFuente`, `GanPrecioCierre`, `GanValuacionCierre`/`Detalle`, `GanProductoSanitario`, `GanFrasco`, `GanPlanSanitario`, `GanCampaniaOficial`, `GanAplicacionSanitaria`/`Detalle`, `GanTrabajoVeterinario`, `GanObservado`, `GanActaVacunacion`/`Detalle` y `GanImportacion`;
  - restricciones únicas: (`Fuente`, `Huella`) en `GanPrecioCierreFuente`; un `GanPrecioCierre` vigente por (`Ejercicio`, `IdCategoria`, `RangoPeso`); un `GanValuacionCierre` vigente por `Ejercicio`; (`Tipo`, `Huella`) en `GanImportacion`;
  - `Estado` limitado a Borrador / Confirmada / AReconfirmar y `Origen` a Calculada / InformadoEstudio;
  - es idempotente y simula por defecto; `--aplicar` exige un backup verificado antes (el DDL no se simula ejecutándolo);
  - probarlo dos veces en LocalDB.
- [x] T046 En `backend/src/db/connection.py`, agregar `ganaderia_transaction(operacion, ejercicio=None)` sobre `_applock_transaction`:
  - recursos fijos `LaHerencia:ganaderia:valuacion:<ejercicio int>` y `LaHerencia:ganaderia:sanidad`; rechazar cualquier otra operación;
  - pruebas en `backend/tests/test_db_connection.py`: recurso permitido, recurso rechazado y reutilización de la conexión por `fetch_all`/`execute_write_transaction`.
- [x] T047 Normalizadores de fecha por fuente (Cañuelas `dd/mm/aaaa`, ESyC y planilla de acta) en `backend/src/features/ganaderia/fechas.py`. Reusar `tesoreria.excel_import.normalizar_fecha` si alcanza. Fecha inválida → `None` → fila incompleta (FR-025). Tests en `backend/tests/ganaderia/test_fechas.py`.
- [x] T048 Helper común de importación en `backend/src/features/ganaderia/importaciones.py`:
  - huella SHA-256 de los bytes;
  - búsqueda en `GanImportacion` por (`Tipo`, `Huella`) dentro de la transacción;
  - estado y fundamento por fila;
  - emparejamiento uno a uno;
  - reintento → la respuesta original con `reprocesado: true` (FR-026).

  Tests en `backend/tests/ganaderia/test_importaciones.py`.
- [x] T049 Roles `Campo` y `Veterinario`:
  - filas en `AuthRoles` con un script idempotente en `backend/scripts/auth_roles_campo_20261127.py`;
  - permisos por prefijo de ruta, con una lista fija, en el middleware de autenticación (`backend/src/main.py` o `backend/src/auth/`): `Campo` escribe solo `/api/ganaderia/sanidad/*`, `/api/ganaderia/recuentos` y `/api/stock/existencias/recuento/carga/*`; `Veterinario` solo `/api/ganaderia/sanidad/*`.

  Regresión: Lectura y Administrador no cambian. Tests en `backend/tests/test_auth_roles_campo.py`.

**Checkpoint:** commit local "052 E2 base". La verificación de Codex es T090.

## Phase 9: US3 · Valuación confirmada al cierre (P2)
**Goal:** Sergio lee los precios, revisa, confirma la valuación del 31/03 y el resultado la usa en lugar de la estimada.
**Independent Test:** quickstart E2 §1 a §3. Con los datos del 31/03/2023 se reproduce el mail al Estudio; producción + tenencia = diferencia de inventario; dos confirmaciones simultáneas dejan una sola.

- [x] T050 [US3] (Hecho 27/11/2026: `entresurcosycorralesya.com`, `ajax-modulo-ternera.php`/`ternero.php` con fechas ISO; promedio por bulto del rango que contiene el kg/cab; reproduce el PDF de 03/2023. Ver R11.) Relevamiento acotado de la página pública de ESyC (solo lectura, autorizado el 27/11/2026): formato (HTML o PDF), URL y si es estable. Guardar un fixture en `backend/tests/ganaderia/fixtures/esyc_*`. Si no es legible de forma estable, registrarlo en `research.md` R11, avisarle a Sergio y seguir con la carga manual sola.
- [x] T051 [P] [US3] (Hecho 27/11/2026: `haciinfo000002` Clasificación Ruca, mediana del mes; ver R10.) Identificar la página de precios por categoría de Cañuelas (`haciinfo0000xx`) y guardar un fixture HTML en `backend/tests/ganaderia/fixtures/canuelas_*`. Actualizar R10 con el código real.
- [x] T052 (Hecho 27/11/2026: `precios_cierre.py`; reproduce el mail del 10/08/2023.) [US3] `backend/src/features/ganaderia/precios_cierre.py`:
  - lectores de Cañuelas (patrón de `pastaje/inmag.py`) y de ESyC, para el día de cierre o el último día hábil anterior;
  - guardan `GanPrecioCierreFuente` (URL, `FechaDato`, `FechaLectura`, `Huella`, `Contenido`) y `GanPrecioCierre`;
  - toro usado = 500 kg de novillo;
  - una falla de lectura se devuelve en `noLeidos`, con un mensaje de negocio.
- [x] T053 (Hecho: 7 pruebas con fixtures, sin red.) [P] [US3] Tests de lectores con los fixtures, sin red, en `backend/tests/ganaderia/test_precios_cierre.py`: lectura, relectura sin duplicar el respaldo y formato cambiado → `noLeidos`.
- [x] T054 (Hecho 27/11/2026: probado con SQL real en LocalDB, T062.) [US3] Carga o corrección manual del precio en `precios_cierre.py`: exige `motivo` si corrige un precio leído y `respaldo` si no hay lectura; marca `CorregidoAMano`. Sin `IdFuente` no se puede confirmar.
- [x] T055 (Hecho: `armar_cierre`/`borrador_cierre`; % de gastos total del ejercicio, ver limitación en validation.md.) [US3] Extender `backend/src/features/ganaderia/valuacion.py` con `borrador_cierre(ejercicio)`:
  - cabezas propias al 31/03, kg/cab con `KgEstimado` y precio con su fuente;
  - % de gastos de las ventas reales (por categoría con ≥ 5 ventas; si no, total);
  - valor neto en pesos y en US$ (BNA del 31/03, FR-016);
  - producción y tenencia en US$ (R12);
  - `HuellaStock`.
- [x] T056 (Hecho 27/11/2026: además rechaza confirmar dos veces (409 "ya confirmada"); probado con SQL real, T062.) [US3] `confirmar_cierre(ejercicio, huella)` en `valuacion.py`, dentro de `ganaderia_transaction("valuacion", ejercicio)`: relee el stock, compara la huella (si difiere, 409 con las diferencias), exige precio con fuente en cada categoría (si falta, 422) y guarda la cabecera y el detalle como `Confirmada`.
- [x] T057 (Hecho: grupo de control "Valuación" con `revisar_reconfirmar`.) [US3] Control "valuación a reconfirmar" en `backend/src/features/ganaderia/controles.py`: un movimiento con fecha ≤ cierre que cambia la huella pasa la valuación a `AReconfirmar`, sin borrarla.
- [x] T058 (Hecho: el resultado usa la confirmada en el total de los campos y expone `valuacion` por período.) [US3] `backend/src/features/ganaderia/resultado.py`: usar la valuación confirmada si existe y exponer `valuacion: "confirmada" | "estimada"` por ejercicio. Prueba: invariante producción + tenencia = diferencia de inventario.
- [x] T059 (Hecho: 7 pruebas de contrato; `{ejercicio}` = año de inicio.) [US3] Endpoints del contrato "Valuación al cierre" en `backend/src/features/ganaderia/router.py`: `GET cierre/{ejercicio}`, `POST precios/leer`, `PUT precios/{categoria}` y `POST confirmar`. Tests de contrato en `backend/tests/ganaderia/test_api_cierre.py`.
- [x] T060 (Hecho 27/11/2026: solo el cierre 31/03/2023 tiene precios informados (mail del 10/08/2023); el del 31/03/2021 informa solo cabezas y queda estimado. Simulación en WC (solo lectura): bruto $ 62.332.500, gastos 3,93 %, neto $ 59.884.063,89. Probado con SQL real en LocalDB; no pisa un cierre confirmado. Sin aplicar en WC: va en T088.) [US3] Script `backend/scripts/ganaderia_valuaciones_historicas_20261127.py`:
  - lee por COM de Outlook, solo lectura, los mails con valuación informada al Estudio (p. ej. el del 10/08/2023);
  - arma `GanValuacionCierre` con `Origen = InformadoEstudio` y su respaldo, con los precios informados (sin recalcularlos) **menos el % de gastos de venta del ejercicio**, como cualquier cierre (Sergio, 27/11/2026: períodos comparables);
  - simula por defecto y graba con `--aplicar`, previo backup;
  - lista los cierres que quedan "estimada".
- [x] T061 (Hecho 27/11/2026: pantalla `/ganaderia/cierre` y menú; `tsc` sin errores. Sin recorrido en el navegador: necesita las tablas E2 en WC (T088) o un backend contra LocalDB; queda para T063/T090.) [US3] Pantalla `frontend/src/app/ganaderia/cierre/page.tsx`:
  - precios por categoría con fuente, fecha y "corregido";
  - botón "Leer precios" con el aviso de no leídos y la carga manual;
  - borrador con valor neto, producción, tenencia y diferencia;
  - confirmar, y el estado "a reconfirmar".

  Nada interno en pantalla y formato numérico local. Agregar al menú Ganadería en `NavHeader.tsx`.
- [x] T062 (Hecho: 5 pruebas con SQL real y dos sesiones, control negativo y reversión; 5 de 5 corridas.) [US3] LocalDB (en T044), con dos sesiones reales y una barrera antes del bloqueo:
  - dos confirmaciones del mismo ejercicio → 1 confirmada y un 409;
  - control negativo sin bloqueo → 2;
  - huella vieja → 409;
  - fallo inducido al guardar el detalle → nada persistido.
- [x] T063 [US3] Quickstart E2 §1 a §3 verificado con pruebas offline, LocalDB privada, Chromium con API interceptada y `npm run build` en copia aislada. Evidencia en `validation.md`. T090 continúa para los demás incrementos de E2.

## Phase 10: US4 · Sanidad (P2)
**Goal:** el plan sanitario, los frascos y las aplicaciones descuentan stock en Ganadería. Los trabajos veterinarios, los observados y las actas quedan registrados con sus avisos.
**Independent Test:** quickstart E2 §4 a §6.

- [X] T064 [P] [US4] `backend/src/features/ganaderia/sanidad.py`: CRUD de `GanProductoSanitario`.
  - `Tipo` ∈ vacuna / antiparasitario / antibiótico / otro;
  - `CarenciaDias NULL` con `FuenteCarencia`;
  - `DosisPorCabeza` y `UnidadDosis`.

  Control "producto sin carencia cargada".
- [X] T065 [P] [US4] `GanFrasco` en `sanidad.py`: alta con `Serie`, `NroSenasa`, `Vencimiento`, `DosisIniciales` y `IdRemitoDetalle NULL`; dosis disponibles calculadas como iniciales − aplicadas (no se guardan).
- [x] T066 [US4] Plan `GanPlanSanitario` (por ejercicio, categoría, mes y producto, con `Obligatoria`) y `GanCampaniaOficial` (fechas cargadas del acta, no fijas) en `sanidad.py`. Importador del Plan Sanitario Valorizado 2026 con el helper de T048. Hecho 28/11/2026: `plan()`, `campanias()`, `guardar_plan()` (PUT, reemplaza plan + campañas en `ganaderia_transaction("sanidad")`), `leer_plan_valorizado()` (Excel desde bytes, sin resolver ni escribir) e `importar_plan()` (helper T048: huella, vista previa sin escritura, confirmación que inserta solo las nuevas, `reprocesado` en reproceso). Rutas mínimas del contrato: `GET|PUT /sanidad/plan/{ejercicio}` y `POST /sanidad/plan/{ejercicio}/importar`. Pruebas sintéticas aisladas en `backend/tests/ganaderia/test_plan_sanitario.py` (sin base ni red; workbooks en memoria). Sin datos reales ni plan real activado. **No ejecutado** en esta sesión (política del entorno deniega pytest); queda la verificación de Codex (T090). **Corrección TEC-019 (28/11/2026):** Codex confirmó que el archivo real tiene 3 solapas (`PlanAplicacionSanitario` + `DosisPorCategoria` + `ProductosSanitarios`, 76 filas) y el parser plano entregaba 0. Reescrito `leer_plan_valorizado()` para cruzar dosis por `(IdProducto del libro, Categoria)`, conservar la frecuencia `AplicacionesMes` (dosis mensual total en `DosisPorCabeza`), cargar solo `TipoConcepto` Producto/Insumo (Servicio/Arancel no, con fundamento por fila), no deducir obligatoriedad de `Referencia` (queda `False`), resolver contra el catálogo solo por coincidencia inequívoca de nombre y usar los IdProducto del libro solo para cruces internos; libro incompatible → `PlanValorizadoIncompatible` (422), nunca 0 filas. En `importar_plan()`: identidad (IdCategoria, Mes, IdProducto) ≠ validez (cargable + dosis), control de claves repetidas del archivo (duplicado vs conflicto de dosis) sin pisar el plan vigente, huella por ejercicio, y el reproceso devuelve la respuesta original con filas. Fixture sintético fiel y casos nuevos en el test. Limitación: los nombres de categorías/productos del archivo real se cotejan contra alias/catálogo antes de T088; regla de obligatoriedad pendiente de Sergio. **Falta aún:** T069 (requerimiento de dosis) y la pantalla de plan (parte de T074).
- [X] T067 [US4] `registrar_aplicacion` en `sanidad.py`, dentro de `ganaderia_transaction("sanidad")`:
  - valida el frasco y su vencimiento (vencido sin `motivoVencido` → 422);
  - controla las dosis del frasco y el stock (negativo sin `confirmar` → 409);
  - crea la baja de stock con `remitos/stock_repo` en la misma transacción (motivo "Aplicación sanitaria", rubro exacto "Sanidad animal", `IdCentro` 2); TEC-017: si falta el rubro exacto o es ambiguo, aviso de negocio (`ConfiguracionSanitariaInvalida`, 409) y ninguna escritura; sin coincidencia parcial ni alternativa "Pérdidas";
  - inserta la cabecera y el detalle por categoría y dueño;
  - con hacienda de terceros no hay baja; si se usó una dosis propia, se agrega una línea "recupero a facturar".

  Invariante: Σ de las dosis propias = cantidad de la baja.
- [x] T068 [US4] `anular_aplicacion` en `sanidad.py`: anula la aplicación y su baja en la misma transacción, con motivo. Hecho 28/11/2026: bajo `ganaderia_transaction("sanidad")`, marca `Anulado = 1` con el motivo (no borra: conserva historial y detalle); reutiliza `stock_repo.anular_baja` en la misma transacción cuando hay `IdBaja`, con lo que el stock descontado y el saldo de dosis del frasco vuelven solos (ambos se recalculan ignorando lo anulado). Terceros sin dosis propia no tienen baja: solo se marca la aplicación. Motivo obligatorio (ValueError), aplicación inexistente (LookupError → 404), reintento sobre una ya anulada (ValueError → 422). Endpoint `POST /api/ganaderia/sanidad/aplicaciones/{id}/anular` (admin) en `router.py`. Casos LocalDB en T075 (4 pruebas: revierte ambos, terceros sin baja, reintento/motivo/doble anulación, fallo inducido al marcar la aplicación revierte la baja con el bloqueo liberado). Corrección TEC-018 28/11/2026: la baja de motivo reservado «Aplicación sanitaria» solo se anula por la vía interna (`stock_repo.anular_baja(..., sanitario=True)`); el flujo ordinario de Stock la rechaza (400, avisa de anular desde Sanidad) y conserva las bajas y motivos ordinarios. Si la baja ya estaba anulada de antes, no se repara el dato ni se vuelve a tocar el stock: solo se marca la aplicación y se informa `bajaYaAnulada`. Motivo acotado a 255 (entra en ambos registros). Se quitó el parámetro `usuario` (no se guardaba). 3 regresiones sintéticas agregadas en T075.
- [x] T069 [US4] Requerimiento de dosis de la campaña (stock × plan − dosis vigentes en frascos no vencidos) y `GET sanidad/avisos`: frascos vencidos o por vencer, campaña oficial próxima o atrasada, productos sin carencia y recuperos a facturar. Hecho 28/11/2026 en `sanidad.py`: `requerimiento(ejercicio, campania=None)` agrupa por producto las dosis necesarias = Σ(cabezas propias de la categoría × dosis por cabeza del plan) y resta las dosis disponibles en frascos NO vencidos (`faltante` nunca negativo); reutiliza `stock.stock(dueno="propia")`, `plan()`, `frascos()` (dosis netas = iniciales − aplicadas) y `productos()`. La campaña es opcional: el nombre del período oficial filtra por los meses que cubre su acta (derivados de `GanCampaniaOficial`, sin fechas fijas; `_meses_entre` maneja el cruce de año). `avisos(ejercicio=None)` arma frascos vencidos / por vencer, campaña oficial próxima / atrasada, productos sin carencia y recuperos a facturar (dosis propia aplicada a terceros, no anulada). Helpers puros `_requerimiento`/`_avisos` sin base ni red. Rutas mínimas `GET /sanidad/requerimiento?ejercicio=&campania=` y `GET /sanidad/avisos?ejercicio=` en `router.py` (sin `ejercicio` = el del día). **Supuesto explícito (no acordado con Sergio):** los umbrales «por vencer» (30 días) y «campaña próxima» (30 días) son constantes documentadas y configurables por parámetro (`DIAS_POR_VENCER`, `DIAS_CAMPANIA`); el contrato no fija días. Verificaciones: unidades (unidad de dosis del producto en cada renglón), frascos no vencidos para el descuento, recuperos solo de aplicaciones no anuladas (`Anulado = 0`), frascos sin dosis disponibles no avisan. Pruebas sintéticas en `backend/tests/ganaderia/test_plan_sanitario.py` (requerimiento, meses de campaña, avisos). **No ejecutado** (política del entorno deniega pytest); queda la verificación de Codex (T090). **Falta aún:** la pantalla (T074). **Corrección TEC-020 (29/11/2026, verificada por Codex en LocalDB privada):** el cómputo por frasco contaba dosis que vencen antes del inicio de la campaña (usaba «vencido hoy») y mezclaba saldos negativos de frascos sobreaplicados. Ahora: (1) un frasco solo suma si su vencimiento ≥ max(corte, inicio de la campaña) —el corte es la fecha a la que se cuenta el stock, hoy por defecto—; (2) suma solo su saldo **positivo** (el frasco deficitario conserva trazabilidad pero no descuenta del inventario de los demás). La campaña ahora se **autoselecciona** cuando no se indica: la vigente al corte o la próxima a empezar (`_campania_vigente_o_proxima`); sin ninguna configurada con fechas se devuelve `{campania: null, aviso, renglones: []}`. Para una campaña cuyo período ya terminó se agrega un `aviso` que pide revisar el registro, sin afirmar que no se cerró; también se reescribió el texto del aviso `campania_atrasada` con el mismo criterio. El supuesto de 30 días (`DIAS_POR_VENCER`/`DIAS_CAMPANIA`) sigue documentado como explícito y configurable. Dosis por producto y recuperos válidos se conservan. Pruebas sintéticas nuevas del helper `_campania_vigente_o_proxima`.
- [X] T070 [US4] Aviso de carencia en ventas de hacienda. El alta y la edición piden `motivoCarencia` ante aplicaciones propias vigentes de la categoría vendida y lo guardan en la misma transacción. El formulario solicita un motivo explícito para el aviso actual. Los ajustes que no representan una salida no disparan el aviso. Verificación independiente en SQL aislado y Chromium el 29/11/2026. El DDL en `scripts/ganaderia_tablas_e2_20261127.py` queda para T088.
- [x] T071 [P] [US4] `backend/src/features/ganaderia/veterinaria.py`: **completada 30/11/2026.** `GanTrabajoVeterinario` (tipos IATF / Tacto / Ecografía / Sangrado / RevisiónToros) con resultado agregado e `IdCompra` elegida de la lista tildable de facturas de Basterrechea (contacto 220) no vinculadas; alta bajo `ganaderia_transaction("sanidad")` con factura única; `GanObservado` (caravana, CUIG como texto, motivo, resultado, destino). **TEC:** un resultado positivo o negativo no puede superar, por sí solo ni sumado, las cabezas trabajadas.
- [x] T072 [US4] Importación de actas (`GanActaVacunacion`/`Detalle`) con el helper T048: vista previa sin escritura, confirmación y reintento con `reprocesado`; control acta vs existencia teórica. **Corrección TEC-024 (30/11/2026):** el reintento devuelve ahora el payload idéntico **incluida la referencia `idActa`** (se persiste la respuesta con `idActa` en `GanImportacion.Respuesta`); el lector acepta el encabezado «Categoría» con o sin tilde (normaliza diacríticos); el original escaneado (casi siempre PDF/JPEG sin texto) se puede cargar por una vía manual que conserva los bytes originales con el acta y toma las cabezas de renglones tipeados y verificados por la persona (`importar_acta(..., renglones=, tipo_archivo=)`); no se registra un acta sin ninguna fila válida; las nuevas columnas `TipoArchivo`/`Contenido` van en el DDL E2 idempotente (T088) y el archivo se descarga con acceso admin.
- [x] T073 [US4] Endpoints del contrato "Sanidad" en `router.py` (trabajos, observados, facturas-veterinario, actas Excel y manual, `GET /sanidad/actas`, `GET /sanidad/actas/{id}/archivo`), con tests de contrato en `backend/tests/ganaderia/test_api_sanidad.py`. Hecho 30/11/2026.
- [x] T074 [US4] Pantalla `frontend/src/app/ganaderia/sanidad/page.tsx` con solapas: avisos, plan y requerimiento, aplicaciones, frascos, productos, trabajos (lista tildable de facturas), observados y actas (Excel + PDF/JPEG manual con vista previa y descarga del original). Enlace "Sanidad animal" en el menú Ganadería. Verificado 30/11/2026 por Codex (TEC-025 cerrado, 8 solapas, Campo/Admin, build 66 páginas). **Ampliación TEC-030 (30/11/2026, pendiente verificación visual de Codex en T076/T077):** en Aplicaciones, solo Administrador ve listado con plazo/fuente, filtro «Solo sin plazo de retiro», corrección con motivo/fuente obligatorios e historial de cambios; Campo conserva su carga; `VentaHaciendaForm` adapta el lenguaje para `carencia_desconocida`.
- [x] T075 [US4] LocalDB (en `test_ganaderia_e2_localdb.py`): aplicación con baja en centro 2; fallo inducido en la baja → revierte la aplicación; dos aplicaciones simultáneas que agotan el frasco → una pide confirmación (y control negativo sin bloqueo); anular revierte las dos cosas (ya cubierto en T068); **T071/T072 nuevos:** factura del veterinario única bajo concurrencia, acta con encabezado con tilde que previsualiza sin escribir / confirma / reintenta con `idActa` idéntico, acta manual PDF que conserva los bytes y es idempotente por huella, y acta sin filas válidas que no se registra. **No ejecutado** (política del entorno deniega pytest); queda la verificación de Codex (T090).
- [x] T076 [US4] Validación del agente veterinario (06) sobre el plan, la carencia y los observados, según la Constitución VI y la memoria de agentes especialistas. Verificado 30/11/2026 por Codex: corrección TEC-030 visible en Sanidad Administrador, Campo conserva su carga, aviso de venta sin plazo, 246 pruebas focalizadas y 3 fixtures corregidos.
- [x] T077 [US4] Correr quickstart E2 §4 a §6, registrar en `validation.md` y hacer commit local (agrupado en el commit local verificado 94b81f9 junto con conciliación y móvil). Queda T090.

## Phase 11: FR-023 · Conciliación resultado ↔ flujo
**Goal:** cuadro por ejercicio que explica la diferencia entre el resultado ganadero y el flujo neto del centro Ganadería.
**Independent Test:** quickstart E2 §7.

- [x] T078 [P] `backend/src/features/ganaderia/conciliacion.py`, con las partidas de R15:
  - diferencia de inventario;
  - forraje propio y reservas consumidas;
  - amortización de pasturas;
  - Δ créditos (ventas y pastaje);
  - Δ deudas con proveedores de Ganadería.

  Compara contra el flujo de `flujo_caja` con `centroCosto` 2. La diferencia queda visible y sin ajuste; `aproximado: true`. Verificado 30/11/2026 por Codex: TEC-026 (créditos por vínculo) y cálculo TEC-027 comprobado (500 vencido, 400 anticipado y 300 parcial en muestra, saldo 750).
- [x] T079 `GET /api/ganaderia/conciliacion-flujo` en `router.py`, con test de contrato. Tests de las partidas con datos simulados en `backend/tests/ganaderia/test_conciliacion.py`. Verificado 30/11/2026 por Codex (contrato HTTP, TEC-026 y TEC-027 deudas por corte en ARS/USD con control independiente, cero ODBC).
- [x] T080 Pantalla: sección "Conciliación con el flujo" en `frontend/src/app/ganaderia/resultado/page.tsx` (o una solapa propia), rotulada "reparto aproximado". Verificado 30/11/2026 por Codex (`ConciliacionFlujo.tsx`, Chromium a 360 px y build aislado de 66 páginas).
- [ ] T081 Validación del agente financiero o contable (07/10) sobre las partidas. Commit local verificado 94b81f9 agrupó Sanidad, conciliación y cargas móviles; conserva pendiente revisión financiera especializada independiente si no consta explícitamente como completada.

## Phase 12: FR-017 · Carga desde el celular
**Goal:** Sergio o Sierra cargan una aplicación y un recuento desde el teléfono.
**Independent Test:** quickstart E2 §8 y §9.

- [x] T082 [P] `frontend/src/app/ganaderia/sanidad/aplicar/page.tsx`: una columna, botones grandes, frasco elegido de una lista con dosis y vencimiento, aviso de vencido y confirmación de negativo. Verificado 30/11/2026 por Codex en Chromium a 360 px con rol `Campo` y API interceptada (`auditoria/052-movil.cjs`): sin desborde horizontal, frasco vencido con motivo obligatorio y confirmación explícita de faltante (409 → `confirmar: true`).
- [x] T083 [P] Adaptar al celular la página existente `frontend/src/app/ganaderia/stock/recuento/page.tsx` (recuento de hacienda por categoría y dueño, en una columna). Usa el `POST /api/ganaderia/recuentos` existente; habilitado también para `Campo`. Verificado 30/11/2026 por Codex (TEC-028 cerrado: `idDueno` real por fila, dueños de terceros separados por nombre, 3 cargas a 360 px y build 66 páginas).
- [ ] T084 Menú reducido para el rol `Campo` en `frontend/src/components/NavHeader.tsx`: solo ve lo que puede usar. Alta del usuario de Sierra (con el script de T049, contraseña entregada a Sergio por fuera del chat). Menú reducido implementado 30/11/2026 en `frontend/src/components/layout/NavHeader.tsx` (y roles `Campo`/`Veterinario` en `frontend/src/services/authApi.ts` + redirección inicial en `frontend/src/app/login/page.tsx`; encabezado adaptable a 360 px sin desborde). **Pendiente:** alta del usuario real de Sierra en WC (excluida del tramo aislado; corresponde a T088 con entrega de contraseña por fuera del chat) y verificación de cierre en T085.
- [x] T091 [P] Recuento de agroquímicos e insumos desde el celular (pedido de Sergio, 27/11/2026). Hoy el recuento se hace bajando la planilla (`GET /api/stock/existencias/recuento`), completándola y subiéndola (`/existencias/recuento/previsualizar` y `/aplicar`, en `backend/src/features/remitos/recuento.py`). Agregar en `backend/src/features/remitos/recuento.py` y `stock_router.py` la variante con datos cargados en pantalla, `POST /api/stock/existencias/recuento/carga/previsualizar` y `/carga/aplicar`, con el cuerpo `{fecha, motivo, renglones: [{idProducto, cantidad, unidad}]}`:
  - reusa la misma comparación contra la existencia a la fecha y el mismo reparto de la diferencia entre las órdenes del período (regla de Sergio del 15/10/2026: el recuento ajusta órdenes; sin órdenes queda sin imputar), sin un motor paralelo;
  - la vista previa no escribe y da los mismos conteos y diferencias que la confirmación;
  - `aplicar` va en una sola transacción con bloqueo (recurso fijo `LaHerencia:stock:recuento`, agregado a la lista permitida de T046) y relee la existencia antes de grabar;
  - un producto repetido en la carga se rechaza; la fecha se guarda como día (FR-025);
  - la planilla sigue funcionando igual.
  Verificado 30/11/2026 por Codex: 35 pruebas focalizadas de carga, planilla y permisos (cero ODBC/red) + 3 pruebas LocalDB (`LaHerenciaCodex052T093`).
- [x] T092 [P] Pantalla `frontend/src/app/produccion/stock/recuento/page.tsx` para el celular: lista con agroquímicos primero, filtros, `NumberInput` local, vista previa con diferencias y órdenes afectadas, confirmar con motivo y permiso `Campo` en `/api/stock/existencias/recuento/carga/*`. Verificado 30/11/2026 por Codex (TEC-029 cerrado: snapshot congelado e invalidación de vistas previas tardías, 3 cargas a 360 px y build 66 páginas).
- [x] T093 Pruebas del recuento desde pantalla:
  - unitarias en `backend/tests/test_recuento_carga.py`: la misma diferencia y el mismo reparto que la planilla con los mismos datos; producto repetido → 422; vista previa sin escrituras;
  - LocalDB: dos recuentos simultáneos del mismo producto → uno espera y relee (control negativo sin bloqueo); un fallo al grabar el ajuste de una orden revierte todo el recuento.
  Verificado 30/11/2026 por Codex: 35 pruebas focalizadas (carga, planilla y permisos) sin ODBC/red y 3 pruebas LocalDB en instancia privada nueva `LaHerenciaCodex052T093` (serialización y relectura, control negativo sin bloqueo y reversión integral).
- [x] T085 Verificar en Chromium a 360 px (API de LocalDB o interceptada) que no haya scroll horizontal en aplicación, recuento de hacienda y recuento de agroquímicos, y que el rol `Campo` reciba 403 en Compras. Registrado en `validation.md`; commit local verificado 94b81f9.

## Phase 13: Polish E2
- [x] T086 [P] Actualizar `specs/052-modulo-ganadero/quickstart.md` y `contracts/api-ganaderia.md` con cualquier cambio real hecho durante la implementación. Verificado 30/11/2026 por Codex con recorridos reales (TEC-026/027/028/029/030, actas manuales y rutas móviles).
- [ ] T087 Correr `pytest backend/tests/ganaderia backend/tests/localdb/test_ganaderia_e2_localdb.py`, la suite completa y `npm run build`. Registrar los resultados con sus números. (Abierta: suite general bloqueada en colección por `test_vista_cuenta_tarjetas.py` que consulta SQL con ODBC bloqueado; 34/34 LocalDB, 246 pruebas focalizadas y build 66 páginas aprobados).
- [ ] T088 Aplicar en WC, en este orden, solo con un backup verificado: el DDL de T045, los roles de T049 y los cierres históricos de T060. Verificar que los saldos de las cuentas no cambien (SC-005) y reiniciar con el launcher.
- [x] T089 Traspaso en `specs/052-modulo-ganadero/traspaso-20261130.md`. La memoria histórica `project_modulo_ganadero_052.md` referencia ese traspaso, el estado compartido de auditoría y la versión local `94b81f9`.
- [ ] T090 Verificación independiente de Codex de cada commit E2 (datos frescos en LocalDB y pantallas). Se cierra solo con su evidencia.
  - Commit local `94b81f9` verificado con datos sintéticos en LocalDB y Chromium. El cierre general sigue pendiente. [Evidencia](../../auditoria/ESTADO_AUDITORIA.md).
  - Verificado el incremento hasta `37f7ec6` el 27/11/2026. Queda abierta por TEC-013–TEC-015. [Evidencia independiente](../../auditoria/052-e2-37f7ec6.md).
  - Correcciones TEC-013–TEC-015 verificadas en cambios locales sobre `37f7ec6`: 10 pruebas LocalDB, 141 focalizadas sin red/ODBC, control HTTP y pantalla. Falta registrar el commit de este incremento y verificar los siguientes tramos de E2. [Reverificación](../../auditoria/ESTADO_AUDITORIA.md#ganadería--etapa-2-de-la-spec-052).

## Dependencies E2
- **Phase 7 → Phase 8:** las dos fases de base bloquean todo lo demás.
- **US3 (Phase 9):**
  - T050 y T051 → T052 → T053 y T054;
  - T055 → T056 → T057 y T058 → T059 → T061;
  - T060 depende de T045;
  - T062 depende de T056.
- **US4 (Phase 10):**
  - T064 y T065 → T067 → T068, T069 y T070;
  - T066 y T072 dependen de T048;
  - T071 es independiente;
  - T073 → T074.
- **FR-023 (Phase 11):** depende de T058 (valuación confirmada en el resultado).
- **Celular (Phase 12):** depende de T049 y T067; T091 → T092 → T093, y T091 depende de T046.
- **Polish (Phase 13):** T088 va antes del uso real; T090, después de cada commit.

## Parallel examples E2
- T051 junto con T050; T053 junto con T054.
- T064, T065 y T071, que van en archivos distintos.
- T078 junto con Phase 10, una vez hecha T058.
- T082, T083 y T091 juntas.

## Implementation strategy E2
1. **MVP de la etapa 2:** Phases 7 y 8, más US3 (valuación confirmada del 31/03/2027 y los cierres históricos). Es lo que necesita el Estudio para el balance.
2. **Después:** US4 Sanidad, que reemplaza la planilla "Req Vacunas" (SC-002).
3. **Luego:** FR-023 y la carga desde el celular.
4. **Cierre de cada incremento:** un commit local más la verificación de Codex (T090) antes de seguir con el próximo.
