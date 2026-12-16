"""Palancas ante un quiebre (FR-030): formas de cubrirlo con las líneas de crédito reales, ordenadas por costo anual en us$.

El costo se mide en dólares con la senda de tipo de cambio del escenario (E35): un préstamo en pesos al 40 % con el dólar
subiendo 30 % cuesta mucho menos en us$ que su tasa. Nunca se aplica sola: Sergio elige y queda como evento del escenario,
con el ingreso del crédito y su devolución con intereses al vencimiento (auditoría 07, punto 8).
"""

from __future__ import annotations

from datetime import date, timedelta

TIPOS = {'canje': 'Canje', 'tarjeta_agro': 'Tarjeta agro', 'echeq_descuento': 'Descuento de eCheq', 'prestamo': 'Préstamo'}


def _n(x: float, dec: int = 0) -> str:
    t = f'{x:,.{dec}f}'
    return t.replace(',', '\x00').replace('.', ',').replace('\x00', '.')


def factor_repago(tasa_anual: float, dias: int) -> float:
    """Interés simple sobre el plazo, como lo cobran bancos y proveedores."""
    return 1 + tasa_anual / 100 * dias / 365


def costo_anual_usd(linea: dict, fecha: date, tc) -> float:
    """Costo anual efectivo en us$ (%): lo que se devuelve contra lo que se recibe, ambos en dólares, llevado a un año."""
    d = linea['plazoDias']
    f = factor_repago(linea['tasaAnual'], d)
    if linea['moneda'] == 'ARS':
        t0, t1 = tc(fecha), tc(fecha + timedelta(days=d))
        f = f * t0 / t1 if t0 and t1 else f
    return round(((f ** (365 / d)) - 1) * 100, 2) if f > 0 else -100.0


def disponible(linea: dict, aplicadas: list[dict]) -> float:
    """Tope menos lo ya usado (deuda vigente) menos lo aplicado en el escenario, en la moneda de la línea."""
    usado = sum(p['montoMoneda'] for p in aplicadas if p.get('idLinea') == linea['id'])
    return max(linea['tope'] - (linea['usado'] or 0) - usado, 0.0)


def sugerir(lineas: list[dict], aplicadas: list[dict], necesidad_usd: float, fecha: date, tc,
            recupera: date | None = None) -> list[dict]:
    """Primero las que vencen después de que la caja vuelve al colchón (`recupera`), de la más barata a la más cara;
    cada una hasta su tope, hasta cubrir lo que falta. Las que vencen antes devolverían el crédito en el pozo:
    se sugieren solo si no alcanza con las otras. Las que no hacen falta quedan listadas sin monto."""
    out, resto = [], max(necesidad_usd, 0.0)
    t = tc(fecha) or 1
    cubre = lambda l: recupera is None or fecha + timedelta(days=l['plazoDias']) >= recupera  # noqa: E731
    opciones = sorted(({**l, 'costoAnualUsd': costo_anual_usd(l, fecha, tc)} for l in lineas
                       if not l.get('vigenciaHasta') or str(l['vigenciaHasta'])[:10] >= fecha.isoformat()),
                      key=lambda l: (not cubre(l), l['costoAnualUsd']))
    for l in opciones:
        disp = disponible(l, aplicadas)
        disp_usd = disp if l['moneda'] == 'USD' else disp / t
        monto_usd = min(disp_usd, resto)
        resto -= monto_usd
        monto = monto_usd if l['moneda'] == 'USD' else monto_usd * t
        venc = fecha + timedelta(days=l['plazoDias'])
        devol = monto * factor_repago(l['tasaAnual'], l['plazoDias'])
        devol_usd = devol if l['moneda'] == 'USD' else devol / (tc(venc) or t)
        out.append({'idLinea': l['id'], 'tipo': l['tipo'], 'tipoTexto': TIPOS.get(l['tipo'], l['tipo']), 'entidad': l['entidad'],
                    'moneda': l['moneda'], 'tasaAnual': l['tasaAnual'], 'plazoDias': l['plazoDias'], 'costoAnualUsd': l['costoAnualUsd'],
                    'disponible': round(disp, 2), 'disponibleUsd': round(disp_usd, 2), 'montoUsd': round(monto_usd, 2),
                    'monto': round(monto, 2), 'fecha': fecha, 'vencimiento': venc, 'devolucion': round(devol, 2),
                    'costoUsd': round(devol_usd - monto_usd, 2), 'venceAntes': not cubre(l),
                    'revisar': l['costoAnualUsd'] < 0})
    return out


def lineas_motor(aplicadas: list[dict]) -> list[dict]:
    """Cada palanca aplicada: el crédito entra en su fecha y se devuelve con intereses al vencimiento.
    El capital queda fuera del resultado; los intereses son resultado financiero."""
    out = []
    for p in aplicadas:
        nombre = f"{TIPOS.get(p['tipo'], p['tipo'])} {p['entidad']}"
        venc = p['fecha'] + timedelta(days=p['plazoDias'])
        capital = p['montoMoneda']
        interes = capital * (factor_repago(p['tasaAnual'], p['plazoDias']) - 1)
        mon = '$' if p['moneda'] == 'ARS' else 'us$'
        origen = {'tipo': 'palanca', 'id': p['id']}
        out += [
            {'fecha': p['fecha'], 'actividad': 'financiero', 'rubro': 'Crédito tomado', 'capa': 'S', 'moneda': p['moneda'],
             'importe': capital, 'origen': origen, 'formula': f'{nombre}: {mon} {_n(capital)} a {p["plazoDias"]} días', 'aCompletar': False},
            {'fecha': venc, 'actividad': 'financiero', 'rubro': 'Devolución de crédito', 'capa': 'S', 'moneda': p['moneda'],
             'importe': -capital, 'origen': origen, 'formula': f'{nombre}: devolución del capital', 'aCompletar': False},
        ]
        if interes:
            out.append({'fecha': venc, 'actividad': 'financiero', 'rubro': 'Intereses de crédito', 'capa': 'S', 'moneda': p['moneda'],
                        'importe': -interes, 'origen': origen, 'aCompletar': False,
                        'formula': f'{nombre}: {mon} {_n(capital)} × {_n(p["tasaAnual"], 2)} % anual × {p["plazoDias"]} días / 365'})
    return out
