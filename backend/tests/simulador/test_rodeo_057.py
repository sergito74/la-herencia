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
            'gan.mes_paricion': 8, 'gan.mes_cambio': 10, 'gan.mes_ternero': 10, 'gan.mes_vaca': 6,
            'gan.precio_ternero': 2, 'gan.peso_ternero': 160, 'gan.precio_vaca': 1, 'gan.peso_vaca': 400,
            'gan.meta_vientres': 100, 'gan.costo_cab': 0}
    base.update(extra)
    return Valores([[{'clave': k, 'ambito': '', 'campania': '', 'valor': x} for k, x in base.items()]])


def test_paricion_venta_de_machos_y_cambio_de_categoria():
    rodeo = {'stock': {11: 100}, 'categorias': CATS}
    eventos, tabla = simular(_v(), rodeo, HOY, date(2027, 12, 1))
    agosto = next(t for t in tabla if t['mes'] == '2027-08')
    assert agosto['categorias'] == {'Terneras': 50.0, 'Terneros': 50.0, 'Vacas': 100.0}
    ventas = {e['rubro']: round(e['cabezas']) for e in eventos if e['tipo'] == 'venta'}
    assert ventas['Venta de terneros'] == 50
    octubre = next(t for t in tabla if t['mes'] == '2027-10')
    assert 'Terneras' not in octubre['categorias']  # las retenidas pasaron a su categoría siguiente


def test_se_retienen_solo_las_terneras_que_faltan_para_la_meta():
    rodeo = {'stock': {11: 80}, 'categorias': CATS}
    eventos, _ = simular(_v(**{'gan.meta_vientres': 90}), rodeo, HOY, date(2027, 12, 1))
    terneras = next(e for e in eventos if e.get('rubro') == 'Venta de terneras')
    assert round(terneras['cabezas']) == 30  # nacen 40, faltan 10 para la meta


def test_motor_usa_el_rodeo_y_guarda_la_tabla():
    r = motor.proyectar(_v(), HOY, 0, [], {}, 2, rodeo={'stock': {11: 100}, 'categorias': CATS})
    assert r['rodeo'] and any(l['rubro'] == 'Venta de terneros' for l in r['lineas'])
