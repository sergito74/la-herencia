"""Riesgo por escenario (FR-032, FR-033): granizo por lote, sequía en todo el campo e inundación, y el seguro de granizo.

- Granizo: baja la venta del lote en el % de daño. Si el lote está asegurado, la indemnización es
  suma por ha × ha × (daño − franquicia), con tope en la suma, y se cobra a los días de la póliza.
- Sequía: baja el rinde de todos los lotes y, con su % de pasto, los kilos de hacienda vendidos de esa campaña. Sin seguro.
- Inundación: un % de las ha del lote no se siembra; se pierde su venta y solo se gasta la parte del costo ya gastada.
  Sin seguro; la prima se paga solo por lo sembrado.
- La prima se cuenta una sola vez: en la fecha de pago (contado) o en el mes de cosecha (a cosecha o canje).
"""

from __future__ import annotations

from datetime import date, timedelta

from src.features.estimador_costos.informe_aseguradora import suma_asegurada_ha

TIPOS = {'granizo': 'Granizo', 'sequia': 'Sequía', 'inundacion': 'Inundación'}


def _n(x: float, dec: int = 0) -> str:
    t = f'{x:,.{dec}f}'
    return t.replace(',', '\x00').replace('.', ',').replace('\x00', '.')


def lote_de(ambito: str) -> str:
    return dict(p.split('=') for p in ambito.split(';') if '=' in p).get('lote', '')


def cultivo_de(ambito: str) -> str:
    return dict(p.split('=') for p in ambito.split(';') if '=' in p).get('cultivo', '')


def _del(eventos, tipo, c, lote=None):
    return [e for e in eventos if e['tipo'] == tipo and e['campania'] == c
            and (lote is None or not e['ambito'] or lote_de(e['ambito']) == lote)]


def factor_venta(eventos: list[dict], c: str, ambito: str, fina: bool = False) -> tuple[float, list[str]]:
    """Lo que queda de la venta del lote y el texto de cada evento que la baja. La sequía de verano no toca la fina."""
    lote, f, txt = lote_de(ambito), 1.0, []
    for tipo in ('inundacion', 'granizo') + (() if fina else ('sequia',)):
        for e in _del(eventos, tipo, c, lote):
            p = min(max(e['porcentaje'] or 0, 0), 100)
            if p:
                f *= 1 - p / 100
                txt.append(f"{TIPOS[tipo].lower()} {_n(p, 0)} %")
    return f, txt


def ha_sin_costo(eventos: list[dict], v, c: str) -> float:
    """Ha inundadas cuyo costo no se llega a gastar."""
    total = 0.0
    for amb in v.ambitos('agri.ha'):
        ha = v.get('agri.ha', amb, c, 0) or 0
        for e in _del(eventos, 'inundacion', c, lote_de(amb)):
            gastado = float((e.get('detalle') or {}).get('gastado', 0) or 0)
            total += ha * (e['porcentaje'] or 0) / 100 * (1 - gastado / 100)
    return total


def factor_hacienda(eventos: list[dict], c: str) -> float:
    f = 1.0
    for e in _del(eventos, 'sequia', c):
        f *= 1 - float((e.get('detalle') or {}).get('pasto', 0) or 0) / 100
    return f


