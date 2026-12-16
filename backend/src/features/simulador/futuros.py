"""Precios de granos desde los futuros de A3 Mercados (Matba-Rofex), ajustados por lo que Giamigli cobra de verdad.

precio de la campaña = ajuste del futuro de Rosario para el mes de cosecha × relación propia
relación propia = mediana de (precio cobrado en US$/t ÷ disponible de Rosario del mismo día) en las ventas desde 2022

Lo bajado se guarda en `futuros_granos.cache` (se renueva una vez por día) para no depender de que el sitio responda.
"""

from __future__ import annotations

import json
import statistics
import time
from datetime import date, timedelta
from pathlib import Path

import requests

from src.db.connection import fetch_all

from .tiempo import fecha_venta_grano

API = 'https://apicem.matbarofex.com.ar/api/v2/closing-prices'
COPIA = Path(__file__).with_name('futuros_granos.cache')
UN_DIA = 24 * 3600
MESES = ['ENE', 'FEB', 'MAR', 'ABR', 'MAY', 'JUN', 'JUL', 'AGO', 'SEP', 'OCT', 'NOV', 'DIC']
CODIGOS = (('soja', 'SOJ'), ('maiz', 'MAI'), ('maíz', 'MAI'), ('trigo', 'TRI'), ('girasol', 'GIR'), ('sorgo', 'SOR'))
_memo: dict = {}


def codigo(cultivo: str) -> str | None:
    n = (cultivo or '').lower()
    return next((c for k, c in CODIGOS if k in n), None)


def _pedir(producto: str, desde: date, hasta: date) -> list[dict]:
    filas, pagina = [], 1
    while True:
        d = requests.get(API, params={'product': producto, 'from': desde.isoformat(), 'to': hasta.isoformat(),
                                      'pageSize': 1000, 'page': pagina},
                         headers={'User-Agent': 'Mozilla/5.0'}, timeout=60).json()
        filas += d.get('data') or []
        if pagina * 1000 >= (d.get('totalEntries') or 0):
            return filas
        pagina += 1


def _bajar(hoy: date) -> dict:
    out = {'fecha': None, 'futuros': {}, 'disponible': {}}
    for cod in sorted({c for _, c in CODIGOS}):
        # El sitio a veces devuelve otros productos: solo las posiciones de este grano (p. ej. GIR.ROS/ABR27).
        fut = [x for x in _pedir(f'{cod} Dolar MATba', hoy - timedelta(days=10), hoy)
               if x.get('settlement') and str(x.get('symbol', '')).startswith(cod + '.ROS/')]
        if fut:
            ultimo = max(x['dateTime'][:10] for x in fut)
            out['fecha'] = max(out['fecha'] or ultimo, ultimo)
            out['futuros'][cod] = {x['symbol'].split('/')[-1]: x['settlement'] for x in fut if x['dateTime'][:10] == ultimo}
        out['disponible'][cod] = {x['dateTime'][:10]: x['settlement']
                                  for x in _pedir(f'{cod} Disponible', date(2022, 7, 1), hoy)
                                  if x.get('settlement') and str(x.get('symbol', '')).startswith(cod + '.ROS')}
    return out


def leer(hoy: date) -> dict | None:
    if _memo.get('t', 0) > time.time() - 3600:
        return _memo['v']
    v = None
    if not (COPIA.exists() and COPIA.stat().st_mtime > time.time() - UN_DIA):
        try:
            v = _bajar(hoy)
            if v['futuros']:
                COPIA.write_text(json.dumps(v), encoding='utf-8')
            else:
                v = None
        except (requests.RequestException, ValueError, KeyError, TypeError):
            v = None
    if v is None and COPIA.exists():
        v = json.loads(COPIA.read_text(encoding='utf-8'))
    # Si no se pudo bajar, se reintenta a los 10 minutos y no a la hora.
    _memo.update(t=time.time() - (0 if v and COPIA.exists() and COPIA.stat().st_mtime > time.time() - UN_DIA else 3000), v=v)
    return v


