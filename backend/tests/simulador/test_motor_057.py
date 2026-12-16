"""057 Simulador: pruebas del motor puro (sin base de datos)."""

from datetime import date

from src.features.simulador import motor, tiempo
from src.features.simulador.parametros import Valores

HOY = date(2026, 12, 15)


def _p(clave, valor, ambito='', campania='', origen='historico', texto=None):
    return {'clave': clave, 'ambito': ambito, 'campania': campania, 'valor': valor, 'origen': origen,
            'ambitoTexto': texto or ambito}


def _base(**extra):
    filas = [_p('tc.hoy', 1000), _p('fin.colchon', 5000), _p('tc.devaluacion', 0), _p('inf.mensual', 0)]
    return filas + [_p(k, v) for k, v in extra.items()]


def test_grilla_13_semanas_y_despues_meses():
    g = tiempo.grilla(HOY, 5)
    assert [p.tipo for p in g[:13]] == ['semana'] * 13 and g[13].tipo == 'mes'
    assert g[-1].hasta == date(2031, 6, 30)
    assert all(g[i].hasta + __import__('datetime').timedelta(days=1) == g[i + 1].desde for i in range(len(g) - 1))


def test_herencia_escenario_campania_padre_historico():
    hist = [_p('agri.rinde', 30, 'cultivo=3', '2026/2027')]
    padre = [_p('agri.rinde', 32, 'cultivo=3', '')]
    hijo = [_p('agri.rinde', 35, 'cultivo=3', '2027/2028')]
    v = Valores([hijo, padre, hist])
    assert v.get('agri.rinde', 'cultivo=3', '2027/2028') == 35
    assert v.get('agri.rinde', 'cultivo=3', '2026/2027') == 30  # campaña puntual del histórico gana sobre "todas" del padre
    assert v.get('agri.rinde', 'cultivo=3', '2028/2029') == 32


def test_terneros_1000_vientres_95_90_dan_855():
    filas = _base() + [_p(k, v, campania='2027/2028') for k, v in {
        'gan.vientres': 1000, 'gan.prenez': 95, 'gan.destete': 90, 'gan.mortandad': 0, 'gan.refugo': 0,
        'gan.precio_ternero': 2, 'gan.peso_ternero': 100, 'gan.mes_ternero': 10}.items()]
    r = motor.proyectar(Valores([filas]), HOY, 0, [], {}, 5)
    venta = [l for l in r['lineas'] if l['rubro'] == 'Venta de terneros']
    assert len(venta) == 1 and abs(venta[0]['usd'] - 855 * 100 * 2) < 0.01
    assert '855 terneros' in venta[0]['formula']


def test_comprometido_descuenta_plan_sin_dejarlo_positivo():
    filas = _base() + [_p('agri.costo_ha', 100, campania='2026/2027'), _p('agri.ha', 10, 'cultivo=1', '2026/2027')]
    comp = [{'fecha': HOY, 'actividad': 'agricultura', 'rubro': 'Agricultura', 'capa': 'C', 'moneda': 'USD', 'importe': -5000,
             'aCompletar': False, 'origen': {'tipo': 'documento'}, 'formula': 'Factura'}]
    r = motor.proyectar(Valores([filas]), HOY, 0, comp, {1: 1.0}, 1)
    plan = [l for l in r['lineas'] if l['actividad'] == 'agricultura' and l['capa'] == 'S']
    assert all(l['usd'] <= 0 for l in plan)
    assert sum(l['usd'] for l in r['lineas'] if l['actividad'] == 'agricultura') == -5000  # no se suma: reemplaza


