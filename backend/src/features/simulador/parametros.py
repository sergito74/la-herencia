"""Catálogo de parámetros, precarga del escenario Base desde la historia y herencia (FR-009 a FR-011).

Herencia: valor del escenario para la campaña → del escenario para todas → del padre → histórico (ValorHistorico).
"""

from __future__ import annotations

from collections import defaultdict

from datetime import date

from . import hacienda_mercado, futuros, historico, rem
from .tiempo import campania_de

TEMAS = {'precios': 'Precios y tipo de cambio', 'agricultura': 'Agricultura', 'hacienda': 'Hacienda', 'gastos': 'Gastos', 'impuestos': 'Impuestos', 'extremos': 'Pesimista y optimista', 'oportunidades': 'Oportunidades'}

# clave → (tema, etiqueta, unidad, por campaña)
CATALOGO = {
    'tc.hoy': ('precios', 'Dólar BNA de partida', '$/US$', False),
    'tc.devaluacion': ('precios', 'Suba mensual del dólar', '%', True),
    'inf.mensual': ('precios', 'Inflación mensual', '%', True),
    'fin.rinde_pesos': ('precios', 'Rinde mensual de los pesos en caja', '%', False),
    'fin.colchon': ('precios', 'Colchón mínimo de caja', 'US$', False),
    'agri.costo_ha': ('agricultura', 'Costo agrícola por hectárea', 'US$/ha', True),
    'agri.seguro_ha': ('agricultura', 'Seguro agrícola que ya trae el costo por ha', 'US$/ha', True),
    'agri.ha': ('agricultura', 'Hectáreas', 'ha', True),
    'agri.rinde': ('agricultura', 'Rinde', 'qq/ha', True),
    'agri.precio': ('agricultura', 'Precio', 'US$/t', True),
    'agri.mes_cosecha': ('agricultura', 'Mes de cosecha y venta', 'mes', True),
    'agri.gastos_venta': ('agricultura', 'Gastos de comercialización de granos', '% del bruto', True),
    'gan.vientres': ('hacienda', 'Vientres entorados', 'cab', True),
    'gan.prenez': ('hacienda', 'Preñez', '%', True),
    'gan.prenez_vaquillona': ('hacienda', 'Preñez de vaquillonas', '%', True),
    'gan.destete': ('hacienda', 'Destete (sobre preñadas)', '%', True),
    'gan.mortandad': ('hacienda', 'Mortandad de adultos y recría', '%', True),
    'gan.toros_pct': ('hacienda', 'Toros cada 100 vientres', '%', True),
    'gan.precio_toro': ('hacienda', 'Precio de compra de un toro', 'US$/cab', True),
    'gan.refugo': ('hacienda', 'Refugo de vacas por edad (además de las vacías)', '%', True),
    'gan.edad_servicio': ('hacienda', 'Edad al primer servicio', 'meses', True),
    'gan.toros_reposicion': ('hacienda', 'Toros que se cambian por año', '%', True),
    'gan.compra_vaquillonas': ('hacienda', 'Compra de vaquillonas preñadas', 'cab', True),
    'gan.precio_vaquillona': ('hacienda', 'Precio de una vaquillona preñada', 'US$/cab', True),
    'gan.mes_compra_vaq': ('hacienda', 'Mes de compra de vaquillonas', 'mes', True),
    'gan.ciclo': ('hacienda', 'Recría de los machos (0 = se venden al destete, 1 = se recrían)', '0/1', True),
    'gan.precio_ternera': ('hacienda', 'Precio de terneras', 'US$/kg', True),
    'gan.peso_ternera': ('hacienda', 'Peso de venta de terneras', 'kg', True),
    'gan.precio_ternero': ('hacienda', 'Precio de terneros', 'US$/kg', True),
    'gan.peso_ternero': ('hacienda', 'Peso de venta de terneros', 'kg', True),
    'gan.mes_ternero': ('hacienda', 'Mes de venta de terneros', 'mes', True),
    'gan.precio_vaca': ('hacienda', 'Precio de vacas de refugo', 'US$/kg', True),
    'gan.peso_vaca': ('hacienda', 'Peso de vacas de refugo', 'kg', True),
    'gan.mes_vaca': ('hacienda', 'Mes de venta del refugo', 'mes', True),
    'gan.gastos_venta': ('hacienda', 'Comisión y gastos de venta de hacienda', '% del bruto', True),
    'gan.cabezas': ('hacienda', 'Cabezas totales', 'cab', True),
    'gan.meta_vientres': ('hacienda', 'Meta de vientres', 'cab', True),
    'gan.mes_paricion': ('hacienda', 'Mes de parición', 'mes', True),
    'gan.mes_cambio': ('hacienda', 'Mes de cambio de categoría', 'mes', True),
    'gan.costo_cab': ('hacienda', 'Costo ganadero por cabeza por año', 'US$/cab', True),
    'gan.ha_campo': ('hacienda', 'Superficie productiva del campo', 'ha', False),
    'gan.precio_novillo': ('hacienda', 'Precio del novillo gordo', 'US$/kg', True),
    'gan.peso_novillo': ('hacienda', 'Peso de venta del novillo', 'kg', True),
    'gan.kg_dia_recria': ('hacienda', 'Aumento diario de los machos en recría y engorde', 'kg/día', True),
    'gan.precio_vaq_gorda': ('hacienda', 'Precio de la vaquillona gorda', 'US$/kg', True),
    'gan.peso_vaq_gorda': ('hacienda', 'Peso de venta de la vaquillona gorda', 'kg', True),
    'gan.kg_dia_vaq': ('hacienda', 'Aumento diario de las vaquillonas en engorde', 'kg/día', True),
    'gan.pastura_ha': ('hacienda', 'Hectáreas de pastura', 'ha', True),
    'gan.pastura_nueva_ha': ('hacienda', 'Pastura que se implanta en el otoño de la campaña', 'ha', True),
    'gan.costo_pastura': ('hacienda', 'Implantación de pastura', 'US$/ha', True),
    'gan.costo_pastura_anual': ('hacienda', 'Mantenimiento y renovación anual de las pasturas', 'US$/ha', True),
    'gan.vida_pastura': ('hacienda', 'Años de vida de una pastura', 'años', True),
    'gastos.mantenimiento': ('gastos', 'Mantenimiento de instalaciones', 'US$/año', True),
    'cap.tierra_ha': ('gastos', 'Valor de la tierra', 'US$/ha', False),
    'cap.instalaciones': ('gastos', 'Valor de las instalaciones y mejoras', 'US$', False),
    'cap.tasa_referencia': ('gastos', 'Rendimiento de referencia: plazo fijo en dólares', '% anual', False),
    'gan.receptividad': ('hacienda', 'Receptividad del campo natural en invierno', 'EV/ha', True),
    'gan.oferta_invierno': ('hacienda', 'Carga que sostiene cada forraje en invierno', 'EV/ha', True),
    'gastos.mensual': ('gastos', 'Gasto mensual', '$', True),
    'ingresos.mensual': ('gastos', 'Ingreso mensual', '$', True),
    'imp.iva_ventas': ('impuestos', 'IVA de las ventas de granos y hacienda', '%', False),
    'imp.iva_compras': ('impuestos', 'IVA incluido en lo que se paga', '%', False),
    'imp.iva_saldo_favor': ('impuestos', 'Saldo a favor de IVA de partida', '$', False),
    'imp.iibb': ('impuestos', 'Ingresos Brutos sobre las ventas', '%', False),
    'imp.ganancias_tasa': ('impuestos', 'Alícuota de Ganancias', '%', False),
    'imp.ganancias_mes': ('impuestos', 'Mes de pago de la declaración de Ganancias', 'mes', False),
    'ext.pes_precio': ('extremos', 'Pesimista: precio', '%', False),
    'ext.opt_precio': ('extremos', 'Optimista: precio', '%', False),
    'ext.pes_rinde': ('extremos', 'Pesimista: rinde', '%', False),
    'ext.opt_rinde': ('extremos', 'Optimista: rinde', '%', False),
    'ext.pes_hacienda': ('extremos', 'Pesimista: precio de la hacienda', '%', False),
    'ext.opt_hacienda': ('extremos', 'Optimista: precio de la hacienda', '%', False),
    'imp.amortizacion': ('impuestos', 'Amortizaciones por campaña', 'US$', False),
    'imp.resultado_acumulado': ('impuestos', 'Resultado de la campaña en curso hasta hoy', 'US$', False),
    'imp.ganancias_ultimo': ('impuestos', 'Último impuesto de Ganancias determinado', '$', False),
    'opo.silo_meses': ('oportunidades', 'Meses de guardado en silo bolsa', 'meses', False),
    'opo.silo_merma': ('oportunidades', 'Merma del silo bolsa', '%', False),
    'opo.mezcla_pct': ('oportunidades', 'Parte de las ha que se cambian de cultivo', '%', False),
    'opo.silo_costo': ('oportunidades', 'Costo del silo bolsa (embolsado, bolsa y extracción)', 'US$/t', False),
    'opo.recria_meses': ('oportunidades', 'Meses de recría de los machos', 'meses', False),
    'opo.recria_kg_dia': ('oportunidades', 'Engorde de la recría', 'kg/día', False),
    'opo.recria_precio': ('oportunidades', 'Precio del novillito contra el del ternero', '%', False),
    'opo.pastaje': ('oportunidades', 'Pastaje cobrado por cabeza por mes', 'US$/cab', False),
    'opo.seguro_tasa': ('oportunidades', 'Tasa del seguro de granizo', '%', False),
    'opo.granizo': ('oportunidades', 'Daño de granizo a comparar', '%', False),
}


