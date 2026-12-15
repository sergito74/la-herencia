"""Busca el certificado SICORE emitido por el Estudio para una orden de pago (15/12/2026).

Los PDF están en Documents/La Herencia/Administracion y gestion/Cuentas a pagar/Certificados Retenciones/<año>/.
Un certificado corresponde a la orden si el CUIT retenido es el del proveedor y la factura que origina la retención es
una de las facturas de la orden. Solo lectura.
"""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import pdfplumber

from src.db.connection import fetch_all, fetch_one

CARPETA = Path.home() / 'Documents/La Herencia/Administracion y gestion/Cuentas a pagar/Certificados Retenciones'
CUIT_AGENTE = '30712114602'
_cache: dict[tuple[str, float], dict | None] = {}


def _num(s: str) -> float:
    return float(s.replace('.', '').replace(',', '.'))


def _leer(ruta: Path) -> dict | None:
    clave = (str(ruta), ruta.stat().st_mtime)
    if clave not in _cache:
        with pdfplumber.open(ruta) as p:
            t = '\n'.join(pg.extract_text() or '' for pg in p.pages)
        numero = re.search(r'Certificado N.{0,3}:\s*([0-9]{4}-[0-9]{4}-[0-9]{6})', t)
        monto = re.search(r'Monto de la Retenci.n\s*:\s*\$\s*([\d\.,]+)', t)
        fecha = re.search(r'Fecha\s*:\s*(\d{2})/(\d{2})/(\d{4})', t)
        if not (numero and monto):
            _cache[clave] = None  # escaneado: no se puede leer
        else:
            cuits = [re.sub(r'\D', '', c) for c in re.findall(r'(\d{2}-\d{8}-\d)', t)]
            _cache[clave] = {
                'numero': numero.group(1), 'importe': round(_num(monto.group(1)), 2),
                'fecha': date(int(fecha.group(3)), int(fecha.group(2)), int(fecha.group(1))).isoformat() if fecha else None,
                'cuit': next((c for c in cuits if c != CUIT_AGENTE), ''),
                'comprobantes': set(re.findall(r'\b(\d{4,5}-\d{8})\b', t)), 'archivo': ruta.name}
    return _cache[clave]


def _normalizar(nro: str) -> str:
    m = re.match(r'\s*(\d+)\D+(\d+)', nro or '')
    return f'{int(m.group(1)):05d}-{int(m.group(2)):08d}' if m else ''


def buscar(id_contacto: int, id_compras: list[int], fecha_pago: date) -> dict | None:
    c = fetch_one('SELECT [CUIT/CUIL] cuit FROM dbo.Contactos WHERE IdContacto=?', (id_contacto,))
    cuit = re.sub(r'\D', '', str((c or {}).get('cuit') or ''))
    if len(cuit) != 11 or not id_compras:
        return None
    marcas = ','.join('?' * len(id_compras))
    numeros = {_normalizar(r['n']) for r in fetch_all(
        f'SELECT [Nro Documento] n FROM dbo.Compras WHERE IdDeuda IN ({marcas})', tuple(id_compras))} - {''}
    hallados = []
    for anio in (fecha_pago.year, fecha_pago.year - 1):
        carpeta = CARPETA / str(anio)
        if not carpeta.is_dir():
            continue
        for ruta in carpeta.glob('*.pdf'):
            d = _leer(ruta)
            if d and d['cuit'] == cuit and {_normalizar(x) for x in d['comprobantes']} & numeros:
                hallados.append(d)
    if not hallados:
        return None
    d = max(hallados, key=lambda x: (x['fecha'] or '', x['numero']))  # el más reciente si se reemitió
    return {'numero': d['numero'], 'importe': d['importe'], 'fecha': d['fecha'], 'archivo': d['archivo']}