def test_quiebre_bajo_colchon_con_faltante():
    filas = _base(**{'gastos.mensual': 0})
    comp = [{'fecha': date(2027, 2, 1), 'actividad': 'pagos', 'rubro': 'Pagos', 'capa': 'C', 'moneda': 'ARS', 'importe': -8_000_000,
             'aCompletar': False, 'origen': {'tipo': 'documento'}, 'formula': 'eCheq'}]
    r = motor.proyectar(Valores([filas]), HOY, 10_000_000, comp, {}, 1)
    assert r['saldoInicialUsd'] == 10000
    assert r['quiebre'] and r['quiebre']['faltanteUsd'] == 3000 and r['quiebre']['estado'] == 'colchon'


def test_gasto_en_pesos_sube_con_inflacion_y_se_pasa_a_usd():
    filas = [_p('tc.hoy', 1000), _p('fin.colchon', 0), _p('tc.devaluacion', 0), _p('inf.mensual', 1),
             _p('gastos.mensual', 100_000, 'centro=Adm. General', '', texto='Adm. General')]
    r = motor.proyectar(Valores([filas]), HOY, 0, [], {}, 1)
    g = sorted((l for l in r['lineas'] if l['rubro'] == 'Adm. General'), key=lambda l: l['fecha'])
    assert g[0]['moneda'] == 'ARS' and g[-1]['importe'] < g[0]['importe'] < 0  # más inflación → más gasto
    assert abs(g[0]['usd'] - g[0]['importe'] / 1000) < 0.01


def test_venta_por_lote_con_precio_y_mes_del_cultivo():
    from src.features.simulador.parametros import _orden_lote
    c = '2026/2027'
    filas = [
        {'clave': 'tc.hoy', 'valor': 1000},
        {'clave': 'agri.ha', 'ambito': 'lote=1;cultivo=7', 'campania': c, 'valor': 10, 'ambitoTexto': 'Lote 2A · Soja'},
        {'clave': 'agri.rinde', 'ambito': 'lote=1;cultivo=7', 'campania': c, 'valor': 30, 'ambitoTexto': 'Lote 2A · Soja'},
        {'clave': 'agri.ha', 'ambito': 'lote=2;cultivo=7', 'campania': c, 'valor': 5, 'ambitoTexto': 'Lote 10A · Soja'},
        {'clave': 'agri.rinde', 'ambito': 'lote=2;cultivo=7', 'campania': c, 'valor': 20, 'ambitoTexto': 'Lote 10A · Soja'},
        {'clave': 'agri.precio', 'ambito': 'cultivo=7', 'campania': c, 'valor': 300, 'ambitoTexto': 'Soja'},
        {'clave': 'agri.mes_cosecha', 'ambito': 'cultivo=7', 'campania': c, 'valor': 5, 'ambitoTexto': 'Soja'},
    ]
    r = motor.proyectar(Valores([filas]), HOY, 0, [], {}, 1)
    ventas = [l for l in r['lineas'] if l['rubro'] == 'Venta Soja']
    assert sorted(round(l['usd']) for l in ventas) == [3000, 9000]  # 5 ha × 2 t × 300 y 10 ha × 3 t × 300
    assert all(l['fecha'] == date(2027, 5, 15) for l in ventas) and ventas[0]['formula'].startswith('Lote')
    assert sorted(['10A', '2A', '3B'], key=_orden_lote) == ['2A', '3B', '10A']


def test_los_pesos_en_caja_pierden_contra_el_dolar_salvo_lo_que_rinden():
    filas = [_p('tc.hoy', 1000), _p('fin.colchon', 0), _p('tc.devaluacion', 2), _p('inf.mensual', 0)]
    r = motor.proyectar(Valores([filas]), HOY, 10_000_000, [], {}, 1)
    ult = r['periodos'][-1]
    assert ult['saldoArs'] == 10_000_000 and ult['saldoUsd'] < 10_000 * 0.95  # los pesos quedan, el dólar sube
    con_rinde = motor.proyectar(Valores([filas + [_p('fin.rinde_pesos', 2)]]), HOY, 10_000_000, [], {}, 1)
    assert abs(con_rinde['periodos'][-1]['saldoUsd'] - 10_000) < 10_000 * 0.02  # rinde igual que la suba: se sostiene
