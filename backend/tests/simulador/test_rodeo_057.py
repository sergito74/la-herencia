"""Rodeo mes a mes (sin base de datos)."""
from datetime import date

from src.features.simulador import motor
from src.features.simulador.parametros import Valores
from src.features.simulador.rodeo import simular

HOY = date(2026, 12, 15)
CATS = [
    {'id': 1, 'nombre': 'Terneras', 'sexo': 'H', 'repro': False, 'peso': 190, 'sig': 3},
    {'id': 2, 'nombre': 'Terneros', 'sexo': 'M', 'repro': False, 'peso': 200, 'sig': None},
    {'id': 3, 'nombre': 'Vaquillonas 2 dientes', 'sexo': 'H', 'repro': True, 'peso': 380, 'sig': 11},
    {'id': 11, 'nombre': 'Vacas', 'sexo': 'H', 'repro': True, 'peso': 450, 'sig': None},
]


def _v(**extra):
    base = {'tc.hoy': 1000, 'gan.prenez': 100, 'gan.destete': 100, 'gan.mortandad': 0, 'gan.refugo': 0,
            'gan.mes_paricion': 8, 'gan.mes_cambio': 10, 'gan.mes_ternero': 4, 'gan.mes_vaca': 6,
            'gan.precio_ternero': 2, 'gan.peso_ternero': 160, 'gan.precio_vaca': 1, 'gan.peso_vaca': 400,
            'gan.meta_vientres': 100, 'gan.costo_cab': 0}
    base.update(extra)
    return Valores([[{'clave': k, 'ambito': '', 'campania': '', 'valor': x} for k, x in base.items()]])


def test_paricion_destete_venta_de_machos_y_cambio_de_categoria_por_edad():
    rodeo = {'stock': {11: 100}, 'categorias': CATS}
    eventos, tabla = simular(_v(**{'gan.meta_vientres': 150}), rodeo, HOY, date(2028, 12, 1))
    agosto = next(t for t in tabla if t['mes'] == '2027-08')
    assert agosto['categorias'] == {'Terneros al pie': 100.0, 'Vacas': 100.0}
    octubre = next(t for t in tabla if t['mes'] == '2027-10')
    assert octubre['categorias'] == agosto['categorias']  # con 2 meses no cambian de categoría
    ventas = [e for e in eventos if e.get('rubro') == 'Venta de terneros']
    assert round(ventas[0]['cabezas']) == 50 and ventas[0]['fecha'] == date(2028, 4, 15)
    assert next(t for t in tabla if t['mes'] == '2028-05')['categorias'].get('Terneras') == 50.0
    assert 'Terneras' not in next(t for t in tabla if t['mes'] == '2028-10')['categorias']  # con 14 meses pasan


def test_paren_vacas_y_vaquillonas_en_servicio_y_las_vacias_se_venden():
    cats = CATS + [{'id': 7, 'nombre': 'Vaquillonas preñadas', 'sexo': 'H', 'repro': True, 'peso': 400, 'sig': 11}]
    rodeo = {'stock': {11: 100, 3: 50, 7: 20}, 'categorias': cats}
    eventos, tabla = simular(_v(**{'gan.prenez': 90, 'gan.prenez_vaquillona': 80}), rodeo, HOY, date(2027, 8, 1))
    nac = next(e for e in eventos if e['tipo'] == 'nacimiento')
    assert round(nac['cabezas'], 1) == 90 + 50 * 0.8 + 20  # las 10 vacías de las vacas se vendieron en el tacto
    vacias = next(e for e in eventos if e.get('rubro') == 'Venta de vaquillonas vacías')
    assert round(vacias['cabezas'], 1) == 10
    assert tabla[-1]['categorias']['Vacas'] == 150  # 90 vacas preñadas + las vaquillonas que parieron


def test_la_ternera_retenida_entra_en_servicio_segun_la_edad():
    cats = CATS + [{'id': 5, 'nombre': 'Terneras 15 meses', 'sexo': 'H', 'repro': False, 'peso': 280, 'sig': 3}]
    rodeo = {'stock': {11: 100, 1: 30}, 'categorias': cats}
    _, t15 = simular(_v(**{'gan.edad_servicio': 15, 'gan.meta_vientres': 200}), rodeo, HOY, date(2027, 10, 1))
    assert t15[-1]['categorias'].get('Vaquillonas 2 dientes') == 30  # servicio a los 15 meses
    _, t27 = simular(_v(**{'gan.edad_servicio': 27, 'gan.meta_vientres': 200}), rodeo, HOY, date(2027, 10, 1))
    assert t27[-1]['categorias'].get('Terneras 15 meses') == 30 and 'Vaquillonas 2 dientes' not in t27[-1]['categorias']


