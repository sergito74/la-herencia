"""T035: compras grandes una por una, con su forma de pago."""

from datetime import date

from src.features.simulador import inversiones as inv

HOY = date(2026, 12, 15)


def _e(forma, **kw):
    return {'id': 1, 'fecha': date(2027, 1, 31), 'detalle': {'descripcion': 'Tractor', 'actividad': 'agricultura', 'moneda': 'USD',
                                                             'importe': 120_000, 'forma': forma, **kw}}


def test_contado_un_solo_pago():
    ls = inv.lineas([_e('contado')], HOY)
    assert len(ls) == 1 and ls[0]['importe'] == -120_000 and ls[0]['fecha'] == date(2027, 1, 31)


def test_cuotas_mensuales_iguales_respetando_fin_de_mes():
    ls = inv.lineas([_e('cuotas', cuotas=3)], HOY)
    assert [l['fecha'] for l in ls] == [date(2027, 1, 31), date(2027, 2, 28), date(2027, 3, 31)]
    assert all(l['importe'] == -40_000 for l in ls)


def test_anticipo_y_resto_en_cuotas_desde_el_mes_siguiente():
    ls = inv.lineas([_e('anticipo', cuotas=2, anticipoPct=25)], HOY)
    assert [(l['fecha'], l['importe']) for l in ls] == [(date(2027, 1, 31), -30_000), (date(2027, 2, 28), -45_000), (date(2027, 3, 31), -45_000)]


def test_lo_pasado_no_entra():
    e = _e('cuotas', cuotas=3)
    e['fecha'] = date(2026, 11, 1)
    assert [l['fecha'] for l in inv.lineas([e], HOY)] == [date(2027, 1, 1)]
