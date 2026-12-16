"""Inversiones y compras grandes (T035, Q39): fuera del promedio histórico; cada escenario las carga una por una,
con su fecha y su forma de pago (contado, en cuotas o con anticipo y el resto en cuotas)."""

from __future__ import annotations

from datetime import date

ACTIVIDADES = {'agricultura': 'Agricultura', 'ganaderia': 'Hacienda', 'estructura': 'Estructura'}
FORMAS = {'contado': 'Contado', 'cuotas': 'En cuotas', 'anticipo': 'Anticipo y cuotas'}


def _n(x: float, dec: int = 0) -> str:
    t = f'{x:,.{dec}f}'
    return t.replace(',', '\x00').replace('.', ',').replace('\x00', '.')


def _mas_meses(f: date, k: int) -> date:
    m = f.month - 1 + k
    y, m = f.year + m // 12, m % 12 + 1
    dias = [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return date(y, m, min(f.day, dias))


def pagos(e: dict) -> list[tuple[date, float, str]]:
    """Fechas e importes (en la moneda de la compra) según la forma de pago."""
    d = e['detalle']
    total = float(d.get('importe') or 0)
    forma = d.get('forma', 'contado')
    if forma == 'contado' or total <= 0:
        return [(e['fecha'], total, 'contado')]
    n = max(int(d.get('cuotas') or 1), 1)
    out = []
    resto, desde = total, 0
    if forma == 'anticipo':
        ant = total * float(d.get('anticipoPct') or 0) / 100
        out.append((e['fecha'], ant, f"anticipo de {_n(float(d.get('anticipoPct') or 0))} %"))
        resto, desde = total - ant, 1
    out += [(_mas_meses(e['fecha'], desde + i), resto / n, f'cuota {i + 1} de {n}') for i in range(n)]
    return out


def lineas(eventos: list[dict], hoy: date) -> list[dict]:
    out = []
    for e in eventos:
        d = e['detalle']
        mon = d.get('moneda', 'USD')
        simbolo = 'us$' if mon == 'USD' else '$'
        for f, imp, txt in pagos(e):
            if f < hoy or not imp:
                continue
            out.append({'fecha': f, 'actividad': d.get('actividad', 'estructura'), 'rubro': 'Inversiones y compras grandes', 'capa': 'S',
                        'moneda': mon, 'importe': -imp, 'origen': {'tipo': 'inversion', 'id': e['id']}, 'aCompletar': False,
                        'formula': f"{d.get('descripcion', 'Compra')}: {txt} ({simbolo} {_n(imp)} de {simbolo} {_n(float(d.get('importe') or 0))})"})
    return out
