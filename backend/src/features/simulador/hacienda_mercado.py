"""Precios de invernada y cría del mercado: promedios semanales que publica Monasterio Tattersall (fuente Entre Surcos y
Corrales). Terneros y terneras en $/kg por rango de peso; vientres con garantía de preñez en $/cabeza.

Lo bajado se guarda en `hacienda_mercado.cache` (se renueva una vez por día) para no depender de que el sitio responda.
"""

from __future__ import annotations

import html
import json
import re
import time
from pathlib import Path

import requests

URL = 'https://www.monasterio-tattersall.com/precios-hacienda'
COPIA = Path(__file__).with_name('hacienda_mercado.cache')
UN_DIA = 24 * 3600
_memo: dict = {}


def interpretar(pagina: str) -> dict | None:
    """{'semana': '30/11/2026 al 07/12/2026', 'precios': {'Terneros 160-180 KG': 6198.0, ...}}"""
    texto = re.sub(r'<script.*?</script>|<style.*?</style>', '', pagina, flags=re.S)
    texto = html.unescape(re.sub(r'<[^>]+>', '|', texto))
    celdas = [c.strip() for c in texto.split('|') if c.strip()]
    precios = {}
    for i, c in enumerate(celdas[:-1]):
        m = re.fullmatch(r'\$\s*([\d.]+)', celdas[i + 1])
        if m and re.match(r'(Terner|Novill|Vaquill|Vacas)', c):
            precios[re.sub(r'\s+', ' ', c)] = float(m.group(1).replace('.', ''))
    semana = re.search(r'Semana:\s*([\d/]+\s*al\s*[\d/]+)', ' '.join(celdas))
    return {'semana': semana.group(1) if semana else None, 'precios': precios} if precios else None


def leer() -> dict | None:
    if _memo.get('t', 0) > time.time() - UN_DIA:
        return _memo['datos']
    datos = None
    if COPIA.exists() and COPIA.stat().st_mtime > time.time() - UN_DIA:
        datos = json.loads(COPIA.read_text(encoding='utf-8'))
    else:
        try:
            r = requests.get(URL, timeout=20, headers={'User-Agent': 'Mozilla/5.0'})
            r.raise_for_status()
            datos = interpretar(r.text)
            if datos:
                COPIA.write_text(json.dumps(datos, ensure_ascii=False), encoding='utf-8')
        except (requests.RequestException, ValueError):
            datos = None
        if datos is None and COPIA.exists():
            datos = json.loads(COPIA.read_text(encoding='utf-8'))  # la última semana leída
    _memo.update(t=time.time(), datos=datos)
    return datos


def por_kg(datos: dict, categoria: str, peso: float) -> tuple[float, str] | None:
    """$/kg de la categoría ('Terneros', 'Terneras') en el rango de peso que contiene `peso` (o el más cercano)."""
    rangos = []
    for nombre, precio in datos['precios'].items():
        m = re.fullmatch(rf'{categoria} (-|\+)?(\d+)(?:-(\d+))? KG', nombre)
        if not m:
            continue
        a = 0 if m.group(1) == '-' else int(m.group(2))
        b = int(m.group(2)) if m.group(1) == '-' else (10_000 if m.group(1) == '+' else int(m.group(3)))
        rangos.append((a, b, precio, nombre))
    if not rangos:
        return None
    a, b, precio, nombre = min(rangos, key=lambda r: 0 if r[0] <= peso <= r[1] else min(abs(peso - r[0]), abs(peso - r[1])))
    return precio, nombre


def por_cabeza(datos: dict, inicio: str) -> tuple[float, str] | None:
    for nombre, precio in datos['precios'].items():
        if nombre.lower().startswith(inicio.lower()):
            return precio, nombre
    return None


# Mismas fuentes que los precios de cierre de la hacienda (GanPrecioFuenteMapa): Cañuelas para la hacienda de faena,
# Entre Surcos y Corrales para terneros, terneras y toros.
CATEGORIAS = {'terneros': 'Terneros', 'terneras': 'Terneras', 'vaca': 'Vacas', 'toro': 'Toritos', 'novillo': 'Novillos',
              'vaq_gorda': 'Vaquillonas 1-2'}
_memo_sis: dict = {}


def precios_sistema(hoy, pesos: dict) -> dict:
    """{'terneros': {'precioKg', 'precioCabeza', 'detalle', 'fuente', 'mes'}, ...} del mes en curso (o el anterior si
    todavía no hay datos). pesos: kg por cabeza de cada clave para elegir el rango de peso."""
    from datetime import timedelta

    from src.features.ganaderia import precios_cierre as pc

    clave = (hoy, tuple(sorted(pesos.items())))
    if clave in _memo_sis:
        return _memo_sis[clave]
    try:
        mapas = {m['categoria']: m for m in pc.mapas_vigentes()}
    except Exception:
        return {}
    usar = {k: mapas[c] for k, c in CATEGORIAS.items() if c in mapas}
    kg = {m['idCategoria']: pesos.get(k) for k, m in usar.items()}
    out: dict = {}
    for fecha in (hoy, hoy.replace(day=1) - timedelta(days=1)):
        falta = [m for k, m in usar.items() if k not in out]
        if not falta:
            break
        try:
            r = pc.leer(fecha, falta, kg)
        except Exception:
            continue
        por_id = {p['idCategoria']: p for p in r['precios']}
        for k, m in usar.items():
            p = por_id.get(m['idCategoria'])
            if k not in out and p:
                out[k] = {**p, 'mes': f'{fecha:%m/%Y}',
                          'fuenteTexto': 'Mercado Agroganadero de Cañuelas' if p['fuente'] == 'Cañuelas' else 'Entre Surcos y Corrales'}
    _memo_sis[clave] = out
    return out
