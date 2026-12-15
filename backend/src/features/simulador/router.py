"""API del simulador (contracts/api.md, etapa 1). Todo en castellano; nada de términos internos en los mensajes."""

from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from . import corrida, repository
from .parametros import CATALOGO, TEMAS

router = APIRouter(prefix='/api/simulador', tags=['simulador'])


def exigir_admin(request: Request) -> None:
    if (getattr(request.state, 'usuario', None) or {}).get('rol') != 'Administrador':
        raise HTTPException(403, 'Solo el administrador puede cambiar la simulación')


def _llamar(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except LookupError as exc:
        raise HTTPException(404, 'No se encontró la simulación') from exc
    except ValueError as exc:
        raise HTTPException(422, 'No se pudo calcular la simulación.') from exc


@router.get('/base')
def base():
    """El escenario Base con su última simulación; si no es de hoy, la recalcula."""
    return _llamar(corrida.asegurar_base)


@router.post('/escenarios/{id_}/recalcular', dependencies=[Depends(exigir_admin)])
def recalcular(id_: int, actualizar: bool = False):
    return _llamar(corrida.recalcular, id_, actualizar)


@router.get('/simulaciones/{id_}')
def simulacion(id_: int):
    """Indicadores, períodos con saldo, líneas proyectadas (con su origen) y meses reales de la campaña."""
    return _llamar(repository.simulacion, id_)


@router.get('/escenarios/{id_}/parametros')
def parametros(id_: int, tema: str | None = Query(default=None)):
    if tema and tema not in TEMAS:
        raise HTTPException(422, 'Tema desconocido')
    return {'temas': TEMAS, 'filas': _llamar(corrida.parametros_de, id_, tema)}


class CambioParametro(BaseModel):
    clave: str = Field(max_length=80)
    ambito: str = Field(default='', max_length=120)
    campania: str = Field(default='', max_length=9)
    valor: float | None = None
    restaurar: bool = False
    copiarASiguientes: bool = False


@router.put('/escenarios/{id_}/parametros', dependencies=[Depends(exigir_admin)])
def guardar_parametros(id_: int, cambios: list[CambioParametro]):
    repository.escenario(id_)
    filas_hist = {(f['clave'], f['ambito'], f['campania']): f for f in corrida.parametros_de(id_)}
    salida = []
    for c in cambios:
        if c.clave not in CATALOGO:
            raise HTTPException(422, 'Parámetro desconocido')
        h = filas_hist.get((c.clave, c.ambito, c.campania))
        if h is None:
            raise HTTPException(422, 'Ese parámetro no existe para esa campaña')
        if not c.restaurar and c.valor is None:
            raise HTTPException(422, 'Falta el valor')
        if not c.restaurar and c.valor < 0:
            raise HTTPException(422, 'El valor no puede ser negativo')
        campanias = [c.campania]
        if c.copiarASiguientes and c.campania:
            campanias = sorted({k[2] for k in filas_hist if k[0] == c.clave and k[1] == c.ambito and k[2] >= c.campania})
        for camp in campanias:
            hh = filas_hist[(c.clave, c.ambito, camp)]
            salida.append({'clave': c.clave, 'ambito': c.ambito, 'campania': camp, 'valor': c.valor,
                           'historico': hh['historico'], 'unidad': hh['unidad'], 'restaurar': c.restaurar})
    repository.guardar_cambios(id_, salida)
    return {'guardados': len(salida)}


@router.get('/simulaciones/{id_}/detalle')
def detalle(id_: int, periodo: str, rubro: str):
    """Las líneas de un rubro en un período (H2): documento o cálculo de cada una."""
    s = _llamar(repository.simulacion, id_)
    lineas = [l for l in s['lineas'] if l['periodo'] == periodo and l['rubro'] == rubro]
    total = defaultdict(float)
    for l in lineas:
        total[l['capa']] += l['usd']
    return {'periodo': periodo, 'rubro': rubro, 'lineas': lineas, 'totalUsd': round(sum(total.values()), 2)}


@router.get('/simulaciones/{id_}/supuestos')
def supuestos(id_: int):
    """Supuestos a completar: parámetros sin fuente y compromisos sin dato firme."""
    s = _llamar(repository.simulacion, id_)
    params = [p for p in s['parametros'] if p.get('origen') == 'a_completar']
    vistos, items = set(), []
    for p in params:
        k = (p['clave'], p.get('ambitoTexto') or '')
        if k in vistos:
            continue
        vistos.add(k)
        items.append({'tipo': 'parametro', 'clave': p['clave'], 'ambito': p.get('ambito') or '', 'tema': p.get('tema'),
                      'etiqueta': p.get('etiqueta'), 'ambitoTexto': p.get('ambitoTexto') or '', 'valor': p.get('valor'),
                      'unidad': p.get('unidad'), 'nota': p.get('nota')})
    for l in s['lineas']:
        if l.get('aCompletar') and l['origen'].get('tipo') == 'documento':
            items.append({'tipo': 'compromiso', 'etiqueta': l['formula'], 'ambitoTexto': l['origen'].get('descripcion'),
                          'valor': l['importe'], 'unidad': 'ARS' if l['moneda'] == 'ARS' else 'USD', 'href': l['origen'].get('href'),
                          'fecha': l['fecha']})
    return items
