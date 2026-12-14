# Pruebas de aceptación y recorridos piloto · Tablero anual de Sanidad 2027

Extensión 053. Todo con **evidencia sintética**, aislado, sin tocar `WC`/`LaHerencia`. Referencia: `spec-tablero.md`, `plan-tablero.md`.

## A. Pruebas de aceptación (criterios "no planilla" y FR-T)

- **PA-01 (vistazo, R1/FR-T01/FR-T03).** Al abrir el tablero, el primer vistazo responde "¿qué toca ahora?" sin scroll ni tabla ancha: se ven Ahora/Próximo/Atrasado con ≤4 tarjetas por columna. El detalle de dosis/filas **no** aparece hasta abrir una jornada. *(Verificación visual Chromium a 390 px, como en 053.)*
- **PA-02 (banda por actividad, FR-T02).** La banda muestra una fila por actividad y 12 columnas de mes; cada jornada es una burbuja con color de certeza y badge de estado. No hay filas producto×categoría a la vista.
- **PA-03 (certeza ≠ estado, FR-T05).** Una jornada `tentativo` con tarea 053 en estado `aprobada` se ve con color tentativo y badge aprobada: las dos dimensiones coexisten y no se confunden.
- **PA-04 (tres momentos y saldo, FR-T04/resp.19-20).** Una campaña con 260 programadas, 150 ejecutadas en la 1ª jornada muestra saldo 110; al crear la 2ª jornada se precarga 110.
- **PA-05 (calendario/ejercicio, FR-T07/§5).** En modo calendario, una tarea de febrero 2027 cae en 2027; en modo ejercicio ganadero cae en 2026/27. Una de abril 2027 cae en 2027/28. Sin columnas nuevas (derivado de la fecha).
- **PA-06 (arrastre, FR-T08).** Una jornada pendiente de 2027 arrastrada a 2028 conserva su historial de eventos; no se recrea la tarea 053.
- **PA-07 (presupuesto estimado, FR-T09/SC-005 053).** La cantidad prevista es dosis×cabezas y el costo usa precio en unidad compatible y moneda explícita; el costo se muestra marcado "estimado", separado propios/terceros, y **no** genera compra ni aviso externo (ninguna escritura a Compras).
- **PA-08 (faltante + pedido, FR-T10/resp.41-42).** A 10 días de una jornada con insumo faltante aparece el aviso; la acción "generar pedido" solo la ofrece a Sergio (admin) y no compra sola.
- **PA-09 (notificación degradada, FR-T11/§6).** Sin canal celular configurado, el recordatorio sigue visible en el tablero y queda "pendiente de envío"; nada se bloquea ni se pierde; el mensaje no expone términos internos.
- **PA-10 (diferencia acta/cabezas, FR-T12/resp.35).** Un acta de 258 contra 260 previstas muestra "−2" como dato, sin bloquear ni pedir aprobador.
- **PA-11 (hecho con acta tentativa, FR-T13/resp.34).** Una jornada marcada hecha con `ActaTentativa=1` se distingue visualmente de la confirmada por acta.
- **PA-12 (alerta ventana sin fecha, FR-T14/resp.32).** Al cargar una ventana oficial sin fecha programada, aparece un aviso dirigido a Sergio.
- **PA-13 (muestra y caravana, FR-T15/resp.37).** Registrar un tubo en una jornada de sangrado, asociarlo a la caravana y adjuntar el resultado sin perder el vínculo. Un número igual en otra jornada no mezcla resultados.
- **PA-14 (autoría sin abrir permisos, FR-T16/§8).** Programar/ajustar la plantilla registra autor; la **aprobación de recursos** sigue exigiendo admin (Sergio) y la **validación clínica** sigue exigiendo veterinario: los gates del 053 no cambian. Un rol Campo NO aprueba (403), igual que en 053.
- **PA-15 (no duplicar, R9/T027 053).** El tablero nunca inserta en `GanTrabajoVeterinario`/`GanAplicacionSanitaria`/`GanActaVacunacion` por fuera de las funciones 052/053.
- **PA-16 (lenguaje de negocio, FR-015 053).** Ningún texto del tablero expone id, tabla, código, estado interno; lo no construido dice "Próximamente".

### A.2 Pruebas de concurrencia, reintentos y registros parciales (TB05 — datos sintéticos)

