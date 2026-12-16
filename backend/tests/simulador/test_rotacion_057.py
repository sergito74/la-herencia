"""Plan de campañas: rotación por lote, cambios del escenario y controles agronómicos."""
from src.features.simulador import rotacion

NOMBRES = {1: 'Maiz', 2: 'Soja primera', 3: 'Trigo', 4: 'Soja segunda', 5: 'Girasol', 6: 'Maiz diferido', 7: 'Avena', 8: 'Pastura'}
CAMPS = ['2026/2027', '2027/2028', '2028/2029', '2029/2030', '2030/2031']


def _plan(lotes, historia=None):
    return {'campanias': CAMPS, 'nombres': NOMBRES, 'forraje': [7, 8], 'historia': historia or {},
            'lotes': [{'lote': i, 'numero': str(i), 'ha': ha, 'cultivos': c} for i, ha, c in lotes]}


def _seq(out, lote):
    return ['+'.join(NOMBRES[i] for i in out[c][lote]['cultivos']) for c in CAMPS]


def test_rotacion_base_de_cuatro_anios():
    out, _ = rotacion.planificar(_plan([(1, 10, [1]), (2, 90, [3, 4])]), {}, set())  # el 2 tiene el girasol en otro año
    assert _seq(out, 1) == ['Maiz', 'Soja primera', 'Trigo+Soja segunda', 'Girasol', 'Maiz']
    out, _ = rotacion.planificar(_plan([(4, 30, [6])]), {}, set())
    assert _seq(out, 4)[1] == 'Soja primera'  # detrás del diferido no va trigo


def test_lote_anegable_sin_trigo_ni_girasol():
    out, _ = rotacion.planificar(_plan([(1, 10, [1])]), {}, {1})
    assert _seq(out, 1) == ['Maiz', 'Soja primera', 'Maiz', 'Soja primera', 'Maiz']


def test_girasol_no_antes_de_cuatro_anios():
    out, _ = rotacion.planificar(_plan([(1, 10, [3, 4])], {1: {'2024/2025': [5]}}), {}, set())
    assert _seq(out, 1)[1] == 'Maiz'  # tocaba girasol pero hubo hace 2 años


def test_tope_de_girasol_pasa_lotes_chicos_a_maiz():
    out, av = rotacion.planificar(_plan([(1, 10, [3, 4]), (2, 20, [3, 4]), (3, 70, [2])]), {}, set())
    gira = [l for l in (1, 2) if out['2027/2028'][l]['cultivos'] == [5]]
    assert gira == [2] and out['2027/2028'][1]['cultivos'] == [1]  # el chico va a maíz
    assert not [a for a in av if a['campania'] == '2027/2028']


def test_cambio_del_escenario_arrastra_la_rotacion_y_se_controla():
    out, av = rotacion.planificar(_plan([(1, 10, [2])], {1: {'2025/2026': [5]}}), {(1, '2027/2028'): [5]}, set())
    assert _seq(out, 1)[:3] == ['Soja primera', 'Girasol', 'Maiz'] and out['2027/2028'][1]['origen'] == 'usuario'
    assert any('antes de 4 años' in a['texto'] for a in av)


def test_lote_ganadero_repite_su_forraje():
    out, _ = rotacion.planificar(_plan([(1, 10, [8]), (2, 10, [6])], {2: {'2024/2025': [6], '2025/2026': [6]}}), {}, set())
    assert _seq(out, 1) == ['Pastura'] * 5 and _seq(out, 2) == ['Maiz diferido'] * 5


def test_anio_lluvioso_descuenta_lo_encharcado():
    from src.features.simulador import parametros
    assert parametros.ha_encharcada('7B1', 15.63) == round(2.7 * 15.63 / 35.9, 2)
    assert parametros.ha_encharcada('1A', 21.3) == 2.6
    assert parametros.ha_encharcada('10A', 22.5) == 0.7
    assert parametros.ha_encharcada('1B1', 20.3) > 0 and parametros.ha_encharcada('2A', 17.6) == 0
    assert parametros.ha_encharcada('10B', 11) == 0
    plan = {'lotes': [{'lote': 1, 'numero': '7B1', 'ha': 15.63}], 'pasturas': [], 'forraje': [], 'nombres': {5: 'Soja'}, 'rindes': {}}
    planif = {'26/27': {1: {'cultivos': [5], 'origen': 'plan', 'uso': 'agricola'}},
              '27/28': {1: {'cultivos': [5], 'origen': 'rotacion', 'uso': 'agricola'}}}
    ha = {f['campania']: f['valor'] for f in parametros.filas_plan(plan, planif, frozenset({'27/28'})) if f['clave'] == 'agri.ha'}
    assert ha['26/27'] == 15.63 and ha['27/28'] == round(15.63 - parametros.ha_encharcada('7B1', 15.63), 2)