def campanias(hoy: date, n: int = 5) -> list[str]:
    c = int(campania_de(hoy)[:4])
    return [f'{c + i}/{c + i + 1}' for i in range(n)]


def plan_base(hoy: date) -> dict:
    """Lo que necesita el plan de campañas: los lotes del plan agrícola de la campaña en curso con su superficie y
    cultivos, lo sembrado en cada lote las 4 campañas anteriores, el rinde de cada cultivo y cuáles son forraje."""
    camps = campanias(hoy)
    agri = historico.agricultura(hoy)
    lotes: dict = {}
    for l in sorted(historico.plan_agricola(camps[0]), key=lambda l: (_orden_lote(l['numero']), l['cultivo'])):
        x = lotes.setdefault(l['lote'], {'lote': l['lote'], 'numero': l['numero'], 'ha': float(l['ha'] or 0), 'cultivos': []})
        x['cultivos'].append(l['cultivo'])
    historia: dict = defaultdict(dict)
    a0 = int(camps[0][:4])
    for k in range(1, 5):
        c = f'{a0 - k}/{a0 - k + 1}'
        for l in historico.plan_agricola(c):
            historia[l['lote']].setdefault(c, []).append(l['cultivo'])
    return {'campanias': camps, 'lotes': list(lotes.values()), 'historia': dict(historia),
            'nombres': {cid: a.get('nombre', str(cid)) for cid, a in agri.items()},
            'forraje': [cid for cid, a in agri.items() if a.get('ganaderia') or _es_pastura(agri, cid)],
            'pasturas': [cid for cid in agri if _es_pastura(agri, cid)],
            'rindes': {cid: a['rinde'] for cid, a in agri.items() if not a.get('ganaderia') and a.get('rinde')}}


