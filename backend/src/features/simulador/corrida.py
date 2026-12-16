"""Orquesta una simulación: lee (historia, saldo, compromisos), calcula en memoria y guarda la foto congelada."""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from datetime import date, timedelta

from . import fuentes, futuros, historico, oportunidades as opo, rodeo as rodeo_mod, inversiones as inv, plan_real, motor, palancas as pal, parametros, repository, riesgo, rotacion
from .tiempo import campania_de

_cache: dict = {}
_lock = threading.Lock()
TTL = 3600  # la historia y los extractos cambian poco: se releen a la hora o al recalcular con datos nuevos


def _vigente(cache: dict, hoy: date) -> dict | None:
    c = cache.get(hoy)
    return c if c and c['t'] > time.time() - TTL else None


def _datos_del_dia(hoy: date, refrescar: bool = False) -> dict:
    # Quien encuentra la lectura vigente no espera: el candado es solo para no leer dos veces lo mismo.
    if not refrescar and (c := _vigente(_cache, hoy)):
        return c
    t0 = time.time()
    with _lock:
        c = _vigente(_cache, hoy)
        if c and (not refrescar or c['t'] >= t0):
            return c
        inicio = date(int(campania_de(hoy)[:4]), 7, 1)
        from src.features.flujo_caja import repository as flujo
        real = flujo.flujo_por_rubro(inicio, hoy, 'mes', 'ARS')
        saldo = fuentes.saldo_inicial(hoy)
        # Saldo de hoy = el del Flujo de caja real (FIMA con sus rescates del mes, no solo la valuación del cierre
        # anterior): así coincide al centavo con esa pantalla (SC-001).
        ultimo = {cta: vals[max(vals)] for cta, vals in real['saldoFinalPorCuenta'].items() if vals}
        if ultimo:
            saldo = {**saldo, 'cuentas': ultimo, 'total': round(sum(ultimo.values()), 2)}
        c = {'t': time.time(), 'precarga': parametros.precarga(hoy, real=real), 'plan': parametros.plan_base(hoy), 'saldo': saldo,
             'u12': historico.ultimos_12_meses(hoy), 'real': real, 'rodeo': historico.rodeo_inicial()}
        _cache.clear()
        _cache[hoy] = c
        return c


_comp: dict = {}
_lock_comp = threading.Lock()


def _comprometido(hoy: date, fresco: bool = False) -> list[dict]:
    """Compromisos del día (lento de leer): Recalcular los relee; las consultas usan la última lectura de la hora."""
    if not fresco and (c := _vigente(_comp, hoy)):
        return c['v']
    t0 = time.time()
    with _lock_comp:
        c = _vigente(_comp, hoy)
        if not c or (fresco and c['t'] < t0):
            c = {'t': time.time(), 'v': fuentes.comprometido(hoy)}
            _comp.clear()
            _comp[hoy] = c
    return c['v']


def _href(origen: dict) -> str | None:
    if origen.get('tabla') == 'Compras' and origen.get('id'):
        return f"/compras/{origen['id']}/editar"
    if origen.get('href'):
        return origen['href']
    if origen.get('tipo') == 'palanca':
        return '/finanzas/simulador?tab=financiamiento'
    if origen.get('tipo') == 'inversion':
        return '/finanzas/simulador?tab=inversiones'
    if origen.get('tipo') == 'poliza':
        return '/finanzas/simulador?tab=riesgo'
    if origen.get('tabla') in ('eCheq', 'Transferencia'):
        return '/finanzas/ordenes-pago'
    return None


RUTAS_DOC = {
    'CompraDeuda': '/compras/{id}/editar',
    'Impuesto': '/finanzas/impuestos/{id}/editar',
    'VentaGranos': '/ventas/granos/{id}/editar',
    'VentaHacienda': '/ventas/hacienda/{id}/editar',
    'Pastaje': '/ventas/pastaje/{id}',
    'Remuneracion': '/personal/remuneraciones',
}


def _documentos(partes: list[dict]) -> dict:
    from src.features.flujo_caja.repository import _obtener_detalles_documentos
    docs = {(d['tipo'], d['id']) for p in partes if (d := p.get('documentoAplicado')) and d.get('id')}
    try:
        return _obtener_detalles_documentos(list(docs)) if docs else {}
    except Exception:  # el detalle es un adorno: sin él igual se enlaza el documento
        return {}


def _movimiento(p: dict, detalles: dict) -> dict:
    d = p.get('documentoAplicado') or {}
    det = detalles.get((d.get('tipo'), d.get('id'))) or {}
    ruta = RUTAS_DOC.get(d.get('tipo'))
    documento = ' '.join(str(x) for x in (det.get('tipoComprobante'), det.get('nroComprobante')) if x) or None
    return {'fecha': str(p['fecha'])[:10], 'contacto': det.get('proveedor') or p.get('contacto'),
            'concepto': det.get('detalleConcepto') or p.get('concepto'), 'documento': documento,
            'cuenta': p.get('cuenta'), 'ars': round(float(p.get('importeArs') or 0), 2),
            'href': ruta.format(id=d['id']) if ruta and d.get('id') else None}


def _real(real: dict, hasta: date) -> tuple[list[dict], list[dict]]:
    """Meses reales de la campaña actual (desde el 1/7), por actividad y rubro, con cada movimiento y su documento."""
    act = {'Agricultura': 'agricultura', 'Ganaderia': 'ganaderia', 'Personal': 'estructura', 'Adm. General': 'estructura',
           'Impuestos': 'impuestos', 'Impuestos bancarios': 'impuestos', 'Socios': 'socios'}
    partes = [p for p in real['_partes'] if p['seccion'] in ('ingresos', 'egresos')]
    detalles = _documentos(partes)
    filas = defaultdict(lambda: [0.0, []])
    for p in partes:
        f = date.fromisoformat(str(p['fecha'])[:10])
        a = 'ingresos' if p['seccion'] == 'ingresos' else act.get(p.get('centroCosto'), 'estructura')
        fila = filas[(f'{f.year}-{f.month:02d}', a, p.get('rubro') or 'Sin rubro')]
        fila[0] += float(p.get('importeArs') or 0)
        fila[1].append(_movimiento(p, detalles))
    lineas = [{'periodo': k[0], 'actividad': k[1], 'rubro': k[2], 'capa': 'R', 'ars': round(v, 2),
               'movimientos': sorted(m, key=lambda x: x['fecha'])} for k, (v, m) in filas.items()]
    saldos = [{'periodo': k, 'saldoArs': round(v, 2)} for k, v in real['saldoFinalPorPeriodo'].items()]
    return lineas, saldos


_planes: dict = {}


def cambios_plan(capas: list[list[dict]]) -> tuple[dict, set]:
    """Cultivos cambiados a mano por lote y campaña, y lotes anegables, de las capas del escenario (gana la más cercana)."""
    cambios, aneg = {}, {}
    for capa in capas:
        for f in capa:
            if f['clave'] == 'plan.lote':
                cambios.setdefault((int(f['ambito'].split('=')[1]), f['campania']),
                                   [int(x) for x in (f.get('texto') or '').split(',') if x.strip()])
            elif f['clave'] == 'plan.anegable':
                aneg.setdefault(int(f['ambito'].split('=')[1]), bool(f['valor']))
    return cambios, {l for l, a in aneg.items() if a}


def lluviosos(capas: list[list[dict]]) -> frozenset:
    """Campañas marcadas como año lluvioso en el escenario (gana la capa más cercana)."""
    marcas: dict = {}
    for capa in capas:
        for f in capa:
            if f['clave'] == 'plan.lluvioso':
                marcas.setdefault(f['campania'], bool(f['valor']))
    return frozenset(c for c, m in marcas.items() if m)


def plan_de(datos: dict, capas: list[list[dict]]) -> tuple[dict, list[dict]]:
    cambios, aneg = cambios_plan(capas)
    clave = (datos.get('t'), frozenset((k, tuple(v)) for k, v in cambios.items()), frozenset(aneg))
    if clave not in _planes:
        if len(_planes) > 100:
            _planes.clear()
        _planes[clave] = rotacion.planificar(datos['plan'], cambios, aneg)
    return _planes[clave]


