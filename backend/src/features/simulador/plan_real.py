"""Plan contra real, mes a mes (T036): lo que proyectó una simulación anterior contra lo que pasó según los extractos.
Las simulaciones nuevas ya usan lo real en los meses cargados; esto muestra la diferencia, agrupada como en el flujo."""

from __future__ import annotations

from collections import defaultdict
from datetime import date

BLOQUES = {'ingresos': 'Ingresos', 'agricultura': 'Egresos de agricultura', 'ganaderia': 'Egresos de hacienda',
           'estructura': 'Estructura', 'impuestos': 'Impuestos', 'financiero': 'Financiero',
           'credito': 'Créditos (capital)', 'socios': 'Socios'}
CAPITAL = ('Crédito tomado', 'Devolución de crédito')


def _bloque(actividad: str, rubro: str, importe: float) -> str:
    if actividad == 'socios' or rubro == 'Cuenta de socios':
        return 'socios'
    if rubro in CAPITAL:
        return 'credito'
    if actividad == 'ingresos' or importe > 0:
        return 'ingresos'
    return actividad if actividad in BLOQUES else 'estructura'


def comparar(plan: dict, real: list[dict], hoy: date) -> dict:
    """plan: simulación anterior (líneas proyectadas); real: líneas reales de la simulación más nueva."""
    corte = str(plan['fechaCorte'])[:7]
    meses_real = sorted({r['periodo'] for r in real if r['periodo'] >= corte})
    if not meses_real:
        return {'desde': corte, 'meses': []}
    pl = defaultdict(lambda: defaultdict(float))
    re_ = defaultdict(lambda: defaultdict(float))
    for l in plan['lineas']:
        mes = str(l['fecha'])[:7]
        if corte <= mes <= meses_real[-1]:
            ars = l['usd'] * l['tc']
            pl[(mes, _bloque(l['actividad'], l['rubro'], ars))][l['rubro']] += ars
    dia_corte = str(plan['fechaCorte'])[:10]
    for r in real:
        if r['periodo'] in meses_real:
            ars = r['ars']
            if r['periodo'] == corte and r.get('movimientos'):  # el mes del corte: solo lo posterior a la simulación
                ars = sum(m['ars'] for m in r['movimientos'] if str(m['fecha'])[:10] >= dia_corte)
            if ars:
                re_[(r['periodo'], _bloque(r['actividad'], r['rubro'], r['ars']))][r['rubro']] += ars
    actual = f'{hoy.year}-{hoy.month:02d}'
    meses = []
    for m in meses_real:
        filas = []
        for b, titulo in BLOQUES.items():
            p, r = pl.get((m, b), {}), re_.get((m, b), {})
            if not p and not r:
                continue
            tp, tr = sum(p.values()), sum(r.values())
            filas.append({'bloque': b, 'titulo': titulo, 'plan': round(tp, 2), 'real': round(tr, 2), 'diferencia': round(tr - tp, 2),
                          'rubrosPlan': sorted(({'rubro': k, 'ars': round(v, 2)} for k, v in p.items()), key=lambda x: x['ars']),
                          'rubrosReal': sorted(({'rubro': k, 'ars': round(v, 2)} for k, v in r.items()), key=lambda x: x['ars'])})
        neto_p = sum(f['plan'] for f in filas)
        neto_r = sum(f['real'] for f in filas)
        meses.append({'mes': m, 'parcial': m == actual, 'filas': filas,
                      'neto': {'plan': round(neto_p, 2), 'real': round(neto_r, 2), 'diferencia': round(neto_r - neto_p, 2)}})
    return {'desde': corte, 'meses': meses}
