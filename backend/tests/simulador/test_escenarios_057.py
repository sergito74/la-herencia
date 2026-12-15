"""Escenarios: herencia, diferencias contra el Base y validaciones del API (sin base de datos)."""
from datetime import date

import pytest
from fastapi import HTTPException

from src.features.simulador import corrida, repository, router

PRE = [
    {'clave': 'tc.hoy', 'ambito': '', 'campania': '', 'valor': 1000, 'origen': 'historico', 'tema': 'precios', 'etiqueta': 'Dólar', 'unidad': '$/US$', 'ambitoTexto': ''},
    {'clave': 'fin.colchon', 'ambito': '', 'campania': '', 'valor': 0, 'origen': 'historico', 'tema': 'precios', 'etiqueta': 'Colchón', 'unidad': 'US$', 'ambitoTexto': ''},
    {'clave': 'gastos.mensual', 'ambito': 'centro=Adm', 'campania': '2026/2027', 'valor': 100_000, 'origen': 'historico',
     'tema': 'gastos', 'etiqueta': 'Gasto mensual', 'unidad': '$', 'ambitoTexto': 'Adm'},
]
ESC = {1: {'id': 1, 'nombre': 'Base', 'padre': None, 'esBase': True, 'campanias': 1},
       2: {'id': 2, 'nombre': 'Gasto alto', 'padre': 1, 'esBase': False, 'campanias': 1},
       3: {'id': 3, 'nombre': 'Hijo', 'padre': 2, 'esBase': False, 'campanias': 1}}
CAMBIOS = {1: [], 2: [{'clave': 'gastos.mensual', 'ambito': 'centro=Adm', 'campania': '2026/2027', 'valor': 300_000}], 3: []}


@pytest.fixture
def falso(monkeypatch):
    monkeypatch.setattr(corrida, '_datos_del_dia', lambda hoy, refrescar=False: {
        'precarga': PRE, 'saldo': {'total': 0}, 'u12': {'patronAgri': {}}, 'rodeo': None})
    monkeypatch.setattr(repository, 'escenario', lambda i: ESC[i])
    monkeypatch.setattr(repository, 'cambios', lambda i: CAMBIOS[i])
    monkeypatch.setattr(corrida.fuentes, 'comprometido', lambda hoy: [])
    monkeypatch.setattr(corrida, 'date', type('D', (), {'today': staticmethod(lambda: date(2026, 12, 15))}))


def test_el_hijo_hereda_del_padre_y_lo_marca(falso):
    f = next(x for x in corrida.parametros_de(3, 'gastos'))
    assert f['valor'] == 300_000 and f['heredado'] is True and f['editado'] is False
    assert next(x for x in corrida.parametros_de(2, 'gastos'))['editado'] is True


def test_diferencia_contra_el_base_con_su_efecto(falso):
    d = corrida.diferencias(2)
    assert len(d) == 1 and d[0]['valorBase'] == 100_000 and d[0]['efectoUsd'] < 0
    assert corrida.diferencias(1) == []


def test_comparar_valida_cantidad():
    for q in ('', '1,2,3,4', 'a'):
        with pytest.raises(HTTPException) as e:
            router.comparar(q)
        assert e.value.status_code == 422


def test_error_de_usuario_se_muestra_y_el_interno_no(monkeypatch):
    def base_no(i):
        raise repository.ErrorUsuario('El escenario Base no se puede dar de baja')
    monkeypatch.setattr(repository, 'baja_escenario', base_no)
    with pytest.raises(HTTPException) as e:
        router.baja_escenario(1)
    assert e.value.detail == 'El escenario Base no se puede dar de baja'
    with pytest.raises(HTTPException) as e:
        router._llamar(lambda: date.fromisoformat('x'))
    assert e.value.detail == 'No se pudo calcular la simulación.'