- **PA-17 (reintento idempotente de ejecución parcial con baja de stock, R10).** Enviar dos veces consecutivas `POST .../jornadas/{id}/ejecuciones` con la misma `ClaveIdempotencia` (simulando doble clic o timeout de red) para una aplicación sanitaria de 150 cabezas sobre un frasco sintético de 300 dosis. **Esperado:** se crea exactamente **1** `GanAplicacionSanitaria`, **1** baja de stock FIFO (150 dosis, no 300) y **1** `GanJornadaEjecucion`; la 2ª llamada devuelve el resultado ya grabado y `CabezasEjecutadas` queda en 150 (saldo 110).
- **PA-18 (concurrencia real de dos ejecuciones simultáneas sobre la misma jornada/frasco, R10).** Disparar en paralelo (hilos concurrentes sobre LocalDB desechable) dos `POST .../jornadas/{id}/ejecuciones` con **distinta** `ClaveIdempotencia` que piden 150 cabezas cada una sobre un frasco sintético con 200 dosis disponibles. **Esperado:** `ganaderia_transaction("agenda-cierre")` serializa ambas transacciones (`agenda → sanidad`); la 1ª descuenta 150 dosis y deja 50 disponibles; la 2ª lee el stock actualizado y responde `409 SinStockOConfirmar` sin crear baja ni incrementar `CabezasEjecutadas`. Cero stock negativo no confirmado, cero deadlocks.
- **PA-19 (concurrencia y reintento en trabajo veterinario + observados, R10).** Dos requests simultáneos registran una revisación de toros con 2 toros observados: (a) con misma `ClaveIdempotencia` → exactamente **1** `GanTrabajoVeterinario`, **2** `GanObservado` (no 4) y **2** `GanTareaSeguimiento` (no 4); (b) con distinta clave intentando enlazar el mismo `IdTrabajo` → el segundo falla con `409` por `UX_GanJE_Trabajo` sin duplicar resultados.
- **PA-20 (concurrencia y reintento en cierre de campaña con acta, R10).** Dos requests simultáneos ejecutan `POST .../jornadas/{id}/cierre-acta` con el mismo `IdActa`: (a) misma `ClaveIdempotencia` → devuelve el cierre existente sin duplicar filas ni eventos; (b) distinta clave intentando enlazar el mismo `IdActa` a otra jornada/campaña → el segundo falla con `409` por `UX_GanJA_Acta` y `ActaPendiente` no queda en estado inconsistente.
- **PA-21 (rollback atómico ante fallo en jornada con varias intervenciones, R9/R10).** En una jornada con dos intervenciones (trabajo + aplicación), forzar un fallo en la aplicación (frasco vencido sin motivo `422` o falta de rubro `"Sanidad animal"`). **Esperado:** la transacción hace rollback completo; no queda `GanJornadaEjecucion` huérfana, no sube `CabezasEjecutadas` y no se descuenta stock parcial.
- **PA-22 (separación ejecución vs cierre con acta y conciliación sin bloqueo, FR-T12/FR-T13).** Ejecutar 150 cabezas en Jornada 1 y 110 en Jornada 2 (saldo campaña 260 → 110 → 0) sin acta: ambas jornadas quedan en **Ejecutada · acta pendiente** con stock descontado y visibles con distintivo propio. Luego cerrar con un acta sintética de 258 cabezas: `ActaPendiente` pasa a `0`, se muestra `"Acta 258 / Ejecutadas 260 / Previstas 260 · Dif. −2"` sin bloquear ni exigir aprobador extra.

## B. Recorridos piloto (tres, concretos, con evidencia sintética)

### Piloto 1 — "Un vistazo en junio: revisación de toros" (corte 1, solo lectura)
Reusa la tarea P1 ya entregada del 053 (revisación de toros, junio 2027).
1. Se precargan en LocalDB sintética 3 tareas 053: revisación de toros (jun, aprobada), tacto (abr, hecha), una campaña aftosa sin fecha (tentativa).
2. Abrir el tablero en modo calendario 2027 con reloj de prueba fijado en junio y la campaña oficial abierta en la misma fecha.
3. **Esperado:** Ahora/Próximo muestran la revisación de junio con responsable y cabezas; Atrasado vacío; la banda ubica cada actividad en su mes; la campaña sin fecha dispara aviso a Sergio (PA-12). Abrir la burbuja de junio muestra el detalle 053 (enlace al trabajo veterinario, observados) sin planilla (PA-01/03/12/16).
**Valor:** valida la forma "no planilla" sobre datos reales del 053 sin construir jornada ni plantilla.

