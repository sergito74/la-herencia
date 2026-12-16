"""Motor puro del simulador (sin base de datos): de parámetros + saldo + compromisos a líneas, saldo y quiebre.

Todo se calcula en us$ (B12): lo que se paga en pesos se proyecta en pesos con la inflación del escenario y se pasa a
us$ con la senda de dólar (E38). Lo comprometido descuenta lo planificado de la misma actividad hasta agotarlo (FR-004).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from .parametros import Valores
from . import impuestos, riesgo
from .rodeo import simular as simular_rodeo
from .tiempo import fecha_venta_grano, Periodo, campania_de, grilla, meses_entre, periodo_de


class Sendas:
    def __init__(self, v: Valores, hoy: date):
        self.v, self.hoy = v, hoy
        self.tc0 = v.get('tc.hoy') or 0

    def _acum(self, clave: str, f: date) -> float:
        """Factor compuesto mes a mes desde hoy con la tasa de cada campaña."""
        factor, d = 1.0, self.hoy
        n = max(meses_entre(self.hoy, f), 0)
        enteros = int(n)
        for i in range(enteros):
            m = date(d.year + (d.month + i - 1) // 12, (d.month + i - 1) % 12 + 1, 1)
            factor *= 1 + (self.v.get(clave, '', campania_de(m), 0) or 0) / 100
        return factor * (1 + (self.v.get(clave, '', campania_de(f), 0) or 0) / 100 * (n - enteros))

    def tc(self, f: date) -> float:
        return self.tc0 * self._acum('tc.devaluacion', f)

    def inflacion(self, f: date) -> float:
        return self._acum('inf.mensual', f)


def _fecha_mes(campania: str, mes: int) -> date:
    inicio = int(campania[:4])
    return date(inicio if mes >= 7 else inicio + 1, int(mes), 15)



def _n(x: float, dec: int = 0) -> str:
    """Número con el formato del sistema: miles '.', decimales ','."""
    t = f'{x:,.{dec}f}'
    return t.replace(',', '\x00').replace('.', ',').replace('\x00', '.')

def _linea(fecha, actividad, rubro, capa, moneda, importe, s: Sendas, origen, formula, a_completar=False):
    tc = s.tc(fecha)
    usd = importe if moneda == 'USD' else (importe / tc if tc else 0)
    return {'fecha': fecha, 'actividad': actividad, 'rubro': rubro, 'capa': capa, 'moneda': moneda,
            'importe': round(importe, 2), 'tc': round(tc, 4), 'usd': round(usd, 2), 'origen': origen,
            'formula': formula, 'aCompletar': a_completar}


def _plan_agricultura(v: Valores, s: Sendas, camps: list[str], patron: dict[int, float], hoy: date,
                      eventos: list[dict] | None = None) -> list[dict]:
    out, eventos = [], eventos or []
    for c in camps:
        # Costo por cultivo (paquete tecnológico) o el general; el forraje (verdeos, silo) es costo de la hacienda.
        sin_costo = riesgo.ha_sin_costo(eventos, v, c)
        grupos: dict = {}
        for amb in v.ambitos('agri.ha'):
            ha = v.get('agri.ha', amb, c, 0)
            if not ha:
                continue
            cul = f"cultivo={amb.split('cultivo=')[-1]}"
            propio = v.get('agri.costo_ha', cul, c)
            costo = propio or v.get('agri.costo_ha', '', c)
            if not costo:
                continue
            forraje = '(forraje)' in ((v.fila('agri.ha', amb, c) or {}).get('ambitoTexto') or '')
            nombre = (v.fila('agri.costo_ha', cul, c) or {}).get('ambitoTexto') or ''
            g = grupos.setdefault(('ganaderia', 'Verdeos y silo') if forraje else ('agricultura', 'Costos agrícolas'), {'usd': 0.0, 'ha': 0.0, 'det': {}})
            g['usd'] += costo * ha
            g['ha'] += ha
            clave_d = nombre or 'resto'
            g['det'][clave_d] = (g['det'].get(clave_d, (0, costo))[0] + ha, costo)
        if sin_costo and ('agricultura', 'Costos agrícolas') in grupos:
            g = grupos[('agricultura', 'Costos agrícolas')]
            prom = g['usd'] / g['ha'] if g['ha'] else 0
            g['usd'] -= prom * min(sin_costo, g['ha'])
        pesos = patron or {m: 1 / 12 for m in range(1, 13)}
        for (act, rubro), g in grupos.items():
            detalle = ', '.join(f"{_n(h, 0)} ha {k.lower() if k != 'resto' else 'de otros cultivos'} × us$ {_n(cu, 0)}"
                                for k, (h, cu) in sorted(g['det'].items()))
            for mes, w in pesos.items():
                f = _fecha_mes(c, mes)
                if f < hoy:
                    continue
                out.append(_linea(f, act, rubro, 'S', 'USD', -g['usd'] * w, s,
                                  {'tipo': 'parametro', 'clave': 'agri.costo_ha', 'campania': c},
                                  f'({detalle}) × {_n(w * 100, 0)} % del año ({c})'
                                  + (f', sin {_n(sin_costo, 0)} ha inundadas' if sin_costo and act == 'agricultura' else '')))
        for amb in v.ambitos('agri.rinde'):
            cul = f"cultivo={amb.split('cultivo=')[-1]}"
            ha, rinde, precio, mes = (v.get('agri.ha', amb, c), v.get('agri.rinde', amb, c), v.get('agri.precio', cul, c),
                                      v.get('agri.mes_cosecha', cul, c))
            if not (ha and rinde and precio and mes):
                continue
            fila = v.fila('agri.rinde', amb, c) or {}
            nombre = (v.fila('agri.precio', cul, c) or {}).get('ambitoTexto', '')
            f = fecha_venta_grano(nombre, c, int(mes))
            if f < hoy:
                continue
            factor, textos = riesgo.factor_venta(eventos, c, amb, any(x in nombre.lower() for x in ('trigo', 'cebada')))
            t = ha * rinde / 10 * factor
            if not t:
                continue
            lote = fila.get('ambitoTexto', amb).split(' · ')[0]
            gv = (v.get('agri.gastos_venta', cul, c, 0) or 0) / 100
            out.append(_linea(f, 'agricultura', f"Venta {nombre}", 'S', 'USD', t * precio * (1 - gv), s,
                              {'tipo': 'parametro', 'clave': 'agri.rinde', 'ambito': amb, 'campania': c},
                              f'{lote}: {_n(ha, 1)} ha × {_n(rinde, 1)} qq/ha'
                              + (f" menos {', '.join(textos)}" if textos else '') + f' × us$ {_n(precio, 0)}/t = {_n(t, 0)} t' + (f', menos {_n(gv * 100, 1)} % de gastos de venta' if gv else '') + f' ({c})',
                              (v.fila('agri.rinde', amb, c) or {}).get('origen') == 'a_completar'
                              or (v.fila('agri.precio', cul, c) or {}).get('origen') == 'a_completar'))
    return out


IMPLANTACION = 'Implantación de pasturas'  # inversión: se amortiza en la vida de la pastura, fuera del resultado


def _plan_pasturas(v: Valores, s: Sendas, camps: list[str], hoy: date) -> list[dict]:
    """Implantación en el otoño (marzo) de la pastura que entra en la campaña siguiente, y mantenimiento más
    renovación de toda la pastura cada mes."""
    out = []
    for c in camps:
        ha, nueva = v.get('gan.pastura_ha', '', c, 0) or 0, v.get('gan.pastura_nueva_ha', '', c, 0) or 0
        impl, anual, vida = (v.get('gan.costo_pastura', '', c, 0) or 0, v.get('gan.costo_pastura_anual', '', c, 0) or 0,
                             v.get('gan.vida_pastura', '', c, 5) or 5)
        f = _fecha_mes(c, 3)
        if nueva and impl and f >= hoy:
            out.append(_linea(f, 'ganaderia', IMPLANTACION, 'S', 'USD', -nueva * impl, s,
                              {'tipo': 'parametro', 'clave': 'gan.costo_pastura', 'campania': c},
                              f'{_n(nueva, 1)} ha de pastura nueva × us$ {_n(impl, 0)}/ha ({c})', True))
        renov = impl / vida if vida else 0
        if ha and (anual or renov):
            for mes in range(1, 13):
                f = _fecha_mes(c, mes)
                if f >= hoy:
                    out.append(_linea(f, 'ganaderia', 'Pasturas', 'S', 'USD', -ha * (anual + renov) / 12, s,
                                      {'tipo': 'parametro', 'clave': 'gan.costo_pastura_anual', 'campania': c},
                                      f'{_n(ha, 0)} ha × (us$ {_n(anual, 0)} de mantenimiento + us$ {_n(renov, 0)} de renovación: '
                                      f'{_n(impl, 0)} ÷ {_n(vida, 0)} años) ÷ 12 ({c})', True))
        mant = v.get('gastos.mantenimiento', '', c, 0) or 0
        if mant:
            for mes in range(1, 13):
                f = _fecha_mes(c, mes)
                if f >= hoy:
                    out.append(_linea(f, 'estructura', 'Mantenimiento de instalaciones', 'S', 'USD', -mant / 12, s,
                                      {'tipo': 'parametro', 'clave': 'gastos.mantenimiento', 'campania': c},
                                      f'us$ {_n(mant, 0)} al año ÷ 12 ({c})', True))
    return out


def _plan_rodeo(v: Valores, s: Sendas, rodeo: dict, hoy: date, hasta: date) -> tuple[list[dict], list[dict]]:
    """Ventas y costos ganaderos del rodeo mes a mes (rodeo.simular)."""
    eventos, tabla = simular_rodeo(v, rodeo, hoy, hasta)
    out = []
    for e in eventos:
        f, c = e['fecha'], e['campania']
        if f < hoy:
            continue
        if e['tipo'] == 'venta':
            gv = (v.get('gan.gastos_venta', '', c, 0) or 0) / 100
            out.append(_linea(f, 'ganaderia', e['rubro'], 'S', 'USD', e['cabezas'] * e['kg'] * e['usdKg'] * (1 - gv), s,
                              {'tipo': 'parametro', 'clave': e['clave'], 'campania': c},
                              f"{e['formula']}" + (f', menos {_n(gv * 100, 1)} % de comisión' if gv else '') + f" ({c})",
                              e.get('aCompletar', False)))
        elif e['tipo'] == 'compra':
            out.append(_linea(f, 'ganaderia', e['rubro'], 'S', 'USD', -e['cabezas'] * e['usdCab'], s,
                              {'tipo': 'parametro', 'clave': e['clave'], 'campania': c}, f"{e['formula']} ({c})",
                              e.get('aCompletar', False)))
        elif e['tipo'] == 'costo':
            cc = v.get('gan.costo_cab', '', c)
            if cc and e['cabezas']:
                out.append(_linea(f, 'ganaderia', 'Costos ganaderos', 'S', 'USD', -e['cabezas'] * cc / 12, s,
                                  {'tipo': 'parametro', 'clave': 'gan.costo_cab', 'campania': c},
                                  f"{_n(e['cabezas'], 0)} cabezas este mes × us$ {_n(cc, 0)}/cabeza al año ÷ 12 ({c})"))
    return out, tabla


def _plan_ganaderia(v: Valores, s: Sendas, camps: list[str], hoy: date) -> list[dict]:
    """Rodeo de cría por campaña: terneros = vientres × preñez × destete; se venden los machos y las hembras que no se
    retienen para reponer el refugo (mantiene los vientres). Refugo = vientres × % refugo."""
    out = []
    for c in camps:
        vi = v.get('gan.vientres', '', c, 0)
        prenez, destete = v.get('gan.prenez', '', c, 0) / 100, v.get('gan.destete', '', c, 0) / 100
        mort, refugo = v.get('gan.mortandad', '', c, 0) / 100, v.get('gan.refugo', '', c, 0) / 100
        terneros = vi * prenez * destete
        gv = (v.get('gan.gastos_venta', '', c, 0) or 0) / 100
        reposicion = min(vi * (refugo + mort), terneros / 2)
        venta = terneros - reposicion
        pt, kt, mt = v.get('gan.precio_ternero', '', c), v.get('gan.peso_ternero', '', c), v.get('gan.mes_ternero', '', c)
        if venta > 0 and pt and kt and mt and _fecha_mes(c, int(mt)) >= hoy:
            out.append(_linea(_fecha_mes(c, int(mt)), 'ganaderia', 'Venta de terneros', 'S', 'USD', venta * kt * pt * (1 - gv), s,
                              {'tipo': 'parametro', 'clave': 'gan.prenez', 'campania': c},
                              f'{_n(vi, 0)} vientres × {_n(prenez * 100, 0)} % preñez × {_n(destete * 100, 0)} % destete = {_n(terneros, 0)} terneros; '
                              f'se retienen {_n(reposicion, 0)} y se venden {_n(venta, 0)} × {_n(kt, 0)} kg × us$ {_n(pt, 2)}/kg ({c})'))
        pv, kv, mv = v.get('gan.precio_vaca', '', c), v.get('gan.peso_vaca', '', c), v.get('gan.mes_vaca', '', c)
        if vi and refugo and pv and kv and mv and _fecha_mes(c, int(mv)) >= hoy:
            out.append(_linea(_fecha_mes(c, int(mv)), 'ganaderia', 'Venta de refugo', 'S', 'USD', vi * refugo * kv * pv * (1 - gv), s,
                              {'tipo': 'parametro', 'clave': 'gan.refugo', 'campania': c},
                              f'{_n(vi, 0)} vientres × {_n(refugo * 100, 0)} % refugo × {_n(kv, 0)} kg × us$ {_n(pv, 2)}/kg ({c})',
                              (v.fila('gan.refugo', '', c) or {}).get('origen') == 'a_completar'))
        cab, cc = v.get('gan.cabezas', '', c, 0), v.get('gan.costo_cab', '', c)
        if cab and cc:
            for mes in range(1, 13):
                f = _fecha_mes(c, mes)
                if f >= hoy:
                    out.append(_linea(f, 'ganaderia', 'Costos ganaderos', 'S', 'USD', -cab * cc / 12, s,
                                      {'tipo': 'parametro', 'clave': 'gan.costo_cab', 'campania': c},
                                      f'{_n(cab, 0)} cabezas × us$ {_n(cc, 0)}/cabeza al año ÷ 12 ({c})'))
    return out


def _plan_gastos(v: Valores, s: Sendas, camps: list[str], hoy: date) -> list[dict]:
    out = []
    for clave, signo, act in (('gastos.mensual', -1, 'estructura'), ('ingresos.mensual', 1, 'otros')):
        for amb in v.ambitos(clave):
            for c in camps:
                base = v.get(clave, amb, c)
                if not base:
                    continue
                txt = (v.fila(clave, amb, c) or {}).get('ambitoTexto', amb)
                for mes in range(1, 13):
                    f = _fecha_mes(c, mes)
                    if f < hoy:
                        continue
                    inf = s.inflacion(f)
                    out.append(_linea(f, 'impuestos' if txt.startswith('Impuestos') else act, txt, 'S', 'ARS',
                                      signo * base * inf, s, {'tipo': 'parametro', 'clave': clave, 'ambito': amb, 'campania': c},
                                      f'$ {_n(base, 0)} de hoy × {_n(inf, 3)} de inflación acumulada'))
    return out


def _descontar_comprometido(plan: list[dict], comprometido: list[dict]) -> None:
    """FR-004: lo comprometido de una actividad reduce el plan de egresos de esa actividad, de lo más próximo en
    adelante, hasta agotarlo (nunca deja plan positivo)."""
    resto = defaultdict(float)
    for c in comprometido:
        if c['usd'] < 0 and c['actividad'] in ('agricultura', 'ganaderia'):
            resto[c['actividad']] += -c['usd']
    for l in sorted(plan, key=lambda x: x['fecha']):
        r = resto.get(l['actividad'], 0)
        if r <= 0 or l['usd'] >= 0:
            continue
        baja = min(r, -l['usd'])
        factor = (l['usd'] + baja) / l['usd'] if l['usd'] else 0
        l['usd'] = round(l['usd'] + baja, 2)
        l['importe'] = round(l['importe'] * factor, 2)
        l['formula'] += f' (menos us$ {_n(baja, 0)} ya comprometidos)'
        resto[l['actividad']] = r - baja


def proyectar(v: Valores, hoy: date, saldo_ars: float, comprometido: list[dict], patron_agri: dict[int, float],
              campanias: int = 5, rodeo: dict | None = None, palancas: list[dict] | None = None,
              eventos: list[dict] | None = None, polizas: list[dict] | None = None, inversiones: list[dict] | None = None) -> dict:
    s = Sendas(v, hoy)
    periodos = grilla(hoy, campanias)
    camps = sorted({p.campania for p in periodos})
    comp = [_linea(c['fecha'], c['actividad'], c['rubro'], c['capa'], c['moneda'], c['importe'], s, c['origen'],
                   c['formula'], c['aCompletar']) for c in comprometido]
    tabla_rodeo = []
    if rodeo and rodeo.get('stock'):
        ganaderia, tabla_rodeo = _plan_rodeo(v, s, rodeo, hoy, max(p.hasta for p in periodos))
    else:
        ganaderia = _plan_ganaderia(v, s, camps, hoy)
    for l in ganaderia:
        f = riesgo.factor_hacienda(eventos or [], campania_de(l['fecha'])) if l['usd'] > 0 else 1
        if f != 1:
            l['usd'], l['importe'] = round(l['usd'] * f, 2), round(l['importe'] * f, 2)
            l['formula'] += f' × {_n(f * 100, 0)} % por la sequía (menos kilos)'

    def _fecha_venta(cultivo, nombre, c):
        mes = v.get('agri.mes_cosecha', f'cultivo={cultivo}', c)
        return fecha_venta_grano(nombre, c, int(mes)) if mes else None

    seguro = [_linea(x['fecha'], x['actividad'], x['rubro'], x['capa'], x['moneda'], x['importe'], s, x['origen'], x['formula'])
              for x in riesgo.seguros(v, polizas or [], eventos or [], hoy, _fecha_venta) + (inversiones or [])]
    plan = (_plan_agricultura(v, s, camps, patron_agri, hoy, eventos) + ganaderia + _plan_pasturas(v, s, camps, hoy)
            + _plan_gastos(v, s, camps, hoy))
    _descontar_comprometido(plan, comp)
    credito = [_linea(c['fecha'], c['actividad'], c['rubro'], c['capa'], c['moneda'], c['importe'], s, c['origen'],
                      c['formula'], c['aCompletar']) for c in palancas or []]
    lineas = [l for l in comp + plan + seguro + credito if abs(l['usd']) >= 0.005]
    hasta = max(p.hasta for p in periodos)
    lineas += [_linea(c['fecha'], c['actividad'], c['rubro'], c['capa'], c['moneda'], c['importe'], s, c['origen'], c['formula'])
               for c in impuestos.plan(v, s.tc0, lineas, hoy, hasta) if abs(c['importe']) >= 0.005]
    for l in lineas:
        l['periodo'] = periodo_de(periodos, l['fecha']).clave
    colchon = v.get('fin.colchon', '', '', 0)
    por_periodo, por_periodo_ars = defaultdict(float), defaultdict(float)
    for l in lineas:
        por_periodo[l['periodo']] += l['usd']
        por_periodo_ars[l['periodo']] += l['importe'] if l['moneda'] == 'ARS' else l['usd'] * l['tc']
    # La caja está en pesos: cada movimiento entra o sale al dólar de su fecha y los pesos no siguen al dólar,
    # solo rinden lo que diga el supuesto (FIMA). El saldo en us$ es el de pesos al dólar del cierre del período.
    rinde = (v.get('fin.rinde_pesos', '', '', 0) or 0) / 100
    saldo = saldo_ars
    anterior = hoy
    filas, minimo, quiebre = [], None, None
    for p in periodos:
        if saldo > 0 and rinde:
            saldo *= (1 + rinde) ** (max((p.hasta - anterior).days, 0) / 30)
        anterior = p.hasta
        saldo += por_periodo_ars[p.clave]
        tc = s.tc(p.hasta)
        saldo_usd = saldo / tc if tc else 0
        fila = {'periodo': p.clave, 'desde': p.desde, 'hasta': p.hasta, 'tipo': p.tipo, 'campania': p.campania,
                'netoUsd': round(por_periodo[p.clave], 2), 'saldoUsd': round(saldo_usd, 2), 'saldoArs': round(saldo, 2),
                'tc': round(tc, 4), 'estado': 'cero' if saldo_usd < 0 else 'colchon' if saldo_usd < colchon else 'ok'}
        filas.append(fila)
        if minimo is None or saldo_usd < minimo['saldoUsd']:
            minimo = fila
        if quiebre is None and saldo_usd < colchon:
            quiebre = {**fila, 'faltanteUsd': round(colchon - saldo_usd, 2), 'faltanteArs': round((colchon - saldo_usd) * tc, 2)}
    return {'periodos': filas, 'lineas': sorted(lineas, key=lambda l: (l['fecha'], l['actividad'])), 'minimo': minimo,
            'quiebre': quiebre, 'colchonUsd': colchon, 'saldoInicialUsd': round(saldo_ars / s.tc0, 2) if s.tc0 else 0,
            'tcInicial': s.tc0, 'rodeo': tabla_rodeo}