def _base(esc: dict, datos: dict, capas: list[list[dict]] | None = None) -> list[dict]:
    """Lo histórico del día más las hectáreas y rindes del plan de campañas de este escenario (o de estas capas)."""
    if 'plan' not in datos:
        return datos['precarga']
    capas = _capas(esc, {}) if capas is None else capas
    plan, _ = plan_de(datos, capas)
    lluv = lluviosos(capas)
    clave = ('filas', datos.get('t'), id(plan), lluv)
    if clave not in _planes:
        _planes[clave] = (plan, datos['precarga'] + parametros.filas_plan(datos['plan'], plan, lluv))
    return _planes[clave][1]


def _capas(esc: dict, textos: dict) -> list[list[dict]]:
    """Cambios del escenario, luego los de su padre, y así hasta el Base (el histórico va aparte)."""
    capas, e = [], esc
    while e:
        capa = [{**c, 'valor': float(c['valor']) if c['valor'] is not None else None, 'origen': 'usuario',
                 'ambitoTexto': textos.get((c['clave'], c['ambito']), c['ambito']), 'escenario': e['id']}
                for c in repository.cambios(e['id'])]
        capas.append(capa)
        e = repository.escenario(e['padre']) if e.get('padre') else None
    return capas


def _cadena(esc: dict) -> list[int]:
    ids, e = [], esc
    while e:
        ids.append(e['id'])
        e = repository.escenario(e['padre']) if e.get('padre') else None
    return ids


def _proyectar(esc: dict, datos: dict, comp: list[dict], capas: list[list[dict]], hoy: date,
               aplicadas: list[dict] | None = None, extra: dict | None = None) -> dict:
    """extra: líneas, eventos y pólizas que se suman sin guardarse (oportunidades)."""
    valores = parametros.Valores(capas + [_base(esc, datos, capas)])
    cadena = _cadena(esc)
    if aplicadas is None:
        aplicadas = repository.palancas(cadena)
    extra = extra or {}
    return motor.proyectar(valores, hoy, datos['saldo']['total'], [dict(c) for c in comp], datos['u12']['patronAgri'],
                           esc['campanias'] or 5, rodeo=datos.get('rodeo'), palancas=pal.lineas_motor(aplicadas),
                           eventos=repository.eventos_riesgo(cadena) + extra.get('eventos', []),
                           polizas=_con_costo(repository.polizas(cadena) + extra.get('polizas', []), hoy),
                           inversiones=inv.lineas(repository.eventos_riesgo(cadena, ('inversion',)), hoy) + extra.get('lineas', []))


def _con_costo(polizas: list[dict], hoy: date) -> list[dict]:
    """Sin suma cargada, la suma por ha es el costo del cultivo del estimador (como el informe a la aseguradora):
    el de la campaña de la póliza o, si todavía no tiene órdenes, el de la campaña en curso."""
    out = []
    for p in polizas:
        if not p.get('sumaHaUsd'):
            cul = str(p['cultivo'])
            costo = _costos_por_cultivo(p['campania'], {cul}).get(cul) or _costos_por_cultivo(campania_de(hoy), {cul}).get(cul)
            p = {**p, 'costoCultivoHa': costo}
        out.append(p)
    return out


def recalcular(id_escenario: int, refrescar: bool = False) -> dict:
    hoy = date.today()
    esc = repository.escenario(id_escenario)
    datos = _datos_del_dia(hoy, refrescar)
    textos = {(f['clave'], f['ambito']): f['ambitoTexto'] for f in _base(esc, datos)}
    capas = _capas(esc, textos)
    comp = _comprometido(hoy, fresco=True)
    r = _proyectar(esc, datos, comp, capas, hoy)
    r['banda'] = banda(esc, datos, comp, capas, hoy, r)
    for l in r['lineas']:
        l['origen']['href'] = _href(l['origen'])
    r['real'], r['saldosReales'] = _real(datos['real'], hoy)
    r['real'] = {'lineas': r['real'], 'saldos': r['saldosReales']}
    resumen = defaultdict(lambda: [0.0, 0.0])
    for l in r['lineas']:
        k = (l['periodo'], l['actividad'], l['rubro'], l['capa'])
        resumen[k][0 if l['usd'] > 0 else 1] += l['usd']
    filas = [{'periodo': k[0], 'actividad': k[1], 'rubro': k[2], 'capa': k[3], 'ingreso': round(v[0], 2), 'egreso': round(-v[1], 2)}
             for k, v in resumen.items()]
    filas += [{'periodo': p['periodo'], 'actividad': 'total', 'rubro': 'Saldo', 'capa': 'T', 'ingreso': 0, 'egreso': 0,
               'saldo': p['saldoUsd']} for p in r['periodos']]
    efectivos = [f for f in _base(esc, datos)] + [c for capa in capas for c in capa]
    id_ = repository.guardar_simulacion(id_escenario, hoy, r, efectivos, datos['saldo'], filas)
    caducar_escenarios()
    threading.Thread(target=_precalcular, args=(id_,), daemon=True).start()
    return {'idSimulacion': id_}


def _precalcular(id_simulacion: int) -> None:
    """Deja listas las oportunidades (y los costos por cultivo que usan) para cuando se abra esa pestaña."""
    try:
        oportunidades(id_simulacion)
    except Exception:  # si falla, se calcula al abrir la pestaña
        pass


def _escalar(valores: parametros.Valores, reglas: list[tuple[str, str | None, float]]) -> list[dict]:
    """Capa que multiplica los valores efectivos de esas claves (y ámbitos) por un factor."""
    capa = []
    for (k, amb, _), f in valores.idx.items():
        for clave, ambito, factor in reglas:
            if k == clave and (ambito is None or ambito == amb) and f.get('valor') is not None:
                capa.append({**f, 'valor': float(f['valor']) * factor, 'escenario': -1})
    return capa


def banda(esc: dict, datos: dict, comp: list[dict], capas: list[list[dict]], hoy: date, r: dict) -> dict:
    """T034: el mismo escenario con los precios, el rinde y la hacienda de la peor y la mejor campaña."""
    valores = parametros.Valores(capas + [_base(esc, datos, capas)])
    out = {}
    for lado, pre in (('pesimista', 'pes'), ('optimista', 'opt')):
        reglas = [('agri.precio', amb, 1 + (valores.get(f'ext.{pre}_precio', amb, '', 0) or 0) / 100)
                  for amb in valores.ambitos(f'ext.{pre}_precio')]
        reglas.append(('agri.rinde', None, 1 + (valores.get(f'ext.{pre}_rinde', '', '', 0) or 0) / 100))
        h = 1 + (valores.get(f'ext.{pre}_hacienda', '', '', 0) or 0) / 100
        reglas += [('gan.precio_ternero', None, h), ('gan.precio_vaca', None, h)]
        x = _proyectar(esc, datos, comp, [_escalar(valores, reglas)] + capas, hoy)
        out[lado] = {'saldoMinimoUsd': x['minimo']['saldoUsd'], 'fechaPrimerQuiebre': x['quiebre']['hasta'] if x['quiebre'] else None,
                     'saldos': {p['periodo']: p['saldoUsd'] for p in x['periodos']}}
    return out


_lock_base = threading.Lock()


def asegurar_base() -> dict:
    hoy = date.today()
    b = repository.base(campania_de(hoy))
    vieja = lambda u: not u or not u['fechaCorte'] or str(u['fechaCorte'])[:10] != hoy.isoformat()  # noqa: E731
    ult = repository.ultima_simulacion(b['id'])
    # El Base se actualiza solo (FR-028): si la última simulación no es de hoy, se recalcula al abrir (una sola vez).
    if vieja(ult):
        with _lock_base:
            ult = repository.ultima_simulacion(b['id'])
            if vieja(ult):
                recalcular(b['id'])
                ult = repository.ultima_simulacion(b['id'])
    return {**b, 'ultima': ult}