### Piloto 2 — "Campaña de aftosa en dos jornadas con saldo" (corte 2)
1. Crear jornada "Aftosa 1ª", certeza tentativo, 260 programadas; vincular las tareas 053 de aftosa por categoría.
2. Ejecutar 1ª jornada: 150 ejecutadas, registrar la ejecución con acta pendiente (PA-11); ver diferencia acta/previstas (PA-10).
3. Crear 2ª jornada: se precarga saldo 110 (PA-04); reprogramar con motivo (reusa 053).
4. Pasar certeza a "oficial" al cargar la ventana oficial; badge de estado sigue el del 053.
**Esperado:** saldo correcto, acta pendiente distinguible, cero escrituras fuera del 052/053 (PA-15), autoría registrada sin abrir permisos (PA-14).

### Piloto 3 — "Generar el año desde la plantilla y presupuestar" (corte 3–4)
1. Definir plantilla La Herencia: destete abril, tacto abr/may, revisación toros junio, aftosa 1ª/2ª, brucelosis, carbunclo (sin dosis clínicas validadas → "a confirmar").
2. Generar las tareas/jornadas programadas de 2027 por mes (resp. 13) en estado prevista/tentativo.
3. Ver cantidad prevista y presupuesto estimado con precio disponible por actividad, separado propios/terceros (PA-07), marcado estimado.
4. A 10 días de una jornada con insumo faltante, aviso + opción "Sergio genera pedido" (PA-08).
**Esperado:** el año queda programado y editable; nada se compra; dosis no validadas quedan "a confirmar con el veterinario" (R7); modo ejercicio ganadero reagrupa para reporte (PA-05).

## C. Cómo se verificará (y registro de ejecución TB05)
Igual que 053: `pytest` aislado con datos simulados (sin ODBC ni red), `npm run build` + chequeo TS, Chromium a 390 px para el vistazo, y LocalDB privada desechable para el DDL con backup verificado antes de `--aplicar`. Ninguna prueba escribe datos reales.

### Registro de ejecución · 02/12/2026 (Corte 1 ajuste + TB05)
- **LocalDB desechable (`LaHerencia053TB05Dec02`, datos sintéticos, sin `WC`/`LaHerencia`):** `RUN_LOCALDB_TB05=1 pytest tests/ganaderia/test_jornadas_localdb.py -v` → **6/6 aprobadas**:
  - Migración TB05 idempotente, `GanTarea` intacta, reversión limpia sin datos y bloqueo de reversión con datos operativos: **OK**.
  - **PA-17** (reintento idempotente parcial 150 cab. sobre frasco 300 dosis → 1 aplicación, 150 dosis, saldo 110): **OK**.
  - **PA-18** (concurrencia multihilo real 2×150 dosis sobre frasco 200 → 1ª OK deja 50, 2ª `409 SinStockOConfirmar`, 0 deadlocks): **OK**.
  - **PA-19** (concurrencia/reintento trabajo veterinario + 2 observados + 2 seguimientos; conflicto `409` al reusar `IdTrabajo` con otra clave): **OK**.
  - **PA-20** (concurrencia/reintento cierre con acta; conflicto `409` al reusar `IdActa` con otra clave): **OK**.
  - **PA-21** (rollback atómico en jornada multi-intervención ante frasco vencido `422` → 0 trabajo, 0 ejecución, 0 baja de stock): **OK**.
  - **PA-22** (2 jornadas 150 + 110 con precarga de saldo 110, ambas `ActaPendiente=1`, cierre con acta 258 cab. → `ActaPendiente=0` y `"Acta 258 / Ejecutadas 260 / Previstas 260 · Dif. −2"` sin bloqueo): **OK**.
