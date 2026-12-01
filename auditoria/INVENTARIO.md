# Inventario global de la auditoría

Base de referencia del repositorio `main`, `70f8731a1a30604146b09595583681fd812e90e1`. El backend está en `backend/src/features/`, la interfaz en `frontend/src/`, las pruebas en `backend/tests/` y los contratos SQL/API donde existen en `specs/`. La matriz agrupa recorridos para orientar la cobertura. Las referencias a las specs incluyen requisitos, contratos y antecedentes. El estado de cada recorrido se registra en el [seguimiento técnico](ESTADO_AUDITORIA.md) y el [seguimiento UX/UI](ESTADO_UX_UI.md).

| Proceso | Requisitos y contratos | Datos y dependencias | Evidencia inicial |
| --- | --- | --- | --- |
| Tesorería, bancos, efectivo y tarjetas | Specs 003, 008, 009, 013, 023–026, 034, 038 y 040 | Extractos, movimientos, cuentas bancarias, resúmenes y vínculos de conciliación. Alimentan Cuentas Corrientes y flujo de caja. | Pruebas de contrato, LocalDB y pantalla en el estado técnico. |
| Cuentas, socios, compras y ventas | Specs 002, 004–007, 014, 019–022, 031–033, 035–036, 041 y 046 | Movimientos por contacto, comprobantes, pagos, cotizaciones y aplicaciones. Los resúmenes de proveedores son referencia de conciliación cuando están disponibles. | Pruebas de orígenes, muestra bimonetaria y trazabilidad inversa de Compras. |
| Insumos, stock y órdenes | Specs 010–011, 017, 048–050 | Remitos, movimientos de stock, compras y órdenes. La unidad y el vínculo con factura condicionan el costo. | `backend/tests/test_stock_fifo.py` y controles de imputación por campaña. |
| Agricultura, campañas y costos | Specs 012, 017, 048–050 | Órdenes, insumos, cosechas, liquidaciones, seguros y cotizaciones. La verificación por campaña depende de la auditoría de vínculos de la spec 036. | Pruebas de cálculo, mapeo y costos de cultivo. Contraste productivo pendiente. |
| Ganadería, sanidad y pastaje | Specs 039 y 052 | Recuentos, movimientos, ventas, categorías, sanidad, forrajes, superficies y centros de costo. | `backend/tests/ganaderia/` y antecedentes de conciliación en la spec 052. |
| Caja, resultados y tablero | Specs 015, 018, 030 y 052 | Cobros, pagos, vencimientos, centros de costo y resultados de los módulos operativos. | Pruebas de flujo por centro y validaciones de las specs. |
| Administración, documentación y acceso | Specs 016, 027–028, 033, 037, 041–047 | Usuarios, portales, documentos, impuestos y remuneraciones. Documentación original y permisos efectivos condicionan las verificaciones. | Pruebas de autenticación y de los módulos. Revisión transversal pendiente. |
| Experiencia de uso | Spec 051 y contrato UX/UI de auditoría | Recorridos en navegador según proceso y rol. Las pruebas de aceptación técnica son antecedentes. | Inventario preparatorio. Recorridos UX/UI formales pendientes. |

SQL Server `WC` es producción. La base histórica y Access se conservan como referencia. La verificación dinámica de auditoría usa datos sintéticos o copias autorizadas y aisladas. Codex releva y verifica. Claude Code implementa los cambios que el propietario prioriza. El propietario decide las reglas de negocio pendientes, acepta riesgos y autoriza intervenciones en producción.