def parametros_de(id_escenario: int, tema: str | None = None) -> list[dict]:
    """Planilla de parámetros: valor efectivo (propio, heredado de los escenarios de arriba o histórico)."""
    hoy = date.today()
    datos = _datos_del_dia(hoy)
    esc = repository.escenario(id_escenario)
    capas = _capas(esc, {})
    out = []
    for f in _base(esc, datos):
        if tema and f['tema'] != tema:
            continue
        c = None
        for capa in capas:
            idx = {(x['clave'], x['ambito'], x['campania']): x for x in capa}
            c = idx.get((f['clave'], f['ambito'], f['campania'])) or idx.get((f['clave'], f['ambito'], ''))
            if c:
                break
        propio = bool(c) and c['escenario'] == id_escenario
        out.append({**f, 'valor': c['valor'] if c else f['valor'], 'editado': propio, 'heredado': bool(c) and not propio,
                    'origen': 'usuario' if c else f['origen']})
    return out


def diferencias(id_escenario: int) -> list[dict]:
    """Cada cambio respecto del Base y cuánto mueve el saldo mínimo: se recalcula sin ese cambio y se compara."""
    hoy = date.today()
    esc = repository.escenario(id_escenario)
    datos = _datos_del_dia(hoy)
    textos = {(f['clave'], f['ambito']): f['ambitoTexto'] for f in _base(esc, datos)}
    hist = {(f['clave'], f['ambito'], f['campania']): f for f in _base(esc, datos)}
    capas = _capas(esc, textos)
    propias = capas[:-1] if len(capas) > 1 else []  # lo del Base no es diferencia
    if not any(propias):
        return []
    comp = _comprometido(hoy)
    minimo = _proyectar(esc, datos, comp, capas, hoy)['minimo']['saldoUsd']
    vistos, out = set(), []
    for capa in propias:
        for c in capa:
            k = (c['clave'], c['ambito'], c['campania'])
            if k in vistos:
                continue
            vistos.add(k)
            sin = [[x for x in cp if (x['clave'], x['ambito'], x['campania']) != k] for cp in capas]
            otro = _proyectar(esc, datos, comp, sin, hoy)['minimo']['saldoUsd']
            h = hist.get(k) or hist.get((c['clave'], c['ambito'], next((x[2] for x in hist if x[:2] == k[:2]), '')))
            if c['clave'] in ('plan.lote', 'plan.anegable', 'plan.lluvioso'):
                h = _etiqueta_plan(c, datos)
            out.append({'clave': c['clave'], 'ambito': c['ambito'], 'campania': c['campania'],
                        'etiqueta': (h or {}).get('etiqueta', c['clave']), 'ambitoTexto': c.get('ambitoTexto') or '',
                        'unidad': (h or {}).get('unidad', ''), 'valor': c['valor'], 'valorBase': (h or {}).get('valor'),
                        'heredado': c['escenario'] != id_escenario, 'efectoUsd': round(minimo - otro, 2),
                        'valorTexto': (h or {}).get('valorTexto'), 'valorBaseTexto': (h or {}).get('valorBaseTexto')})
    return sorted(out, key=lambda d: -abs(d['efectoUsd']))


CAPITAL = ('Crédito tomado', 'Devolución de crédito', 'Compra de vaquillonas preñadas', 'Implantación de pasturas')


def _etiqueta_plan(c: dict, datos: dict) -> dict:
    plan = datos.get('plan') or {'lotes': [], 'nombres': {}}
    if c['clave'] == 'plan.lluvioso':
        return {'etiqueta': f"Campaña {c['campania']} lluviosa", 'unidad': '', 'valorTexto': 'Sí' if c['valor'] else 'No',
                'valorBaseTexto': 'No'}
    lote = int(c['ambito'].split('=')[1])
    numero = next((l['numero'] for l in plan['lotes'] if l['lote'] == lote), lote)
    if c['clave'] == 'plan.anegable':
        return {'etiqueta': f'Lote {numero} se anega', 'unidad': '', 'valorTexto': 'Sí' if c['valor'] else 'No', 'valorBaseTexto': 'No'}
    ids = [int(x) for x in (c.get('texto') or '').split(',') if x.strip()]
    return {'etiqueta': f'Cultivo del lote {numero}', 'unidad': '', 'valorBaseTexto': 'Rotación',
            'valorTexto': ' + '.join(plan['nombres'].get(i, str(i)) for i in ids) or 'Sin sembrar'}


def comparar(ids: list[int]) -> list[dict]:
    """Hasta 3 simulaciones: saldo mínimo, primer quiebre y resultado por campaña (lo proyectado, en us$)."""
    out = []
    for i in ids[:3]:
        s = repository.simulacion(i)
        camp = {p['periodo']: p['campania'] for p in s['periodos']}
        res = defaultdict(float)
        for l in s['lineas']:
            if l['rubro'] not in CAPITAL and not l['rubro'].startswith('IVA '):  # el capital de un crédito no es resultado
                res[camp.get(l['periodo'], '')] += l['usd']
        e = repository.escenario(s['idEscenario'])
        out.append({'idSimulacion': i, 'idEscenario': e['id'], 'escenario': e['nombre'], 'esBase': bool(e['esBase']),
                    'ejecutada': s['ejecutada'], 'saldoMinimoUsd': s['saldoMinimoUsd'], 'saldoMinimoArs': s['saldoMinimoArs'],
                    'fechaPrimerQuiebre': s['fechaPrimerQuiebre'], 'faltanteArs': s['faltanteArs'],
                    'resultadoPorCampania': {k: round(v, 2) for k, v in sorted(res.items()) if k}})
    return out


def _sendas(esc: dict, hoy: date) -> motor.Sendas:
    datos = _datos_del_dia(hoy)
    return motor.Sendas(parametros.Valores(_capas(esc, {}) + [_base(esc, datos)]), hoy)


def financiamiento(id_simulacion: int) -> dict:
    """Lo que falta para no bajar del colchón, las formas de cubrirlo y las palancas ya aplicadas en el escenario."""
    hoy = date.today()
    s = repository.simulacion(id_simulacion)
    esc = repository.escenario(s['idEscenario'])
    sendas = _sendas(esc, hoy)
    aplicadas = repository.palancas(_cadena(esc))
    necesidad = round(max(s['colchonUsd'] - s['saldoMinimoUsd'], 0), 2)
    fecha = None
    if s['fechaPrimerQuiebre']:
        q = str(s['fechaPrimerQuiebre'])[:10]
        per = next((p for p in s['periodos'] if str(p['hasta'])[:10] == q), None)
        fecha = date.fromisoformat(str(per['desde'] if per else q)[:10])
    recupera = None
    if fecha:
        # Fin del pozo: el primer período después del mínimo en que la caja vuelve al colchón.
        pers = s['periodos']
        i_min = min(range(len(pers)), key=lambda i: pers[i]['saldoUsd'])
        sig = next((p for p in pers[i_min:] if p['saldoUsd'] >= s['colchonUsd']), None)
        recupera = date.fromisoformat(str(sig['hasta'])[:10]) if sig else None
    opciones = pal.sugerir(repository.lineas(), aplicadas, necesidad, max(fecha, hoy), sendas.tc,
                           recupera or date.max) if fecha else []
    return {'necesidadUsd': necesidad, 'fecha': fecha, 'recupera': recupera, 'opciones': opciones,
            'aplicadas': [{**p, 'propia': p['escenario'] == esc['id'], 'tipoTexto': pal.TIPOS.get(p['tipo'], p['tipo']),
                           'vencimiento': p['fecha'] + timedelta(days=p['plazoDias'])} for p in aplicadas]}