- **Regresiones aisladas (sin ODBC):** `pytest tests/ganaderia/test_tablero.py tests/ganaderia/test_jornadas.py tests/ganaderia/test_agenda.py tests/ganaderia/test_api_agenda.py tests/ganaderia/test_jornadas_localdb.py -q` → **47 aprobadas, 6 omitidas (LocalDB)**, incluida etiqueta visible «Revisación de toros» conservando valor interno `RevisiónToros` y permisos vigentes (PA-14).
- **Frontend:** `npx tsc --noEmit` (salida 0) y `npm run build` (salida 0, 68 páginas, incluida `/ganaderia/sanidad/tablero`).
- **Pendientes:** aplicación controlada del DDL del 053 y TB05 en `WC` con respaldo verificado cuando Sergio autorice; avanzar a TB06 (plantilla anual) cuando corresponda.


### Registro de ejecución · 02/12/2026 (TB06 · Plantilla versionada, generación mensual y arrastre)
- **LocalDB desechable (`LaHerencia053TB06Dec02`, datos sintéticos, sin `WC`/`LaHerencia`):** `RUN_LOCALDB_TB06=1 pytest tests/ganaderia/test_plantilla_localdb.py -v` → **5/5 aprobadas**:
  - Migración `ganaderia_tablero_plantilla_20261202.py` idempotente (doble aplicación), `GanTarea` y `GanJornada` intactas, reversión limpia sin datos y bloqueo de reversión con datos cargados: **OK**.
  - Piloto sintético (destete en abril, tacto en abril/mayo, revisación de toros en junio): generación paralela (2 hilos simultáneos) para abril 2027 sin duplicados; reintento preserva ajustes manuales de título/cabezas/fecha/nota; dosis y fechas clínicas en «A confirmar»: **OK**.
  - Publicación de v2 archiva v1 y **no reescribe** borradores generados con v1 (conservan `VersionPlantilla = 1` y sus ediciones), mientras nuevas actividades de v2 se generan con `VersionPlantilla = 2`: **OK**.
  - Borradores nacen en `prevista`: Campo recibe `403` al validar/aprobar, Veterinario valida (`200`) pero recibe `403` al aprobar, Administrador aprueba (`200`), y cerrar antes de aprobar devuelve `422`: **OK**.
  - Arrastre de jornada/tarea pendiente 2027→2028 (**PA-06**): conserva `IdTarea`, `IdJornada`, `GanTarea.Ejercicio = 2027` e historial previo; registra nuevo `GanTareaEvento` con autor (`sierra`), `fechaAnterior`, `fechaNueva`, `fechaAlta` y motivo (`Arrastre 2027→2028`), y aparece en el tablero 2028 sin duplicar: **OK**.
- **Regresión TB05 LocalDB (`LaHerencia053TB05Dec02`):** `RUN_LOCALDB_TB05=1 pytest tests/ganaderia/test_jornadas_localdb.py -q` → **6/6 aprobadas**.
- **Pruebas aisladas (sin ODBC):** `pytest tests/ganaderia/test_plantilla.py tests/ganaderia/test_jornadas.py tests/ganaderia/test_tablero.py tests/ganaderia/test_agenda.py tests/ganaderia/test_api_agenda.py -q` → **50/50 aprobadas**.
- **UI:** sin cambios de interfaz en TB06.


### Registro de ejecución · 02/12/2026 (TB07 · Trazabilidad de tubo de muestra, caravana y seguimiento)
- **LocalDB desechable (`LaHerencia053TB07Dec02`, datos sintéticos, sin `WC`/`LaHerencia`):** `RUN_LOCALDB_TB07=1 pytest tests/ganaderia/test_muestras_localdb.py -v` → **2/2 aprobadas**:
  - Migración `ganaderia_tablero_muestras_20261202.py` idempotente + reversión limpia: **OK**.
  - **PA-13 (piloto de sangrado):** tubo `T-01` en Jornada 1 (`positivo` → crea `GanObservado` + `GanTareaSeguimiento` conservando vínculo tubo↔caravana) y mismo tubo `T-01` en Jornada 2 (`negativo`) sin mezclar resultados; duplicado en misma jornada devuelve `409`; avisos `diagnostico-vencido`, `diagnostico-sin-revision` y `diagnostico-seguimiento` visibles en el Tablero; revisión por Veterinario (`miguel`) apaga `diagnostico-sin-revision`: **OK**.
- **Suite aislada sin ODBC:** `pytest tests/ganaderia/test_muestras.py tests/ganaderia/test_plantilla.py tests/ganaderia/test_jornadas.py tests/ganaderia/test_tablero.py tests/ganaderia/test_agenda.py tests/ganaderia/test_api_agenda.py -q` → **52/52 aprobadas**.