def test_refugo_por_edad_mas_vacias():
    eventos, _ = simular(_v(**{'gan.prenez': 90, 'gan.refugo': 5}), {'stock': {11: 100}, 'categorias': CATS}, HOY, date(2027, 7, 1))
    refugo = next(e for e in eventos if e.get('rubro') == 'Venta de refugo')
    assert round(refugo['cabezas'], 1) == 15


def test_ciclo_completo_engorda_novillos_y_vaquillonas_hasta_el_peso_de_venta():
    rodeo = {'stock': {11: 100}, 'categorias': CATS}
    ev, _ = simular(_v(**{'gan.ciclo': 1, 'gan.kg_dia_recria': 0.65, 'gan.peso_novillo': 430, 'gan.precio_novillo': 2.5,
                          'gan.kg_dia_vaq': 0.6, 'gan.peso_vaq_gorda': 335, 'gan.precio_vaq_gorda': 2.4}),
                    rodeo, HOY, date(2029, 12, 1))
    assert not [e for e in ev if e.get('rubro') in ('Venta de terneros', 'Venta de terneras')]
    nov = next(e for e in ev if e.get('rubro') == 'Venta de novillos')
    assert nov['fecha'] == date(2029, 6, 15) and round(nov['cabezas']) == 50 and nov['kg'] >= 430 and nov['usdKg'] == 2.5
    vaq = next(e for e in ev if e.get('rubro') == 'Venta de vaquillonas gordas')  # con la meta cubierta sobran las 50
    assert vaq['fecha'] == date(2029, 2, 15) and round(vaq['cabezas']) == 50 and vaq['kg'] >= 335


def test_compra_de_vaquillonas_suma_vientres():
    cats = CATS + [{'id': 7, 'nombre': 'Vaquillonas preñadas', 'sexo': 'H', 'repro': True, 'peso': 400, 'sig': 11}]
    ev, tabla = simular(_v(**{'gan.compra_vaquillonas': 20, 'gan.precio_vaquillona': 1200}),
                        {'stock': {11: 100}, 'categorias': cats}, HOY, date(2027, 5, 1))
    compra = next(e for e in ev if e.get('rubro') == 'Compra de vaquillonas preñadas')
    assert compra['cabezas'] == 20 and tabla[-1]['vientres'] == 120


def test_se_retienen_solo_las_terneras_que_faltan_para_la_meta():
    rodeo = {'stock': {11: 80}, 'categorias': CATS}
    eventos, _ = simular(_v(**{'gan.meta_vientres': 90}), rodeo, HOY, date(2028, 6, 1))
    terneras = next(e for e in eventos if e.get('rubro') == 'Venta de terneras')
    assert round(terneras['cabezas']) == 30  # nacen 40, faltan 10 para la meta


def test_motor_usa_el_rodeo_y_guarda_la_tabla():
    r = motor.proyectar(_v(), HOY, 0, [], {}, 2, rodeo={'stock': {11: 100}, 'categorias': CATS})
    assert r['rodeo'] and any(l['rubro'] == 'Venta de terneros' for l in r['lineas'])


def test_toros_de_mas_se_venden_y_los_que_faltan_se_compran():
    cats = CATS + [{'id': 14, 'nombre': 'Toros', 'sexo': 'M', 'repro': True, 'peso': 700, 'sig': None}]
    ev, _ = simular(_v(**{'gan.toros_pct': 3.5, 'gan.precio_toro': 3000, 'gan.toros_reposicion': 0}), {'stock': {11: 100, 14: 8}, 'categorias': cats},
                    HOY, date(2027, 7, 1))
    venta = next(e for e in ev if e.get('clave') == 'gan.toros_pct')
    assert round(venta['cabezas'], 1) == 4.5 and venta['fecha'] == date(2027, 6, 15)
    ev, _ = simular(_v(**{'gan.toros_pct': 3.5, 'gan.precio_toro': 3000, 'gan.toros_reposicion': 0}), {'stock': {11: 100, 14: 1}, 'categorias': cats},
                    HOY, date(2027, 7, 1))
    assert round(next(e for e in ev if e['tipo'] == 'compra')['cabezas'], 1) == 2.5