# Superficie que se encharca en años lluviosos (imágenes Sentinel-2 2017-2026, segunda fecha más mojada del año) y la
# superficie del lote en el plano de lotes. Un lote del plan que es parte de uno del plano (1B1, 3AB, 7B1) lleva su parte.
ENCHARCADA = {'1A': (2.6, 21.3), '1B': (0.9, 27.4), '3A': (1.4, 30.9), '7B': (2.7, 35.9), '9B': (0.8, 26.7), '10A': (0.7, 20.9)}


def ha_encharcada(numero: str, ha: float) -> float:
    n = str(numero).upper()
    for k, (agua, total) in ENCHARCADA.items():
        if n.startswith(k):
            return round(agua * min(ha / total, 1), 2)
    return 0.0


PESO_DESTETE = 185
# Paquete tecnológico por cultivo (US$/ha, labores contratadas). Lo que no está acá usa el costo agrícola general.
PAQUETES = {
    'maiz': (522, 'Costo de la campaña 2026/27 en el sistema'),
    'maiz diferido': (384, 'Costo de la campaña 2026/27 en el sistema (para picarlo como silo se suman unos 150 a 180)'),
    'sorgo': (421, 'Costo de la campaña 2026/27 en el sistema'),
    'avena': (205, 'Estimado: verdeo de avena o raigrás (180 a 230)'),
}
# EV por ha que sostiene cada forraje en julio y agosto (lo consumido de mayo a septiembre, unos 1,5 t de materia seca por EV).
OFERTA_INVIERNO = {
    'avena': (2.0, 'Estimado: avena, unas 3 t de materia seca en otoño-invierno'),
    'diferido': (4.5, 'Estimado: maíz diferido, unas 7 t de materia seca aprovechable'),
    'sorgo': (5.0, 'Estimado: sorgo para silo o diferido, unas 8 t de materia seca aprovechable'),
    'pastura': (1.2, 'Estimado: pastura en invierno'),
}


ORIGEN_PLAN = {'plan': 'Plan agrícola cargado', 'rotacion': 'Rotación del lote', 'transicion': 'Transición a campo ganadero',
               'usuario': 'Cambiado en el escenario'}
HA_PRODUCTIVAS = 400


def filas_plan(plan: dict, planificado: dict, lluviosos: set | frozenset = frozenset()) -> list[dict]:
    """Hectáreas y rinde de cada lote y cultivo en cada campaña del plan (las pasturas van con la hacienda). En los años
    lluviosos se descuenta lo que se encharca de cada lote."""
    filas = []
    lotes = {l['lote']: l for l in plan['lotes']}
    for c, por_lote in planificado.items():
        for lote, p in por_lote.items():
            l = lotes[lote]
            for cul in p['cultivos']:
                if cul in plan['pasturas']:
                    continue  # pastura perenne: su costo va con la hacienda, no con el costo agrícola por hectárea
                nombre = plan['nombres'].get(cul, str(cul))
                forraje = cul in plan['forraje']
                amb = f'lote={lote};cultivo={cul}'
                txt = f"Lote {l['numero']} · {nombre}" + (' (forraje)' if forraje else '')
                origen = 'usuario' if p['origen'] == 'usuario' else 'historico'
                agua = ha_encharcada(l['numero'], l['ha']) if c in lluviosos else 0
                nota = f"Superficie del lote; {ORIGEN_PLAN[p['origen']].lower()}"
                if agua:
                    nota += f"; año lluvioso: {agua:.1f} ha encharcadas".replace('.', ',')
                filas.append(_fila('agri.ha', amb, c, {'valor': round(l['ha'] - agua, 2), 'origen': origen, 'casos': 1,
                                                       'nota': nota}, txt))
                r = plan['rindes'].get(cul)
                if forraje or not r:
                    continue  # forraje para la hacienda: sin venta, el costo queda en el costo por hectárea
                filas.append(_fila('agri.rinde', amb, c, {**r, 'nota': f"Mediana de {nombre} en las campañas base"
                                                               + (f" ({r['casos']} campañas)" if r.get('casos') else '')
                                                               + (f"; {r['nota']}" if r.get('nota') else '')}, txt))
    # Pastura: la de los lotes del plan más la que está fuera del plan (pasturas viejas: 1A, 4, 7B2, 9B...).
    fuera = max(HA_PRODUCTIVAS - sum(l['ha'] for l in plan['lotes']), 0)
    camps = list(planificado)
    es_past = lambda p: any(cul in plan['pasturas'] for cul in p['cultivos'])  # noqa: E731
    for k, c in enumerate(camps):
        ha_p = fuera + sum(lotes[lt]['ha'] for lt, p in planificado[c].items() if es_past(p))
        filas.append(_fila('gan.pastura_ha', '', c, {'valor': round(ha_p, 1), 'origen': 'historico', 'casos': 1,
                                                     'nota': f'{fuera:.0f} ha de pasturas fuera del plan agrícola más los lotes con pastura'}))
        sig = planificado[camps[k + 1]] if k + 1 < len(camps) else {}
        nuevos = [lotes[lt] for lt, p in sig.items() if es_past(p) and not es_past(planificado[c][lt])]
        filas.append(_fila('gan.pastura_nueva_ha', '', c, {'valor': round(sum(l['ha'] for l in nuevos), 1), 'origen': 'historico', 'casos': 1,
                                                           'nota': 'Lotes que pasan a pastura en la campaña siguiente: '
                                                                   + (', '.join(str(l['numero']) for l in nuevos) or 'ninguno')}))
    return filas


def _miles(x: float) -> str:
    return f'{x:,.0f}'.replace(',', '.')


