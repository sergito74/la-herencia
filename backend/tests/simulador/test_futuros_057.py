"""Precio de granos desde futuros (sin bajar nada ni tocar la base)."""
from datetime import date

from src.features.simulador import futuros
from src.features.simulador.tiempo import fecha_venta_grano

DATOS = {'fecha': '2026-12-14', 'futuros': {'SOJ': {'MAY27': 335.1, 'NOV27': 356.0}, 'MAI': {'JUL27': 185.4}}}
REL = {'SOJ': (0.95, 17), 'MAI': (0.97, 17)}


def test_la_cosecha_se_vende_el_anio_siguiente():
    assert fecha_venta_grano('Maiz', '2026/2027', 7) == date(2027, 7, 15)
    assert fecha_venta_grano('Soja primera', '2026/2027', 5) == date(2027, 5, 15)
    assert fecha_venta_grano('Trigo', '2026/2027', 12) == date(2026, 12, 15)
    assert fecha_venta_grano('Trigo', '2026/2027', 4) == date(2027, 4, 15)


def test_precio_es_futuro_por_relacion_propia():
    p = futuros.precio(DATOS, REL, 'Maiz', '2026/2027', 7)
    assert p['valor'] == round(185.4 * 0.97, 2) and 'julio 2027' in p['nota'] and '0,970' in p['nota']


def test_sin_posicion_usa_la_ultima_y_lo_dice():
    p = futuros.precio(DATOS, REL, 'Soja primera', '2029/2030', 5)
    assert p['valor'] == round(356.0 * 0.95, 2) and 'última posición' in p['nota']


def test_grano_sin_futuro_queda_con_el_historico():
    assert futuros.precio(DATOS, REL, 'Girasol', '2026/2027', 4) is None
    assert futuros.codigo('Maíz picado') == 'MAI' and futuros.codigo('Avena') is None
