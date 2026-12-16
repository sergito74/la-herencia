"""T030: palancas ante un quiebre, dentro de las líneas reales, ordenadas por costo anual en us$."""

from datetime import date

from src.features.simulador import palancas as pal

HOY = date(2026, 12, 15)


def tc_plano(_f):
    return 1000.0


def tc_que_sube(f):
    # 2 % por mes
    return 1000.0 * 1.02 ** ((f - HOY).days / 30.4)


def _l(id_, tipo, moneda, tope, tasa, dias, usado=0):
    return {'id': id_, 'tipo': tipo, 'entidad': f'E{id_}', 'moneda': moneda, 'tope': tope, 'usado': usado,
            'tasaAnual': tasa, 'plazoDias': dias, 'vigenciaHasta': None}


def test_prestamo_en_pesos_cuesta_menos_en_dolares_si_el_dolar_sube():
    l = _l(1, 'prestamo', 'ARS', 1e8, 30, 180)
    assert pal.costo_anual_usd(l, HOY, tc_que_sube) < pal.costo_anual_usd(l, HOY, tc_plano)
    assert abs(pal.costo_anual_usd(_l(2, 'canje', 'USD', 1e5, 10, 365), HOY, tc_plano) - 10) < 0.01


def test_sugiere_de_la_mas_barata_y_respeta_topes():
    lineas = [_l(1, 'prestamo', 'ARS', 50_000_000, 60, 180), _l(2, 'canje', 'USD', 20_000, 8, 180, usado=5_000),
              _l(3, 'tarjeta_agro', 'ARS', 30_000_000, 20, 180)]
    ops = pal.sugerir(lineas, [], 40_000, HOY, tc_plano)
    assert [o['idLinea'] for o in ops] == [2, 3, 1]
    assert ops[0]['montoUsd'] == 15_000  # tope 20.000 menos 5.000 usados
    assert ops[1]['montoUsd'] == 25_000  # completa lo que falta
    assert ops[2]['montoUsd'] == 0      # no hace falta
    assert sum(o['montoUsd'] for o in ops) == 40_000


def test_sin_lineas_no_hay_sugerencias():
    assert pal.sugerir([], [], 10_000, HOY, tc_plano) == []


def test_lo_aplicado_descuenta_el_disponible():
    l = _l(1, 'prestamo', 'USD', 10_000, 10, 90)
    assert pal.disponible(l, [{'idLinea': 1, 'montoMoneda': 4_000}]) == 6_000


def test_palanca_aplicada_entra_y_se_devuelve_con_intereses():
    p = {'id': 7, 'idLinea': 1, 'tipo': 'prestamo', 'entidad': 'Banco', 'moneda': 'ARS', 'tasaAnual': 36.5,
         'plazoDias': 100, 'montoMoneda': 1_000_000, 'fecha': HOY}
    ls = pal.lineas_motor([p])
    assert [l['rubro'] for l in ls] == ['Crédito tomado', 'Devolución de crédito', 'Intereses de crédito']
    assert ls[0]['importe'] == 1_000_000 and ls[1]['importe'] == -1_000_000
    assert abs(ls[2]['importe'] + 100_000) < 0.01
    assert ls[1]['fecha'] == date(2027, 3, 25)


def test_primero_las_que_vencen_despues_de_que_la_caja_se_recupera():
    lineas = [_l(1, 'echeq', 'ARS', 50_000_000, 10, 30), _l(2, 'prestamo', 'ARS', 50_000_000, 40, 365)]
    ops = pal.sugerir(lineas, [], 10_000, HOY, tc_plano, recupera=date(2027, 6, 30))
    assert [o['idLinea'] for o in ops] == [2, 1]  # el eCheq es más barato pero se devolvería en el pozo
    assert ops[0]['montoUsd'] == 10_000 and not ops[0]['venceAntes'] and ops[1]['venceAntes']


def test_comision_y_recargo_suben_el_costo_en_dolares():
    l = _l(1, 'canje', 'USD', 1e5, 10, 365)
    base = pal.costo_anual_usd(l, HOY, tc_plano)
    assert pal.costo_anual_usd({**l, 'comisionPct': 2}, HOY, tc_plano) > base
    assert abs(pal.costo_anual_usd({**l, 'recargoPct': 5}, HOY, tc_plano) - 15.5) < 0.05


def test_sistema_frances_y_aleman_devuelven_el_capital_en_cuotas():
    l = {**_l(1, 'prestamo', 'USD', 1e5, 12, 360), 'amortizacion': 'frances'}
    fr = pal.cuotas(l, 12_000, HOY)
    assert len(fr) == 12 and abs(sum(c for _, c, _ in fr) - 12_000) < 0.01
    tot = [c + k for _, c, k in fr]
    assert max(tot) - min(tot) < 0.01                       # cuota constante
    al = pal.cuotas({**l, 'amortizacion': 'aleman'}, 12_000, HOY)
    assert all(abs(c - 1_000) < 0.01 for _, c, _ in al) and al[0][2] > al[-1][2]
    assert 12.6 < pal.costo_anual_usd(l, HOY, tc_plano) < 12.8   # 1 % mensual efectivo


def test_palanca_en_cuotas_con_comision():
    p = {'id': 7, 'idLinea': 1, 'tipo': 'prestamo', 'entidad': 'Banco', 'moneda': 'USD', 'tasaAnual': 12, 'plazoDias': 90,
         'montoMoneda': 3_000, 'fecha': HOY, 'comisionPct': 1, 'amortizacion': 'aleman'}
    ls = pal.lineas_motor([p])
    assert [l['rubro'] for l in ls][:2] == ['Crédito tomado', 'Comisión de crédito'] and ls[1]['importe'] == -30
    assert sum(1 for l in ls if l['rubro'] == 'Devolución de crédito') == 3