### Registro de ejecución · 02/12/2026 (TB08 · Cantidades previstas, presupuesto, faltantes a 10 días y pedido manual)
- **LocalDB desechable (`LaHerencia053TB08Dec02`, eliminada al cerrar; sin `WC`, `LaHerencia` ni Access; sin aplicar DDL TB07):** `RUN_LOCALDB_TB08=1 pytest tests/ganaderia/test_presupuesto_localdb.py -v` → **1/1 aprobada**:
  - **Piloto 3 + PA-07:** cantidad prevista `dosis × cabezas` con unidad explícita; precio de referencia validado solo con unidad compatible y moneda identificada (`ARS` y `USD` estrictamente separados); unidad incompatible (`dosis` vs. `frasco` en Carbunclo) detectada en `datosPendientes` sin valorizar; comparación estimado vs. real por jornada (insumos + honorarios con factura veterinaria en `USD`, y costo real pendiente cuando falta factura); separación `propia` vs. `terceros` en jornadas y total anual: **OK**.
  - **PA-08 y fronteras 10 vs. 11 días:** aviso `faltante-insumo` visible en el tablero a 10 días (Aftosa 520 vs. 300 dosis → faltan 220), ausente a 11 días y ausente en hacienda de terceros; stock suficiente sin faltante; cero escrituras en `dbo.Compras` durante consulta, cálculo, aviso y pedido; `POST /api/ganaderia/sanidad/pedidos` devuelve `403` para Campo, Veterinario y Lectura, y `201` para Sergio (Administrador) con borrador manual (`creoCompra=false`, `envioComunicacion=false`) y constancia auditada en `GanTareaEvento`: **OK**.
- **Pruebas aisladas + regresiones focalizadas (sin ODBC):** `pytest tests/ganaderia/test_presupuesto.py tests/ganaderia/test_muestras.py tests/ganaderia/test_plantilla.py tests/ganaderia/test_jornadas.py tests/ganaderia/test_tablero.py tests/ganaderia/test_agenda.py tests/ganaderia/test_api_agenda.py -q` → **56/56 aprobadas** (incluye fronteras 10/11 días, datos incompletos, monedas distintas, propios/terceros, permisos y guardia de no-escritura).
- **Frontend:** `npx tsc --noEmit` (salida 0) y `npm run build` (salida 0, 68 páginas, incluida `/ganaderia/sanidad/tablero`).


### Registro de ejecución · 02/12/2026 (TB09 · Notificaciones al celular — verificado con adaptador simulado; canal real pendiente)
- **LocalDB desechable (`LaHerencia053TB09Dec02`, eliminada al cerrar; sin `WC`, `LaHerencia` ni Access; sin aplicar DDL TB07):** `RUN_LOCALDB_TB09=1 pytest tests/ganaderia/test_notificaciones_localdb.py -v` → **5/5 aprobadas** (actualizado 03/12/2026 con Web Push y piloto completo del circuito normal):
  - Migración aditiva `ganaderia_tablero_notificaciones_20261202.py` (4 tablas, incluida `GanNotificacionSuscripcionPush`) idempotente, sin depender de TB07, reversión limpia y bloqueo con datos: **OK**.
  - **Piloto de punta a punta del circuito normal (`test_piloto_completo_circuito_normal_tablero_a_navegador_localdb`):** carga VAPID desde archivo fuera de Git, prepara exactamente 1 aviso sintético (`ganaderia_piloto_webpush_tb09.py`), suscribe celular → consentimiento verificable automático, `ciclo_despacho_push` lee `tablero.tablero(...)` y despacha paquete cifrado `aes128gcm` con URL `/ganaderia/sanidad/tablero` dejando estado `enviado` (no `entregado`), 2ª corrida no duplica (1 solo envío), revocación mantiene el aviso visible en el tablero (`sin_consentimiento`), y `--limpiar` deja 0 avisos sintéticos: **OK**.
  - **Recorrido faltante a 10 días (destinatario Sergio) + PA-09 + Web Push 503/201/410 + concurrencia en 4 hilos:** **OK**.
