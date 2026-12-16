"""16/12/2026: una baja que indica su capa sale de esa capa; las demás salidas siguen FIFO con lo que queda."""
from datetime import date

from src.features.remitos.stock_fifo import Capa, Salida, asignar_fifo


def _capa(i, f, cant, cu):
    return Capa(id=i, fecha=f, cantidad=cant, costo_unitario=cu, orden=0)


def test_baja_con_capa_indicada_no_sigue_fifo():
    capas = [_capa("R1", date(2024, 12, 10), 1400, 1000.0), _capa("R2", date(2025, 10, 15), 3500, 470.0)]
    salidas = [Salida(id="OT", fecha=date(2025, 12, 4), cantidad=3500),
               Salida(id="B", fecha=date(2026, 11, 17), cantidad=1400, tipo="baja", capa="R1")]
    r = asignar_fifo(capas, salidas)
    assert r["consumos"]["B"]["items"] == [{"capa": "R1", "cantidad": 1400, "costo_unitario": 1000.0}]
    assert r["consumos"]["OT"]["costo"] == 3500 * 470.0
    assert abs(r["existencia"]) < 1e-9