def aplicar_palanca(id_escenario: int, id_linea: int, fecha: date, monto_usd: float) -> int:
    esc = repository.escenario(id_escenario)
    if esc['esBase']:
        raise repository.ErrorUsuario('El Base queda como está: para aplicar una forma de cubrir el quiebre, creá un escenario')
    if monto_usd <= 0:
        raise repository.ErrorUsuario('El monto tiene que ser mayor que cero')
    hoy = date.today()
    l = repository.linea(id_linea)
    if l.get('vigenciaHasta') and str(l['vigenciaHasta'])[:10] < fecha.isoformat():
        raise repository.ErrorUsuario('La línea ya no está vigente en esa fecha')
    tc = _sendas(esc, hoy).tc(fecha)
    monto = monto_usd if l['moneda'] == 'USD' else monto_usd * tc
    if monto > pal.disponible(l, repository.palancas(_cadena(esc))) + 0.01:
        raise repository.ErrorUsuario('El monto supera lo que queda disponible en la línea')
    return repository.aplicar_palanca(id_escenario, fecha, round(monto_usd, 2), {
        'idLinea': l['id'], 'tipo': l['tipo'], 'entidad': l['entidad'], 'moneda': l['moneda'], 'tasaAnual': l['tasaAnual'],
        'plazoDias': l['plazoDias'], 'montoMoneda': round(monto, 2), 'recargoPct': l.get('recargoPct') or 0,
        'comisionPct': l.get('comisionPct') or 0, 'amortizacion': l.get('amortizacion') or 'vencimiento'})


def riesgo_de(id_escenario: int) -> dict:
    """Eventos y pólizas del escenario (propios y heredados) y las opciones para cargarlos: campañas, cultivos y lotes."""
    hoy = date.today()
    esc = repository.escenario(id_escenario)
    datos = _datos_del_dia(hoy)
    cadena = _cadena(esc)
    camps = sorted({f['campania'] for f in _base(esc, datos) if f['clave'] == 'agri.ha'})
    cultivos = {f['ambito'].split('=')[1]: f['ambitoTexto'] for f in _base(esc, datos) if f['clave'] == 'agri.precio'}
    lotes = {}
    for f in _base(esc, datos):
        if f['clave'] == 'agri.ha':
            l = riesgo.lote_de(f['ambito'])
            lotes.setdefault(l, {'id': l, 'nombre': (f['ambitoTexto'] or '').split(' · ')[0], 'cultivos': {}})
            lotes[l]['cultivos'][f['campania']] = riesgo.cultivo_de(f['ambito'])
    marca = lambda x: {**x, 'propio': x['escenario'] == esc['id']}
    return {'campanias': camps, 'cultivos': [{'id': k, 'nombre': v} for k, v in cultivos.items()], 'lotes': list(lotes.values()),
            'eventos': [marca(e) for e in repository.eventos_riesgo(cadena)], 'polizas': [marca(p) for p in repository.polizas(cadena)]}


def _no_base(id_escenario: int) -> None:
    if repository.escenario(id_escenario)['esBase']:
        raise repository.ErrorUsuario('El Base queda como está: para simular un riesgo, creá un escenario')


def guardar_evento(id_escenario: int, d: dict, id_evento: int | None = None) -> int:
    _no_base(id_escenario)
    if d['tipo'] not in riesgo.TIPOS:
        raise repository.ErrorUsuario('Tipo de evento desconocido')
    for k in ('porcentaje', 'pasto', 'gastado'):
        val = d['porcentaje'] if k == 'porcentaje' else (d.get('detalle') or {}).get(k, 0)
        if val is None or not 0 <= val <= 100:
            raise repository.ErrorUsuario('Los porcentajes van de 0 a 100')
    if d['tipo'] == 'granizo' and not d.get('fecha'):
        raise repository.ErrorUsuario('El granizo necesita la fecha, para saber cuándo se cobra el seguro')
    if d['tipo'] == 'sequia':
        d['ambito'] = ''
    return repository.guardar_evento(id_escenario, d, id_evento)


def guardar_poliza(id_escenario: int, d: dict, id_poliza: int | None = None) -> int:
    _no_base(id_escenario)
    if d['formaPago'] not in ('contado', 'cosecha', 'canje'):
        raise repository.ErrorUsuario('Forma de pago desconocida')
    if d['formaPago'] == 'contado' and not d.get('fechaPago'):
        raise repository.ErrorUsuario('Al contado hace falta la fecha de pago')
    if not 0 < d['tasaPct'] <= 100 or not 0 <= (d.get('franquiciaPct') or 0) <= 100 or (d.get('sumaHaUsd') or 0) < 0:
        raise repository.ErrorUsuario('Revisá la tasa, la franquicia y la suma asegurada')
    return repository.guardar_poliza(id_escenario, d, id_poliza)


def _palancas_sensibilidad(valores: parametros.Valores, datos: dict) -> list[tuple[str, list[tuple[str, str | None]]]]:
    """Los parámetros principales: precio de cada cultivo, rinde, costos, hacienda, estructura, dólar e inflación."""
    sembrados = {a.split('cultivo=')[-1] for a in valores.ambitos('agri.rinde')}
    cultivos = sorted({(f['ambito'], f['ambitoTexto']) for f in datos['precarga']
                       if f['clave'] == 'agri.precio' and f['ambito'].split('=')[-1] in sembrados})
    out = [(f'Precio de {txt.lower()}', [('agri.precio', amb)]) for amb, txt in cultivos]
    out += [('Rinde de todos los lotes', [('agri.rinde', None)]), ('Costo agrícola por ha', [('agri.costo_ha', None)]),
            ('Precio de la hacienda', [('gan.precio_ternero', None), ('gan.precio_vaca', None)]),
            ('Costo ganadero por cabeza', [('gan.costo_cab', None)]), ('Gastos de estructura', [('gastos.mensual', None)]),
            ('Suba del dólar', [('tc.devaluacion', None)]), ('Inflación', [('inf.mensual', None)])]
    return [(e, cl) for e, cl in out if any(k == c and (a is None or a == amb) for (k, amb, _) in valores.idx for c, a in cl)]


def sensibilidad(id_simulacion: int, pct: float = 10) -> dict:
    """Tornado (FR-035): un parámetro a la vez, ±pct %, y cuánto mueve el saldo mínimo en us$."""
    clave = ('sens', id_simulacion, pct, date.today())
    if clave in _sens:
        return _sens[clave]
    with _lock_sens:
        _purgar(_sens, -1)
        if clave not in _sens:
            _sens[clave] = _sensibilidad(id_simulacion, pct)
        return _sens[clave]


_sens: dict = {}
TASAS_SENS = ('tc.devaluacion', 'inf.mensual')
_lock_sens = threading.Lock()


def _purgar(cache: dict, pos: int) -> None:
    """Saca lo calculado otros días (la fecha va en la posición `pos` de la clave)."""
    hoy = date.today()
    for k in [k for k in list(cache) if k[pos] != hoy]:
        cache.pop(k, None)


def _sensibilidad(id_simulacion: int, pct: float) -> dict:
    hoy = date.today()
    s = repository.simulacion(id_simulacion)
    esc = repository.escenario(s['idEscenario'])
    datos = _datos_del_dia(hoy)
    textos = {(f['clave'], f['ambito']): f['ambitoTexto'] for f in _base(esc, datos)}
    capas = _capas(esc, textos)
    comp = _comprometido(hoy)
    valores = parametros.Valores(capas + [_base(esc, datos, capas)])
    aplicadas = repository.palancas(_cadena(esc))
    r0 = _proyectar(esc, datos, comp, capas, hoy, aplicadas)
    base = r0['minimo']['saldoUsd']
    quiebre = lambda r: r['quiebre']['hasta'] if r['quiebre'] else None  # noqa: E731
    filas = []
    for etiqueta, claves in _palancas_sensibilidad(valores, datos):
        efecto, fechas = {}, {}
        # Las tasas mensuales (dólar, inflación) se mueven en puntos: 10 % de una suba del 2 % no mueve nada.
        tasa = all(c in TASAS_SENS for c, _ in claves)
        for signo in (-1, 1):
            capa = [{**f, 'valor': float(f['valor']) + signo * pct / 10 if tasa else float(f['valor']) * (1 + signo * pct / 100),
                     'escenario': -1}
                    for (k, amb, _), f in valores.idx.items() if f.get('valor') is not None
                    and any(k == c and (a is None or a == amb) for c, a in claves)]
            r = _proyectar(esc, datos, comp, [capa] + capas, hoy, aplicadas)
            efecto[signo] = round(r['minimo']['saldoUsd'] - base, 2)
            fechas[signo] = quiebre(r)
        filas.append({'etiqueta': etiqueta, 'menos': efecto[-1], 'mas': efecto[1],
                      'variacion': f'{pct / 10:g} punto{"s" if pct != 10 else ""} por mes' if tasa else f'{pct:g} %',
                      'quiebreMenos': fechas[-1], 'quiebreMas': fechas[1]})
    filas.sort(key=lambda f: -max(abs(f['menos']), abs(f['mas'])))
    return {'pct': pct, 'saldoMinimoUsd': base, 'quiebre': quiebre(r0), 'filas': filas}