def _p_vacio() -> dict:
    return {'valor': None, 'origen': 'a_completar', 'nota': 'Sin ventas registradas'}


def _fila(clave, ambito, campania, p, etiqueta_ambito=None):
    tema, etiqueta, unidad, _ = CATALOGO[clave]
    return {'clave': clave, 'ambito': ambito, 'ambitoTexto': etiqueta_ambito or '', 'campania': campania or '',
            'valor': p['valor'], 'historico': p['valor'], 'unidad': p.get('unidad') or unidad, 'origen': p['origen'],
            'casos': p.get('casos'), 'nota': p.get('nota'), 'tema': tema, 'etiqueta': etiqueta}


def precarga(hoy: date, con_mercado: bool = True, real: dict | None = None) -> list[dict]:
    """Valores de partida del Base. Lo que no tiene fuente va 'a_completar' con su estimación rotulada.
    real: el flujo real desde el 1/07 (para el resultado de la campaña que va de hoy hacia atrás)."""
    camps = campanias(hoy)
    filas = []
    if real is not None:
        res = historico.resultado_real_usd(real['_partes'])
        filas.append(_fila('imp.resultado_acumulado', '', '', {'valor': round(res, 2), 'origen': 'historico', 'casos': 1,
                                                               'nota': f'Ingresos menos egresos reales desde el 01/07/{camps[0][:4]} (sin socios, IVA ni créditos)'}))
    tc = historico.tc_hoy(hoy)
    dev, casos_tc = historico.devaluacion_mensual(hoy)
    filas.append(_fila('tc.hoy', '', '', {'valor': tc[0] if tc else None, 'origen': 'historico' if tc else 'a_completar',
                                          'casos': 1, 'nota': f'BNA vendedor del {tc[1]:%d/%m/%Y}' if tc else None}))
    filas.append(_fila('fin.colchon', '', '', {'valor': round(5_000_000 / tc[0], 2) if tc else None, 'origen': 'usuario',
                                               'nota': '$ 5.000.000 al TC de hoy, fijo en us$'}))
    filas.append(_fila('fin.rinde_pesos', '', '', {'valor': 0, 'origen': 'a_completar',
                                                   'nota': 'Lo que rinden los pesos que quedan en caja (FIMA): sin completar, los pesos no rinden y pierden contra el dólar'}))
    senda_inf = rem.senda_inflacion(hoy)
    senda_tc = rem.senda_devaluacion(hoy)
    pub = (rem.leer() or {}).get('publicacion', '')
    for c in camps:
        d_rem = rem.promedio_campania(senda_tc, c)
        if d_rem is not None:
            filas.append(_fila('tc.devaluacion', '', c, {'valor': round(d_rem * 100, 3), 'origen': 'historico', 'casos': 1,
                                                         'nota': f'Expectativa del mercado (REM del BCRA, {pub})'}))
        else:
            filas.append(_fila('tc.devaluacion', '', c, {'valor': round((dev or 0) * 100, 3), 'origen': 'historico' if dev else 'a_completar',
                                                         'casos': casos_tc, 'nota': 'Promedio de los últimos 12 meses del BNA'}))
        i_rem = rem.promedio_campania(senda_inf, c)
        if i_rem is not None:
            filas.append(_fila('inf.mensual', '', c, {'valor': round(i_rem * 100, 3), 'origen': 'historico', 'casos': 1,
                                                      'nota': f'Expectativa del mercado (REM del BCRA, {pub})'}))
        else:
            filas.append(_fila('inf.mensual', '', c, {'valor': round((dev or 0) * 100, 3), 'origen': 'a_completar',
                                                      'nota': 'No se pudo leer la expectativa del BCRA: se usa la suba del dólar'}))
    # Agricultura: hectáreas y rindes de cada lote salen del plan de campañas de cada escenario (filas_plan).
    agri = historico.agricultura(hoy)  # solo lo vendido antes de la fecha de la corrida (prueba contra el pasado)
    gcom = historico.gastos_comercializacion(hoy)
    fut = futuros.leer(hoy) if con_mercado else None
    rel_fut = futuros.relacion_propia(fut) if fut else {}
    u12 = historico.ultimos_12_meses(hoy)
    imp = historico.impuestos_12m(hoy)
    filas += _impuestos(imp)
    filas.append(_fila('gan.ha_campo', '', '', {'valor': 400, 'origen': 'usuario',
                                               'nota': 'Definido por Sergio: 400 ha realmente productivas de las 434,6 ha del perímetro'}))
    filas += [_fila('cap.tierra_ha', '', '', {'valor': 4500, 'origen': 'a_completar',
                                              'nota': 'Estimado: campo mixto bonaerense US$ 4.000 a 5.000/ha (conviene una tasación)'}),
              _fila('cap.instalaciones', '', '', {'valor': 0, 'origen': 'a_completar',
                                                  'nota': 'Sin relevar: alambrados, aguadas, corrales, manga y galpones a valor residual'}),
              _fila('cap.tasa_referencia', '', '', {'valor': 3.5, 'origen': 'a_completar',
                                                    'nota': 'Plazo fijo en dólares: 2 % a 30 días y hasta 5 % a un año en 2026'})]
    filas += _extremos(historico.extremos(hoy), agri)
    filas += _oportunidades(historico.pastaje(hoy), tc[0] if tc else None)
    ha_prev = sum(float(l['ha'] or 0) for l in historico.plan_agricola(campania_de(date(hoy.year - 1, hoy.month, 1)))
                  if not _es_pastura(agri, l['cultivo']))
    costo_ha = u12['centrosUsd'].get('Agricultura', 0) / ha_prev if ha_prev else None
    for c in camps:
        filas.append(_fila('agri.costo_ha', '', c, {'valor': round(costo_ha, 2) if costo_ha else None,
                                                    'origen': 'historico' if costo_ha else 'a_completar', 'casos': 12,
                                                    'nota': f'Egresos de Agricultura de los últimos 12 meses ÷ {ha_prev:.0f} ha'}))
        seg = u12.get('seguroAgriUsd', 0) / ha_prev if ha_prev else 0
        filas.append(_fila('agri.seguro_ha', '', c, {'valor': round(seg, 2), 'origen': 'historico', 'casos': 12,
                                                     'nota': 'Primas de seguros agrícolas de los últimos 12 meses ÷ ha: con una póliza cargada se cuenta solo la diferencia'}))
        # Precio, mes y gastos de venta de todos los granos con historia: el plan de cada escenario puede rotar a cualquiera.
        cultivos_vendidos = {cid for cid, a in agri.items() if not a.get('ganaderia') and (a.get('precio') or {}).get('valor')}
        for cul in sorted(cultivos_vendidos):
            a = agri[cul]
            amb, txt = f'cultivo={cul}', a['nombre']
            for k, campo in (('agri.precio', 'precio'), ('agri.mes_cosecha', 'mesCosecha')):
                valor = a[campo]
                if k == 'agri.precio' and fut and a['mesCosecha'].get('valor'):
                    p_fut = futuros.precio(fut, rel_fut, txt, c, a['mesCosecha']['valor'])
                    if p_fut:
                        valor = {**valor, **p_fut, 'origen': 'a_completar' if p_fut.get('estimado') else 'historico'}
                filas.append(_fila(k, amb, c, valor, txt))
            filas.append(_fila('agri.gastos_venta', amb, c, gcom['granos'].get(cul) or gcom['granos'].get(int(cul))
                               or _p_vacio(), txt))
    # Hacienda desde el último recuento y las ventas.
    st = historico.stock_hacienda()
    hv = historico.hacienda_ventas(hoy)
    rod = historico.rodeo_inicial()  # el recuento propio más lo que se movió después (ventas, muertes, nacimientos)
    cat_rod = {c['id']: c for c in rod['categorias']}
    cats = defaultdict(float)
    for i, cab in rod['stock'].items():
        if i in cat_rod:
            cats[cat_rod[i]['nombre']] += cab
    vientres = sum(v for k, v in cats.items() if k in ('Vacas', 'Vacas preñadas', 'Vacas 2º servicio', 'Vaquillonas preñadas', 'Vaquillonas 2 dientes'))
    cabezas = sum(cats.values())
    recria = sum(cab for i, cab in rod['stock'].items() if i in cat_rod and not cat_rod[i]['repro'] and cat_rod[i]['sexo'] == 'H'
                 and cat_rod[i]['nombre'] != 'Terneras')
    mort = rod.get('mortandad')
    costo_cab = u12['centrosUsd'].get('Ganaderia', 0) / cabezas if cabezas else None
    nota_rec = f"Recuento del {date.fromisoformat(str(st['fecha'])[:10]):%d/%m/%Y} con los movimientos posteriores" if st['fecha'] else None
    mercado = hacienda_mercado.leer() if con_mercado else None
    pesos = {'terneros': PESO_DESTETE, 'terneras': PESO_DESTETE,
             'vaca': ((hv.get('vacas') or {}).get('peso') or {}).get('valor') or 400, 'toro': 800,
             'novillo': 430, 'vaq_gorda': 335}
    pesos = {k: round(x) for k, x in pesos.items()}
    sistema = hacienda_mercado.precios_sistema(hoy, pesos) if con_mercado and tc else {}
    toro_mercado = None
    if sistema.get('toro') and sistema['toro'].get('precioCabeza'):
        t = sistema['toro']
        toro_mercado = {'valor': round(t['precioCabeza'] / tc[0], 0), 'origen': 'historico', 'casos': 1,
                        'nota': f"{t['fuenteTexto']}, {t['mes']}: {t['detalle']}, $ {_miles(t['precioCabeza'])} ÷ dólar {_miles(tc[0])}"}
    vaq_mercado = None
    if mercado and tc:
        m = hacienda_mercado.por_cabeza(mercado, 'Vaquillonas C/ gtia de pre')
        if m:
            vaq_mercado = {'valor': round(m[0] / tc[0], 0), 'origen': 'historico', 'casos': 1,
                           'nota': f"Entre Surcos y Corrales (promedio semanal publicado por Monasterio Tattersall): vaquillonas con "
                                   f"garantía de preñez, $ {_miles(m[0])} ÷ dólar {_miles(tc[0])} "
                                   f"(semana {mercado['semana']})"}
    for c in camps:
        filas += [
            _fila('gan.meta_vientres', '', c, {'valor': 560, 'origen': 'usuario',
                                               'nota': 'Techo de 2,3 a 2,5 EV/ha sobre 400 ha en ciclo completo (unos 170 EV cada 100 vientres): '
                                                       f'se retienen todas las hembras hasta llegar. {nota_rec}: {vientres:.0f} vientres '
                                                       f'y {recria:.0f} hembras en recría'}),
            _fila('gan.edad_servicio', '', c, {'valor': 15, 'origen': 'usuario', 'nota': 'Definido por Sergio: entore a los 15 meses'}),
            _fila('gan.toros_reposicion', '', c, {'valor': 20, 'origen': 'a_completar', 'nota': 'Estimado: un toro dura 4 a 5 servicios'}),
            _fila('gan.compra_vaquillonas', '', c, {'valor': 0, 'origen': 'usuario', 'nota': 'Para crecer más rápido que con la retención propia'}),
            _fila('gan.precio_vaquillona', '', c, vaq_mercado or {'valor': 1200, 'origen': 'a_completar',
                                                                   'nota': 'Estimado: no se pudo leer el precio de mercado'}),
            _fila('gan.mes_compra_vaq', '', c, {'valor': 4, 'origen': 'usuario', 'nota': 'Antes del invierno'}),
            _fila('gan.ciclo', '', c, {'valor': 1, 'origen': 'usuario', 'nota': 'Definido por Sergio: ciclo completo, se venden novillos gordos'}),
            _fila('gan.peso_novillo', '', c, {'valor': 430, 'origen': 'usuario', 'nota': 'Novillo de 420 a 440 kg a los 18-22 meses'}),
            _fila('gan.kg_dia_recria', '', c, {'valor': 0.65, 'origen': 'a_completar',
                                               'nota': 'Estimado: verdeo en invierno, pastura en primavera y silo para terminar'}),
            _fila('gan.peso_vaq_gorda', '', c, {'valor': 335, 'origen': 'usuario', 'nota': 'Vaquillona gorda de 320 a 350 kg'}),
            _fila('gan.kg_dia_vaq', '', c, {'valor': 0.6, 'origen': 'a_completar', 'nota': 'Estimado: verdeo y silo'}),
            _fila('gan.costo_pastura', '', c, {'valor': 410, 'origen': 'a_completar',
                                               'nota': 'Estimado: semilla, fósforo, herbicidas y labores contratadas (390 a 430)'}),
            _fila('gan.costo_pastura_anual', '', c, {'valor': 90, 'origen': 'a_completar',
                                                     'nota': 'Estimado: fósforo y control de malezas (70 a 110); la renovación sale de la vida útil'}),
            _fila('gan.vida_pastura', '', c, {'valor': 5, 'origen': 'a_completar', 'nota': 'Estimado: 4 a 5 años'}),
            _fila('gastos.mantenimiento', '', c, {'valor': 11000, 'origen': 'a_completar',
                                                  'nota': 'Estimado: el gasto de 2022/23 repartido; en los últimos años casi no se hizo'}),
            _fila('gan.receptividad', '', c, {'valor': 0.6, 'origen': 'a_completar',
                                              'nota': 'Estimado: campo natural en invierno 0,5 a 0,7; los verdeos, el diferido, '
                                                      'el silo y las pasturas suman su propia oferta'}),
            _fila('gan.mes_paricion', '', c, {'valor': rod.get('mesParicion') or 8, 'origen': 'historico' if rod.get('mesParicion') else 'a_completar',
                                              'nota': 'Mes con más nacimientos registrados desde jul/2022'}),
            _fila('gan.mes_cambio', '', c, {'valor': rod.get('mesCambio') or 10, 'origen': 'historico' if rod.get('mesCambio') else 'a_completar',
                                            'nota': 'Mes con más cambios de categoría registrados desde jul/2022'}),
            _fila('gan.prenez', '', c, {'valor': 95, 'origen': 'usuario', 'nota': 'Definido por Sergio'}),
            _fila('gan.prenez_vaquillona', '', c, {'valor': 88, 'origen': 'a_completar',
                                                   'nota': 'Estimado: vaquillonas de 15 meses dan 85 a 90 %'}),
            _fila('gan.gastos_venta', '', c, gcom['hacienda']),
            _fila('gan.destete', '', c, {'valor': 90, 'origen': 'usuario', 'nota': 'Definido por Sergio'}),
            _fila('gan.mortandad', '', c, {'valor': 2, 'origen': 'usuario',
                                           'nota': 'Objetivo definido por Sergio' + (f"; la registrada desde jul/2022 es {mort * 100:.2f} %".replace('.', ',')
                                                                                     if mort else '')}),
            _fila('gan.toros_pct', '', c, {'valor': 3.5, 'origen': 'a_completar',
                                           'nota': 'Estimado: toros cada 100 vientres; los que sobran se venden con el refugo y los que faltan se compran'}),
            _fila('gan.precio_toro', '', c, toro_mercado or {'valor': 3000, 'origen': 'a_completar',
                                                             'nota': 'Estimado: no se pudo leer el precio de los toros'}),
            _fila('gan.refugo', '', c, {'valor': 10, 'origen': 'usuario',
                                         'nota': 'Definido por Sergio; las vacías del tacto salen de la preñez y se venden aparte'}),
            _fila('gan.costo_cab', '', c, {'valor': 15, 'origen': 'a_completar',
                                           'nota': 'Sanidad y reproducción: US$ 15 a 18 por EV en 2020-2026; verdeos, silo y pasturas van aparte'
                                                   + (f'; todo Ganadería de los últimos 12 meses dio US$ {costo_cab:.0f}/cab' if costo_cab else '')}),
        ]
        for k, g, campo in (('gan.precio_ternero', 'terneros', 'precio'), ('gan.peso_ternero', 'terneros', 'peso'),
                            ('gan.mes_ternero', 'terneros', 'mes'), ('gan.precio_ternera', 'terneras', 'precio'),
                            ('gan.peso_ternera', 'terneras', 'peso'), ('gan.precio_vaca', 'vacas', 'precio'),
                            ('gan.peso_vaca', 'vacas', 'peso'), ('gan.mes_vaca', 'vacas', 'mes')):
            propio = (hv.get(g) or {}).get(campo) or {'valor': None, 'origen': 'a_completar'}
            if campo == 'peso' and g in ('terneros', 'terneras'):
                propio = {'valor': PESO_DESTETE, 'origen': 'usuario', 'nota': 'Objetivo definido por Sergio: destete de 180 a 190 kg'
                          + (f"; el vendido desde 2020 pesó {propio['valor']:.0f} kg" if propio.get('valor') else '')}
            clave_m = {'terneros': 'terneros', 'terneras': 'terneras', 'vacas': 'vaca'}.get(g)
            m = sistema.get(clave_m) if campo == 'precio' else None
            if m and tc:
                nota = f"{m['fuenteTexto']}, {m['mes']}: {m['detalle']}, $ {_miles(m['precioKg'])}/kg ÷ dólar {_miles(tc[0])}"
                if propio.get('valor'):
                    nota += f"; lo cobrado por Giamigli desde 2020: {propio['valor']:.2f} US$/kg".replace('.', ',')
                propio = {'valor': round(m['precioKg'] / tc[0], 3), 'origen': 'historico', 'casos': 1, 'nota': nota}
            filas.append(_fila(k, '', c, propio))
        for k, clave_m in (('gan.precio_novillo', 'novillo'), ('gan.precio_vaq_gorda', 'vaq_gorda')):
            m = sistema.get(clave_m)
            filas.append(_fila(k, '', c, {'valor': round(m['precioKg'] / tc[0], 3), 'origen': 'historico', 'casos': 1,
                                          'nota': f"{m['fuenteTexto']}, {m['mes']}: {m['detalle']}, $ {_miles(m['precioKg'])}/kg ÷ dólar {_miles(tc[0])}"}
                               if m and tc else {'valor': None, 'origen': 'a_completar', 'nota': 'No se pudo leer el precio de mercado'}))
        for cul, a in agri.items():
            nombre = (a.get('nombre') or '').lower()
            paquete = next((x for k, x in PAQUETES.items() if k == nombre), None)
            if paquete:
                filas.append(_fila('agri.costo_ha', f'cultivo={cul}', c, {'valor': paquete[0], 'origen': 'a_completar', 'nota': paquete[1]},
                                   a['nombre']))
            ev, nota_f = next((x for k, x in OFERTA_INVIERNO.items() if k in (a.get('nombre') or '').lower()), (None, None))
            if ev:
                filas.append(_fila('gan.oferta_invierno', f'cultivo={cul}', c, {'valor': ev, 'origen': 'a_completar', 'nota': nota_f},
                                   a['nombre']))
        for centro in historico.CENTROS_ESTRUCTURA:
            v = u12['centrosArs'].get(centro)
            if v and centro == 'Impuestos':
                v -= imp['calculadosArs']  # IVA, Ganancias e Ingresos Brutos se calculan aparte
            if v:
                filas.append(_fila('gastos.mensual', f'centro={centro}', c, {'valor': round(v / 12, 2), 'origen': 'historico', 'casos': 12,
                                   'nota': 'Promedio de los últimos 12 meses, en pesos de hoy'}, centro))
        for rubro, v in u12['otrosIngresosArs'].items():
            if v > 0:
                filas.append(_fila('ingresos.mensual', f'rubro={rubro}', c, {'valor': round(v / 12, 2), 'origen': 'historico', 'casos': 12,
                                   'nota': 'Promedio de los últimos 12 meses, en pesos de hoy'}, rubro))
    return filas


