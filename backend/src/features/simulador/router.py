"""API del simulador (contracts/api.md, etapa 1). Todo en castellano; nada de términos internos en los mensajes."""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from . import corrida, repository
from .parametros import CATALOGO, TEMAS

def _caducar(request: Request):
    """Todo lo que no es consulta cambia el escenario o el financiamiento: lo calculado sobre él se rehace."""
    yield
    if request.method != 'GET':
        corrida.caducar_escenarios()


_log = logging.getLogger(__name__)
router = APIRouter(prefix='/api/simulador', tags=['simulador'], dependencies=[Depends(_caducar)])


def exigir_admin(request: Request) -> None:
    if (getattr(request.state, 'usuario', None) or {}).get('rol') != 'Administrador':
        raise HTTPException(403, 'Solo el administrador puede cambiar la simulación')


def _llamar(fn, *args, **kw):
    try:
        return fn(*args, **kw)
    except LookupError as exc:
        raise HTTPException(404, 'No se encontró la simulación') from exc
    except repository.ErrorUsuario as exc:
        raise HTTPException(422, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, 'No se pudo calcular la simulación.') from exc
    except HTTPException:
        raise
    except Exception as exc:  # lo no previsto: queda en el registro y el usuario recibe un mensaje claro
        _log.exception('simulador')
        raise HTTPException(500, 'No se pudo calcular la simulación. Probá Recalcular.') from exc


@router.get('/base')
def base():
    """El escenario Base con su última simulación; si no es de hoy, la recalcula."""
    return _llamar(corrida.asegurar_base)


class EscenarioNuevo(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)
    idPadre: int
    descripcion: str | None = Field(default=None, max_length=400)


class EscenarioCambio(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)
    descripcion: str | None = Field(default=None, max_length=400)


@router.get('/escenarios')
def escenarios():
    return repository.escenarios()


@router.post('/escenarios', dependencies=[Depends(exigir_admin)])
def crear_escenario(body: EscenarioNuevo):
    return {'id': _llamar(repository.crear_escenario, body.nombre.strip(), body.idPadre, body.descripcion)}


@router.patch('/escenarios/{id_}', dependencies=[Depends(exigir_admin)])
def modificar_escenario(id_: int, body: EscenarioCambio):
    _llamar(repository.modificar_escenario, id_, body.nombre.strip(), body.descripcion)
    return {'ok': True}


@router.delete('/escenarios/{id_}', dependencies=[Depends(exigir_admin)])
def baja_escenario(id_: int):
    _llamar(repository.baja_escenario, id_)
    return {'ok': True}


@router.get('/escenarios/{id_}/diferencias')
def diferencias(id_: int):
    """Parámetros distintos del Base con su efecto en el saldo mínimo, de mayor a menor."""
    return _llamar(corrida.diferencias, id_)


@router.get('/comparar')
def comparar(simulaciones: str):
    try:
        ids = [int(x) for x in simulaciones.split(',') if x.strip()]
    except ValueError as exc:
        raise HTTPException(422, 'Simulaciones inválidas') from exc
    if not 1 <= len(ids) <= 3:
        raise HTTPException(422, 'Se comparan de 1 a 3 escenarios')
    return _llamar(corrida.comparar, ids)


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


class CambioLote(BaseModel):
    lote: int
    campania: str = Field(min_length=9, max_length=9)
    cultivos: list[int] | None = None  # None: vuelve a la rotación


class LoteAnegable(BaseModel):
    lote: int
    anegable: bool


class CampaniaLluviosa(BaseModel):
    campania: str = Field(min_length=9, max_length=9)
    lluvioso: bool


@router.put('/escenarios/{id_}/plan/lluviosos', dependencies=[Depends(exigir_admin)])
def marcar_lluvioso(id_: int, body: CampaniaLluviosa):
    _llamar(corrida.marcar_lluvioso, id_, body.campania, body.lluvioso)
    return {'ok': True}


@router.get('/escenarios/{id_}/plan')
def plan(id_: int):
    return _llamar(corrida.plan_campanias, id_)


@router.put('/escenarios/{id_}/plan/lotes', dependencies=[Depends(exigir_admin)])
def cambiar_lote(id_: int, body: CambioLote):
    _llamar(corrida.cambiar_lote, id_, body.lote, body.campania, body.cultivos)
    return {'ok': True}