def inversiones_de(id_escenario: int) -> dict:
    """Compras grandes del escenario (propias y heredadas) y las de los últimos 12 meses que se sacaron del promedio."""
    hoy = date.today()
    esc = repository.escenario(id_escenario)
    datos = _datos_del_dia(hoy)
    evs = repository.eventos_riesgo(_cadena(esc), ('inversion',))
    return {'actividades': inv.ACTIVIDADES, 'formas': inv.FORMAS,
            'inversiones': [{'id': e['id'], 'propio': e['escenario'] == esc['id'], 'fecha': e['fecha'], **e['detalle'],
                             'pagos': [{'fecha': f, 'importe': round(i, 2), 'texto': t} for f, i, t in inv.pagos(e)]} for e in evs],
            'excluidas': sorted(datos['u12'].get('inversiones', []), key=lambda x: x['fecha'])}


def guardar_inversion(id_escenario: int, d: dict, id_evento: int | None = None) -> int:
    if repository.escenario(id_escenario)['esBase']:
        raise repository.ErrorUsuario('El Base queda como está: para cargar una inversión, creá un escenario')
    if d['actividad'] not in inv.ACTIVIDADES or d['forma'] not in inv.FORMAS or d['moneda'] not in ('ARS', 'USD'):
        raise repository.ErrorUsuario('Revisá la actividad, la forma de pago y la moneda')
    if d['importe'] <= 0:
        raise repository.ErrorUsuario('El importe tiene que ser mayor que cero')
    if d['forma'] != 'contado' and not 1 <= (d.get('cuotas') or 0) <= 120:
        raise repository.ErrorUsuario('Las cuotas van de 1 a 120')
    if d['forma'] == 'anticipo' and not 0 < (d.get('anticipoPct') or 0) < 100:
        raise repository.ErrorUsuario('El anticipo va entre 0 y 100 %')
    fecha = d.pop('fecha')
    return repository.guardar_evento(id_escenario, {'tipo': 'inversion', 'campania': campania_de(fecha), 'fecha': fecha, 'ambito': '',
                                                    'porcentaje': None, 'detalle': d}, id_evento, ('inversion',))


def plan_vs_real(id_simulacion: int) -> dict:
    """Lo que proyectó esa simulación contra lo real de la simulación más nueva del mismo escenario."""
    plan = repository.simulacion(id_simulacion)
    ult = repository.ultima_simulacion(plan['idEscenario'])
    actual = repository.simulacion(ult['id']) if ult and ult['id'] != id_simulacion else plan
    real = actual['real']['lineas'] if isinstance(actual.get('real'), dict) else actual.get('real') or []
    return {**plan_real.comparar(plan, real, date.today()), 'simulacion': {'id': plan['id'], 'ejecutada': plan['ejecutada']},
            'realHasta': actual.get('fechaSaldoInicial')}


DESDE_BACKTEST = date(2025, 7, 1)


def backtest(desde: date = DESDE_BACKTEST) -> dict:
    """T037: el simulador corrido como si fuera el {desde}, contra lo que pasó de verdad, mes a mes y rubro por rubro.
    Parte del saldo real de ese día y de los parámetros que salen de la historia anterior; el dólar es el que hubo.
    El rodeo es el de hoy deshaciendo los movimientos posteriores. Sin los compromisos de ese momento (no se pueden reconstruir)."""
    from src.features.flujo_caja import cotizacion, repository as flujo
    hoy = date.today()
    hasta = date(hoy.year, hoy.month, 1) - timedelta(days=1)  # último mes cerrado
    esc = repository.escenario(repository.base(campania_de(hoy))['id'])
    pre = parametros.precarga(desde, con_mercado=False)
    serie = cotizacion.cargar_serie(desde - timedelta(days=10), hasta)
    tc_mes = {}
    for d, v in sorted(serie.items()):
        tc_mes[(d.year, d.month)] = v
    camp_dev = defaultdict(list)
    meses = sorted(tc_mes)
    for a, b in zip(meses, meses[1:]):
        camp_dev[campania_de(date(b[0], b[1], 1))].append(tc_mes[b] / tc_mes[a] - 1)
    real_dev = [{'clave': 'tc.devaluacion', 'ambito': '', 'campania': c, 'valor': round(sum(x) / len(x) * 100, 3), 'origen': 'historico',
                 'escenario': -1} for c, x in camp_dev.items() if x]
    valores = parametros.Valores([real_dev, pre])
    saldo = fuentes.saldo_inicial(desde)
    r = motor.proyectar(valores, desde, saldo['total'], [], historico.ultimos_12_meses(desde)['patronAgri'], 5,
                        rodeo=historico.rodeo_al(desde))
    real = flujo.flujo_por_rubro(desde, hasta, 'mes', 'ARS')
    lineas_reales, saldos_reales = _real(real, hasta)
    comp = plan_real.comparar({'fechaCorte': desde.isoformat(), 'lineas': r['lineas']}, lineas_reales, hoy)
    proy = defaultdict(float)
    for p in r['periodos']:
        proy[str(p['hasta'])[:7]] = p['saldoArs']
    comp['saldos'] = [{'mes': s['periodo'], 'real': s['saldoArs'], 'proyectado': round(proy.get(s['periodo'], 0), 2)}
                      for s in sorted(saldos_reales, key=lambda x: x['periodo']) if s['periodo'] in proy]
    comp['desdeFecha'] = desde
    comp['hasta'] = hasta
    for l in r['lineas']:
        l['origen']['href'] = _href(l['origen'])
    id_ = repository.guardar_simulacion(esc['id'], desde, r, pre, {**saldo, 'fechaExtracto': desde}, [], backtest=comp)
    return {'idSimulacion': id_, **comp}


def ultimo_backtest() -> dict | None:
    s = repository.ultimo_backtest()
    return {'idSimulacion': s['id'], 'ejecutada': s['ejecutada'], **s['backtest']} if s and s.get('backtest') else None


def caducar_escenarios() -> None:
    """Algo del escenario cambió (supuestos, financiamiento, riesgos, inversiones): sensibilidad y oportunidades se rehacen."""
    _sens.clear()
    _opo.clear()


def caducar_cache() -> None:
    _comp.clear()
    _cache.clear()
    caducar_escenarios()


_ = timedelta  # (reservado para la prueba contra lo real)


_opo: dict = {}
_costos: dict = {}


def _costos_por_cultivo(campania: str, cultivos: set[str]) -> dict[str, float]:
    """Costo por ha de cada cultivo según el estimador de costos (campaña en curso). Lento: se guarda por día."""
    from src.features.estimador_costos import foto
    from src.db.connection import fetch_one
    hoy = date.today()
    if any(k[2] != hoy for k in _costos):
        _costos.clear()
    faltan = sorted(cul for cul in cultivos if (campania, cul, hoy) not in _costos)
    if faltan:
        c = fetch_one('SELECT [IdCampaña] id FROM dbo.[Campañas] WHERE [Campaña]=?', (campania,))
        def uno(cul):
            try:
                ha = foto.calcular(int(cul), c['id']).get('totalHa') if c else None
                return cul, float(ha) if ha else None
            except Exception:  # cultivo ya cosechado o sin órdenes: queda afuera de la comparación
                return cul, None
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=4) as ex:
            for cul, ha in ex.map(uno, faltan):
                _costos[(campania, cul, hoy)] = ha
    return {cul: _costos[(campania, cul, hoy)] for cul in cultivos if _costos.get((campania, cul, hoy))}


