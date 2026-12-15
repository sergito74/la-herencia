"""Tarjetas en el simulador: resúmenes a pagar y facturas que se pagan con tarjeta (sin base de datos)."""
from datetime import date

from src.features.simulador import fuentes as F

HOY = date(2026, 12, 15)
T = {
    'resumenes': [
        {'id': 1, 'tarjeta': 4, 'nombre': 'Visa Galicia', 'cierre': date(2026, 10, 29), 'vto': date(2026, 11, 11), 'lineas': 9, 'total': 800.0, 'pagado': 800.0},
        {'id': 2, 'tarjeta': 4, 'nombre': 'Visa Galicia', 'cierre': date(2026, 12, 10), 'vto': date(2026, 12, 23), 'lineas': 5, 'total': 1000.0, 'pagado': 300.0},
        {'id': 3, 'tarjeta': 2, 'nombre': 'Corporativa', 'cierre': date(2026, 10, 9), 'vto': date(2026, 10, 22), 'lineas': 2, 'total': 100.0, 'pagado': 100.0},
        {'id': 4, 'tarjeta': 2, 'nombre': 'Corporativa', 'cierre': date(2026, 12, 9), 'vto': date(2026, 12, 22), 'lineas': 0, 'total': 0.0, 'pagado': 0.0},
    ],
    'preferida': {10: 4},
    'compras': [{'contacto': 11, 'importe': 50.0, 'f': date(2026, 12, 2), 'vto': date(2026, 12, 23)}],
}


def test_resumen_impago_y_resumen_sin_lineas():
    ls = F._resumenes_a_pagar(HOY, T)
    assert [(l['capa'], l['importe'], l['aCompletar']) for l in ls] == [('C', -700.0, False), ('S', -100.0, True)]
    assert ls[0]['origen']['href'] == '/finanzas/tarjetas/resumenes/2/editar'


def test_factura_va_al_proximo_resumen_de_su_tarjeta():
    f = {'idContacto': 10, 'fecha': '2026-12-20', 'proveedor': 'X', 'numero': '1', 'idCompra': 5}
    l = F._factura_con_tarjeta(f, 60.0, False, 'estructura', 'Adm. General', HOY, T)
    assert l['fecha'] == date(2027, 1, 23) and l['capa'] == 'C' and 'Visa Galicia' in l['formula']


def test_factura_ya_en_un_resumen_no_se_cuenta_dos_veces():
    f = {'idContacto': 11, 'fecha': '2026-12-05', 'proveedor': 'Y', 'numero': '2', 'idCompra': 6}
    assert F._factura_con_tarjeta(f, 50.0, False, 'estructura', 'Adm. General', HOY, T) is None


def test_sin_tarjeta_conocida_queda_a_completar():
    f = {'idContacto': 99, 'fecha': '2026-12-05', 'proveedor': 'Z', 'numero': '3', 'idCompra': 7}
    assert F._factura_con_tarjeta(f, 10.0, False, 'estructura', 'Adm. General', HOY, T)['aCompletar'] is True


def test_sumar_meses_respeta_fin_de_mes():
    assert F._mas_meses(date(2026, 1, 31), 1) == date(2026, 2, 28)
