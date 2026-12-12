"""056 T029: lista de revisión de propagaciones (US4), sin base."""
import pytest

from src.features.integracion_pagos import repository as r
from src.features.integracion_pagos import router


def _props(*estados):
    return [{"id": i, "evento": "conciliar-renglon", "medio": None, "mov": None, "orden": None, "estado": e,
             "motivo": None, "revisado": rev, "fecha": "2026-12-11"} for i, (e, rev) in enumerate(estados, 1)]


def test_orden_pendientes_propuestas_y_aplicadas_sin_revisar(monkeypatch):
    props = _props(("Aplicada", True), ("Aplicada", False), ("Propuesta", False), ("Pendiente", False))
    monkeypatch.setattr(r, "fetch_all", lambda sql, p=(): [{"estado": "Aplicada", "n": 2}] if "GROUP BY" in sql
                        else ([] if "Efectos" in sql else list(props)))
    out = r.listar_revision()
    assert [i["estado"] for i in out["items"]] == ["Pendiente", "Propuesta", "Aplicada", "Aplicada"]
    assert out["items"][2]["revisado"] is False and out["porEstado"] == {"Aplicada": 2}


def test_lista_general_o_por_documento(monkeypatch):
    monkeypatch.setattr(r, "listar_revision", lambda **k: {"items": [], "total": 0, "porEstado": {}})
    monkeypatch.setattr(r, "listar", lambda t, d: [{"x": 1}])
    assert "porEstado" in router.propagaciones()
    assert router.propagaciones(tipo="orden", documento=1)["total"] == 1


@pytest.mark.parametrize("fn,estado", [(r.confirmar, "Aplicada"), (r.reintentar, "Aplicada")])
def test_confirmar_y_reintentar_solo_en_su_estado(monkeypatch, fn, estado):
    monkeypatch.setattr(r, "_propagacion", lambda i: {"estado": estado})
    with pytest.raises(ValueError):
        fn(1, "u")


def test_reintentar_reevalua_el_movimiento(monkeypatch):
    monkeypatch.setattr(r, "_propagacion", lambda i: {"estado": "Pendiente", "medio": "galicia", "mov": 5})
    monkeypatch.setattr(r.eventos, "propagar_conciliacion", lambda m, i, u: {"estado": "Aplicada", "motivo": None})
    assert r.reintentar(1, "u")["estado"] == "Aplicada"


def test_ya_imputado_sin_orden_no_genera_nada_que_revisar():
    from datetime import date
    from decimal import Decimal

    from src.features.integracion_pagos import propagacion, reglas
    d = reglas.decidir(reglas.Contexto(Decimal(1), date(2026, 11, 1), ya_imputado=True))
    assert propagacion.registrar(propagacion.Origen("conciliar-renglon", "galicia", 1), d, "u")["idPropagacion"] is None


def test_para_decidir_trae_el_movimiento_del_extracto(monkeypatch):
    props = [{**_props(("Pendiente", False))[0], "mov": 77}]
    monkeypatch.setattr(r, "fetch_all", lambda sql, p=(): [] if "Efectos" in sql else list(props))
    assert router.para_decidir("galicia")["items"][0]["idMovimiento"] == 77
