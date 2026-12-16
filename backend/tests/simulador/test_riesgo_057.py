"""T032: granizo por lote con seguro, sequía e inundación."""

from datetime import date

from src.features.simulador import motor, riesgo
from src.features.simulador.parametros import Valores

HOY = date(2026, 12, 15)
C = '2026/2027'


def _v():
    f = lambda clave, amb, val, txt='': {'clave': clave, 'ambito': amb, 'campania': C, 'valor': val, 'ambitoTexto': txt, 'origen': 'usuario'}
    return Valores([[
        f('tc.hoy', '', 1000), f('agri.costo_ha', '', 400),
        f('agri.ha', 'lote=1;cultivo=3', 100, 'Lote 1 · Soja'), f('agri.rinde', 'lote=1;cultivo=3', 30, 'Lote 1 · Soja'),
        f('agri.ha', 'lote=2;cultivo=3', 50, 'Lote 2 · Soja'), f('agri.rinde', 'lote=2;cultivo=3', 30, 'Lote 2 · Soja'),
        f('agri.precio', 'cultivo=3', 300, 'Soja primera'), f('agri.mes_cosecha', 'cultivo=3', 5, 'Soja primera'),
    ]])


def _ventas(r):
    return sum(l['usd'] for l in r['lineas'] if l['rubro'].startswith('Venta'))


def _ev(tipo, pct, lote='', fecha=None, **det):
    return {'tipo': tipo, 'campania': C, 'ambito': f'lote={lote}' if lote else '', 'porcentaje': pct, 'fecha': fecha, 'detalle': det}


POL = {'id': 1, 'campania': C, 'cultivo': '3', 'lotes': '1', 'sumaHaUsd': 400, 'tasaPct': 3, 'franquiciaPct': 10,
       'formaPago': 'contado', 'fechaPago': date(2027, 1, 10), 'dias': 45}


def test_granizo_50_en_lote_asegurado_baja_la_venta_y_entra_la_indemnizacion():
    v = _v()
    base = motor.proyectar(v, HOY, 0, [], {}, 1)
    r = motor.proyectar(v, HOY, 0, [], {}, 1, eventos=[_ev('granizo', 50, '1', date(2027, 2, 1))], polizas=[POL])
    assert abs(_ventas(base) - _ventas(r) - 100 * 3 * 300 * 0.5) < 1
    ind = [l for l in r['lineas'] if l['rubro'] == 'Indemnización de seguro']
    assert len(ind) == 1 and ind[0]['fecha'] == date(2027, 3, 18)
    assert abs(ind[0]['usd'] - 400 * 100 * 0.40) < 0.01   # (50 % − 10 % de franquicia)
    prima = [l for l in r['lineas'] if l['rubro'] == 'Seguro de granizo']
    assert len(prima) == 1 and abs(prima[0]['usd'] + 400 * 100 * 0.03) < 0.01


def test_granizo_bajo_la_franquicia_no_cobra():
    r = motor.proyectar(_v(), HOY, 0, [], {}, 1, eventos=[_ev('granizo', 8, '1', date(2027, 2, 1))], polizas=[POL])
    assert not [l for l in r['lineas'] if l['rubro'] == 'Indemnización de seguro']


def test_sequia_baja_todos_los_lotes_sin_seguro():
    v = _v()
    base = motor.proyectar(v, HOY, 0, [], {}, 1)
    r = motor.proyectar(v, HOY, 0, [], {}, 1, eventos=[_ev('sequia', 40, pasto=20)], polizas=[POL])
    assert abs(_ventas(r) - _ventas(base) * 0.6) < 1
    assert not [l for l in r['lineas'] if l['rubro'] == 'Indemnización de seguro']


def test_inundacion_saca_venta_y_parte_del_costo_y_la_prima_solo_por_lo_sembrado():
    v = _v()
    ev = [_ev('inundacion', 100, '2', gastado=30)]
    assert abs(riesgo.ha_sin_costo(ev, v, C) - 50 * 0.7) < 0.01
    r = motor.proyectar(v, HOY, 0, [], {}, 1, eventos=ev + [_ev('inundacion', 50, '1')], polizas=[POL])
    assert not [l for l in r['lineas'] if l['rubro'].startswith('Venta') and 'Lote 2' in l['formula']]
    prima = [l for l in r['lineas'] if l['rubro'] == 'Seguro de granizo'][0]
    assert abs(prima['usd'] + 400 * 50 * 0.03) < 0.01


