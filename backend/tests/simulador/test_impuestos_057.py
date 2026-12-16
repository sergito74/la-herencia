"""T031: IVA, Ganancias con anticipos e Ingresos Brutos, con su calendario."""

from datetime import date

from src.features.simulador import impuestos
from src.features.simulador.parametros import Valores

HOY = date(2026, 12, 15)
HASTA = date(2031, 6, 30)


def _v(**kw):
    filas = []
    for k, val in kw.items():
        clave, _, centro = k.partition('__')
        filas.append({'clave': 'imp.' + clave, 'ambito': f'centro={centro.replace("_", " ")}' if centro else '', 'campania': '', 'valor': val})
    return Valores([filas])


def _venta(f, usd):
    return {'fecha': f, 'actividad': 'agricultura', 'rubro': 'Venta Soja', 'capa': 'S', 'usd': usd}


def _costo(f, usd):
    return {'fecha': f, 'actividad': 'agricultura', 'rubro': 'Costos agrícolas', 'capa': 'S', 'usd': -usd}


def test_iva_se_cobra_con_la_venta_y_se_paga_si_queda_a_pagar():
    v = _v(iva_ventas=10.5, iva_compras__Agricultura=10, ganancias_tasa=0)
    ls = impuestos.plan(v, 1000, [_venta(date(2027, 5, 15), 100_000), _costo(date(2027, 5, 10), 50_000)], HOY, HASTA)
    cobrado = [l for l in ls if l['rubro'] == 'IVA cobrado en las ventas']
    pagar = [l for l in ls if l['rubro'] == 'IVA a pagar']
    assert cobrado[0]['importe'] == 10_500 and cobrado[0]['fecha'] == date(2027, 5, 15)
    assert pagar[0]['fecha'] == date(2027, 6, 20) and abs(pagar[0]['importe'] + 5_500) < 0.01


def test_iva_con_saldo_a_favor_no_se_paga():
    v = _v(iva_ventas=10.5, iva_saldo_favor=20_000_000, ganancias_tasa=0)
    ls = impuestos.plan(v, 1000, [_venta(date(2027, 5, 15), 100_000)], HOY, HASTA)
    assert not [l for l in ls if l['rubro'] == 'IVA a pagar']


def test_iibb_al_mes_siguiente():
    v = _v(iibb=1, ganancias_tasa=0)
    ls = impuestos.plan(v, 1000, [_venta(date(2027, 5, 15), 100_000)], HOY, HASTA)
    i = [l for l in ls if l['rubro'] == 'Ingresos Brutos'][0]
    assert i['fecha'] == date(2027, 6, 15) and i['importe'] == -1_000


def test_ganancias_anticipos_y_saldo():
    v = _v(ganancias_tasa=30, ganancias_mes=8, ganancias_ultimo=10_000_000)
    ls = impuestos.plan(v, 1000, [_venta(date(2027, 5, 15), 100_000)], HOY, HASTA)
    ant = [l for l in ls if l['rubro'] == 'Anticipos de Ganancias' and l['fecha'] <= date(2027, 6, 30)]
    # anticipos de 2026/27 sobre us$ 10.000: los que caen desde hoy (ene-jun 2027, del 4 al 9)
    assert [l['fecha'].month for l in ant] == [1, 2, 3, 4, 5, 6]
    assert abs(ant[0]['importe'] + 10_000 * 75 / 9 / 100) < 0.01
    saldo = [l for l in ls if l['rubro'].startswith('Ganancias (saldo')][0]
    assert saldo['fecha'] == date(2027, 8, 13)
    assert abs(saldo['importe'] + (30_000 - 10_000)) < 0.01  # 30 % de 100.000 menos los 10 anticipos (100 %)


def test_sin_resultado_no_hay_ganancias():
    v = _v(ganancias_tasa=30, ganancias_mes=8, ganancias_ultimo=0)
    ls = impuestos.plan(v, 1000, [_costo(date(2027, 5, 15), 100_000)], HOY, HASTA)
    assert not [l for l in ls if 'Ganancias' in l['rubro']]


def test_ganancias_suma_lo_transcurrido_de_la_campania():
    v = _v(ganancias_tasa=30, ganancias_mes=8, ganancias_ultimo=0, resultado_acumulado=-40_000)
    ls = impuestos.plan(v, 1000, [_venta(date(2027, 5, 15), 100_000)], HOY, HASTA)
    saldo = [l for l in ls if l['rubro'].startswith('Ganancias (saldo')][0]
    assert abs(saldo['importe'] + 0.30 * 60_000) < 0.01  # 100.000 proyectado menos 40.000 ya perdidos desde el 1/07


def test_quebranto_de_una_campania_baja_la_siguiente():
    v = _v(ganancias_tasa=30, ganancias_mes=8, ganancias_ultimo=0)
    ls = impuestos.plan(v, 1000, [_costo(date(2027, 5, 15), 50_000), _venta(date(2028, 5, 15), 100_000)], HOY, HASTA)
    saldo = [l for l in ls if l['rubro'].startswith('Ganancias (saldo')]
    assert len(saldo) == 1 and abs(saldo[0]['importe'] + 0.30 * 50_000) < 0.01