def _extremos(ext: dict, agri: dict) -> list[dict]:
    """Peor y mejor campaña desde 2020 contra la mediana (sin 2022/2023). El rinde no tiene historia confiable
    (sale de lo vendido, no de lo cosechado): va estimado."""
    filas = []
    for cul, r in sorted(ext['cultivos'].items()):
        nombre = (agri.get(int(cul)) or {}).get('nombre', cul)
        rp = r.get('precio')
        for clave, lado in (('ext.pes_precio', 'bajo'), ('ext.opt_precio', 'alto')):
            filas.append(_fila(clave, f'cultivo={cul}', '', {
                'valor': round((rp[lado] - 1) * 100, 1) if rp else (-15 if lado == 'bajo' else 15),
                'origen': 'historico' if rp else 'a_completar', 'casos': rp['casos'] if rp else None,
                'nota': ('Peor campaña desde 2020 contra la mediana' if lado == 'bajo' else 'Mejor campaña desde 2020 contra la mediana')
                if rp else 'Estimado: no hay ventas suficientes'}, nombre))
    filas += [
        _fila('ext.pes_rinde', '', '', {'valor': -30, 'origen': 'a_completar', 'nota': 'Estimado (un año de sequía): lo vendido no mide el rinde'}),
        _fila('ext.opt_rinde', '', '', {'valor': 15, 'origen': 'a_completar', 'nota': 'Estimado (un año muy bueno): lo vendido no mide el rinde'}),
    ]
    h = ext.get('hacienda')
    for clave, lado in (('ext.pes_hacienda', 'bajo'), ('ext.opt_hacienda', 'alto')):
        filas.append(_fila(clave, '', '', {'valor': round((h[lado] - 1) * 100, 1) if h else (-20 if lado == 'bajo' else 20),
                                          'origen': 'historico' if h else 'a_completar', 'casos': h['casos'] if h else None,
                                          'nota': 'Campaña de precio más bajo desde 2020 contra la mediana' if lado == 'bajo'
                                          else 'Campaña de precio más alto desde 2020 contra la mediana'}))
    return filas