def seguros(v, polizas: list[dict], eventos: list[dict], hoy: date, fecha_venta) -> list[dict]:
    """Prima e indemnización de cada póliza (líneas en us$, sin convertir)."""
    out = []
    for p in polizas:
        c = p['campania']
        lotes = {x.strip() for x in (p['lotes'] or '').split(',') if x.strip()}
        suma_ha = float(p['sumaHaUsd'] or 0) if p.get('sumaHaUsd') else suma_asegurada_ha(p.get('costoCultivoHa'))
        asegurados = []
        for amb in v.ambitos('agri.ha'):
            if cultivo_de(amb) != str(p['cultivo']) or (lotes and lote_de(amb) not in lotes):
                continue
            ha = v.get('agri.ha', amb, c, 0) or 0
            inund = sum((e['porcentaje'] or 0) for e in _del(eventos, 'inundacion', c, lote_de(amb)))
            sembradas = ha * max(1 - inund / 100, 0)
            if sembradas:
                asegurados.append((amb, sembradas))
        if not asegurados:
            continue
        ha_tot = sum(h for _, h in asegurados)
        prima = suma_ha * ha_tot * float(p['tasaPct']) / 100
        detalle = f'{_n(ha_tot, 1)} ha × us$ {_n(suma_ha)}/ha × {_n(float(p["tasaPct"]), 2)} % de prima'
        if p['formaPago'] == 'canje' and p.get('canjeTHa'):
            precio = v.get('agri.precio', f"cultivo={p['cultivo']}", c, 0) or 0
            prima = float(p['canjeTHa']) * ha_tot * precio
            detalle = f'{_n(ha_tot, 1)} ha × {_n(float(p["canjeTHa"]), 3)} t/ha × us$ {_n(precio)}/t de canje'
        elif p['formaPago'] == 'cosecha' and p.get('recargoPct'):
            prima *= 1 + float(p['recargoPct']) / 100
            detalle += f' + {_n(float(p["recargoPct"]), 2)} % de recargo por pagar a cosecha'
        incluida = (v.get('agri.seguro_ha', '', c, 0) or 0) * ha_tot  # el costo por ha ya trae el seguro de siempre
        nombre = (v.fila('agri.precio', f"cultivo={p['cultivo']}", c) or {}).get('ambitoTexto', 'cultivo')
        if p['formaPago'] == 'contado' and p.get('fechaPago'):
            f_prima = p['fechaPago']
        else:
            f_prima = fecha_venta(str(p['cultivo']), nombre, c)
        origen = {'tipo': 'poliza', 'id': p['id']}
        if f_prima and f_prima >= hoy:
            out.append({'fecha': f_prima, 'actividad': 'agricultura', 'rubro': 'Seguro de granizo', 'capa': 'S', 'moneda': 'USD',
                        'importe': -(prima - incluida), 'origen': origen,
                        'aCompletar': bool(p.get('tasaACompletar') or not suma_ha),
                        'formula': f'{nombre} {c}: {detalle}'
                                   + (f', menos us$ {_n(incluida)} que el costo por ha ya trae' if incluida else '')})
        franq = float(p['franquiciaPct'] or 0)
        deducible = (p.get('tipoFranquicia') or 'deducible') == 'deducible'
        inicio = p.get('inicioCobertura')
        cosecha = fecha_venta(str(p['cultivo']), nombre, c)
        for amb, ha in asegurados:
            cobrado = 0.0  # % de la suma ya pagado en el lote: entre todos los granizos no pasa del 100 %
            for e in sorted(_del(eventos, 'granizo', c, lote_de(amb)), key=lambda e: e.get('fecha') or date.max):
                dano = e['porcentaje'] or 0
                # deducible: se cobra el daño menos la franquicia; no deducible: si la supera, se cobra todo el daño
                pct = min(max(dano - franq, 0) if deducible else (dano if dano > franq else 0), 100 - cobrado)
                if not pct or not e.get('fecha') or (cosecha and e['fecha'] > cosecha) or (inicio and e['fecha'] < inicio):
                    continue  # sin daño indemnizable, o el granizo cae fuera de la cobertura
                cobrado += pct
                indem = suma_ha * ha * pct / 100
                f = e['fecha'] + timedelta(days=int(p['dias'] or 45))
                if f >= hoy:
                    texto = (v.fila('agri.ha', amb, c) or {}).get('ambitoTexto', '').split(' · ')[0] or 'Lote'
                    out.append({'fecha': f, 'actividad': 'agricultura', 'rubro': 'Indemnización de seguro', 'capa': 'S', 'moneda': 'USD',
                                'importe': indem, 'origen': origen, 'aCompletar': False,
                                'formula': f'{texto}: {_n(ha, 1)} ha × us$ {_n(suma_ha)}/ha × ({_n(dano, 0)} % de daño' + (f' − {_n(franq, 0)} % de franquicia)' if deducible else ', franquicia no deducible superada)')})
    return out