def _resultado(r: dict) -> dict[str, float]:
    """Resultado por campaña antes de impuestos: Ganancias y sus anticipos corren el efecto de una campaña a otra.
    Lo proyectado de un cultivo o del rodeo va a la campaña que lo produce aunque se cobre en la siguiente."""
    camp = {p['periodo']: p['campania'] for p in r['periodos']}
    res = defaultdict(float)
    for l in r['lineas']:
        o = l.get('origen') or {}
        if l['rubro'] not in CAPITAL and o.get('tipo') != 'calculo':
            res[(o.get('campania') if l.get('capa') == 'S' else None) or camp.get(l['periodo'], '')] += l['usd']
    return res


_lock_opo = threading.Lock()


def oportunidades(id_simulacion: int) -> dict:
    clave = (id_simulacion, date.today())
    if clave in _opo:
        return _opo[clave]
    with _lock_opo:  # si ya se está calculando (después de Recalcular), se espera ese cálculo
        _purgar(_opo, -1)
        if clave not in _opo:
            _opo[clave] = _oportunidades(id_simulacion)
        return _opo[clave]


def _oportunidades(id_simulacion: int) -> dict:
    """T039: cada comparación con la diferencia de resultado por campaña y de saldo mínimo contra el escenario."""
    hoy = date.today()
    s = repository.simulacion(id_simulacion)
    esc = repository.escenario(s['idEscenario'])
    datos = _datos_del_dia(hoy)
    textos = {(f['clave'], f['ambito']): f['ambitoTexto'] for f in _base(esc, datos)}
    capas = _capas(esc, textos)
    comp = _comprometido(hoy)
    v = parametros.Valores(capas + [_base(esc, datos, capas)])
    aplicadas = repository.palancas(_cadena(esc))
    base = _proyectar(esc, datos, comp, capas, hoy, aplicadas)
    res_base = _resultado(base)
    hasta = max(p['hasta'] for p in base['periodos'])

    def medir(nombre: str, detalle: str, extra: dict, contra: dict | None = None) -> dict:
        r = _proyectar(esc, datos, comp, capas, hoy, aplicadas, extra)
        ref, res_ref = (contra, _resultado(contra)) if contra else (base, res_base)
        res = _resultado(r)
        dif = {c: round(res.get(c, 0) - res_ref.get(c, 0), 2) for c in sorted(set(res) | set(res_ref)) if c}
        return {'nombre': nombre, 'detalle': detalle, 'resultadoUsd': {c: x for c, x in dif.items() if abs(x) >= 1},
                'totalUsd': round(sum(dif.values()), 2),
                'saldoMinimoUsd': round(r['minimo']['saldoUsd'] - ref['minimo']['saldoUsd'], 2),
                'primerQuiebre': (r['quiebre'] or {}).get('hasta')}

    def sup(*claves):
        out = []
        for k in claves:
            f = v.fila(k) or {}
            if f.get('valor') is not None:
                out.append({'clave': k, 'texto': f"{parametros.CATALOGO[k][1]}: {opo._n(float(f['valor']), 2 if float(f['valor']) % 1 else 0)} "
                                                 f"{parametros.CATALOGO[k][2]}", 'aCompletar': f.get('origen') == 'a_completar'})
        return out

    ventas_grano = [l for l in base['lineas'] if (l.get('origen') or {}).get('clave') == 'agri.rinde' and l['usd'] > 0]
    camps = sorted({l['origen']['campania'] for l in ventas_grano})
    c1 = camps[0] if camps else None
    c2 = camps[1] if len(camps) > 1 else None
    out = []

    # Vender o guardar en silo (cosecha que viene).
    fut = futuros.leer(hoy)
    rel = futuros.relacion_propia(fut) if fut else {}
    meses, costo_t = int(v.get('opo.silo_meses', '', '', 3)), v.get('opo.silo_costo', '', '', 0)
    merma = v.get('opo.silo_merma', '', '', 0)
    if c1 and fut:
        alts = []
        for cul in sorted({opo._cultivo(l['origen']['ambito']) for l in ventas_grano if l['origen']['campania'] == c1}):
            nombre = textos.get(('agri.precio', f'cultivo={cul}'), cul)
            ventas = opo.ventas_de(base['lineas'], c1, cul)
            precio = v.get('agri.precio', f'cultivo={cul}', c1)
            if not ventas or not precio:
                continue
            f0 = min(l['fecha'] for l in ventas)
            p0 = futuros.precio_en(fut, rel, nombre, f0)
            p = futuros.precio_en(fut, rel, nombre, opo._mas_meses(f0, meses))
            if not p or not p['exacta'] or not p0 or not p0['exacta']:
                continue  # sin futuro para los dos meses no hay con qué comparar
            alts.append(medir(f'Guardar {nombre.lower()} {meses} meses',
                              f"El futuro de {p['posicion']} paga us$ {opo._n(p['valor'] - p0['valor'])}/t más que el de {p0['posicion']}",
                              {'lineas': opo.silo(ventas, nombre, precio, meses, costo_t, p0['valor'], p['valor'], p['posicion'], merma)}))
        if alts:
            out.append({'id': 'silo', 'titulo': 'Vender o guardar en silo', 'campania': c1,
                        'pregunta': f'¿Conviene guardar la cosecha {c1} y venderla más tarde, al precio de los futuros?',
                        'alternativas': alts, 'supuestos': sup('opo.silo_meses', 'opo.silo_costo', 'opo.silo_merma'),
                        'nota': 'Lo que se gana por esperar sale de la misma curva de futuros de Rosario (mes de venta contra mes de cosecha) '
                                'aplicado al precio del escenario. No incluye flete ni comisión extra.'})

    # Mezcla de cultivos (la campaña que todavía no se sembró).
    if c2:
        cultivos = {opo._cultivo(a) for a in v.ambitos('agri.rinde')}
        costos = _costos_por_cultivo(c1, cultivos)
        tabla = opo.margenes(v, c2, costos)
        pct = v.get('opo.mezcla_pct', '', '', 25)
        lineas = opo.mezcla(tabla, c2, datos['u12']['patronAgri'], hoy, pct)
        sin_costo = sorted(textos.get(('agri.precio', f'cultivo={c}'), c) for c in cultivos
                           if c not in costos and ('agri.precio', f'cultivo={c}') in textos)
        if lineas:
            mejor, peor = tabla[0], tabla[-1]
            out.append({'id': 'mezcla', 'titulo': 'Mezcla de cultivos', 'campania': c2,
                        'pregunta': f'¿Qué pasa si en {c2} se siembra más del cultivo que deja más margen por ha?',
                        'alternativas': [medir(f"{opo._n(peor['ha'] * pct / 100, 1)} ha de {peor['nombre'].lower()} a {mejor['nombre'].lower()}",
                                               f"Margen de {mejor['nombre'].lower()} us$ {opo._n(mejor['margenHa'])}/ha contra "
                                               f"us$ {opo._n(peor['margenHa'])}/ha de {peor['nombre'].lower()}", {'lineas': lineas})],
                        'tabla': [{**t, 'fechaVenta': t['fechaVenta'].isoformat()} for t in tabla], 'supuestos': sup('opo.mezcla_pct'),
                        'nota': f'El costo de cada cultivo es el del estimador de costos de {c1}. La soja de segunda y la fina no entran '
                                '(van juntas en el mismo lote). No mira la rotación de cada lote.'
                                + (f" Sin costo en el estimador, quedan afuera: {', '.join(sin_costo)}." if sin_costo else '')})

    # Recría de machos y pastaje contra recría propia.
    rod = datos.get('rodeo')
    if rod and rod.get('stock'):
        evs, _ = rodeo_mod.simular(v, rod, hoy, hasta)
        terneros = [e for e in evs if e['tipo'] == 'venta' and e.get('rubro') == 'Venta de terneros' and e['fecha'] >= hoy]
        rm, kg_dia, pct = int(v.get('opo.recria_meses', '', '', 7)), v.get('opo.recria_kg_dia', '', '', 0.65), v.get('opo.recria_precio', '', '', 90)
        evs_cat = {c['nombre']: float(c.get('ev') or 0) for c in rod.get('categorias', [])}
        ev = (evs_cat.get('Terneros') or 0.6) / (evs_cat.get('Vaquillonas 1-2') or 0.8)
        if terneros:
            cc = v.get('gan.costo_cab', '', terneros[0]['campania'], 0)
            mort = v.get('gan.mortandad', '', terneros[0]['campania'], 0)
            lin_r = opo.recria(terneros, rm, kg_dia, pct, cc, hasta, mort)
            if lin_r:
                recr = medir('Recriar los machos', f'Ganando {opo._n(kg_dia, 2)} kg por día, {rm} meses después del destete', {'lineas': lin_r})
                out.append({'id': 'recria', 'titulo': 'Recría de machos',
                            'pregunta': '¿Conviene recriar los terneros machos en lugar de venderlos al destete?',
                            'alternativas': [recr], 'supuestos': sup('opo.recria_meses', 'opo.recria_kg_dia', 'opo.recria_precio'),
                            'nota': 'Los machos en recría cuestan lo mismo por cabeza que el resto del rodeo (con sanidad y algo de suplemento) '
                                    'y se les aplica la mortandad del rodeo. No resta comisión ni flete aparte.'})
                usd = v.get('opo.pastaje', '', '', 0)
                lin_p = opo.pastaje(terneros, rm, usd, hasta, ev) if usd else []
                if lin_p:
                    out.append({'id': 'pastaje', 'titulo': 'Pastaje contra recría propia',
                                'pregunta': '¿El pasto de esos meses deja más recriando los machos propios o tomando hacienda de terceros?',
                                'alternativas': [recr, medir('Vender al destete y tomar pastaje',
                                                             f'El mismo pasto con hacienda de terceros a us$ {opo._n(usd, 2)} por cabeza por mes',
                                                             {'lineas': lin_p})],
                                'supuestos': sup('opo.recria_meses', 'opo.pastaje'),
                                'nota': f'El pastaje se mide con el mismo pasto y los mismos meses que la recría: cada ternero deja lugar para '
                                        f'{opo._n(ev, 2)} cabezas de terceros (por equivalente vaca). La hacienda de terceros no suma costos '
                                        'propios; el personal y la estructura del campo siguen igual en los dos casos.'})

    # Suma asegurada (seguro de granizo por cultivo).
    if c1:
        tasa, dano = v.get('opo.seguro_tasa', '', '', 3), v.get('opo.granizo', '', '', 50)
        alts = []
        ya = {str(p['cultivo']) for p in repository.polizas(_cadena(esc)) if p['campania'] == c1}
        for cul in sorted({opo._cultivo(l['origen']['ambito']) for l in ventas_grano if l['origen']['campania'] == c1} - ya):
            nombre = textos.get(('agri.precio', f'cultivo={cul}'), cul)
            ev = opo.granizo(v, c1, cul, dano, hoy)
            pol = {**opo.poliza(c1, cul, tasa), 'tasaACompletar': (v.fila('opo.seguro_tasa', '', '') or {}).get('origen') == 'a_completar'}
            con_granizo = _proyectar(esc, datos, comp, capas, hoy, aplicadas, {'eventos': ev})
            sin = medir(f'Asegurar {nombre.lower()}: año sin granizo', 'Se paga la prima y no se cobra nada', {'polizas': [pol]})
            con = medir(f'Asegurar {nombre.lower()}: granizo del {opo._n(dano)} %',
                        'Contra el mismo granizo sin seguro', {'polizas': [pol], 'eventos': ev}, con_granizo)
            alts += [sin, con]
        if alts:
            out.append({'id': 'seguro', 'titulo': 'Suma asegurada', 'campania': c1,
                        'pregunta': f'¿Cuánto cuesta asegurar cada cultivo de {c1} contra granizo y cuánto devuelve si graniza?',
                        'alternativas': alts, 'supuestos': sup('opo.seguro_tasa', 'opo.granizo'),
                        'nota': 'La suma por ha es el costo por ha de cada cultivo, como en el informe a la aseguradora; la prima se paga a cosecha '
                                'y se cuenta solo lo que supera al seguro que ya trae el costo por ha. '
                                'Los cultivos que ya tienen póliza en el escenario no se comparan.'})

    orden = ['mezcla', 'silo', 'recria', 'pastaje', 'seguro']
    out.sort(key=lambda o: orden.index(o['id']))
    return {'simulacion': id_simulacion, 'oportunidades': out}