def _oportunidades(pastaje: dict | None, tc: float | None) -> list[dict]:
    """Supuestos de las comparaciones de la pestaña Oportunidades."""
    usd = pastaje['arsCabMes'] / tc if pastaje and tc else None
    return [
        _fila('opo.silo_meses', '', '', {'valor': 3, 'origen': 'a_completar', 'nota': 'Estimado: cuánto se guarda antes de vender'}),
        _fila('opo.silo_costo', '', '', {'valor': 9, 'origen': 'a_completar',
                                         'nota': 'Estimado (us$ 8 a 10/t en la zona): completar con lo que cobran el embolsado, la bolsa y la extracción'}),
        _fila('opo.silo_merma', '', '', {'valor': 1, 'origen': 'a_completar', 'nota': 'Estimado: grano que se pierde en la bolsa'}),
        _fila('opo.mezcla_pct', '', '', {'valor': 25, 'origen': 'usuario',
                                         'nota': 'Parte de las ha del cultivo de menor margen que se pasa al de mayor margen'}),
        _fila('opo.recria_meses', '', '', {'valor': 5, 'origen': 'a_completar', 'nota': 'Estimado: del destete a la venta como novillito (4 a 6 meses)'}),
        _fila('opo.recria_kg_dia', '', '', {'valor': 0.5, 'origen': 'a_completar',
                                            'nota': 'Estimado: 0,4 a 0,5 kg/día sobre avena'}),
        _fila('opo.recria_precio', '', '', {'valor': 90, 'origen': 'a_completar',
                                            'nota': 'Estimado: el kilo de novillito vale menos que el de ternero'}),
        _fila('opo.pastaje', '', '', {'valor': round(usd, 2) if usd else None, 'origen': 'historico' if usd else 'a_completar',
                                      'casos': 1 if usd else None,
                                      'nota': f"Última liquidación de pastaje ({pastaje['periodo']}): {pastaje['kgCabMes']:.1f} kg por cabeza por mes"
                                              .replace('.', ',') if usd else 'Completar con lo que se cobra por cabeza'}),
        _fila('opo.seguro_tasa', '', '', {'valor': 3, 'origen': 'a_completar', 'nota': 'Estimado: completar con la tasa de la aseguradora'}),
        _fila('opo.granizo', '', '', {'valor': 50, 'origen': 'usuario', 'nota': 'Daño con el que se compara asegurar o no'}),
    ]


