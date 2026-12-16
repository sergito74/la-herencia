"""Rodeo mes a mes (T020): cohortes por categoría desde el último recuento.

Orden de cada mes: mortandad → parición → destete y ventas (machos y hembras sobrantes; refugo) → cambio de categoría.
Paren las vacas (con la preñez) y las vaquillonas preñadas (con la de vaquillonas); las de 2 dientes todavía no.
Los terneros nacidos quedan al pie de la madre hasta el mes de venta: ahí se venden los machos y se retienen las
hembras que hacen falta, que recién entonces pasan a Terneras. Así nadie cambia de categoría con 2 meses.
Los costos ganaderos se calculan con las cabezas de cada mes.
"""

from __future__ import annotations

from datetime import date

from .tiempo import campania_de

MACHOS_VENTA = ('Terneros', 'Novillitos', 'Novillos')
TERNERAS = 'Terneras'
VACAS = ('Vacas', 'Vacas preñadas', 'Vacas 2º servicio')
VAQ_PRENADAS = 'Vaquillonas preñadas'


def _n(x: float, dec: int = 0) -> str:
    t = f'{x:,.{dec}f}'
    return t.replace(',', '\x00').replace('.', ',').replace('\x00', '.')


def _meses(desde: date, hasta: date) -> list[date]:
    out, m = [], date(desde.year, desde.month, 1)
    while m <= hasta:
        out.append(m)
        m = date(m.year + m.month // 12, m.month % 12 + 1, 1)
    return out


def simular(v, rodeo: dict, hoy: date, hasta: date) -> tuple[list[dict], list[dict]]:
    """Devuelve (eventos, tabla). Evento: {fecha, tipo, cabezas, kg, usdKg, campania, formula, aCompletar, clave}.
    Tabla: una fila por mes con las cabezas de cada categoría al cierre del mes."""
    cats = {c['id']: c for c in rodeo['categorias']}
    por_nombre = {c['nombre']: c['id'] for c in rodeo['categorias']}
    stock = {i: float(rodeo['stock'].get(i, 0)) for i in cats}
    vientres_ids = [i for i, c in cats.items() if c['repro'] and c['sexo'] == 'H']
    recria_ids = [i for i, c in cats.items() if not c['repro'] and c['sexo'] == 'H' and c['nombre'] != TERNERAS]
    paren_vacas = [por_nombre[n] for n in VACAS if n in por_nombre]
    paren_vaq = [por_nombre[VAQ_PRENADAS]] if VAQ_PRENADAS in por_nombre else []
    al_pie = {'M': 0.0, 'H': 0.0}  # nacidos que todavía no se destetaron
    eventos, tabla = [], []
    for m in _meses(hoy, hasta):
        c = campania_de(m)
        g = lambda k, d=0: v.get(k, '', c, d) or d  # noqa: E731
        mort = g('gan.mortandad') / 100
        for i in stock:
            stock[i] *= 1 - mort / 12
        # La pérdida de terneros hasta el destete ya está en el % de destete: la mortandad no los toca.
        vientres = sum(stock[i] for i in vientres_ids)
        if m.month == int(g('gan.mes_paricion', 8)):
            vacas, vaq = sum(stock[i] for i in paren_vacas), sum(stock[i] for i in paren_vaq)
            p_vaca, p_vaq, dest = g('gan.prenez') / 100, g('gan.prenez_vaquillona', g('gan.prenez')) / 100, g('gan.destete') / 100
            nacidos = (vacas * p_vaca + vaq * p_vaq) * dest
            al_pie['M'] += nacidos / 2
            al_pie['H'] += nacidos / 2
            eventos.append({'fecha': m, 'tipo': 'nacimiento', 'cabezas': nacidos, 'campania': c,
                            'formula': f'({_n(vacas)} vacas × {_n(p_vaca * 100)} % + {_n(vaq)} vaquillonas preñadas × '
                                       f'{_n(p_vaq * 100)} %) × {_n(dest * 100)} % destete = {_n(nacidos)} terneros'})
        if m.month == int(g('gan.mes_ternero', 4)) and m >= hoy.replace(day=1):
            pt, kt = g('gan.precio_ternero'), g('gan.peso_ternero')
            if 'Terneros' in por_nombre:
                stock[por_nombre['Terneros']] += al_pie['M']
            if TERNERAS in por_nombre:
                stock[por_nombre[TERNERAS]] += al_pie['H']
            al_pie = {'M': 0.0, 'H': 0.0}
            machos = {n: stock[por_nombre[n]] for n in MACHOS_VENTA if n in por_nombre and stock[por_nombre[n]] >= 0.5}
            for n, cab in machos.items():
                kg = kt if n == 'Terneros' else float(cats[por_nombre[n]]['peso'] or kt)
                eventos.append({'fecha': m.replace(day=15), 'tipo': 'venta', 'rubro': 'Venta de terneros' if n == 'Terneros' else 'Venta de novillos',
                                'cabezas': cab, 'kg': kg, 'usdKg': pt, 'campania': c, 'clave': 'gan.precio_ternero',
                                'formula': f'{_n(cab)} {n.lower()} × {_n(kg)} kg × us$ {_n(pt, 2)}/kg'})
                stock[por_nombre[n]] = 0
            if TERNERAS in por_nombre:
                meta = g('gan.meta_vientres')
                recria = sum(stock[i] for i in recria_ids)
                # Lo que se retiene entra como vientre en unos 2 años: se cubre la reposición de esos 2 años.
                reposicion = vientres * (g('gan.refugo') / 100 + mort) * 2
                retener = max(0.0, min(stock[por_nombre[TERNERAS]], reposicion + meta - vientres - recria))
                sobran = stock[por_nombre[TERNERAS]] - retener
                if sobran >= 0.5:
                    eventos.append({'fecha': m.replace(day=15), 'tipo': 'venta', 'rubro': 'Venta de terneras', 'cabezas': sobran,
                                    'kg': kt, 'usdKg': pt, 'campania': c, 'clave': 'gan.meta_vientres',
                                    'formula': f'{_n(sobran)} terneras × {_n(kt)} kg × us$ {_n(pt, 2)}/kg; se retienen {_n(retener)} '
                                               f'(reposición {_n(reposicion)} y meta de {_n(meta)} vientres con {_n(vientres)} '
                                               f'vientres y {_n(recria)} hembras en recría)'})
                stock[por_nombre[TERNERAS]] = retener
        if m.month == int(g('gan.mes_vaca', 6)) and m >= hoy.replace(day=1):
            refugo, pv, kv = g('gan.refugo') / 100, g('gan.precio_vaca'), g('gan.peso_vaca')
            for n in VACAS:
                if n in por_nombre and stock[por_nombre[n]] >= 0.5 and refugo:
                    cab = stock[por_nombre[n]] * refugo
                    stock[por_nombre[n]] -= cab
                    eventos.append({'fecha': m.replace(day=15), 'tipo': 'venta', 'rubro': 'Venta de refugo', 'cabezas': cab,
                                    'kg': kv, 'usdKg': pv, 'campania': c, 'clave': 'gan.refugo',
                                    'aCompletar': (v.fila('gan.refugo', '', c) or {}).get('origen') == 'a_completar',
                                    'formula': f'{_n(cab)} {n.lower()} ({_n(refugo * 100)} % refugo) × {_n(kv)} kg × us$ {_n(pv, 2)}/kg'})
        if m.month == int(g('gan.mes_vaca', 6)) and m >= hoy.replace(day=1) and 'Toros' in por_nombre and g('gan.toros_pct'):
            i_t = por_nombre['Toros']
            vientres = sum(stock[i] for i in vientres_ids)
            meta_t = vientres * g('gan.toros_pct') / 100
            dif = stock[i_t] - meta_t
            if dif >= 1:
                kg_t = float(cats[i_t].get('peso') or 650)
                eventos.append({'fecha': m.replace(day=15), 'tipo': 'venta', 'rubro': 'Venta de refugo', 'cabezas': dif,
                                'kg': kg_t, 'usdKg': g('gan.precio_vaca'), 'campania': c, 'clave': 'gan.toros_pct',
                                'aCompletar': (v.fila('gan.toros_pct', '', c) or {}).get('origen') == 'a_completar',
                                'formula': f'{_n(dif)} toros de más ({_n(stock[i_t])} para {_n(vientres)} vientres al '
                                           f'{_n(g("gan.toros_pct"), 1)} %) × {_n(kg_t)} kg × us$ {_n(g("gan.precio_vaca"), 2)}/kg'})
                stock[i_t] = meta_t
            elif dif <= -1 and g('gan.precio_toro'):
                eventos.append({'fecha': m.replace(day=15), 'tipo': 'compra', 'rubro': 'Compra de toros', 'cabezas': -dif,
                                'usdCab': g('gan.precio_toro'), 'campania': c, 'clave': 'gan.precio_toro',
                                'aCompletar': (v.fila('gan.precio_toro', '', c) or {}).get('origen') == 'a_completar',
                                'formula': f'{_n(-dif)} toros que faltan para {_n(vientres)} vientres × us$ {_n(g("gan.precio_toro"))}'})
                stock[i_t] = meta_t
        if m.month == int(g('gan.mes_cambio', 10)):
            nuevo = {i: 0.0 for i in stock}
            for i, cab in stock.items():
                destino = cats[i]['sig'] if cats[i]['sig'] in nuevo else i
                nuevo[destino] += cab
            stock = nuevo
        total = sum(stock.values()) + al_pie['M'] + al_pie['H']
        eventos.append({'fecha': m.replace(day=15), 'tipo': 'costo', 'cabezas': total, 'campania': c})
        tabla.append({'mes': f'{m.year}-{m.month:02d}', 'campania': c, 'total': round(total, 1),
                      'vientres': round(sum(stock[i] for i in vientres_ids), 1),
                      'categorias': {**{cats[i]['nombre']: round(x, 1) for i, x in stock.items() if x >= 0.05},
                                     **({'Terneros al pie': round(al_pie['M'] + al_pie['H'], 1)} if al_pie['M'] + al_pie['H'] >= 0.05 else {})}})
    return eventos, tabla