@router.put('/escenarios/{id_}/plan/anegables', dependencies=[Depends(exigir_admin)])
def marcar_anegable(id_: int, body: LoteAnegable):
    _llamar(corrida.marcar_anegable, id_, body.lote, body.anegable)
    return {'ok': True}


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


# ---- Líneas de crédito y palancas (T030) ----

class LineaCredito(BaseModel):
    tipo: str = Field(max_length=20)
    entidad: str = Field(min_length=1, max_length=100)
    moneda: str = Field(max_length=3)
    tope: float
    usado: float = 0
    tasaAnual: float
    plazoDias: int
    vigenciaHasta: date | None = None
    recargoPct: float = 0
    comisionPct: float = 0
    amortizacion: str = Field(default='vencimiento', max_length=10)


@router.get('/lineas')
def lineas():
    return {'tipos': repository.TIPOS_LINEA, 'lineas': _llamar(repository.lineas)}


@router.post('/lineas', dependencies=[Depends(exigir_admin)])
def crear_linea(body: LineaCredito):
    return {'id': _llamar(repository.guardar_linea, body.model_dump())}


@router.put('/lineas/{id_}', dependencies=[Depends(exigir_admin)])
def modificar_linea(id_: int, body: LineaCredito):
    return {'id': _llamar(repository.guardar_linea, body.model_dump(), id_)}


@router.delete('/lineas/{id_}', dependencies=[Depends(exigir_admin)])
def baja_linea(id_: int):
    _llamar(repository.baja_linea, id_)
    return {'ok': True}


@router.get('/simulaciones/{id_}/financiamiento')
def financiamiento(id_: int):
    """Lo que falta para el colchón, las formas de cubrirlo de la más barata a la más cara y las ya aplicadas."""
    return _llamar(corrida.financiamiento, id_)


class PalancaNueva(BaseModel):
    idLinea: int
    fecha: date
    montoUsd: float


@router.post('/escenarios/{id_}/palancas', dependencies=[Depends(exigir_admin)])
def aplicar_palanca(id_: int, body: PalancaNueva):
    return {'id': _llamar(corrida.aplicar_palanca, id_, body.idLinea, body.fecha, body.montoUsd)}


@router.delete('/escenarios/{id_}/palancas/{id_evento}', dependencies=[Depends(exigir_admin)])
def quitar_palanca(id_: int, id_evento: int):
    _llamar(repository.quitar_palanca, id_, id_evento)
    return {'ok': True}


# ---- Riesgo (T032) ----

class EventoRiesgo(BaseModel):
    tipo: str = Field(max_length=20)
    campania: str = Field(min_length=9, max_length=9)
    fecha: date | None = None
    ambito: str = Field(default='', max_length=120)
    porcentaje: float
    detalle: dict = Field(default_factory=dict)


class Poliza(BaseModel):
    campania: str = Field(min_length=9, max_length=9)
    cultivo: str = Field(max_length=50)
    lotes: str = Field(default='', max_length=400)
    sumaHaUsd: float | None = None
    tasaPct: float
    franquiciaPct: float = 0
    formaPago: str = Field(max_length=20)
    fechaPago: date | None = None
    dias: int = 45
    tipoFranquicia: str = Field(default='deducible', max_length=15)
    inicioCobertura: date | None = None
    recargoPct: float = 0
    canjeTHa: float | None = None


@router.get('/escenarios/{id_}/riesgo')
def riesgo(id_: int):
    return _llamar(corrida.riesgo_de, id_)


@router.post('/escenarios/{id_}/eventos', dependencies=[Depends(exigir_admin)])
def crear_evento(id_: int, body: EventoRiesgo):
    return {'id': _llamar(corrida.guardar_evento, id_, body.model_dump())}


@router.put('/escenarios/{id_}/eventos/{id_evento}', dependencies=[Depends(exigir_admin)])
def modificar_evento(id_: int, id_evento: int, body: EventoRiesgo):
    return {'id': _llamar(corrida.guardar_evento, id_, body.model_dump(), id_evento)}


