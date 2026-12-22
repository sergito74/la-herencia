"""Regla 22/12/2026: un cultivo sin sembrar no se queda con más de lo que hay en el depósito."""

from src.features.remitos import recuento_pendientes as rp


def _fila(id_distrib, cultivo, cantidad, sembrado, orden=168, insumo=1931):
    return {"idDistrib": id_distrib, "idOrdenInsumo": insumo, "idOrdenTrabajo": orden, "idCultivo": id_distrib,
            "cultivo": cultivo, "cantidad": cantidad, "sembrado": sembrado}


def test_sobrante_del_cultivo_pendiente_pasa_a_los_sembrados(monkeypatch):
    monkeypatch.setattr(rp, "_filas", lambda _p: [
        _fila(1, "Soja", 3000, 1), _fila(2, "Maiz", 1000, 1), _fila(3, "Sorgo", 1000, 0)])
    r = rp.calcular(11287, 200)
    nuevas = {f["idDistrib"]: f["nueva"] for f in r["filas"]}
    assert nuevas == {3: 200.0, 1: 3600.0, 2: 1200.0}
    assert r["movido"] == 800 and r["aviso"] is None
    assert sum(nuevas.values()) == 5000  # el total de la orden no cambia


def test_si_alcanza_no_mueve_nada(monkeypatch):
    monkeypatch.setattr(rp, "_filas", lambda _p: [_fila(1, "Soja", 3000, 1), _fila(3, "Sorgo", 1000, 0)])
    assert rp.calcular(11287, 1000) is None


def test_varias_ordenes_pendientes_solo_avisa(monkeypatch):
    monkeypatch.setattr(rp, "_filas", lambda _p: [
        _fila(1, "Soja", 3000, 1), _fila(3, "Sorgo", 1000, 0), _fila(4, "Sorgo", 500, 0, orden=170, insumo=1940)])
    r = rp.calcular(11287, 100)
    assert r["filas"] == [] and "168, 170" in r["aviso"]


def test_sin_cultivos_sembrados_con_ese_insumo_solo_avisa(monkeypatch):
    monkeypatch.setattr(rp, "_filas", lambda _p: [_fila(3, "Sorgo", 1000, 0), _fila(5, "Girasol", 1000, 0)])
    r = rp.calcular(11287, 100)
    assert r["filas"] == [] and "no tiene cultivos sembrados" in r["aviso"]
