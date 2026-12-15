"""Orquesta una simulación: lee (historia, saldo, compromisos), calcula en memoria y guarda la foto congelada."""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from datetime import date, timedelta

from . import fuentes, historico, motor, parametros, repository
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


def recalcular(id_escenario: int, refrescar: bool = False) -> dict:
    hoy = date.today()
    esc = repository.escenario(id_escenario)
    datos = _datos_del_dia(hoy, refrescar)
    capas, e = [], esc
    while e:  # escenario → padre → ... → histórico
        capas.append([{**c, 'valor': float(c['valor']) if c['valor'] is not None else None, 'origen': 'usuario'}
                      for c in repository.cambios(e['id'])])
        e = repository.escenario(e['padre']) if e.get('padre') else None
    textos = {(f['clave'], f['ambito']): f['ambitoTexto'] for f in datos['precarga']}
    for capa in capas:
        for c in capa:
            c['ambitoTexto'] = textos.get((c['clave'], c['ambito']), c['ambito'])
    valores = parametros.Valores(capas + [datos['precarga']])
    comp = fuentes.comprometido(hoy)
    r = motor.proyectar(valores, hoy, datos['saldo']['total'], comp, datos['u12']['patronAgri'], esc['campanias'] or 5,
                        rodeo=datos.get('rodeo'))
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
    """Planilla de parámetros: valor efectivo, histórico, origen y si Sergio lo cambió."""
    hoy = date.today()
    datos = _datos_del_dia(hoy)
    propios = {(c['clave'], c['ambito'], c['campania']): c for c in repository.cambios(id_escenario)}
    out = []
    for f in datos['precarga']:
        if tema and f['tema'] != tema:
            continue
        c = propios.get((f['clave'], f['ambito'], f['campania']))
        out.append({**f, 'valor': float(c['valor']) if c and c['valor'] is not None else f['valor'],
                    'editado': bool(c), 'origen': 'usuario' if c else f['origen']})
    return out


def caducar_cache() -> None:
    _cache.clear()


_ = timedelta  # (reservado para la prueba contra lo real)
