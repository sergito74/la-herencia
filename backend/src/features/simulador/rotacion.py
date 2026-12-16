"""Plan de campañas: qué se siembra en cada lote en las campañas que vienen.

La primera campaña es el plan agrícola cargado. Las siguientes salen de la rotación del lote (criterio del agrónomo,
revisión del 16/12/2026), salvo lo que el escenario cambie a mano; un cambio arrastra la rotación de las campañas
siguientes:

    Maíz → Soja 1ª → Trigo + Soja 2ª → Girasol → Maíz
    Maíz diferido o sorgo → Soja 1ª (detrás del diferido no va trigo); trigo solo (falló la 2ª) → Maíz.
    Lote anegable: Soja 1ª ↔ Maíz, sin trigo ni girasol (son los que se pierden con el agua).
    Girasol: no antes de 4 años en el mismo lote (sclerotinia, Phomopsis); si toca antes, va Maíz.
    Lotes ganaderos (verdeos y pasturas, o solo sorgo / maíz diferido en las últimas campañas): repiten su forraje.
"""

from __future__ import annotations

SIGUIENTE = {'maiz': 'soja1', 'maiz diferido': 'soja1', 'sorgo': 'soja1', 'soja1': 'trigo+soja2',
             'trigo+soja2': 'girasol', 'cebada+soja2': 'girasol', 'girasol': 'maiz', 'trigo': 'maiz', 'cebada': 'maiz',
             'soja2': 'maiz'}
ANEGABLE = {'maiz': 'soja1', 'maiz diferido': 'soja1', 'sorgo': 'soja1', 'soja1': 'maiz', 'trigo+soja2': 'maiz',
            'cebada+soja2': 'maiz', 'girasol': 'maiz', 'trigo': 'maiz', 'cebada': 'maiz', 'soja2': 'maiz'}
ETAPA_CULTIVOS = {'maiz': ('maiz',), 'soja1': ('soja primera',), 'trigo+soja2': ('trigo', 'soja segunda'),
                  'girasol': ('girasol',)}
FORRAJE_FIJO = ('sorgo', 'maiz diferido')  # en un lote que solo tuvo estos y verdeos, son silo / diferido para la hacienda
# Transición a campo ganadero (Sergio y agente agrónomo, 16/12/2026): desde la segunda campaña del plan, lo que va en
# cada lote; la última etapa se repite. La pastura se implanta en el otoño tras un antecesor con poco rastrojo.
TRANSICION = {
    **{n: [('pastura',)] for n in ('6', '6A', '8A', '5', '7A', '6B', '6C')},
    **{n: [('avena',)] for n in ('1B1', '3C')},
    **{n: [('maiz diferido',)] for n in ('3AL', '3AB')},
    **{n: [('trigo',), ('pastura',)] for n in ('2A', '2B')},
    '3B': [('maiz',), ('soja primera',), ('pastura',)],
}
TOPE_GIRASOL = 25  # % de la superficie agrícola
AÑOS_GIRASOL = 4


def norm(nombre: str) -> str:
    return str(nombre or '').lower().replace('í', 'i').replace('á', 'a').strip()


def etapa(nombres: list[str]) -> str:
    ns = {norm(n) for n in nombres}
    for invierno in ('trigo', 'cebada'):
        if invierno in ns and 'soja segunda' in ns:
            return f'{invierno}+soja2'
    for n in ('maiz', 'maiz diferido', 'soja primera', 'girasol', 'sorgo', 'trigo', 'cebada', 'soja segunda'):
        if n in ns:
            return {'soja primera': 'soja1', 'soja segunda': 'soja2'}.get(n, n)
    return ''


def _ids(nombres: dict, etapa_: str) -> list | None:
    por_nombre = {norm(n): i for i, n in nombres.items()}
    ids = [por_nombre.get(n) for n in ETAPA_CULTIVOS.get(etapa_, ())]
    return ids if ids and all(ids) else None