- **Pruebas aisladas + regresiones focalizadas (sin ODBC ni red):** `78/78 aprobadas` (incluye round-trip criptográfico RFC 8291/8292 y permisos TB10 intactos).
- **Frontend:** `npx tsc --noEmit` (salida 0) y `npm run build` (salida 0, 68 páginas, incluida `/ganaderia/sanidad/tablero`).
- **Simulado / pendiente de prueba real autorizada (TB09 queda abierta):** el transporte al celular y los acuses de entrega se probaron mediante `AdaptadorCelularSimulado` (cero envíos reales). La validación sobre el **canal real al celular** queda pendiente de definición de proveedor/destinatarios/consentimiento operativo y prueba real autorizada por Sergio.


### Registro de ejecución · 02/12/2026 (TB10 · Matriz de permisos efectivos por rol y revisión de cierre multi-jornada / multi-acta)
- **Matriz de permisos aislada (sin ODBC ni red):** `pytest tests/ganaderia/test_tb10_permisos_y_cierre.py tests/ganaderia/test_notificaciones.py tests/ganaderia/test_presupuesto.py tests/ganaderia/test_muestras.py tests/ganaderia/test_plantilla.py tests/ganaderia/test_jornadas.py tests/ganaderia/test_tablero.py tests/ganaderia/test_agenda.py tests/ganaderia/test_api_agenda.py -q` → **76/76 aprobadas** (incluye 15 acciones × 4 roles = 60 aserciones permitidas/403 cubriendo aprobación/gestión del plan, aprobación de recursos, registro de resultados y validación clínica, sin modificar `permisos.py`).
- **LocalDB desechable (`LaHerencia053TB10Dec02`, eliminada al cerrar; sin `WC`, `LaHerencia` ni Access):** `RUN_LOCALDB_TB10=1 pytest tests/ganaderia/test_tb10_cierre_campania_localdb.py -v` → **2/2 aprobadas**:
  - Piloto sintético de campaña (260 cab.) en 2 jornadas (J1=150, J2=110 con ejecución parcial 60→+50) y 2 actas separadas (Acta 1=148, Acta 2=110) con `consolidarCampania=False`: verifica qué queda pendiente tras Acta 1 (J2 sigue `ejecutada_parcial` con saldo 50), reintento idempotente (`reprocesado=True`) y conflicto `409` por acta repetida, suma final de actas (`258`, `Dif. −2`, saldo `0`) y persistencia de `GanTarea` raíz en `aprobada`: **OK**.
  - Evidencia reproducible de la ambigüedad del default `consolidarCampania=True` (cierra prematuramente J2 parcial y bloquea ejecutar las 50 cab. restantes), documentada en `spec-tablero.md` §15.2 con opciones para decisión de Sergio antes de cambiar el comportamiento: **OK**.

## Optimización operativa

Base reproducida sobre `94ae6d9` con [el guion de auditoría](../../../auditoria/053-operativa-pantalla.cjs). Los resultados esperados de esta sección corresponden a la entrega corregida.

- **UX-001 · Seguimiento.** Con rol Campo, abrir un seguimiento pendiente. Cancelar por botón o Escape. Verificar cero solicitudes de cierre, seguimiento abierto y foco devuelto al disparador. Guardar explícitamente sin nota envía una solicitud y registra el cierre con autor e historial. Lectura carece de la acción.
- **UX-002 · Aplicación.** Simular un conflicto de configuración y un faltante confirmable, ambos HTTP 409. El primero conserva la carga, informa que no se registró y no ofrece confirmación. El segundo permite confirmar según la regla vigente. Cambiar un dato relevante invalida la confirmación anterior. Verificar en el formulario de Aplicaciones y en el recorrido desde Agenda.
- **UX-003 · Jornada.** En una jornada sintética con dos intervenciones, abrir «Registrar lo hecho» desde el Tablero y registrar una ejecución parcial sobre la jornada correcta. Repetir con la misma clave y comprobar una sola ejecución y baja, saldo actualizado y acta pendiente cuando corresponda. Volver y verificar año, establecimiento y alcance. Probar también una tarea individual sin jornada y un rol sin permiso de ejecución.
- **Evidencia.** Repetir con Chrome a 390 y 1280 px, rol Campo y API sintética. Verificar adicionalmente la ejecución y el reintento en LocalDB privada. Comparar pasos y cambios de pantalla usando el mismo punto de partida.