def _impuestos(imp: dict) -> list[dict]:
    filas = [_fila('imp.iva_ventas', '', '', {'valor': imp['ivaVenta'] or 10.5, 'origen': 'historico' if imp['ivaVenta'] else 'a_completar',
                                              'casos': imp['casosIvaVenta'], 'nota': 'Alícuota de las liquidaciones de granos de los últimos 2 años'})]
    for centro, (pct, n) in sorted(imp['ivaCompras'].items()):
        if centro in ('Agricultura', 'Ganaderia', 'Adm. General'):
            filas.append(_fila('imp.iva_compras', f'centro={centro}', '', {'valor': round(pct, 2), 'origen': 'historico', 'casos': n,
                               'nota': 'IVA sobre el total de las facturas de los últimos 12 meses'}, centro))
    g = imp['ganancias']
    filas += [
        _fila('imp.iva_saldo_favor', '', '', {'valor': 0, 'origen': 'a_completar',
                                              'nota': 'Completar con el saldo técnico a favor de la última declaración de IVA'}),
        _fila('imp.iibb', '', '', {'valor': round(imp['iibbPct'], 3) if imp['iibbPct'] is not None else None,
                                   'origen': 'historico' if imp['iibbPct'] is not None else 'a_completar', 'casos': 12,
                                   'nota': f"Pagado en los últimos 12 meses ($ {imp['iibbPagado']:,.0f}) sobre las ventas de granos y hacienda".replace(',', '.')}),
        _fila('imp.amortizacion', '', '', {'valor': 0, 'origen': 'a_completar',
                                           'nota': 'Completar con las amortizaciones del balance: se restan del resultado para Ganancias'}),
        _fila('imp.ganancias_tasa', '', '', {'valor': 35, 'origen': 'a_completar',
                                             'nota': 'Estimado (alícuota máxima de sociedades): completar con la del contador'}),
        _fila('imp.ganancias_mes', '', '', {'valor': g['fecha'].month if g else 5, 'origen': 'historico' if g else 'a_completar', 'casos': 1,
                                            'nota': f"Mes del último pago ({g['fecha']:%d/%m/%Y})" if g else None}),
        _fila('imp.ganancias_ultimo', '', '', {'valor': round(g['importe'], 2) if g else 0, 'origen': 'historico' if g else 'a_completar',
                                               'casos': 1, 'nota': (f"Saldo de la declaración del {g['fecha']:%d/%m/%Y} ($ {g['saldo']:,.0f}) más los anticipos "
                                                                    f"del ejercicio ($ {g['anticipos']:,.0f}): base de los anticipos de la campaña en curso").replace(',', '.')
                                               if g else 'Impuesto determinado de la última declaración'}),
    ]
    return filas


class Valores:
    """Resuelve un valor con la herencia: escenario por campaña → escenario todas → padre → histórico."""

    def __init__(self, capas: list[list[dict]]):
        self.idx = {}
        for capa in reversed(capas):  # la primera capa (escenario) gana
            for f in capa:
                self.idx[(f['clave'], f.get('ambito') or '', f.get('campania') or '')] = f

    def fila(self, clave, ambito='', campania=''):
        return self.idx.get((clave, ambito, campania)) or self.idx.get((clave, ambito, ''))

    def get(self, clave, ambito='', campania='', defecto=None):
        f = self.fila(clave, ambito, campania)
        return defecto if not f or f.get('valor') is None else float(f['valor'])

    def ambitos(self, clave):
        return sorted({a for (k, a, _) in self.idx if k == clave})


def _orden_lote(numero) -> tuple:
    """Lote 2A antes que 10A: primero el número, después las letras."""
    import re
    m = re.match(r'(\d+)(.*)', str(numero or ''))
    return (int(m.group(1)), m.group(2)) if m else (9999, str(numero))


def _es_pastura(agri: dict, cultivo: int) -> bool:
    return 'pastura' in str((agri.get(cultivo) or {}).get('nombre', '')).lower()