def planificar(plan: dict, cambios: dict, anegables: set) -> tuple[dict, list[dict]]:
    """plan: {campanias, lotes: [{lote, numero, ha, cultivos}], historia: {lote: {campania: [ids]}}, nombres: {id: nombre},
    forraje: [ids]}. cambios: {(lote, campania): [ids]} hechos en el escenario. anegables: lotes marcados.
    Devuelve ({campania: {lote: {'cultivos', 'origen', 'uso'}}}, avisos)."""
    nombres, forraje = plan['nombres'], set(plan['forraje'])
    camps = plan['campanias']
    ha = {l['lote']: float(l['ha'] or 0) for l in plan['lotes']}
    es_girasol = lambda cult: any(norm(nombres.get(i)) == 'girasol' for i in cult)  # noqa: E731
    hist = {l['lote']: dict(plan['historia'].get(l['lote'], {})) for l in plan['lotes']}
    fijo = {}
    for l in plan['lotes']:
        previas = [hist[l['lote']][c] for c in sorted(hist[l['lote']]) if c < camps[0]][-AÑOS_GIRASOL:]
        es_forraje = lambda i: norm(nombres.get(i)) in FORRAJE_FIJO or i in forraje  # noqa: E731
        fijo[l['lote']] = bool(previas) and all(es_forraje(i) for cs in previas for i in cs) and all(es_forraje(i) for i in l['cultivos'])
    out: dict = {c: {} for c in camps}
    avisos: list[dict] = []
    ant = {l['lote']: None for l in plan['lotes']}
    for k, c in enumerate(camps):
        for l in plan['lotes']:
            lote, prev = l['lote'], ant[l['lote']]
            etapas = TRANSICION.get(str(l['numero']).upper())
            if (lote, c) in cambios:
                cult, origen = list(cambios[(lote, c)]), 'usuario'
            elif k >= 1 and etapas:
                por_nombre = {norm(n): i for i, n in nombres.items()}
                ids = [por_nombre.get(n) for n in etapas[min(k, len(etapas)) - 1]]
                cult, origen = ([i for i in ids if i] or list(prev)), 'transicion'
            elif k == 0:
                cult, origen = list(l['cultivos']), 'plan'
            elif fijo[lote] or all(i in forraje for i in prev):
                cult, origen = list(prev), 'rotacion'
            else:
                sig = (ANEGABLE if lote in anegables else SIGUIENTE).get(etapa([nombres.get(i, '') for i in prev]))
                recientes = [hist[lote][x] for x in sorted(hist[lote]) if x < c][-(AÑOS_GIRASOL - 1):]
                if sig == 'girasol' and any(es_girasol(cs) for cs in recientes):
                    sig = 'maiz'
                cult, origen = (_ids(nombres, sig) or list(prev)) if sig else list(prev), 'rotacion'
            out[c][lote] = {'cultivos': cult, 'origen': origen}
        # Tope de girasol: lo que la rotación manda de más pasa a maíz, empezando por los lotes chicos.
        agri = sum(ha[lt] for lt, p in out[c].items() if p['cultivos'] and not all(i in forraje for i in p['cultivos']))
        rotados = sorted((lt for lt, p in out[c].items() if p['origen'] == 'rotacion' and es_girasol(p['cultivos'])), key=lambda lt: ha[lt])
        maiz = _ids(nombres, 'maiz')
        while maiz and rotados and agri and sum(ha[lt] for lt, p in out[c].items() if es_girasol(p['cultivos'])) / agri * 100 > TOPE_GIRASOL:
            out[c][rotados.pop(0)]['cultivos'] = list(maiz)
        for l in plan['lotes']:
            lote = l['lote']
            p = out[c][lote]
            cult = p['cultivos']
            p['uso'] = 'ganadero' if cult and all(i in forraje for i in cult) else ('agricola' if cult else 'sin uso')
            # Controles agronómicos de lo que se cambió o del plan cargado (la rotación ya los respeta).
            if p['origen'] not in ('rotacion', 'transicion'):
                ns = [norm(nombres.get(i)) for i in cult]
                previo = [hist[lote][x] for x in sorted(hist[lote]) if x < c]
                if 'girasol' in ns and any(es_girasol(cs) for cs in previo[-(AÑOS_GIRASOL - 1):]):
                    avisos.append({'campania': c, 'lote': l['numero'], 'texto': f'Girasol en el lote {l["numero"]} antes de '
                                   f'{AÑOS_GIRASOL} años del anterior: riesgo de sclerotinia y Phomopsis'})
                if previo and etapa([nombres.get(i, '') for i in previo[-1]]) in ('soja1', 'soja2') and etapa(ns) == 'soja1':
                    avisos.append({'campania': c, 'lote': l['numero'], 'texto': f'Soja sobre soja en el lote {l["numero"]}'})
                if lote in anegables and any(n in ('trigo', 'cebada') for n in ns):
                    avisos.append({'campania': c, 'lote': l['numero'], 'texto': f'Trigo en el lote {l["numero"]}, que se anega'})
            hist[lote][c] = cult
            ant[lote] = cult
        gira = sum(ha[lt] for lt, p in out[c].items() if es_girasol(p['cultivos']))
        if agri and gira / agri * 100 > TOPE_GIRASOL:
            avisos.append({'campania': c, 'lote': '', 'texto': f'Girasol en {gira:.0f} ha, el {gira / agri * 100:.0f} % de la '
                           f'superficie agrícola: conviene no pasar del {TOPE_GIRASOL} %'.replace('.', ',')})
    return out, avisos
