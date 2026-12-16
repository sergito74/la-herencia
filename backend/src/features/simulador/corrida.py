"""Orquesta una simulación: lee (historia, saldo, compromisos), calcula en memoria y guarda la foto congelada."""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from datetime import date, timedelta

from . import fuentes, historico, inversiones as inv, plan_real, motor, palancas as pal, parametros, repository, riesgo
from .tiempo import campania_de

_cache: dict = {}
_lock = threading.Lock()
TTL = 3600  # la historia y los extractos cambian poco: se releen a la hora o al recalcular con datos nuevos


def _datos_del_dia(hoy: date, refrescar: bool = False) -> dict:
    with _lock:
        c = _cache.get(hoy)
        if c and not refrescar and c['t'] > time.time() - TTL:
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
        c = {'t': time.time(), 'precarga': parametros.precarga(hoy), 'saldo': saldo,
             'u12': historico.ultimos_12_meses(hoy), 'real': real, 'rodeo': historico.rodeo_inicial()}
        _cache.clear()
        _cache[hoy] = c
        return c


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
               aplicadas: list[dict] | None = None) -> dict:
    valores = parametros.Valores(capas + [datos['precarga']])
    cadena = _cadena(esc)
    if aplicadas is None:
        aplicadas = repository.palancas(cadena)
    return motor.proyectar(valores, hoy, datos['saldo']['total'], [dict(c) for c in comp], datos['u12']['patronAgri'],
                           esc['campanias'] or 5, rodeo=datos.get('rodeo'), palancas=pal.lineas_motor(aplicadas),
                           eventos=repository.eventos_riesgo(cadena), polizas=repository.polizas(cadena),
                           inversiones=inv.lineas(repository.eventos_riesgo(cadena, ('inversion',)), hoy))


def recalcular(id_escenario: int, refrescar: bool = False) -> dict:
    hoy = date.today()
    esc = repository.escenario(id_escenario)
    datos = _datos_del_dia(hoy, refrescar)
    textos = {(f['clave'], f['ambito']): f['ambitoTexto'] for f in datos['precarga']}
    capas = _capas(esc, textos)
    comp = fuentes.comprometido(hoy)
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
    efectivos = [f for f in datos['precarga']] + [c for capa in capas for c in capa]
    id_ = repository.guardar_simulacion(id_escenario, hoy, r, efectivos, datos['saldo'], filas)
    return {'idSimulacion': id_}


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
    valores = parametros.Valores(capas + [datos['precarga']])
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


def asegurar_base() -> dict:
    hoy = date.today()
    b = repository.base(campania_de(hoy))
    ult = repository.ultima_simulacion(b['id'])
    # El Base se actualiza solo (FR-028): si la última simulación no es de hoy, se recalcula al abrir.
    if not ult or (ult['fechaCorte'] and str(ult['fechaCorte'])[:10] != hoy.isoformat()):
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
    for f in datos['precarga']:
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
    textos = {(f['clave'], f['ambito']): f['ambitoTexto'] for f in datos['precarga']}
    hist = {(f['clave'], f['ambito'], f['campania']): f for f in datos['precarga']}
    capas = _capas(esc, textos)
    propias = capas[:-1] if len(capas) > 1 else []  # lo del Base no es diferencia
    if not any(propias):
        return []
    comp = fuentes.comprometido(hoy)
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
            out.append({'clave': c['clave'], 'ambito': c['ambito'], 'campania': c['campania'],
                        'etiqueta': (h or {}).get('etiqueta', c['clave']), 'ambitoTexto': c.get('ambitoTexto') or '',
                        'unidad': (h or {}).get('unidad', ''), 'valor': c['valor'], 'valorBase': (h or {}).get('valor'),
                        'heredado': c['escenario'] != id_escenario, 'efectoUsd': round(minimo - otro, 2)})
    return sorted(out, key=lambda d: -abs(d['efectoUsd']))


