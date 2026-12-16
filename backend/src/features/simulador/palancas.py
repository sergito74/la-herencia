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


AMORTIZACION = {'vencimiento': 'Todo al vencimiento', 'frances': 'Sistema francés', 'aleman': 'Sistema alemán'}


def _sumar_meses(d: date, n: int) -> date:
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    dias = [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
    return date(y, m, min(d.day, dias))


def cuotas(linea: dict, monto: float, fecha: date) -> list[tuple[date, float, float]]:
    """Pagos de la línea: (fecha, capital, costo). El capital suma lo recibido; el costo es interés más el recargo sobre
    el precio de contado (canje y tarjeta agro financian a un precio mayor que el de contado)."""
    dias = int(linea['plazoDias'])
    deuda = monto * (1 + float(linea.get('recargoPct') or 0) / 100)
    tasa = float(linea['tasaAnual'] or 0) / 100
    sistema = linea.get('amortizacion') or 'vencimiento'
    n = max(round(dias / 30), 1)
    if sistema == 'vencimiento' or n == 1:
        venc = fecha + timedelta(days=dias)
        return [(venc, monto, deuda * factor_repago(tasa * 100, dias) - monto)]
    i, saldo, out = tasa / 12, deuda, []
    cuota_fr = deuda / n if not i else deuda * i / (1 - (1 + i) ** -n)
    for k in range(1, n + 1):
        interes = saldo * i
        amort = deuda / n if sistema == 'aleman' else cuota_fr - interes
        saldo -= amort
        cap = amort * monto / deuda if deuda else 0
        out.append((_sumar_meses(fecha, k), cap, amort - cap + interes))
    return out


def _tir(flujos: list[tuple[int, float]]) -> float:
    """Tasa anual que anula el valor actual de los flujos (días desde el inicio, importe)."""
    def van(r: float) -> float:
        return sum(f / (1 + r) ** (d / 365) for d, f in flujos)
    lo, hi = -0.99, 10.0
    if van(lo) * van(hi) > 0:
        return -1.0 if van(0) > 0 else 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if van(lo) * van(mid) <= 0:
            hi = mid
        else:
            lo = mid
    return (lo + hi) / 2


def flujo_usd(linea: dict, monto: float, fecha: date, tc) -> list[tuple[date, float]]:
    """Lo que entra y sale en dólares: el crédito neto de comisión y cada pago, al tipo de cambio de su fecha."""
    usd = linea['moneda'] == 'USD'
    a_usd = (lambda x, d: x) if usd else (lambda x, d: x / (tc(d) or tc(fecha) or 1))  # noqa: E731
    out = [(fecha, a_usd(monto * (1 - float(linea.get('comisionPct') or 0) / 100), fecha))]
    out += [(d, -a_usd(cap + costo, d)) for d, cap, costo in cuotas(linea, monto, fecha)]
    return out


def costo_anual_usd(linea: dict, fecha: date, tc) -> float:
    """Costo anual efectivo en us$ (%): la TIR de lo que se recibe y se paga, todo en dólares, con comisión,
    recargo sobre contado y sistema de amortización. Un préstamo en pesos con el dólar subiendo cuesta menos en us$."""
    flujos = flujo_usd(linea, 1000.0, fecha, tc)
    return round(_tir([((d - fecha).days, f) for d, f in flujos]) * 100, 2)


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
        pagos = cuotas(l, monto, fecha)
        venc = pagos[-1][0]
        devol = sum(c + k for _, c, k in pagos)
        devol_usd = -sum(f for _, f in flujo_usd(l, monto, fecha, tc)[1:])
        devol_usd += monto_usd * float(l.get('comisionPct') or 0) / 100
        out.append({'idLinea': l['id'], 'tipo': l['tipo'], 'tipoTexto': TIPOS.get(l['tipo'], l['tipo']), 'entidad': l['entidad'],
                    'moneda': l['moneda'], 'tasaAnual': l['tasaAnual'], 'plazoDias': l['plazoDias'], 'costoAnualUsd': l['costoAnualUsd'],
                    'amortizacion': l.get('amortizacion') or 'vencimiento', 'cuotas': len(pagos),
                    'disponible': round(disp, 2), 'disponibleUsd': round(disp_usd, 2), 'montoUsd': round(monto_usd, 2),
                    'monto': round(monto, 2), 'fecha': fecha, 'vencimiento': venc, 'devolucion': round(devol, 2),
                    'costoUsd': round(devol_usd - monto_usd, 2), 'venceAntes': not cubre(l),
                    'revisar': l['costoAnualUsd'] < 0})
    return out


def lineas_motor(aplicadas: list[dict]) -> list[dict]:
    """Cada palanca aplicada: el crédito entra en su fecha, se paga la comisión y se devuelve en sus cuotas.
    El capital queda fuera del resultado; intereses, recargo y comisión son resultado financiero."""
    out = []
    for p in aplicadas:
        nombre = f"{TIPOS.get(p['tipo'], p['tipo'])} {p['entidad']}"
        capital = p['montoMoneda']
        mon = '$' if p['moneda'] == 'ARS' else 'us$'
        origen = {'tipo': 'palanca', 'id': p['id']}
        base = {'actividad': 'financiero', 'capa': 'S', 'moneda': p['moneda'], 'origen': origen, 'aCompletar': False}
        out.append({**base, 'fecha': p['fecha'], 'rubro': 'Crédito tomado', 'importe': capital,
                    'formula': f'{nombre}: {mon} {_n(capital)} a {p["plazoDias"]} días'})
        com = capital * float(p.get('comisionPct') or 0) / 100
        if com:
            out.append({**base, 'fecha': p['fecha'], 'rubro': 'Comisión de crédito', 'importe': -com,
                        'formula': f'{nombre}: {mon} {_n(capital)} × {_n(float(p["comisionPct"]), 2)} % de comisión'})
        pagos = cuotas(p, capital, p['fecha'])
        recargo = float(p.get('recargoPct') or 0)
        for k, (f, cap, costo) in enumerate(pagos, 1):
            cuota = f' (cuota {k} de {len(pagos)})' if len(pagos) > 1 else ''
            out.append({**base, 'fecha': f, 'rubro': 'Devolución de crédito', 'importe': -cap,
                        'formula': f'{nombre}: devolución del capital{cuota}'})
            if costo:
                texto = (f'{mon} {_n(capital)} × {_n(p["tasaAnual"], 2)} % anual × {p["plazoDias"]} días / 365' if len(pagos) == 1
                         else f'{_n(p["tasaAnual"], 2)} % anual sobre el saldo{cuota}')
                out.append({**base, 'fecha': f, 'rubro': 'Intereses de crédito', 'importe': -costo,
                            'formula': f'{nombre}: {texto}' + (f', con {_n(recargo, 2)} % de recargo sobre contado' if recargo else '')})
    return out
