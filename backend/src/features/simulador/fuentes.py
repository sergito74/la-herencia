"""Lo REAL y lo COMPROMETIDO que el simulador lee del sistema (FR-001, FR-005, FR-005b). Solo lectura.

- Saldo inicial: cada cuenta a su último extracto cargado + FIMA a su última valuación (flujo de caja).
- Comprometido: facturas "a pagar" (Facturas a pagar), pagos en camino (eCheqs y transferencias ya emitidos, a su
  fecha de pago). Una factura cubierta por un pago en camino ya viene descontada en Facturas a pagar (una sola vez).
- Tarjetas: cada resumen que vence desde hoy entra por lo que le falta pagar (líneas + cargos − pagos) a su vencimiento;
  un resumen cargado sin líneas se estima con la mediana de los anteriores ("a completar"). Las facturas que se pagan
  con tarjeta y todavía no están en un resumen van al vencimiento estimado del próximo resumen de la tarjeta que usa
  ese proveedor. El canje se paga con grano y no sale de la caja.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime

import statistics

from src.db.connection import fetch_all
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
    tarjetas = _tarjetas()
    lineas += _resumenes_a_pagar(hoy, tarjetas)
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
        if tarjeta:
            linea = _factura_con_tarjeta(f, importe, usd, actividad, centro, hoy, tarjetas)
            if linea:
                lineas.append(linea)
            continue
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


CARGOS = ('ImpuestoSellos', 'GastosAdmin', 'MantCuenta', 'RenovAnual', 'PromocionBNA', 'IntFinanc', 'IntCompens',
          'IVA105', 'PercepIVA105', 'IVA21', 'PercepIVA21', 'PercepIIBB', 'AjusteResAnterior')


def _tarjetas() -> dict:
    """Resúmenes de las tarjetas activas con su total (líneas + cargos) y lo pagado, más qué tarjeta usa cada proveedor."""
    cargos = ' + '.join(f'ISNULL(r.[{c}],0)' for c in CARGOS)
    res = fetch_all(f"""
        SELECT r.IdResumen id, r.IdTarjeta tarjeta, t.TarjetaNombre nombre, r.FechaCierre cierre, r.FechaVencimiento vto,
               (SELECT COUNT(*) FROM dbo.Tarjetas_Resumenes_Lineas l WHERE l.IdResumen=r.IdResumen) lineas,
               ISNULL((SELECT SUM(l.Importe) FROM dbo.Tarjetas_Resumenes_Lineas l WHERE l.IdResumen=r.IdResumen),0) + {cargos} total,
               ISNULL((SELECT SUM(p.Importe) FROM dbo.Tarjetas_Resumenes_Pagos p WHERE p.IdResumen=r.IdResumen),0) pagado
        FROM dbo.Tarjetas_Resumenes r JOIN dbo.Tarjetas t ON t.IdTarjeta=r.IdTarjeta
        WHERE t.Activa=1 AND r.FechaVencimiento IS NOT NULL ORDER BY r.FechaVencimiento""")
    uso = fetch_all("""SELECT l.IdContacto contacto, r.IdTarjeta tarjeta, COUNT(*) n, MAX(r.FechaVencimiento) ult
                       FROM dbo.Tarjetas_Resumenes_Lineas l JOIN dbo.Tarjetas_Resumenes r ON r.IdResumen=l.IdResumen
                       WHERE l.IdContacto IS NOT NULL GROUP BY l.IdContacto, r.IdTarjeta""")
    preferida: dict[int, int] = {}
    for u in sorted(uso, key=lambda u: (u['n'], _d(u['ult']))):
        preferida[u['contacto']] = u['tarjeta']
    compras = fetch_all("""SELECT l.IdContacto contacto, l.Importe importe, l.FechaCompra f, r.FechaVencimiento vto
                           FROM dbo.Tarjetas_Resumenes_Lineas l JOIN dbo.Tarjetas_Resumenes r ON r.IdResumen=l.IdResumen
                           WHERE l.FechaCompra >= DATEADD(year, -1, GETDATE())""")
    return {'resumenes': [{**r, 'cierre': _d(r['cierre']), 'vto': _d(r['vto']), 'total': float(r['total']),
                           'pagado': float(r['pagado'])} for r in res],
            'preferida': preferida, 'compras': compras}


def _resumenes_a_pagar(hoy: date, t: dict) -> list[dict]:
    out = []
    for r in t['resumenes']:
        if r['vto'] < hoy:
            continue
        href = f"/finanzas/tarjetas/resumenes/{r['id']}/editar"
        if r['lineas']:
            falta = round(r['total'] - r['pagado'], 2)
            if falta <= 0:
                continue
            out.append({'fecha': r['vto'], 'actividad': 'estructura', 'rubro': 'Tarjetas de crédito', 'capa': 'C',
                        'moneda': 'ARS', 'importe': -falta, 'aCompletar': False,
                        'origen': {'tipo': 'documento', 'tabla': 'Resumen', 'id': r['id'], 'href': href,
                                   'descripcion': f"Resumen {r['nombre']} · cierre {r['cierre']:%d/%m/%Y}"},
                        'formula': f"Resumen de tarjeta, vence el {r['vto']:%d/%m/%Y}"})
            continue
        anteriores = [x['total'] for x in t['resumenes'] if x['tarjeta'] == r['tarjeta'] and x['lineas'] and x['total'] > 0][-6:]
        if not anteriores:
            continue
        estimado = statistics.median(anteriores)
        out.append({'fecha': r['vto'], 'actividad': 'estructura', 'rubro': 'Tarjetas de crédito', 'capa': 'S',
                    'moneda': 'ARS', 'importe': -estimado, 'aCompletar': True,
                    'origen': {'tipo': 'documento', 'tabla': 'Resumen', 'id': r['id'], 'href': href,
                               'descripcion': f"Resumen {r['nombre']} · cierre {r['cierre']:%d/%m/%Y}"},
                    'formula': f"Falta cargar las compras del resumen: se estima con la mediana de los últimos {len(anteriores)}"})
    return out


def _proximo_vencimiento(t: dict, tarjeta: int, desde: date) -> tuple[date, str] | None:
    """Vencimiento del primer resumen que cierra después de la compra: el cargado o, si no, el último + meses."""
    propios = [r for r in t['resumenes'] if r['tarjeta'] == tarjeta and r['cierre']]
    if not propios:
        return None
    for r in propios:
        if r['cierre'] >= desde:
            return r['vto'], r['nombre']
    ult = propios[-1]
    cierre, vto, k = ult['cierre'], ult['vto'], 0
    while cierre < desde:
        k += 1
        cierre = _mas_meses(ult['cierre'], k)
        vto = _mas_meses(ult['vto'], k)
    return vto, ult['nombre']


def _mas_meses(d: date, k: int) -> date:
    m = d.month - 1 + k
    y, m = d.year + m // 12, m % 12 + 1
    for dia in (d.day, 30, 29, 28):
        try:
            return date(y, m, dia)
        except ValueError:
            continue
    return date(y, m, 28)


def _factura_con_tarjeta(f: dict, importe: float, usd: bool, actividad: str, centro: str, hoy: date, t: dict) -> dict | None:
    fecha = _d(f.get('fecha')) or hoy
    # Si la compra ya está en un resumen, la cuenta el resumen (o ya se pagó): no se suma dos veces.
    for c in t['compras']:
        if c['contacto'] == f['idContacto'] and abs(float(c['importe']) - importe) <= 1 and abs((_d(c['f']) - fecha).days) <= 10:
            return None
    tarjeta = t['preferida'].get(f['idContacto'])
    prox = _proximo_vencimiento(t, tarjeta, max(fecha, hoy)) if tarjeta else None
    base = {'actividad': actividad, 'rubro': centro, 'moneda': 'USD' if usd else 'ARS', 'importe': -importe,
            'origen': {'tipo': 'documento', 'tabla': f.get('origen') or 'Compras', 'id': f.get('idCompra') or None,
                       'descripcion': f"{f.get('proveedor') or ''} · {f.get('numero') or ''}".strip(' ·')}}
    if prox:
        return {**base, 'fecha': max(prox[0], hoy), 'capa': 'C', 'aCompletar': False,
                'formula': f"Se paga con la {prox[1]}: entra en el resumen que vence el {prox[0]:%d/%m/%Y}"}
    return {**base, 'fecha': hoy, 'capa': 'S', 'aCompletar': True,
            'formula': 'Se paga con tarjeta: no se sabe con cuál, falta el resumen con la fecha'}
