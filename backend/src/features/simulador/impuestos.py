"""IVA, Ganancias e Ingresos Brutos desde las ventas y compras proyectadas, con su calendario (FR-031, E37).

- IVA: las ventas se cobran con su IVA; el IVA de lo que se paga es crédito. La posición se acumula mes a mes desde el
  saldo a favor de partida y solo se paga el día 20 del mes siguiente cuando queda a pagar.
- Ingresos Brutos: un porcentaje de las ventas, el día 15 del mes siguiente.
- Ganancias: la alícuota sobre el resultado de cada campaña (lo proyectado, sin capital de créditos ni socios), en el mes
  de la declaración; diez anticipos sobre el impuesto anterior (el primero 25 %, los otros 8,33 %) y el saldo al declarar.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from .tiempo import campania_de

CENTRO_DE = {'agricultura': 'Agricultura', 'ganaderia': 'Ganaderia', 'estructura': 'Adm. General'}
FUERA_DEL_RESULTADO = ('Crédito tomado', 'Devolución de crédito', 'Compra de vaquillonas preñadas', 'Implantación de pasturas')
ANTICIPOS = [25.0] + [75.0 / 9] * 9


def _n(x: float, dec: int = 0) -> str:
    t = f'{x:,.{dec}f}'
    return t.replace(',', '\x00').replace('.', ',').replace('\x00', '.')


def _mes_sig(f: date, dia: int, k: int = 1) -> date:
    m = f.month - 1 + k
    return date(f.year + m // 12, m % 12 + 1, dia)


def _l(fecha, rubro, usd, formula, clave):
    return {'fecha': fecha, 'actividad': 'impuestos', 'rubro': rubro, 'capa': 'S', 'moneda': 'USD', 'importe': round(usd, 2),
            'origen': {'tipo': 'calculo', 'clave': clave}, 'formula': formula, 'aCompletar': False}


def es_venta(l: dict) -> bool:
    return l['capa'] == 'S' and l['actividad'] in ('agricultura', 'ganaderia') and l['usd'] > 0 and l['rubro'].startswith('Venta')


def plan(v, tc0: float, lineas: list[dict], hoy: date, hasta: date) -> list[dict]:
    """Líneas de impuestos (en us$) a partir de las líneas ya proyectadas."""
    out = []
    alic = v.get('imp.iva_ventas', '', '', 0) or 0
    iibb = v.get('imp.iibb', '', '', 0) or 0
    pos = defaultdict(float)
    ventas_mes = defaultdict(float)
    for l in lineas:
        if es_venta(l):
            iva = l['usd'] * alic / 100
            if iva:
                out.append(_l(l['fecha'], 'IVA cobrado en las ventas', iva, f"{l['rubro']}: us$ {_n(l['usd'])} × {_n(alic, 1)} %", 'imp.iva_ventas'))
            pos[(l['fecha'].year, l['fecha'].month)] += iva
            ventas_mes[(l['fecha'].year, l['fecha'].month)] += l['usd']
        elif l['capa'] == 'S' and l['usd'] < 0 and l['actividad'] in CENTRO_DE:
            centro = CENTRO_DE[l['actividad']]
            if l['actividad'] == 'estructura' and centro not in l['rubro']:
                continue
            pct = v.get('imp.iva_compras', f'centro={centro}', '', 0) or 0
            pos[(l['fecha'].year, l['fecha'].month)] -= -l['usd'] * pct / 100
    # IVA: posición acumulada; se paga solo lo que queda a pagar.
    acum = -(v.get('imp.iva_saldo_favor', '', '', 0) or 0) / tc0 if tc0 else 0
    for ym in sorted(pos):
        acum += pos[ym]
        if acum > 0:
            f = _mes_sig(date(ym[0], ym[1], 1), 20)
            if f <= hasta:
                out.append(_l(f, 'IVA a pagar', -acum, f'Posición de {ym[1]:02d}/{ym[0]}: débito de las ventas menos el crédito de lo pagado',
                              'imp.iva_ventas'))
            acum = 0
    # Ingresos Brutos
    for ym, vtas in sorted(ventas_mes.items()):
        if iibb and vtas:
            out.append(_l(_mes_sig(date(ym[0], ym[1], 1), 15), 'Ingresos Brutos', -vtas * iibb / 100,
                          f'Ventas de {ym[1]:02d}/{ym[0]}: us$ {_n(vtas)} × {_n(iibb, 3)} %', 'imp.iibb'))
    # Ganancias por campaña
    tasa = v.get('imp.ganancias_tasa', '', '', 0) or 0
    mes = int(v.get('imp.ganancias_mes', '', '', 5) or 5)
    resultado = defaultdict(float)
    for l in lineas + out:
        if l['rubro'] in FUERA_DEL_RESULTADO or l['actividad'] == 'socios' or l['rubro'].startswith('IVA'):
            continue
        usd = l['usd'] if 'usd' in l else l['importe']
        if (l.get('origen') or {}).get('tipo') == 'inversion':
            continue  # compra grande: es capital, se deduce la amortización
        if l.get('capa') == 'C' and usd < 0:
            continue  # deuda de compras ya hechas: el gasto es de la campaña en que se compró
        if l.get('capa') == 'S' and usd < 0 and l['actividad'] in CENTRO_DE:
            usd *= 1 - (v.get('imp.iva_compras', f"centro={CENTRO_DE[l['actividad']]}", '', 0) or 0) / 100  # sin el IVA crédito
        resultado[campania_de(l['fecha'])] += usd
    actual = campania_de(hoy)
    resultado[actual] += v.get('imp.resultado_acumulado', '', '', 0) or 0  # lo ya transcurrido de la campaña
    base = (v.get('imp.ganancias_ultimo', '', '', 0) or 0) / tc0 if tc0 else 0
    camps = sorted(c for c in resultado if c >= actual)
    amort = v.get('imp.amortizacion', '', '', 0) or 0
    quebranto = favor = 0.0
    for c in camps:
        fin = int(c[5:])  # año en que termina la campaña
        ddjj = date(fin if mes >= 7 else fin + 1, mes, 13)
        ddjj_ant = date(ddjj.year - 1, mes, 13)
        pagados = 0.0
        for i, pct in enumerate(ANTICIPOS):
            f = _mes_sig(ddjj_ant, 13, i + 1)
            a = base * pct / 100
            pagados += a
            if a and hoy <= f <= hasta:
                out.append(_l(f, 'Anticipos de Ganancias', -a, f'Anticipo {i + 1} de 10 de la campaña {c}: {_n(pct, 2)} % de us$ {_n(base)}',
                              'imp.ganancias_ultimo'))
        sujeto = resultado[c] - amort + quebranto
        quebranto = min(sujeto, 0.0)  # la pérdida se descuenta de las campañas siguientes
        imp = max(sujeto, 0) * tasa / 100
        saldo = imp - pagados - favor
        favor = max(-saldo, 0.0)  # anticipos de más: saldo a favor para la declaración siguiente
        if saldo > 0 and hoy <= ddjj <= hasta:
            out.append(_l(ddjj, 'Ganancias (saldo de la declaración)', -saldo,
                          f'Campaña {c}: resultado us$ {_n(resultado[c])}'
                          + (f' menos us$ {_n(amort)} de amortizaciones' if amort else '')
                          + (f' y us$ {_n(sujeto - resultado[c] + amort)} de quebranto anterior' if sujeto - resultado[c] + amort < 0 else '')
                          + f' × {_n(tasa, 1)} % = us$ {_n(imp)}, menos us$ {_n(pagados)} de anticipos', 'imp.ganancias_tasa'))
        base = imp
    return out