def test_prima_cuenta_solo_lo_que_supera_al_seguro_del_costo_por_ha():
    pol, vta = {**POL, 'lotes': ''}, lambda *a: date(2027, 5, 15)
    sin = [l for l in riesgo.seguros(_v(), [pol], [], HOY, vta) if l['rubro'] == 'Seguro de granizo']
    assert abs(sin[0]['importe'] + 150 * 400 * 0.03) < 0.01
    v2 = _v()
    v2.idx[('agri.seguro_ha', '', C)] = {'clave': 'agri.seguro_ha', 'ambito': '', 'campania': C, 'valor': 5}
    con = [l for l in riesgo.seguros(v2, [pol], [], HOY, vta) if l['rubro'] == 'Seguro de granizo']
    assert abs(con[0]['importe'] + (150 * 400 * 0.03 - 150 * 5)) < 0.01


def test_sin_suma_ni_costo_del_cultivo_la_prima_queda_para_completar():
    l = riesgo.seguros(_v(), [{**POL, 'sumaHaUsd': None}], [], HOY, lambda *a: date(2027, 5, 15))
    assert l[0]['aCompletar']


def test_dos_granizos_no_pagan_mas_que_la_suma_asegurada():
    pol = {**POL, 'franquiciaPct': 0}
    evs = [_ev('granizo', 60, '1', date(2027, 1, 10)), _ev('granizo', 60, '1', date(2027, 2, 10))]
    ind = [l for l in riesgo.seguros(_v(), [pol], evs, HOY, lambda *a: date(2027, 5, 15)) if l['rubro'] == 'Indemnización de seguro']
    assert abs(sum(l['importe'] for l in ind) - 100 * 400) < 0.01


def test_granizo_despues_de_la_cosecha_no_se_indemniza():
    ind = [l for l in riesgo.seguros(_v(), [POL], [_ev('granizo', 50, '1', date(2027, 6, 1))], HOY, lambda *a: date(2027, 5, 15))
           if l['rubro'] == 'Indemnización de seguro']
    assert not ind


def _seg(pol, evs=()):
    return riesgo.seguros(_v(), [pol], list(evs), HOY, lambda *a: date(2027, 5, 15))


def test_franquicia_no_deducible_paga_todo_el_dano_si_la_supera():
    ind = [l for l in _seg({**POL, 'tipoFranquicia': 'no_deducible'}, [_ev('granizo', 50, '1', date(2027, 2, 1))])
           if l['rubro'] == 'Indemnización de seguro']
    assert abs(ind[0]['importe'] - 400 * 100 * 0.50) < 0.01


def test_granizo_antes_del_inicio_de_cobertura_no_se_indemniza():
    ind = [l for l in _seg({**POL, 'inicioCobertura': date(2027, 2, 15)}, [_ev('granizo', 50, '1', date(2027, 2, 1))])
           if l['rubro'] == 'Indemnización de seguro']
    assert not ind


def test_prima_a_cosecha_con_recargo_y_en_canje():
    cos = [l for l in _seg({**POL, 'formaPago': 'cosecha', 'recargoPct': 10}) if l['rubro'] == 'Seguro de granizo']
    assert abs(cos[0]['importe'] + 400 * 100 * 0.03 * 1.1) < 0.01
    can = [l for l in _seg({**POL, 'formaPago': 'canje', 'canjeTHa': 0.05}) if l['rubro'] == 'Seguro de granizo']
    assert abs(can[0]['importe'] + 0.05 * 100 * 300) < 0.01


def test_gastos_de_venta_bajan_el_ingreso_de_granos():
    v = _v()
    base = _ventas(motor.proyectar(v, HOY, 0, [], {}, 1))
    f = lambda clave, amb, val, txt='': {'clave': clave, 'ambito': amb, 'campania': C, 'valor': val, 'ambitoTexto': txt, 'origen': 'usuario'}
    filas = [f('tc.hoy', '', 1000), f('agri.costo_ha', '', 400), f('agri.gastos_venta', 'cultivo=3', 10),
             f('agri.ha', 'lote=1;cultivo=3', 100, 'Lote 1 · Soja'), f('agri.rinde', 'lote=1;cultivo=3', 30, 'Lote 1 · Soja'),
             f('agri.ha', 'lote=2;cultivo=3', 50, 'Lote 2 · Soja'), f('agri.rinde', 'lote=2;cultivo=3', 30, 'Lote 2 · Soja'),
             f('agri.precio', 'cultivo=3', 300, 'Soja primera'), f('agri.mes_cosecha', 'cultivo=3', 5, 'Soja primera')]
    assert abs(_ventas(motor.proyectar(Valores([filas]), HOY, 0, [], {}, 1)) - base * 0.9) < 1
