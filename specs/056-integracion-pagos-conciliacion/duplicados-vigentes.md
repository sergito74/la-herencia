# T003 — Aplicaciones vigentes repetidas por (origen, movimiento, documento) — 11/12/2026

**Rótulo: a verificar** (no son errores confirmados: pueden ser imputaciones partidas legítimas). Consecuencia de diseño: no se crea índice único en `AplicacionesPago`; la protección contra doble aplicación va en el código ("ya aplicado") y el índice único queda en `IntegracionPropagaciones`.

```text
Anulada: [{'t': 'bit', 'n': 'NO'}]
Grupos duplicados vigentes: 19
{'OrigenMovimiento': 'bna', 'IdMovimientoOrigen': 15027, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143511318, 'n': 2, 'total': 146936.85, 'primera': 21750, 'ultima': 21753}
{'OrigenMovimiento': 'bna', 'IdMovimientoOrigen': 16291, 'TipoDocumento': 'VentaGranos', 'IdDocumentoAplicado': 72, 'n': 3, 'total': 6307.03, 'primera': 17005, 'ultima': 23677}
{'OrigenMovimiento': 'bna', 'IdMovimientoOrigen': 16325, 'TipoDocumento': 'VentaGranos', 'IdDocumentoAplicado': 58, 'n': 3, 'total': 211.47, 'primera': 15584, 'ultima': 30689}
{'OrigenMovimiento': 'bna', 'IdMovimientoOrigen': 16325, 'TipoDocumento': 'VentaGranos', 'IdDocumentoAplicado': 59, 'n': 3, 'total': 271004.22, 'primera': 15585, 'ultima': 30690}
{'OrigenMovimiento': 'bna', 'IdMovimientoOrigen': 16326, 'TipoDocumento': 'VentaHacienda', 'IdDocumentoAplicado': 56, 'n': 3, 'total': 492000.0, 'primera': 15586, 'ultima': 30695}
{'OrigenMovimiento': 'bna', 'IdMovimientoOrigen': 16327, 'TipoDocumento': 'VentaHacienda', 'IdDocumentoAplicado': 56, 'n': 3, 'total': 809886.99, 'primera': 15587, 'ultima': 30697}
{'OrigenMovimiento': 'comp-compra', 'IdMovimientoOrigen': 2143510790, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143510789, 'n': 2, 'total': 161.18, 'primera': 21121, 'ultima': 23215}
{'OrigenMovimiento': 'comp-compra', 'IdMovimientoOrigen': 2143515145, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143515119, 'n': 2, 'total': 1217260.8, 'primera': 20396, 'ultima': 29901}
{'OrigenMovimiento': 'comp-compra', 'IdMovimientoOrigen': 2143523696, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143516381, 'n': 2, 'total': 1059379.2, 'primera': 20399, 'ultima': 29902}
{'OrigenMovimiento': 'comp-compra', 'IdMovimientoOrigen': 2143523696, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143516382, 'n': 2, 'total': 8359382.88, 'primera': 20400, 'ultima': 29903}
{'OrigenMovimiento': 'comp-compra', 'IdMovimientoOrigen': 2143523728, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143515191, 'n': 2, 'total': 3180.0, 'primera': 21059, 'ultima': 22929}
{'OrigenMovimiento': 'comp-compra', 'IdMovimientoOrigen': 2143523729, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143515192, 'n': 2, 'total': 2908.82, 'primera': 21060, 'ultima': 22930}
{'OrigenMovimiento': 'comp-compra', 'IdMovimientoOrigen': 2143523730, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143515257, 'n': 2, 'total': 1821.38, 'primera': 21061, 'ultima': 22931}
{'OrigenMovimiento': 'comp-compra', 'IdMovimientoOrigen': 2143523731, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143514091, 'n': 2, 'total': 60.0, 'primera': 21062, 'ultima': 25399}
{'OrigenMovimiento': 'ret-ventas-hacienda', 'IdMovimientoOrigen': 10, 'TipoDocumento': 'VentaHacienda', 'IdDocumentoAplicado': 56, 'n': 3, 'total': 17580.93, 'primera': 15715, 'ultima': 30694}
{'OrigenMovimiento': 'retenciones', 'IdMovimientoOrigen': 110, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143514353, 'n': 2, 'total': 5215.0, 'primera': 20370, 'ultima': 29882}
{'OrigenMovimiento': 'retenciones', 'IdMovimientoOrigen': 172, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143514797, 'n': 2, 'total': 6045.44, 'primera': 20372, 'ultima': 29884}
{'OrigenMovimiento': 'retenciones', 'IdMovimientoOrigen': 189, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143514944, 'n': 2, 'total': 380335.54, 'primera': 20379, 'ultima': 29885}
{'OrigenMovimiento': 'retenciones', 'IdMovimientoOrigen': 225, 'TipoDocumento': 'CompraDeuda', 'IdDocumentoAplicado': 2143515347, 'n': 2, 'total': 31836.0, 'primera': 20386, 'ultima': 29886}
```