# ----------------------------------------------------------------- plan de campañas (rotación y objetivos)

OBJETIVOS = ('gan.meta_vientres', 'gan.compra_vaquillonas', 'gan.ciclo', 'gan.edad_servicio')


def plan_campanias(id_escenario: int) -> dict:
    """Grilla lotes × campañas con lo que se siembra, los objetivos de cada campaña y lo que da la última simulación:
    márgenes, resultado, caja mínima, vientres, carga y valor de la hacienda."""
    hoy = date.today()
    esc = repository.escenario(id_escenario)
    datos = _datos_del_dia(hoy)
    plan = datos['plan']
    capas = _capas(esc, {})
    planificado, avisos = plan_de(datos, capas)
    avisos = list(avisos)
    _, aneg = cambios_plan(capas)
    lluv = lluviosos(capas)
    v = parametros.Valores(capas + [_base(esc, datos, capas)])
    camps = plan['campanias']
    nombres = plan['nombres']
    lotes = [{'lote': l['lote'], 'numero': l['numero'], 'ha': round(l['ha'], 1), 'anegable': l['lote'] in aneg,
              'haEncharcada': parametros.ha_encharcada(l['numero'], l['ha']),
              'celdas': {c: {'cultivos': [{'id': i, 'nombre': nombres.get(i, str(i))} for i in planificado[c][l['lote']]['cultivos']],
                             'origen': planificado[c][l['lote']]['origen'], 'uso': planificado[c][l['lote']]['uso']}
                         for c in camps}} for l in plan['lotes']]
    opciones = sorted(({'id': i, 'nombre': n, 'forraje': i in plan['forraje']} for i, n in nombres.items()),
                      key=lambda o: (o['forraje'], o['nombre']))
    sim = repository.ultima_simulacion(id_escenario)
    s = repository.simulacion(sim['id']) if sim else None
    camp_de = {p['periodo']: p['campania'] for p in (s or {}).get('periodos', [])}
    resumen = []
    valor_inicio = None  # hacienda al cierre de la campaña anterior (o al arranque)
    rod_todo = (s or {}).get('rodeo') or []
    tierra = (v.get('gan.ha_campo', '', '', 0) or 0) * (v.get('cap.tierra_ha', '', '', 0) or 0)
    instalaciones = v.get('cap.instalaciones', '', '', 0) or 0
    tasa_ref = v.get('cap.tasa_referencia', '', '', 0) or 0
    previa = None
    for c in camps:
        por_cultivo: dict = defaultdict(float)
        ha_agri = ha_lotes_agri = ha_forraje = capacidad = 0.0
        agua_total = sum(a for a, _ in parametros.ENCHARCADA.values()) if c in lluv else 0
        for l in plan['lotes']:
            p = planificado[c][l['lote']]
            agua = parametros.ha_encharcada(l['numero'], l['ha']) if c in lluv else 0
            if p['uso'] == 'agricola':
                ha_agri += l['ha'] - agua
                ha_lotes_agri += l['ha']
                agua_total -= agua
            for i in p['cultivos']:
                por_cultivo[nombres.get(i, str(i))] += l['ha'] - agua
            if p['uso'] != 'agricola':
                ofertas = [v.get('gan.oferta_invierno', f'cultivo={i}', c) for i in p['cultivos']]
                ofertas = [o for o in ofertas if o]
                if ofertas:  # verdeo, diferido, silo o pastura: su propia oferta en vez del campo natural
                    ha_forraje += l['ha'] - agua
                    capacidad += (l['ha'] - agua) * sum(ofertas)
        ha_campo = v.get('gan.ha_campo', '', c, 0) or 0
        ha_gan = max(ha_campo - ha_lotes_agri - agua_total, 0)  # lo encharcado en lotes ganaderos tampoco se pastorea
        capacidad += max(ha_gan - ha_forraje, 0) * (v.get('gan.receptividad', '', c) or 0)
        fila = {'campania': c, 'lluvioso': c in lluv, 'haAgricola': round(ha_agri, 1), 'haGanadera': round(ha_gan, 1),
                'porCultivo': {k: round(x, 1) for k, x in sorted(por_cultivo.items())},
                'objetivos': {k: v.get(k, '', c) for k in OBJETIVOS}, 'receptividad': v.get('gan.receptividad', '', c),
                'capacidadEv': round(capacidad, 0), 'haForraje': round(ha_forraje, 1)}
        if s:
            # Cada venta y costo en la campaña de su cultivo o parámetro (el maíz de 27/28 se cobra en 28/29); la caja va por fecha.
            lin = [l for l in s['lineas'] if l['capa'] == 'S'
                   and ((l.get('origen') or {}).get('campania') or camp_de.get(l['periodo'])) == c]
            agri_v = sum(l['usd'] for l in lin if l['actividad'] == 'agricultura' and l['rubro'].startswith('Venta'))
            agri_c = sum(l['usd'] for l in lin if l['actividad'] == 'agricultura' and not l['rubro'].startswith('Venta'))
            gan = [l for l in lin if l['actividad'] == 'ganaderia' and l['rubro'] not in CAPITAL]
            gan_m = sum(l['usd'] for l in gan)
            inversion = -sum(l['usd'] for l in lin if l['rubro'] == rodeo_mod.COMPRA_VAQUILLONAS)
            pers = [p for p in s['periodos'] if p['campania'] == c]
            minimo = min(pers, key=lambda p: p['saldoUsd']) if pers else None
            rod = [r for r in (s.get('rodeo') or []) if r['campania'] == c]
            invierno = [r for r in rod if r['mes'][5:] in ('07', '08')]
            ev = max((r.get('ev') or 0 for r in invierno), default=None)
            cierre = rod[-1] if rod else None
            inicio = (rod_todo[rod_todo.index(rod[0]) - 1] if rod and rod_todo.index(rod[0]) > 0 else (rod[0] if rod else None))
            v_ini_c = _valor_hacienda(inicio, v, c, datos['rodeo']) if inicio else 0  # al precio de esta campaña
            v_ini_p = _valor_hacienda(inicio, v, previa or c, datos['rodeo']) if inicio else 0  # al de la anterior
            v_cie = _valor_hacienda(cierre, v, c, datos['rodeo']) if cierre else 0
            var_prod, var_precio = v_cie - v_ini_c, v_ini_c - v_ini_p
            res_caja = _resultado(s).get(c, 0)
            implant = -sum(l['usd'] for l in lin if l['rubro'] == motor.IMPLANTACION)
            economico = res_caja + var_prod + var_precio
            capital = tierra + v_ini_p + instalaciones
            neto_caja = sum(p['netoUsd'] for p in pers)
            fila.update({
                'margenAgricolaUsd': round(agri_v + agri_c, 0), 'margenAgricolaHa': round((agri_v + agri_c) / ha_agri, 1) if ha_agri else None,
                'margenGanaderoUsd': round(gan_m, 0), 'margenGanaderoHa': round(gan_m / ha_gan, 1) if ha_gan else None,
                'resultadoUsd': round(_resultado(s).get(c, 0), 0), 'inversionVientresUsd': round(inversion, 0),
                'saldoMinimoUsd': round(minimo['saldoUsd'], 0) if minimo else None, 'fechaSaldoMinimo': minimo['hasta'] if minimo else None,
                'vientresCierre': round(cierre['vientres']) if cierre else None, 'cabezasCierre': round(cierre['total']) if cierre else None,
                'evInvierno': round(ev, 1) if ev else None, 'cargaEvHa': round(ev / ha_gan, 2) if ev and ha_gan else None,
                'valorHaciendaUsd': round(v_cie, 0) if cierre else None,
                'variacionProduccionUsd': round(var_prod, 0), 'variacionPrecioUsd': round(var_precio, 0),
                'implantacionUsd': round(implant, 0), 'resultadoEconomicoUsd': round(economico, 0),
                'capitalUsd': round(capital, 0), 'rentabilidadPct': round(economico / capital * 100, 2) if capital else None,
                'tasaReferenciaPct': tasa_ref, 'flujoCajaUsd': round(neto_caja, 0),
                'necesidadFinanciamientoUsd': round(max(-minimo['saldoUsd'], 0), 0) if minimo else None})
            if ev and capacidad and ev > capacidad:
                avisos.append({'campania': c, 'lote': '', 'texto': f"En invierno hay {ev:.0f} EV y el campo con sus verdeos, diferidos "
                               f"y silo sostiene {capacidad:.0f}: faltan {ev - capacidad:.0f} EV de comida".replace('.', ',')})
        resumen.append(fila)
        previa = c
    return {'campanias': camps, 'lotes': lotes, 'opciones': opciones, 'resumen': resumen, 'avisos': avisos,
            'simulacion': {'id': s['id'], 'ejecutada': s['ejecutada']} if s else None,
            'esBase': bool(esc.get('esBase'))}