CAPITAL = ('Crédito tomado', 'Devolución de crédito')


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
    return motor.Sendas(parametros.Valores(_capas(esc, {}) + [datos['precarga']]), hoy)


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
    opciones = pal.sugerir(repository.lineas(), aplicadas, necesidad, max(fecha, hoy), sendas.tc) if fecha else []
    return {'necesidadUsd': necesidad, 'fecha': fecha, 'opciones': opciones,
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
        'plazoDias': l['plazoDias'], 'montoMoneda': round(monto, 2)})


def riesgo_de(id_escenario: int) -> dict:
    """Eventos y pólizas del escenario (propios y heredados) y las opciones para cargarlos: campañas, cultivos y lotes."""
    hoy = date.today()
    esc = repository.escenario(id_escenario)
    datos = _datos_del_dia(hoy)
    cadena = _cadena(esc)
    camps = sorted({f['campania'] for f in datos['precarga'] if f['clave'] == 'agri.ha'})
    cultivos = {f['ambito'].split('=')[1]: f['ambitoTexto'] for f in datos['precarga'] if f['clave'] == 'agri.precio'}
    lotes = {}
    for f in datos['precarga']:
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
    cultivos = sorted({(f['ambito'], f['ambitoTexto']) for f in datos['precarga'] if f['clave'] == 'agri.precio'})
    out = [(f'Precio de {txt.lower()}', [('agri.precio', amb)]) for amb, txt in cultivos]
    out += [('Rinde de todos los lotes', [('agri.rinde', None)]), ('Costo agrícola por ha', [('agri.costo_ha', None)]),
            ('Precio de la hacienda', [('gan.precio_ternero', None), ('gan.precio_vaca', None)]),
            ('Costo ganadero por cabeza', [('gan.costo_cab', None)]), ('Gastos de estructura', [('gastos.mensual', None)]),
            ('Suba del dólar', [('tc.devaluacion', None)]), ('Inflación', [('inf.mensual', None)])]
    return [(e, cl) for e, cl in out if any(k == c and (a is None or a == amb) for (k, amb, _) in valores.idx for c, a in cl)]


def sensibilidad(id_simulacion: int, pct: float = 10) -> dict:
    """Tornado (FR-035): un parámetro a la vez, ±pct %, y cuánto mueve el saldo mínimo en us$."""
    clave = ('sens', id_simulacion, pct, date.today())
    if clave not in _sens:
        _sens[clave] = _sensibilidad(id_simulacion, pct)
    return _sens[clave]


_sens: dict = {}


def _sensibilidad(id_simulacion: int, pct: float) -> dict:
    hoy = date.today()
    s = repository.simulacion(id_simulacion)
    esc = repository.escenario(s['idEscenario'])
    datos = _datos_del_dia(hoy)
    textos = {(f['clave'], f['ambito']): f['ambitoTexto'] for f in datos['precarga']}
    capas = _capas(esc, textos)
    comp = fuentes.comprometido(hoy)
    valores = parametros.Valores(capas + [datos['precarga']])
    aplicadas = repository.palancas(_cadena(esc))
    base = _proyectar(esc, datos, comp, capas, hoy, aplicadas)['minimo']['saldoUsd']
    filas = []
    for etiqueta, claves in _palancas_sensibilidad(valores, datos):
        efecto = {}
        for signo in (-1, 1):
            capa = [{**f, 'valor': float(f['valor']) * (1 + signo * pct / 100), 'escenario': -1}
                    for (k, amb, _), f in valores.idx.items() if f.get('valor') is not None
                    and any(k == c and (a is None or a == amb) for c, a in claves)]
            minimo = _proyectar(esc, datos, comp, [capa] + capas, hoy, aplicadas)['minimo']['saldoUsd']
            efecto[signo] = round(minimo - base, 2)
        filas.append({'etiqueta': etiqueta, 'menos': efecto[-1], 'mas': efecto[1]})
    filas.sort(key=lambda f: -max(abs(f['menos']), abs(f['mas'])))
    return {'pct': pct, 'saldoMinimoUsd': base, 'filas': filas}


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


def caducar_cache() -> None:
    _sens.clear()
    _cache.clear()


_ = timedelta  # (reservado para la prueba contra lo real)
