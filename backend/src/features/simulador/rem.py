"""Expectativas del BCRA (REM): inflación (IPC nivel general) y tipo de cambio nominal, mediana del mercado.

Se baja el último Excel de tablas publicado y se guarda en una copia local (`rem_tablas.cache`) para no depender
de que el sitio del BCRA responda. Se vuelve a consultar como máximo una vez por día.
"""

from __future__ import annotations

import io
import re
import time
from datetime import date, datetime
from pathlib import Path

import openpyxl
import requests

PAGINA = 'https://www.bcra.gob.ar/relevamiento-expectativas-mercado-rem/'
BASE = 'https://www.bcra.gob.ar'
COPIA = Path(__file__).with_name('rem_tablas.cache')
UN_DIA = 24 * 3600
_memo: dict = {}


def _bajar() -> bytes | None:
    try:
        html = requests.get(PAGINA, timeout=20, headers={'User-Agent': 'Mozilla/5.0'}).text
        m = re.search(r'href="([^"]*relevamiento-expectativas-mercado-tablas-\d{4}-\d{2}\.xlsx)"', html)
        if not m:
            return None
        url = m.group(1) if m.group(1).startswith('http') else BASE + m.group(1)
        r = requests.get(url, timeout=30, headers={'User-Agent': 'Mozilla/5.0'})
        r.raise_for_status()
        return r.content
    except requests.RequestException:
        return None


def _contenido() -> bytes | None:
    fresca = COPIA.exists() and COPIA.stat().st_mtime > time.time() - UN_DIA
    if not fresca:
        nuevo = _bajar()
        if nuevo:
            COPIA.write_bytes(nuevo)
            return nuevo
    return COPIA.read_bytes() if COPIA.exists() else None


def _seccion(filas: list[tuple], titulo: str) -> tuple[dict[date, float], dict[int, float]]:
    """Mensuales (fin de mes → mediana) y anuales (año → mediana a diciembre) de una sección del cuadro."""
    mensual, anual, dentro = {}, {}, False
    for f in filas:
        a = f[0] if f else None
        if isinstance(a, str) and a.startswith(titulo):
            dentro = True
            continue
        if not dentro:
            continue
        if isinstance(a, str) and f[1] is None and not a.startswith('Per'):
            break  # empieza otra sección
        if isinstance(a, datetime) and isinstance(f[2], (int, float)):
            mensual[a.date()] = float(f[2])
        elif isinstance(a, str) and re.fullmatch(r'\d{4}', a) and isinstance(f[2], (int, float)):
            anual[int(a)] = float(f[2])
    return mensual, anual


def leer() -> dict | None:
    """{'publicacion': 'nov-2026', 'ipc': (mensual, anual), 'tc': (mensual, anual)} o None si nunca se pudo bajar."""
    if _memo.get('t', 0) > time.time() - 3600:
        return _memo['v']
    datos = _contenido()
    v = None
    if datos:
        ws = openpyxl.load_workbook(io.BytesIO(datos), data_only=True, read_only=True).worksheets[0]
        filas = []
        for r in ws.iter_rows(values_only=True):
            vals = list(r)
            while vals and vals[0] is None:
                vals.pop(0)
            if vals:
                filas.append(tuple(vals + [None] * 3)[:3])
        titulo = next((str(f[0]) for f in filas if 'REM' in str(f[0])), '')
        m = re.search(r'-\s*(\w+)\s+(\d{4})', titulo)
        v = {'publicacion': f'{m.group(1).lower()} {m.group(2)}' if m else '',
             'ipc': _seccion(filas, 'Precios minoristas (IPC nivel general'),
             'tc': _seccion(filas, 'Tipo de cambio nominal')}
    _memo.update(t=time.time(), v=v)
    return v


def _meses(desde: date, n: int) -> list[date]:
    return [date(desde.year + (desde.month - 1 + i) // 12, (desde.month - 1 + i) % 12 + 1, 1) for i in range(n)]


def senda_inflacion(hoy: date, n: int = 72) -> dict[date, float]:
    """Inflación mensual (fracción) para cada mes desde hoy: la mensual del REM; después, la anual del año; después, la última."""
    r = leer()
    if not r:
        return {}
    mensual, anual = r['ipc']
    por_mes = {(d.year, d.month): v / 100 for d, v in mensual.items()}
    out, ultima = {}, None
    for m in _meses(hoy, n):
        if (m.year, m.month) in por_mes:
            out[m] = por_mes[(m.year, m.month)]
        elif m.year in anual:
            out[m] = (1 + anual[m.year] / 100) ** (1 / 12) - 1
        elif anual:
            out[m] = (1 + anual[max(anual)] / 100) ** (1 / 12) - 1
        else:
            out[m] = ultima if ultima is not None else 0
        ultima = out[m]
    return out


def senda_devaluacion(hoy: date, n: int = 72) -> dict[date, float]:
    """Suba mensual del dólar (fracción) según el ritmo entre los niveles esperados por el REM. Se usa el ritmo y no el
    nivel porque el REM mide el mayorista y el simulador parte del BNA vendedor de hoy. Antes del primer dato va el
    ritmo del primer tramo; después del último, el dólar acompaña a la inflación esperada."""
    r = leer()
    if not r:
        return {}
    mensual, anual = r['tc']
    niveles = {date(d.year, d.month, 1): v for d, v in mensual.items()}
    niveles.update({date(a, 12, 1): v for a, v in anual.items()})
    puntos = sorted(niveles.items())
    if len(puntos) < 2:
        return {}
    out = {}
    for (d0, v0), (d1, v1) in zip(puntos, puntos[1:]):
        meses = (d1.year - d0.year) * 12 + d1.month - d0.month
        if meses <= 0 or not v0:
            continue
        tasa = (v1 / v0) ** (1 / meses) - 1
        for m in _meses(d0, meses):
            out[date(m.year, m.month, 1)] = tasa
    primera = out[min(out)]
    inflacion = senda_inflacion(hoy, n)
    return {m: out.get(m, primera if m < min(out) else inflacion.get(m, 0)) for m in _meses(hoy, n)}


def promedio_campania(senda: dict[date, float], campania: str) -> float | None:
    """Tasa mensual equivalente (geométrica) de los meses de la campaña que quedan en la senda."""
    ini = int(campania[:4])
    tasas = [t for m, t in senda.items() if date(ini, 7, 1) <= m <= date(ini + 1, 6, 1)]
    if not tasas:
        return None
    f = 1.0
    for t in tasas:
        f *= 1 + t
    return f ** (1 / len(tasas)) - 1
