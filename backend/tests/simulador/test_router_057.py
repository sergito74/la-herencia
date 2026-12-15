"""Contrato del API del simulador (057): validaciones y forma de las respuestas, sin base de datos."""

import pytest
from fastapi import HTTPException

from src.features.simulador import router as r

HIST = [
    {'clave': 'gan.prenez', 'ambito': '', 'campania': c, 'historico': 95, 'unidad': '%', 'valor': 95}
    for c in ('2026/2027', '2027/2028', '2028/2029')
]

SIM = {
    'parametros': [
        {'clave': 'gan.refugo', 'ambito': '', 'ambitoTexto': '', 'campania': '2026/2027', 'origen': 'a_completar',
         'tema': 'hacienda', 'etiqueta': 'Refugo', 'valor': 15, 'unidad': '%', 'nota': None},
        {'clave': 'gan.refugo', 'ambito': '', 'ambitoTexto': '', 'campania': '2027/2028', 'origen': 'a_completar',
         'tema': 'hacienda', 'etiqueta': 'Refugo', 'valor': 15, 'unidad': '%', 'nota': None},
        {'clave': 'tc.hoy', 'ambito': '', 'campania': '', 'origen': 'historico'},
    ],
    'lineas': [
        {'periodo': '2027-01', 'rubro': 'Sueldos', 'capa': 'C', 'usd': -100.0},
        {'periodo': '2027-01', 'rubro': 'Sueldos', 'capa': 'S', 'usd': -50.5},
        {'periodo': '2027-02', 'rubro': 'Sueldos', 'capa': 'S', 'usd': -1.0},
        {'periodo': '2027-01', 'rubro': 'Tarjeta', 'capa': 'S', 'usd': -10.0, 'aCompletar': True, 'moneda': 'ARS',
         'importe': -16290.0, 'formula': 'Resumen de tarjeta a pagar', 'fecha': '2027-01-10',
         'origen': {'tipo': 'documento', 'descripcion': 'Visa', 'href': '/compras/1/editar'}},
    ],
}


@pytest.fixture
def sin_db(monkeypatch):
    guardado = {}
    monkeypatch.setattr(r.repository, 'escenario', lambda i: {'id': i})
    monkeypatch.setattr(r.repository, 'simulacion', lambda i: SIM)
    monkeypatch.setattr(r.corrida, 'parametros_de', lambda i, tema=None: HIST)
    monkeypatch.setattr(r.repository, 'guardar_cambios', lambda i, filas: guardado.setdefault('filas', filas))
    return guardado


def test_detalle_filtra_por_periodo_y_rubro(sin_db):
    d = r.detalle(1, '2027-01', 'Sueldos')
    assert len(d['lineas']) == 2 and d['totalUsd'] == -150.5


def test_supuestos_sin_repetir_y_con_compromisos(sin_db):
    items = r.supuestos(1)
    assert [i['tipo'] for i in items] == ['parametro', 'compromiso']
    assert items[1]['href'] == '/compras/1/editar' and items[1]['unidad'] == 'ARS'


def test_copiar_a_las_siguientes(sin_db):
    r.guardar_parametros(1, [r.CambioParametro(clave='gan.prenez', campania='2027/2028', valor=90, copiarASiguientes=True)])
    assert [f['campania'] for f in sin_db['filas']] == ['2027/2028', '2028/2029']


@pytest.mark.parametrize('cambio, mensaje', [
    (dict(clave='no.existe', campania='2026/2027', valor=1), 'Parámetro desconocido'),
    (dict(clave='gan.prenez', campania='1999/2000', valor=1), 'Ese parámetro no existe para esa campaña'),
    (dict(clave='gan.prenez', campania='2026/2027'), 'Falta el valor'),
    (dict(clave='gan.prenez', campania='2026/2027', valor=-1), 'El valor no puede ser negativo'),
])
def test_validaciones_en_castellano(sin_db, cambio, mensaje):
    with pytest.raises(HTTPException) as e:
        r.guardar_parametros(1, [r.CambioParametro(**cambio)])
    assert e.value.status_code == 422 and e.value.detail == mensaje


def test_restaurar_no_pide_valor(sin_db):
    r.guardar_parametros(1, [r.CambioParametro(clave='gan.prenez', campania='2026/2027', restaurar=True)])
    assert sin_db['filas'][0]['restaurar'] is True


def test_tema_desconocido():
    with pytest.raises(HTTPException) as e:
        r.parametros(1, 'otro')
    assert e.value.status_code == 422


def test_solo_administrador_modifica():
    class Req:
        class state:
            usuario = {'rol': 'Lectura'}
    with pytest.raises(HTTPException) as e:
        r.exigir_admin(Req())
    assert e.value.status_code == 403 and 'bóveda' not in e.value.detail
