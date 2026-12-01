"""Chequea solamente la lectura del archivo de referencia y resume filas sin mostrar su contenido."""

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pyodbc

os.environ['LA_HERENCIA_DSN'] = 'AUDITORIA_052_SANIDAD_INEXISTENTE'
from src.features.ganaderia.sanidad import leer_plan_valorizado

path = Path(sys.argv[1])
with patch.object(pyodbc, 'connect', side_effect=AssertionError('ODBC bloqueado')) as db:
    filas = leer_plan_valorizado(path.read_bytes())
    assert db.call_count == 0
print(f'Filas de plan reconocidas: {len(filas)}')
assert len(filas) == 76, 'La hoja PlanAplicacionSanitario tiene 76 filas de datos.'
assert sum(f['aplicacionesMes'] == 2 for f in filas) == 5
assert sum(f['dosisPorAnimal'] is not None for f in filas) == 75
assert sum(f['cargable'] for f in filas) == 53
assert not any(f['obligatoria'] for f in filas)
