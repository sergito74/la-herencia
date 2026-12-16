"""T039: oportunidades como líneas que se suman a la proyección."""

from datetime import date

from src.features.simulador import oportunidades as opo
from src.features.simulador.parametros import Valores

HOY = date(2026, 12, 15)
C = '2027/2028'


def _v():
    filas = [
        {'clave': 'agri.ha', 'ambito': 'lote=1;cultivo=3', 'campania': C, 'valor': 100},
        {'clave': 'agri.rinde', 'ambito': 'lote=1;cultivo=3', 'campania': C, 'valor': 30},
        {'clave': 'agri.precio', 'ambito': 'cultivo=3', 'campania': C, 'valor': 300, 'ambitoTexto': 'Soja'},
        {'clave': 'agri.mes_cosecha', 'ambito': 'cultivo=3', 'campania': C, 'valor': 5},
        {'clave': 'agri.ha', 'ambito': 'lote=2;cultivo=1', 'campania': C, 'valor': 50},
        {'clave': 'agri.rinde', 'ambito': 'lote=2;cultivo=1', 'campania': C, 'valor': 80},
        {'clave': 'agri.precio', 'ambito': 'cultivo=1', 'campania': C, 'valor': 180, 'ambitoTexto': 'Maíz'},
        {'clave': 'agri.mes_cosecha', 'ambito': 'cultivo=1', 'campania': C, 'valor': 7},
    ]
    return Valores([filas])


def test_margenes_ordenados_y_mezcla_pasa_las_ha_del_peor_al_mejor():
    tabla = opo.margenes(_v(), C, {'3': 400, '1': 1000})
    # soja: 3 t × 300 − 400 = 500; maíz: 8 t × 180 − 1000 = 440
    assert [t['nombre'] for t in tabla] == ['Soja', 'Maíz']
    assert tabla[0]['margenHa'] == 500 and tabla[1]['margenHa'] == 440
    lineas = opo.mezcla(tabla, C, {1: 1.0}, HOY)
    total = sum(l['importe'] for l in lineas)
    assert round(total, 2) == 50 * (500 - 440)  # 50 ha × la diferencia de margen
    assert lineas[0]['fecha'] == date(2028, 7, 15)  # el maíz de 2027/28 se cobra en julio de 2028


def test_cultivo_sin_costo_no_entra_en_la_mezcla():
    assert [t['cultivo'] for t in opo.margenes(_v(), C, {'3': 400})] == ['3']
    assert opo.mezcla(opo.margenes(_v(), C, {'3': 400}), C, {}, HOY) == []


def test_silo_resta_la_venta_suma_la_tardia_y_paga_el_silo():
    ventas = [{'fecha': date(2028, 5, 15), 'usd': 30_000}]  # 100 t a 300
    # el futuro paga 330 en agosto contra 300 en mayo: +10 % sobre el precio del escenario, 1 % de merma
    ls = opo.silo(ventas, 'Soja', 300, 3, 6, 300, 330, 'agosto 2028', 1)
    assert [round(l['importe'], 2) for l in ls] == [-30_000, -600, round(99 * 330, 2)]
    assert ls[2]['fecha'] == date(2028, 8, 15)


def test_recria_cambia_terneros_por_novillitos_con_su_costo():
    ev = [{'fecha': date(2027, 4, 15), 'cabezas': 10, 'kg': 190, 'usdKg': 3.0}]
    ls = opo.recria(ev, 6, 0.6, 90, 120, date(2031, 6, 30))  # 183 días × 0,6 kg = 109,8 kg más
    assert ls[0]['importe'] == -5700 and ls[1]['importe'] == round(10 * 299.8 * 2.7, 2) and ls[1]['fecha'] == date(2027, 10, 15)
    con_muertes = opo.recria(ev, 6, 0.6, 90, 120, date(2031, 6, 30), mortandad_pct=4)
    assert con_muertes[1]['importe'] == round(10 * 0.98 * 299.8 * 2.7, 2)
    assert len(ls) == 8 and round(sum(l['importe'] for l in ls[2:]), 2) == -600  # 10 cab × 120/12 × 6 meses


def test_recria_que_termina_fuera_del_horizonte_no_se_cuenta():
    ev = [{'fecha': date(2031, 4, 15), 'cabezas': 10, 'kg': 190, 'usdKg': 3.0}]
    assert opo.recria(ev, 6, 300, 90, 120, date(2031, 6, 30)) == []
    assert opo.pastaje(ev, 6, 12, date(2031, 6, 30)) == []


def test_pastaje_cobra_las_mismas_cabezas_y_meses():
    ev = [{'fecha': date(2027, 4, 15), 'cabezas': 10, 'kg': 190, 'usdKg': 3.0}]
    ls = opo.pastaje(ev, 6, 12.5, date(2031, 6, 30))
    assert len(ls) == 6 and sum(l['importe'] for l in ls) == 750


def test_granizo_solo_en_los_lotes_del_cultivo():
    ev = opo.granizo(_v(), C, '1', 50, HOY)
    assert [e['ambito'] for e in ev] == ['lote=2;cultivo=1'] and ev[0]['fecha'] == date(2028, 1, 15)
