from src.features.simulador import hacienda_mercado as hm

PAGINA = """<table><tr><td>Categoría</td><td>Promedio</td></tr>
<tr><td>Terneros  160-180 KG</td><td>$ 6198</td></tr><tr><td>Terneros  180-200 KG</td><td>$ 5963</td></tr>
<tr><td>Terneros  -100 KG</td><td>$ 8870</td></tr><tr><td>Terneras  150-170 KG</td><td>$ 5826</td></tr>
<tr><td>Vaquillonas C/ gtia de preñez</td><td>$ 2433456</td></tr></table>
<p>Semana: 30/11/2026 al 07/12/2026</p><script>var x='$ 1';</script>"""


def test_interpreta_la_pagina_de_precios():
    d = hm.interpretar(PAGINA)
    assert d['semana'] == '30/11/2026 al 07/12/2026'
    assert d['precios']['Terneros 160-180 KG'] == 6198
    assert hm.por_kg(d, 'Terneros', 185) == (5963, 'Terneros 180-200 KG')
    assert hm.por_kg(d, 'Terneros', 90)[0] == 8870
    assert hm.por_kg(d, 'Terneras', 200)[0] == 5826  # fuera de rango: el más cercano
    assert hm.por_cabeza(d, 'Vaquillonas C/ gtia de pre')[0] == 2433456
    assert hm.interpretar('<p>nada</p>') is None
