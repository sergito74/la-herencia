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


def test_paren_vacas_y_vaquillonas_preniadas_no_las_de_2_dientes():
    cats = CATS + [{'id': 7, 'nombre': 'Vaquillonas preñadas', 'sexo': 'H', 'repro': True, 'peso': 400, 'sig': 11}]
    rodeo = {'stock': {11: 100, 3: 50, 7: 20}, 'categorias': cats}
    eventos, _ = simular(_v(**{'gan.prenez': 90, 'gan.prenez_vaquillona': 80}), rodeo, HOY, date(2027, 9, 1))
    nac = next(e for e in eventos if e['tipo'] == 'nacimiento')
    assert round(nac['cabezas'], 1) == 100 * 0.9 + 20 * 0.8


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
    ev, _ = simular(_v(**{'gan.toros_pct': 3.5, 'gan.precio_toro': 3000}), {'stock': {11: 100, 14: 8}, 'categorias': cats},
                    HOY, date(2027, 7, 1))
    venta = next(e for e in ev if e.get('clave') == 'gan.toros_pct')
    assert round(venta['cabezas'], 1) == 4.5 and venta['fecha'] == date(2027, 6, 15)
    ev, _ = simular(_v(**{'gan.toros_pct': 3.5, 'gan.precio_toro': 3000}), {'stock': {11: 100, 14: 1}, 'categorias': cats},
                    HOY, date(2027, 7, 1))
    assert round(next(e for e in ev if e['tipo'] == 'compra')['cabezas'], 1) == 2.5