@router.delete('/escenarios/{id_}/eventos/{id_evento}', dependencies=[Depends(exigir_admin)])
def quitar_evento(id_: int, id_evento: int):
    _llamar(repository.quitar_evento, id_, id_evento)
    return {'ok': True}


@router.post('/escenarios/{id_}/polizas', dependencies=[Depends(exigir_admin)])
def crear_poliza(id_: int, body: Poliza):
    return {'id': _llamar(corrida.guardar_poliza, id_, body.model_dump())}


@router.put('/escenarios/{id_}/polizas/{id_poliza}', dependencies=[Depends(exigir_admin)])
def modificar_poliza(id_: int, id_poliza: int, body: Poliza):
    return {'id': _llamar(corrida.guardar_poliza, id_, body.model_dump(), id_poliza)}


@router.delete('/escenarios/{id_}/polizas/{id_poliza}', dependencies=[Depends(exigir_admin)])
def quitar_poliza(id_: int, id_poliza: int):
    _llamar(repository.quitar_poliza, id_, id_poliza)
    return {'ok': True}


@router.get('/simulaciones/{id_}/sensibilidad')
def sensibilidad(id_: int, pct: float = Query(default=10, gt=0, le=50)):
    """Qué dato mueve más la caja: cada parámetro principal ±pct %, sobre el saldo mínimo."""
    return _llamar(corrida.sensibilidad, id_, pct)


@router.get('/simulaciones/{id_}/oportunidades')
def oportunidades(id_: int):
    """Comparaciones explícitas (mezcla, silo, recría, pastaje, seguro) contra el escenario de esa simulación."""
    return _llamar(corrida.oportunidades, id_)


# ---- Inversiones y compras grandes (T035) ----

class Inversion(BaseModel):
    descripcion: str = Field(min_length=1, max_length=120)
    actividad: str = Field(max_length=20)
    fecha: date
    moneda: str = Field(max_length=3)
    importe: float
    forma: str = Field(max_length=20)
    cuotas: int | None = None
    anticipoPct: float | None = None


@router.get('/escenarios/{id_}/inversiones')
def inversiones(id_: int):
    return _llamar(corrida.inversiones_de, id_)


@router.post('/escenarios/{id_}/inversiones', dependencies=[Depends(exigir_admin)])
def crear_inversion(id_: int, body: Inversion):
    return {'id': _llamar(corrida.guardar_inversion, id_, body.model_dump())}


@router.put('/escenarios/{id_}/inversiones/{id_evento}', dependencies=[Depends(exigir_admin)])
def modificar_inversion(id_: int, id_evento: int, body: Inversion):
    return {'id': _llamar(corrida.guardar_inversion, id_, body.model_dump(), id_evento)}


@router.delete('/escenarios/{id_}/inversiones/{id_evento}', dependencies=[Depends(exigir_admin)])
def quitar_inversion(id_: int, id_evento: int):
    _llamar(repository.quitar_evento, id_, id_evento, ('inversion',))
    return {'ok': True}


# ---- Plan contra real (T036) ----

@router.get('/escenarios/{id_}/simulaciones')
def simulaciones(id_: int):
    return _llamar(repository.simulaciones, id_)


@router.get('/simulaciones/{id_}/plan-vs-real')
def plan_vs_real(id_: int):
    return _llamar(corrida.plan_vs_real, id_)


# ---- Prueba contra el pasado (T037) ----

@router.post('/backtest', dependencies=[Depends(exigir_admin)])
def correr_backtest():
    """Corre el simulador como si fuera el 01/07/2025 y lo compara con lo real."""
    return _llamar(corrida.backtest)


@router.get('/backtest')
def ver_backtest():
    return _llamar(corrida.ultimo_backtest)


# ---- Exportación (T038) ----

@router.get('/simulaciones/{id_}/excel')
def excel(id_: int):
    from fastapi.responses import Response
    from . import exportacion
    s = _llamar(repository.simulacion, id_)
    esc = repository.escenario(s['idEscenario'])
    contenido = exportacion.simulacion_xlsx(s, esc['nombre'])
    nombre = f"simulacion-{esc['nombre'].lower().replace(' ', '-')}-{str(s['ejecutada'])[:10]}.xlsx"
    return Response(content=contenido, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{nombre}"'})
