"""Exportación de una simulación a planilla (.xlsx), T038. Mismo patrón que las otras exportaciones: openpyxl directo."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

_PESOS = '"$" #,##0.00;[Red]-"$" #,##0.00'
_USD = '"us$" #,##0.00;[Red]-"us$" #,##0.00'
_NUM = '#,##0.00'
_FECHA = 'dd/mm/yyyy'
CAPAS = {'R': 'Real', 'C': 'Comprometido', 'S': 'Supuesto'}
ACTIVIDADES = {'agricultura': 'Agricultura', 'ganaderia': 'Hacienda', 'estructura': 'Estructura', 'impuestos': 'Impuestos',
               'financiero': 'Financiero', 'otros': 'Otros ingresos', 'socios': 'Socios', 'ingresos': 'Ingresos'}
MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']


def _d(x):
    return date.fromisoformat(str(x)[:10]) if x else None


def _hoja(wb: Workbook, titulo: str, columnas: list[tuple[str, float]], primera: bool = False):
    ws = wb.active if primera else wb.create_sheet()
    ws.title = titulo
    ws.append([c for c, _ in columnas])
    for i, (_, ancho) in enumerate(columnas, start=1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = PatternFill('solid', fgColor='1F3D2B')
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = ancho
    ws.freeze_panes = 'A2'
    return ws


def _formatos(ws, formatos: dict[int, str], desde: int = 2) -> None:
    for fila in ws.iter_rows(min_row=desde, max_row=ws.max_row):
        for col, fmt in formatos.items():
            if col < len(fila):
                fila[col].number_format = fmt


def simulacion_xlsx(s: dict, escenario: str) -> bytes:
    wb = Workbook()
    ws = _hoja(wb, 'Resumen', [('Dato', 34), ('Valor', 22)], primera=True)
    banda = s.get('banda') or {}
    filas = [('Escenario', escenario), ('Simulación del', s['ejecutada']), ('Saldo de partida ($)', s['saldoInicialArs']),
             ('Saldo de partida (us$)', s['saldoInicialUsd']), ('Saldo mínimo (us$)', s['saldoMinimoUsd']),
             ('Saldo mínimo ($)', s['saldoMinimoArs']), ('Colchón (us$)', s['colchonUsd']),
             ('Primer quiebre', _d(s['fechaPrimerQuiebre']) or 'Sin quiebre en 5 campañas'), ('Faltante en el quiebre ($)', s.get('faltanteArs'))]
    if banda:
        filas += [('Saldo mínimo, peor campaña (us$)', banda['pesimista']['saldoMinimoUsd']),
                  ('Saldo mínimo, mejor campaña (us$)', banda['optimista']['saldoMinimoUsd'])]
    for k, v in filas:
        ws.append([k, v])
        c = ws.cell(row=ws.max_row, column=2)
        c.number_format = _USD if 'us$' in k else _PESOS if '$' in k else _FECHA if isinstance(v, (date,)) or k == 'Simulación del' else 'General'

    ws = _hoja(wb, 'Saldo por período', [('Desde', 12), ('Hasta', 12), ('Campaña', 11), ('Neto (us$)', 16), ('Saldo (us$)', 16),
                                         ('Saldo ($)', 20), ('Dólar', 12), ('Estado', 16)])
    estados = {'ok': 'Bien', 'colchon': 'Bajo el colchón', 'cero': 'Sin caja'}
    for p in s['periodos']:
        ws.append([_d(p['desde']), _d(p['hasta']), p['campania'], p['netoUsd'], p['saldoUsd'], p['saldoArs'], p['tc'], estados.get(p['estado'], '')])
    _formatos(ws, {0: _FECHA, 1: _FECHA, 3: _USD, 4: _USD, 5: _PESOS, 6: _NUM})

    # Flujo mensual en us$: actividad y rubro por fila, meses por columna
    por = defaultdict(lambda: defaultdict(float))
    meses = sorted({str(l['fecha'])[:7] for l in s['lineas']})
    for l in s['lineas']:
        por[(ACTIVIDADES.get(l['actividad'], l['actividad']), l['rubro'])][str(l['fecha'])[:7]] += l['usd']
    ws = _hoja(wb, 'Flujo mensual (us$)', [('Actividad', 16), ('Rubro', 34)] + [(f"{MESES[int(m[5:]) - 1]} {m[2:4]}", 13) for m in meses] + [('Total', 15)])
    for (act, rub), vals in sorted(por.items()):
        ws.append([act, rub] + [round(vals.get(m, 0), 2) or None for m in meses] + [round(sum(vals.values()), 2)])
    ws.append(['Neto', ''] + [round(sum(v.get(m, 0) for v in por.values()), 2) for m in meses] + [round(sum(sum(v.values()) for v in por.values()), 2)])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    _formatos(ws, {i: _USD for i in range(2, len(meses) + 3)})

    ws = _hoja(wb, 'Líneas', [('Fecha', 12), ('Actividad', 16), ('Rubro', 30), ('Tipo', 14), ('Moneda', 8), ('Importe', 18), ('Dólar', 12),
                              ('us$', 16), ('Cálculo o documento', 80), ('A completar', 11)])
    for l in s['lineas']:
        ws.append([_d(l['fecha']), ACTIVIDADES.get(l['actividad'], l['actividad']), l['rubro'], CAPAS.get(l['capa'], l['capa']),
                   'us$' if l['moneda'] == 'USD' else '$', l['importe'], l['tc'], l['usd'], l.get('formula') or (l.get('origen') or {}).get('descripcion'),
                   'Sí' if l.get('aCompletar') else ''])
    _formatos(ws, {0: _FECHA, 5: _NUM, 6: _NUM, 7: _USD})
    ws.auto_filter.ref = ws.dimensions

    ws = _hoja(wb, 'Parámetros', [('Tema', 18), ('Dato', 36), ('Ámbito', 30), ('Campaña', 11), ('Valor', 14), ('Unidad', 10), ('Origen', 14), ('Nota', 70)])
    origenes = {'historico': 'Historia', 'usuario': 'Cargado', 'mercado': 'Mercado', 'a_completar': 'A completar'}
    for p in sorted(s['parametros'], key=lambda x: (x.get('tema') or '', x.get('etiqueta') or '', x.get('ambitoTexto') or '', x.get('campania') or '')):
        if not p.get('etiqueta'):
            continue
        ws.append([p.get('tema'), p.get('etiqueta'), p.get('ambitoTexto') or '', p.get('campania') or 'Todas', p.get('valor'),
                   (p.get('unidad') or '').replace('US$', 'us$'), origenes.get(p.get('origen'), p.get('origen')), p.get('nota') or ''])
    _formatos(ws, {4: _NUM})
    ws.auto_filter.ref = ws.dimensions

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
