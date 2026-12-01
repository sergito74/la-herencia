"""Contraste de solicitudes y precios con respuestas HTML archivadas, sin red."""

from datetime import date
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from src.features.ganaderia import precios_cierre

fixtures = Path('tests/ganaderia/fixtures')
calls = []


class ArchivedResponse:
    def __init__(self, name):
        self.name = name

    def read(self):
        return (fixtures / self.name).read_bytes()


def offline(request, **kwargs):
    url = urlparse(request.full_url)
    calls.append((url.path, parse_qs(url.query)))
    if url.path.endswith('haciinfo000002'):
        assert parse_qs(request.data.decode()) == {
            'txtFechaIni': ['01/03/2023'], 'txtFechaFin': ['31/03/2023'],
        }
        return ArchivedResponse('canuelas_ruca_202303.html')
    if url.path.endswith('precio-toros.php'):
        assert parse_qs(url.query) == {'desde': ['2022-04-01'], 'hasta': ['2023-03-31']}
        return ArchivedResponse('esyc_toros_202303_vacio.html')
    for category in ('ternera', 'ternero'):
        if url.path.endswith(f'ajax-modulo-{category}.php'):
            assert parse_qs(url.query) == {'desde': ['2023-03-01'], 'hasta': ['2023-03-31']}
            return ArchivedResponse(f'esyc_{category}_202303.html')
    raise AssertionError(f'Solicitud inesperada: {url.path}')


maps = [
    {'idCategoria': 1, 'categoria': 'Vacas', 'fuente': 'Cañuelas', 'subcategoria': 'VACAS Buenas'},
    {'idCategoria': 2, 'categoria': 'Terneras', 'fuente': 'ESyC', 'subcategoria': 'Terneras'},
    {'idCategoria': 3, 'categoria': 'Terneros', 'fuente': 'ESyC', 'subcategoria': 'Terneros'},
    {'idCategoria': 4, 'categoria': 'Toritos', 'fuente': 'ESyC-Toros', 'subcategoria': 'A.ANGUS GRAL.*',
     'fuenteAlternativa': 'Cañuelas', 'subcategoriaAlternativa': 'MEJ EyB'},
]
with patch('urllib.request.urlopen', side_effect=offline):
    result = precios_cierre.leer(date(2023, 3, 31), maps, {1: 480, 2: 190, 3: 200, 4: 367})
values = {r['categoria']: r['precioCabeza'] for r in result['precios']}
assert values == {'Vacas': 139200, 'Terneras': 87831, 'Terneros': 101132, 'Toritos': 163315}, result
assert len(calls) == 4 and result['noLeidos'] == []
assert 8 * (values['Toritos'] - 163300) == 120
print('Cuatro solicitudes interceptadas: Cañuelas, ESyC ternera/ternero y reproductores. Diferencia de toritos: ARS 120.')
