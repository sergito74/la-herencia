"""056 US1: el evento conciliar-renglon y su gancho en Tesorería (sin base: se reemplazan las lecturas)."""
from contextlib import nullcontext
from datetime import date
from decimal import Decimal as D

import pytest

from src.features.integracion_pagos import eventos, propagacion, reglas


@pytest.fixture
def sin_base(monkeypatch):
    import src.db.connection as conn
    monkeypatch.setattr(conn, "integracion_pagos_transaction", lambda: nullcontext())
    registrados = []
    monkeypatch.setattr(propagacion, "registrar",
                        lambda o, d, u, simular=False: registrados.append((o, d)) or {"estado": d.accion, "motivo": d.motivo})
    return registrados


def test_medio_no_bancario_no_propaga(sin_base):
    assert eventos.propagar_conciliacion("efectivo", 1, "u") is None
    assert sin_base == []


def test_rechazo_de_negocio_queda_pendiente(sin_base, monkeypatch):
    from src.features.vinculos.validacion import ExcesoVinculo

    def falla(*a, **k):
        raise ExcesoVinculo("El vínculo deja la factura imputada de más")
    monkeypatch.setattr(eventos, "al_conciliar_renglon", falla)
    r = eventos.propagar_conciliacion("galicia", 10, "u")
    assert r["estado"] == "pendiente" and "de más" in r["motivo"]


def test_renglon_ya_imputado_enlaza_la_orden_sin_imputar(sin_base, monkeypatch):
    ctx = reglas.Contexto(D("200000"), date(2026, 11, 13), ya_imputado=True,
                          medios=[reglas.Medio(5, 4, D("200000"), fecha_orden=date(2026, 11, 12))])
    monkeypatch.setattr(eventos, "contexto_renglon", lambda m, i, n=None: (ctx, 459))
    eventos.al_conciliar_renglon("galicia", 3548, "u")
    origen, decision = sin_base[0]
    assert (origen.evento, origen.id_contacto) == ("conciliar-renglon", 459)
    assert (decision.accion, decision.imputaciones, decision.id_orden) == ("aplicar", [], 4)


def test_renglon_repartido_entre_proveedores_no_genera_revision(sin_base, monkeypatch):
    monkeypatch.setattr(eventos, "contexto_renglon",
                        lambda m, i, n=None: (reglas.Contexto(D(0), date(2026, 11, 13), categoria="varios"), None))
    eventos.al_conciliar_renglon("galicia", 1, "u")
    assert sin_base[0][1].accion == "nada" and "varios proveedores" in sin_base[0][1].motivo


def test_quitar_vinculo_deshace_antes_de_borrar(monkeypatch):
    from src.features.conciliacion_tesoreria import repository as tes
    orden = []
    monkeypatch.setattr(tes, "_movimiento_original", lambda m, i: {})
    monkeypatch.setattr(tes, "fetch_one", lambda *a: {"IdConciliacion": 7})
    monkeypatch.setattr(tes, "execute_write", lambda *a: orden.append("borrar"))
    monkeypatch.setattr(eventos, "al_desconciliar_renglon", lambda *a: orden.append("deshacer") or [])
    tes.quitar_vinculo.__wrapped__("galicia", 3548, 7)
    assert orden == ["deshacer", "borrar"]


def test_contacto_cero_es_sin_proveedor(sin_base, monkeypatch):
    from src.features.aplicaciones_pago import sugerencia
    monkeypatch.setattr(sugerencia, "_contacto_fecha_importe", lambda m, i: (0, date(2026, 11, 2), -706.8))
    monkeypatch.setattr(eventos, "fetch_all", lambda sql, p=(): [])
    monkeypatch.setattr(eventos, "numero_echeq", lambda m, i: None)
    assert eventos.contexto_renglon("galicia", 1)[1] is None
