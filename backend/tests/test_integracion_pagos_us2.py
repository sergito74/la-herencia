"""056 US2: pagos de resúmenes de tarjeta, sin base."""
from src.features.tarjetas_resumenes import repository as tr


def test_borrar_pago_del_resumen_libera_el_movimiento_del_banco(monkeypatch):
    escrito = []
    monkeypatch.setattr(tr, "fetch_one", lambda sql, p=(): {"origen": "Galicia", "mov": 3600, "contacto": 88})
    monkeypatch.setattr(tr, "execute_write_transaction", lambda st: escrito.extend(st))
    tr.eliminar_pago(5)
    assert escrito[0][0].startswith("DELETE FROM dbo.Tarjetas_Resumenes_Pagos")
    sql, params = escrito[1]
    assert "Movimientos Galicia" in sql and "SET IdContacto = NULL" in sql and "ConciliacionesTesoreria" in sql
    assert params[:2] == (3600, 88)  # solo si sigue con el contacto de la tarjeta


def test_pago_sin_movimiento_solo_se_borra(monkeypatch):
    escrito = []
    monkeypatch.setattr(tr, "fetch_one", lambda sql, p=(): {"origen": "Crédito banco", "mov": None, "contacto": 88})
    monkeypatch.setattr(tr, "execute_write_transaction", lambda st: escrito.extend(st))
    tr.eliminar_pago(5)
    assert len(escrito) == 1
