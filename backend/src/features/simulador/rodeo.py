"""Rodeo mes a mes (T020): cohortes por categoría desde el último recuento.

Orden de cada mes: mortandad → parición → destete y ventas (machos y hembras sobrantes) → recría → compras →
refugo y toros → cambio de categoría (inicio del servicio).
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
ENTORADAS = 'Vaquillonas 2 dientes'          # vaquillonas en servicio: paren en la parición siguiente
RECRIA_HEMBRAS = ('Terneras 15 meses', 'Vaquillonas 1-2')
COMPRA_VAQUILLONAS = 'Compra de vaquillonas preñadas'  # inversión en vientres: fuera del resultado
EV_AL_PIE = 0.25
EV_VAQ_GORDA = 0.6


def _norm(nombre: str) -> str:
    return str(nombre).lower().replace('°', 'º').strip()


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
    Tabla: una fila por mes con las cabezas de cada categoría al cierre del mes y los EV.

    Hembras: la ternera retenida entra en servicio a la edad de primer servicio (15 o 27 meses) en el mes de cambio
    (inicio del servicio) y pare en la parición siguiente con la preñez de vaquillonas; las vacías se venden.
    Vacas: paren con la preñez; en el mes de refugo se venden las vacías del tacto más el refugo por edad."""
    cats = {c['id']: c for c in rodeo['categorias']}
    por_nombre = {_norm(c['nombre']): c['id'] for c in rodeo['categorias']}
    idn = lambda n: por_nombre.get(_norm(n))  # noqa: E731
    stock = {i: float(rodeo['stock'].get(i, 0)) for i in cats}
    vientres_ids = [i for i, c in cats.items() if c['repro'] and c['sexo'] == 'H']
    vacas_ids = [idn(n) for n in VACAS if idn(n)]
    recria_ids = [idn(n) for n in RECRIA_HEMBRAS if idn(n)]
    i_ent, i_vqp, i_v2 = idn(ENTORADAS), idn(VAQ_PRENADAS), idn('Vacas 2º servicio')
    i_ta, i_t15, i_ro = idn(TERNERAS), idn('Terneras 15 meses'), idn('Terneros')
    al_pie = {'M': 0.0, 'H': 0.0}  # nacidos que todavía no se destetaron
    tactadas = False  # vacías del tacto ya vendidas: en la parición paren todas las que quedan
    eventos, tabla = [], []
    # Ciclo completo: cada tanda de destete engorda hasta el peso de venta (machos como novillos, hembras que sobran como
    # vaquillonas gordas). Los machos que ya están en el campo arrancan con el peso de su categoría.
    tandas: list[dict] = []
    c0 = campania_de(hoy)
    if int(v.get('gan.ciclo', '', c0, 0) or 0):
        for n in MACHOS_VENTA:
            i = idn(n)
            if i and stock[i] >= 0.5:
                tandas.append({'sexo': 'M', 'cab': stock[i], 'kg': float(cats[i].get('peso') or v.get('gan.peso_ternero', '', c0, 185) or 185)})
    for m in _meses(hoy, hasta):
        c = campania_de(m)
        g = lambda k, d=0: v.get(k, '', c, d) or d  # noqa: E731
        ac = lambda k: (v.fila(k, '', c) or {}).get('origen') == 'a_completar'  # noqa: E731
        venta = m >= hoy.replace(day=1)
        mort = g('gan.mortandad') / 100
        p_vaca, p_vaq = g('gan.prenez') / 100, g('gan.prenez_vaquillona', g('gan.prenez')) / 100
        edad = g('gan.edad_servicio', 27)
        for i in stock:
            stock[i] *= 1 - mort / 12
        for t in tandas:
            t['cab'] *= 1 - mort / 12
            t['kg'] += g('gan.kg_dia_recria', 0.65) * 30.4 if t['sexo'] == 'M' else g('gan.kg_dia_vaq', 0.6) * 30.4
        # La pérdida de terneros hasta el destete ya está en el % de destete: la mortandad no los toca.
        if m.month == int(g('gan.mes_paricion', 8)):
            vacas = sum(stock[i] for i in vacas_ids)
            ent = stock[i_ent] if i_ent else 0.0
            vqp = stock[i_vqp] if i_vqp else 0.0
            dest = g('gan.destete') / 100
            p_par = 1.0 if tactadas else p_vaca
            tactadas = False
            nacidos = (vacas * p_par + ent * p_vaq + vqp) * dest
            al_pie['M'] += nacidos / 2
            al_pie['H'] += nacidos / 2
            eventos.append({'fecha': m, 'tipo': 'nacimiento', 'cabezas': nacidos, 'campania': c,
                            'formula': f'({_n(vacas)} vacas × {_n(p_par * 100)} % + {_n(ent)} vaquillonas en servicio × '
                                       f'{_n(p_vaq * 100)} % + {_n(vqp)} vaquillonas preñadas) × {_n(dest * 100)} % destete = '
                                       f'{_n(nacidos)} terneros'})
            # Las que parieron pasan a vacas de 2º servicio; las vaquillonas vacías se venden.
            destino = i_v2 or (vacas_ids[0] if vacas_ids else None)
            if destino:
                stock[destino] += ent * p_vaq + vqp
            if i_vqp:
                stock[i_vqp] = 0.0
            if i_ent:
                stock[i_ent] = 0.0
                vacias = ent * (1 - p_vaq)
                if vacias >= 0.5 and venta:
                    kv = float(cats[i_ent].get('peso') or g('gan.peso_vaca'))
                    eventos.append({'fecha': m.replace(day=15), 'tipo': 'venta', 'rubro': 'Venta de vaquillonas vacías',
                                    'cabezas': vacias, 'kg': kv, 'usdKg': g('gan.precio_vaca'), 'campania': c,
                                    'clave': 'gan.prenez_vaquillona', 'aCompletar': ac('gan.prenez_vaquillona'),
                                    'formula': f'{_n(vacias)} vaquillonas vacías ({_n(ent)} en servicio × {_n((1 - p_vaq) * 100)} %) × '
                                               f'{_n(kv)} kg × us$ {_n(g("gan.precio_vaca"), 2)}/kg'})
        ciclo = int(g('gan.ciclo', 0))
        mes_t = int(g('gan.mes_ternero', 4))
        if m.month == mes_t and venta:
            pt, kt = g('gan.precio_ternero'), g('gan.peso_ternero')
            if i_ro:
                stock[i_ro] += al_pie['M']
            if i_ta:
                stock[i_ta] += al_pie['H']
            if ciclo and al_pie['M'] >= 0.5:
                tandas.append({'sexo': 'M', 'cab': al_pie['M'], 'kg': kt})
            al_pie = {'M': 0.0, 'H': 0.0}
            if not ciclo:  # cría: los machos se venden al destete
                for n in MACHOS_VENTA:
                    i = idn(n)
                    if not i or stock[i] < 0.5:
                        continue
                    kg = kt if n == 'Terneros' else float(cats[i]['peso'] or kt)
                    eventos.append({'fecha': m.replace(day=15), 'tipo': 'venta',
                                    'rubro': 'Venta de terneros' if n == 'Terneros' else 'Venta de novillos',
                                    'cabezas': stock[i], 'kg': kg, 'usdKg': pt, 'campania': c, 'clave': 'gan.precio_ternero',
                                    'formula': f'{_n(stock[i])} {n.lower()} × {_n(kg)} kg × us$ {_n(pt, 2)}/kg'})
                    stock[i] = 0
            if i_ta:
                meta = g('gan.meta_vientres')
                vientres = sum(stock[i] for i in vientres_ids)
                recria = sum(stock[i] for i in recria_ids)
                anios = 1 if edad <= 15 else 2
                perdida = g('gan.refugo') / 100 + (1 - p_vaca) + mort
                # Vientres que hacen falta cuando estas terneras entren en servicio: la meta más lo que se va hasta entonces.
                faltan = meta + vientres * perdida * anios - vientres
                retener = max(0.0, min(stock[i_ta], faltan / (p_vaq or 1) - recria))
                sobran = stock[i_ta] - retener
                if sobran >= 0.5 and ciclo:
                    tandas.append({'sexo': 'H', 'cab': sobran, 'kg': g('gan.peso_ternera', kt)})
                elif sobran >= 0.5:
                    pa, ka = g('gan.precio_ternera', pt), g('gan.peso_ternera', kt)
                    eventos.append({'fecha': m.replace(day=15), 'tipo': 'venta', 'rubro': 'Venta de terneras', 'cabezas': sobran,
                                    'kg': ka, 'usdKg': pa, 'campania': c, 'clave': 'gan.meta_vientres',
                                    'formula': f'{_n(sobran)} terneras × {_n(ka)} kg × us$ {_n(pa, 2)}/kg; se retienen {_n(retener)} '
                                               f'para la meta de {_n(meta)} vientres (hoy {_n(vientres)} y {_n(recria)} hembras en recría; '
                                               f'se reponen {_n(perdida * 100, 1)} % por año entre refugo, vacías y mortandad)'})
                stock[i_ta] = retener
        if venta:  # tandas que llegaron al peso de venta
            for t in [t for t in tandas if t['kg'] >= (g('gan.peso_novillo', 430) if t['sexo'] == 'M' else g('gan.peso_vaq_gorda', 335))]:
                tandas.remove(t)
                if t['cab'] < 0.5:
                    continue
                if t['sexo'] == 'M':
                    precio, rubro, clave, nombre = g('gan.precio_novillo') or g('gan.precio_ternero'), 'Venta de novillos', 'gan.precio_novillo', 'novillos'
                    quedan = t['cab']
                    for n in ('Novillos', 'Novillitos', 'Terneros'):
                        i = idn(n)
                        if i and quedan > 0:
                            baja = min(stock[i], quedan)
                            stock[i] -= baja
                            quedan -= baja
                else:
                    precio, rubro, clave, nombre = g('gan.precio_vaq_gorda') or g('gan.precio_vaca'), 'Venta de vaquillonas gordas', 'gan.precio_vaq_gorda', 'vaquillonas gordas'
                dias = 'gan.kg_dia_recria' if t['sexo'] == 'M' else 'gan.kg_dia_vaq'
                eventos.append({'fecha': m.replace(day=15), 'tipo': 'venta', 'rubro': rubro, 'cabezas': t['cab'], 'kg': t['kg'],
                                'usdKg': precio, 'campania': c, 'clave': clave, 'aCompletar': ac(dias),
                                'formula': f"{_n(t['cab'])} {nombre} × {_n(t['kg'])} kg (engorde a {_n(g(dias, 0.6), 2)} kg/día) "
                                           f"× us$ {_n(precio, 2)}/kg"})
        if m.month == int(g('gan.mes_compra_vaq', 4)) and venta and g('gan.compra_vaquillonas') and i_vqp:
            cab, pv_q = g('gan.compra_vaquillonas'), g('gan.precio_vaquillona')
            stock[i_vqp] += cab
            eventos.append({'fecha': m.replace(day=15), 'tipo': 'compra', 'rubro': COMPRA_VAQUILLONAS, 'cabezas': cab,
                            'usdCab': pv_q, 'campania': c, 'clave': 'gan.compra_vaquillonas', 'aCompletar': ac('gan.precio_vaquillona'),
                            'formula': f'{_n(cab)} vaquillonas preñadas × us$ {_n(pv_q)}'})
        if m.month == int(g('gan.mes_vaca', 6)) and venta:
            edad_r, pv, kv = g('gan.refugo') / 100, g('gan.precio_vaca'), g('gan.peso_vaca')
            tasa = min(edad_r + (1 - p_vaca), 1)
            tactadas = True
            for i in vacas_ids:
                if stock[i] >= 0.5 and tasa:
                    cab = stock[i] * tasa
                    stock[i] -= cab
                    eventos.append({'fecha': m.replace(day=15), 'tipo': 'venta', 'rubro': 'Venta de refugo', 'cabezas': cab,
                                    'kg': kv, 'usdKg': pv, 'campania': c, 'clave': 'gan.refugo', 'aCompletar': ac('gan.refugo'),
                                    'formula': f'{_n(cab)} {cats[i]["nombre"].lower()} ({_n(edad_r * 100)} % por edad + '
                                               f'{_n((1 - p_vaca) * 100)} % vacías) × {_n(kv)} kg × us$ {_n(pv, 2)}/kg'})
            i_t = idn('Toros')
            if i_t and g('gan.toros_pct'):
                vientres = sum(stock[i] for i in vientres_ids)
                meta_t = vientres * g('gan.toros_pct') / 100
                rep = min(stock[i_t], meta_t) * (v.get('gan.toros_reposicion', '', c, 20) or 0) / 100  # toros viejos que se cambian
                vender, comprar = max(stock[i_t] - meta_t, 0) + rep, max(meta_t - stock[i_t], 0) + rep
                kg_t = float(cats[i_t].get('peso') or 650)
                if vender >= 0.5:
                    eventos.append({'fecha': m.replace(day=15), 'tipo': 'venta', 'rubro': 'Venta de refugo', 'cabezas': vender,
                                    'kg': kg_t, 'usdKg': pv, 'campania': c, 'clave': 'gan.toros_pct', 'aCompletar': ac('gan.toros_pct'),
                                    'formula': f'{_n(vender)} toros ({_n(stock[i_t])} para {_n(vientres)} vientres al '
                                               f'{_n(g("gan.toros_pct"), 1)} %, con {_n(v.get("gan.toros_reposicion", "", c, 20) or 0)} % de reposición) '
                                               f'× {_n(kg_t)} kg × us$ {_n(pv, 2)}/kg'})
                if comprar >= 0.5 and g('gan.precio_toro'):
                    eventos.append({'fecha': m.replace(day=15), 'tipo': 'compra', 'rubro': 'Compra de toros', 'cabezas': comprar,
                                    'usdCab': g('gan.precio_toro'), 'campania': c, 'clave': 'gan.precio_toro', 'aCompletar': ac('gan.precio_toro'),
                                    'formula': f'{_n(comprar)} toros para {_n(vientres)} vientres × us$ {_n(g("gan.precio_toro"))}'})
                stock[i_t] = meta_t
        if m.month == int(g('gan.mes_cambio', 10)):
            nuevo = {i: 0.0 for i in stock}
            for i, cab in stock.items():
                if i == i_ta:
                    destino = i_ent if edad <= 15 and i_ent else (i_t15 or i_ent or i)
                elif i in recria_ids:
                    destino = i_ent or i  # entran en servicio
                elif i in (i_ent, i_vqp):
                    destino = i  # paren en la parición siguiente
                else:
                    destino = cats[i]['sig'] if cats[i]['sig'] in nuevo else i
                nuevo[destino] += cab
            stock = nuevo
        total = sum(stock.values()) + al_pie['M'] + al_pie['H'] + sum(t['cab'] for t in tandas if t['sexo'] == 'H')
        gordas = sum(t['cab'] for t in tandas if t['sexo'] == 'H')
        ev = (sum(stock[i] * float(cats[i].get('ev') or 1) for i in stock) + (al_pie['M'] + al_pie['H']) * EV_AL_PIE
              + gordas * EV_VAQ_GORDA)
        eventos.append({'fecha': m.replace(day=15), 'tipo': 'costo', 'cabezas': total, 'campania': c})
        tabla.append({'mes': f'{m.year}-{m.month:02d}', 'campania': c, 'total': round(total, 1), 'ev': round(ev, 1),
                      'vientres': round(sum(stock[i] for i in vientres_ids), 1),
                      'categorias': {**{cats[i]['nombre']: round(x, 1) for i, x in stock.items() if x >= 0.05},
                                     **({'Terneros al pie': round(al_pie['M'] + al_pie['H'], 1)} if al_pie['M'] + al_pie['H'] >= 0.05 else {})}})
    return eventos, tabla