def relacion_propia(datos: dict) -> dict[str, tuple[float, int]]:
    """Por grano: mediana de precio cobrado (US$/t) ÷ disponible Rosario del día, y cuántas ventas la sostienen."""
    ventas = fetch_all("SELECT c.Cultivo n, v.Fecha f, v.[Precio unitario] p, v.[Tipo Cambio] tc FROM dbo.[Venta Granos] v "
                       "JOIN dbo.Map_CultivoResultado m ON m.IdGrano=v.IdProducto JOIN dbo.Cultivos c ON c.IdCultivo=m.IdCultivo "
                       "WHERE m.Activo=1 AND m.EsGanaderia=0 AND v.Fecha>='2022-07-01' AND v.[Precio unitario]>0 AND v.[Tipo Cambio]>0")
    rel: dict[str, list[float]] = {}
    for v in ventas:
        cod = codigo(v['n'])
        disp = datos['disponible'].get(cod) or {}
        if not disp:
            continue
        f = str(v['f'])[:10]
        previas = [k for k in disp if k <= f]
        if previas:
            r = float(v['p']) / float(v['tc']) / disp[max(previas)]
            if 0.6 <= r <= 1.4:  # fuera de ±40 % del disponible es precio o TC mal cargado
                rel.setdefault(cod, []).append(r)
    return {c: (statistics.median(r), len(r)) for c, r in rel.items() if r}


def _posicion(simbolo: str) -> date:
    return date(2000 + int(simbolo[3:5]), MESES.index(simbolo[:3]) + 1, 1)


def precio(datos: dict, rel: dict, cultivo: str, campania: str, mes_cosecha: int) -> dict | None:
    """Precio en US$/t para el mes de cosecha de la campaña, con la nota de dónde sale. None si no hay futuro del grano."""
    return precio_en(datos, rel, cultivo, fecha_venta_grano(cultivo, campania, int(mes_cosecha)))


def precio_en(datos: dict, rel: dict, cultivo: str, fecha: date) -> dict | None:
    """Precio en US$/t para vender en el mes de esa fecha."""
    cod = codigo(cultivo)
    posiciones = {s: p for s, p in (datos.get('futuros', {}).get(cod) or {}).items() if s[:3] in MESES and s[3:].isdigit()}
    if not posiciones or not rel:
        return None
    buscado = fecha.replace(day=1)
    ordenadas = sorted(posiciones, key=_posicion)
    exacta = next((s for s in ordenadas if _posicion(s) == buscado), None)
    if exacta:
        sim, aclaracion = exacta, ''
    elif buscado > _posicion(ordenadas[-1]):
        sim, aclaracion = ordenadas[-1], '; no hay futuro para esa fecha: se usa la última posición'
    else:
        sim = min(ordenadas, key=lambda s: abs((_posicion(s) - buscado).days))
        aclaracion = '; posición más cercana al mes de cosecha'
    propia = cod in rel
    # Sin ventas propias contra el disponible (girasol no tiene disponible; sorgo y maíz diferido no se vendieron):
    # se usa la relación de los otros granos y el precio queda para completar.
    factor, casos = rel[cod] if propia else (statistics.median(x for x, _ in rel.values()), 0)
    f = datos['fecha']
    fecha = f'{f[8:10]}/{f[5:7]}/{f[:4]}' if f else ''
    pos = _posicion(sim)
    nombre = {'SOJ': 'soja', 'MAI': 'maíz', 'TRI': 'trigo', 'GIR': 'girasol', 'SOR': 'sorgo'}[cod]
    mes = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre',
           'noviembre', 'diciembre'][pos.month - 1]
    coma = lambda x, d: f'{x:.{d}f}'.replace('.', ',')
    rel_txt = f'lo cobrado contra el disponible, {casos} ventas' if propia else \
        'sin ventas propias para comparar: la relación de los otros granos'
    return {'valor': round(posiciones[sim] * factor, 2), 'casos': casos, 'exacta': sim == exacta, 'posicion': f'{mes} {pos.year}',
            'estimado': not propia,
            'nota': f'Futuro de {nombre} en Rosario, {mes} {pos.year}, al {fecha}: us$ {coma(posiciones[sim], 1)}/t '
                    f'× {coma(factor, 3)} ({rel_txt}){aclaracion}'}
