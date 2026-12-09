# Quickstart / validación: 043 — Rutina automática de documentos nuevos

Prerrequisitos: backend y frontend levantados en la computadora de la oficina, Outlook abierto, respaldo de `WC` verificado antes de aplicar `backend/scripts/crear_esquema_rutina_043.py`.

## 1. Esquema

- `python -m scripts.crear_esquema_rutina_043 --verificar` → informa qué se crea, no escribe.
- `python -m scripts.crear_esquema_rutina_043` → respaldo + tablas de [data-model.md](data-model.md).

## 2. Rutina (sin esperar al horario)

- Adelantar `Rutina_Programacion.ProximaCorrida` a ahora (solo para la validación) y esperar el próximo minuto.
- Esperado: una fila en `Rutina_Corridas` que termina `ok` o `con_problemas`; una corrida por cada cuenta sincronizable en la bóveda; `Rutina_MarcaMails` adelantada por almacén.
- Repetir: la segunda corrida no vuelve a procesar los mismos mails ni crea avisos repetidos (SC-004, SC-006).

## 3. Mails

- Enviarse a la casilla un mail con una factura PDF de un proveedor conocido y otro con un PDF que no sea comprobante.
- Esperado: la factura queda en la carpeta de Compras del ejercicio y en el aviso de Compras; el otro PDF se ignora (Clarification 1). Ningún mail queda marcado, movido ni borrado.
- Un comprobante de un emisor no registrado queda "para cargar a mano" con "Emisor nuevo".

## 4. Avisos y revisión

- El menú muestra el número en Compras (y en Ventas/Finanzas según corresponda); el clic abre "Nuevos para revisar" con el primero abierto ([contracts/api.md](contracts/api.md)).
- "Revisado" baja el número; "Ver compra" abre la compra; un "sin clasificar" se puede mover a su módulo.
- La pantalla de la bóveda ya no muestra el listado "Cargado solo en Compras — para revisar".

## 5. De Campo a Campo

- Sincronizar la cuenta: solo aparecen liquidaciones/retenciones de Giamigli; **ninguna operación de Ganadera San Justo** se lista ni se baja.

## 6. Verificaciones automáticas

- Pruebas de contrato de `/api/documentos-nuevos` con datos simulados (sin escribir en `WC`).
- Pruebas unitarias del clasificador (tipo, emisor, receptor) con textos de PDF de ejemplo y de la marca de mails.
- `npx tsc --noEmit` del frontend.

## 7. Factura del Fideicomiso La Esperanza

- En **Compras → Nuevas para revisar**, abrir la factura A 00002-00000069 del 04/12/2026. El aviso ya existía con origen correo al iniciar el cambio.
- El formulario debe mostrar el PDF, condición Contado, Asesoramiento por $789.541,80 y Seguimiento Cultivos por $854.304,00, ambos al 21 % de IVA. Neto $1.643.845,80, IVA $345.207,62 y total $1.989.053,42. La fecha de pago impresa coincide con la emisión.
- Revisar el rubro, centro de costos, destino y campaña que el formulario completa por renglón. Guardar deja la compra registrada y el aviso revisado. Si ya se cargó por otro medio, usar el registro existente.
- Las compras de septiembre, octubre y noviembre respaldan la distribución automática de Seguimiento Cultivos sobre 278,10 hectáreas en siete destinos. El asesoramiento se imputa a Honorarios Administración, con destino General y campaña No Aplica.
- Verificación del 09/12/2026 sobre `main` en `94ae6d9` más cambios locales. La consulta de solo lectura del aviso 1201 y su PDF en Dropbox devolvió la precarga esperada. El caso de diciembre estaba pendiente y no existía como compra. El PDF permanece en Dropbox, fuera de Git. Las pruebas HTTP usan una carpeta temporal y un repositorio simulado.
- Pasaron 145 pruebas de Documentos nuevos y del contrato de alta de Compras. El lector aceptó ocho de nueve PDF del proveedor entre abril y diciembre. El de junio queda para carga manual por un concepto largo que el PDF reparte entre renglones.
- La prueba en navegador con API simulada verificó la precarga, el bloqueo de guardado cuando falta imputación, la distribución entre destinos y campañas, el alta con total fiscal exacto y el cierre del aviso. También se verificó el tipado de TypeScript.
- Tras el pedido de imputación automática, la lectura del aviso real devolvió ocho renglones completamente imputados. Seguimiento se repartió en Pastura, Sorgo, Maíz diferido, Soja primera, Maíz, Girasol y Trigo. El cálculo habitual de Compras confirmó el neto, el IVA y el total fiscal al centavo. La verificación del aviso y los catálogos fue de solo lectura.
- Pasaron 152 pruebas de Documentos nuevos y del contrato de alta de Compras con el reparto automático. Una prueba en navegador con ocho imputaciones simuladas confirmó que el formulario permite guardar sin editar renglones y envía las ocho líneas con sus importes, IVA y datos de imputación.
