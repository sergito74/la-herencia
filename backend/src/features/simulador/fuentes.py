"""Lo REAL y lo COMPROMETIDO que el simulador lee del sistema (FR-001, FR-005, FR-005b). Solo lectura.

- Saldo inicial: cada cuenta a su último extracto cargado + FIMA a su última valuación (flujo de caja).
- Comprometido: facturas "a pagar" (Facturas a pagar), pagos en camino (eCheqs y transferencias ya emitidos, a su
  fecha de pago). Una factura cubierta por un pago en camino ya viene descontada en Facturas a pagar (una sola vez).
- Lo que se paga con tarjeta entra como Supuesto "a completar" (no hay cronograma de cuotas futuras); el canje se paga
  con grano y no sale de la caja.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime

from src.features.flujo_caja import repository as flujo
from src.features.flujo_caja.atribucion import _rubros_de_compra


def _d(v) -> date | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])


def saldo_inicial(hoy: date) -> dict:
    cuentas = flujo.saldos_por_cuenta_al(hoy)
    fechas = {f"{u['banco']} {u['numeroCuenta']}": _d(u['fecha']) for u in flujo.ultima_fecha_por_cuenta() if u['fecha']}
    bancos = [f for k, f in fechas.items() if not k.startswith('Caja')]
    return {'cuentas': cuentas, 'total': round(sum(cuentas.values()), 2),
            'fechaExtracto': max(bancos) if bancos else None, 'fechasPorCuenta': fechas}


_ACTIVIDAD = {'Agricultura': 'agricultura', 'Ganaderia': 'ganaderia', 'Personal': 'estructura', 'Adm. General': 'estructura',
              'Impuestos': 'impuestos', 'Impuestos bancarios': 'impuestos'}


def _actividad_de_compra(id_compra: int) -> tuple[str, str]:
    """Centro de costo con más peso en los renglones de la compra → actividad del simulador."""
    if not id_compra:
        return 'estructura', 'Sin imputar'
    peso = defaultdict(float)
    for r in _rubros_de_compra(id_compra):
        peso[r.get('centroCosto') or 'Sin imputar'] += float(r.get('peso') or 0)
    centro = max(peso, key=peso.get) if peso else 'Sin imputar'
    return _ACTIVIDAD.get(centro, 'estructura'), centro


def comprometido(hoy: date) -> list[dict]:
    from src.features.ordenes_pago import repository as op

    lineas = []
    for f in op.pendientes():
        if f.get('suspendida') or f['estado'] == 'canje':
            continue
        usd = f.get('moneda') == 'Dolares' and f.get('saldoUsd')
        importe = float(f['saldoUsd'] if usd else f['saldo'])
        if importe <= 0:
            continue
        actividad, centro = _actividad_de_compra(f.get('idCompra'))
        vto = _d(f.get('vencimiento')) or hoy
        tarjeta = f['estado'] == 'tarjeta'
        lineas.append({
            'fecha': max(vto, hoy), 'actividad': actividad, 'rubro': centro, 'capa': 'S' if tarjeta else 'C',
            'moneda': 'USD' if usd else 'ARS', 'importe': -importe, 'aCompletar': tarjeta,
            'origen': {'tipo': 'documento', 'tabla': f.get('origen') or 'Compras', 'id': f.get('idCompra') or None,
                       'descripcion': f"{f.get('proveedor') or ''} · {f.get('numero') or ''}".strip(' ·')},
            'formula': ('Se paga con tarjeta: falta el resumen con la fecha y el importe de la cuota' if tarjeta
                        else f"Factura a pagar, vence el {vto:%d/%m/%Y}"),
        })
    for c in op.pagos_en_camino():
        fp = _d(c.get('fechaPago')) or hoy
        lineas.append({
            'fecha': max(fp, hoy), 'actividad': 'pagos', 'rubro': 'Pagos en camino', 'capa': 'C', 'moneda': 'ARS',
            'importe': -float(c['importe']), 'aCompletar': False,
            'origen': {'tipo': 'documento', 'tabla': 'eCheq' if c.get('tipo') == 'echeq' else 'Transferencia',
                       'id': c.get('cheque') or c.get('operacion'), 'archivo': c.get('archivo'),
                       'descripcion': f"{c.get('proveedor') or ''} · {c.get('concepto') or ''}".strip(' ·')},
            'formula': f"{'eCheq' if c.get('tipo') == 'echeq' else 'Transferencia'} emitido, se debita el {fp:%d/%m/%Y}",
        })
    return lineas