def _valor_hacienda(fila: dict, v, c: str, rodeo: dict) -> float:
    """Cabezas al cierre × peso típico × precio: los adultos al de la vaca y la recría al del ternero."""
    pesos = {x['nombre']: float(x.get('peso') or 0) for x in rodeo['categorias']}
    pv, pt = v.get('gan.precio_vaca', '', c, 0) or 0, v.get('gan.precio_ternero', '', c, 0) or 0
    total = 0.0
    for n, cab in fila['categorias'].items():
        kg = pesos.get(n) or v.get('gan.peso_ternero', '', c, 0) or 0
        adulto = any(x in n.lower() for x in ('vaca', 'toro', 'vaquillona'))
        total += cab * kg * (pv if adulto else pt)
    return total


def cambiar_lote(id_escenario: int, lote: int, campania: str, cultivos: list[int] | None) -> None:
    """Cultivos de un lote en una campaña (None vuelve a la rotación). Arrastra la rotación de las siguientes."""
    esc = repository.escenario(id_escenario)
    datos = _datos_del_dia(date.today())
    plan = datos['plan']
    if lote not in {l['lote'] for l in plan['lotes']}:
        raise repository.ErrorUsuario('Ese lote no está en el plan')
    if campania not in plan['campanias']:
        raise repository.ErrorUsuario('Esa campaña no está en el plan')
    if cultivos is not None:
        if len(cultivos) > 2 or any(i not in plan['nombres'] for i in cultivos):
            raise repository.ErrorUsuario('Elegí hasta dos cultivos de la lista')
    repository.guardar_cambios(esc['id'], [{'clave': 'plan.lote', 'ambito': f'lote={lote}', 'campania': campania, 'valor': None,
                                            'texto': ','.join(str(i) for i in (cultivos or [])), 'unidad': 'cultivos',
                                            'restaurar': cultivos is None}])


def marcar_anegable(id_escenario: int, lote: int, anegable: bool) -> None:
    esc = repository.escenario(id_escenario)
    if lote not in {l['lote'] for l in _datos_del_dia(date.today())['plan']['lotes']}:
        raise repository.ErrorUsuario('Ese lote no está en el plan')
    repository.guardar_cambios(esc['id'], [{'clave': 'plan.anegable', 'ambito': f'lote={lote}', 'campania': '',
                                            'valor': 1 if anegable else 0, 'unidad': 'si/no', 'restaurar': not anegable}])


def marcar_lluvioso(id_escenario: int, campania: str, lluvioso: bool) -> None:
    """Año lluvioso: a cada lote se le descuenta la superficie que se encharca."""
    esc = repository.escenario(id_escenario)
    if campania not in _datos_del_dia(date.today())['plan']['campanias']:
        raise repository.ErrorUsuario('Esa campaña no está en el plan')
    repository.guardar_cambios(esc['id'], [{'clave': 'plan.lluvioso', 'ambito': '', 'campania': campania,
                                            'valor': 1 if lluvioso else 0, 'unidad': 'si/no', 'restaurar': not lluvioso}])
