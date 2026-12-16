"""T036: plan contra real por mes y bloque."""

from datetime import date

from src.features.simulador import plan_real


def test_compara_desde_el_corte_por_bloque():
    plan = {'fechaCorte': '2027-01-10', 'lineas': [
        {'fecha': '2027-01-20', 'actividad': 'agricultura', 'rubro': 'Costos agrícolas', 'usd': -100, 'tc': 1000},
        {'fecha': '2027-02-15', 'actividad': 'agricultura', 'rubro': 'Venta Soja', 'usd': 500, 'tc': 1000},
        {'fecha': '2027-03-15', 'actividad': 'agricultura', 'rubro': 'Venta Soja', 'usd': 500, 'tc': 1000}]}
    real = [
        {'periodo': '2027-01', 'actividad': 'agricultura', 'rubro': 'Semillas', 'ars': -150_000,
         'movimientos': [{'fecha': '2027-01-05', 'ars': -50_000}, {'fecha': '2027-01-12', 'ars': -100_000}]},
        {'periodo': '2027-02', 'actividad': 'ingresos', 'rubro': 'Venta de granos', 'ars': 450_000, 'movimientos': []}]
    r = plan_real.comparar(plan, real, date(2027, 3, 1))
    assert [m['mes'] for m in r['meses']] == ['2027-01', '2027-02']
    ene = r['meses'][0]['filas'][0]
    assert ene['bloque'] == 'agricultura' and ene['plan'] == -100_000 and ene['real'] == -100_000 and ene['diferencia'] == 0
    feb = r['meses'][1]['filas'][0]
    assert feb['bloque'] == 'ingresos' and feb['diferencia'] == -50_000


def test_sin_meses_reales_no_hay_comparacion():
    assert plan_real.comparar({'fechaCorte': '2027-01-10', 'lineas': []}, [], date(2027, 1, 11))['meses'] == []
