"""Sendas de inflación y dólar a partir del REM (sin bajar nada)."""
from datetime import date

from src.features.simulador import rem

DATOS = {'publicacion': 'noviembre 2026',
         'ipc': ({date(2026, 12, 31): 2.0, date(2027, 1, 31): 1.8}, {2027: 24.0, 2028: 17.0}),
         'tc': ({date(2026, 12, 31): 1600.0, date(2027, 1, 31): 1632.0}, {2026: 1600.0, 2027: 2000.0})}


def test_inflacion_mensual_luego_anual_luego_ultima(monkeypatch):
    monkeypatch.setattr(rem, 'leer', lambda: DATOS)
    s = rem.senda_inflacion(date(2026, 12, 15), 40)
    assert round(s[date(2026, 12, 1)], 4) == 0.02 and round(s[date(2027, 1, 1)], 4) == 0.018
    assert abs((1 + s[date(2027, 6, 1)]) ** 12 - 1.24) < 1e-9
    assert abs((1 + s[date(2029, 6, 1)]) ** 12 - 1.17) < 1e-9


def test_dolar_usa_el_ritmo_y_despues_sigue_a_la_inflacion(monkeypatch):
    monkeypatch.setattr(rem, 'leer', lambda: DATOS)
    s = rem.senda_devaluacion(date(2026, 12, 15), 40)
    assert round(s[date(2026, 12, 1)], 4) == 0.02
    assert s[date(2029, 3, 1)] == rem.senda_inflacion(date(2026, 12, 15), 40)[date(2029, 3, 1)]


def test_promedio_de_campania_es_geometrico():
    s = {date(2027, 7, 1): 0.01, date(2027, 8, 1): 0.03}
    assert abs((1 + rem.promedio_campania(s, '2027/2028')) ** 2 - 1.01 * 1.03) < 1e-12
    assert rem.promedio_campania(s, '2030/2031') is None


def test_sin_rem_no_hay_senda(monkeypatch):
    monkeypatch.setattr(rem, 'leer', lambda: None)
    assert rem.senda_inflacion(date(2026, 12, 15)) == {} and rem.senda_devaluacion(date(2026, 12, 15)) == {}
