"""056 US3: eCheqs de órdenes de pago, sin base."""
from datetime import date
from decimal import Decimal as D

from src.features.integracion_pagos import eventos, reglas


def _comprobante(monkeypatch, conciliado=False, medio=None):
    llamadas = {"conciliar": [], "writes": []}

    def one(sql, p=()):
        if "PagosEmitidosComprobantes" in sql:
            return {"tipo": "echeq", "numero": "128", "importe": 2292468.4, "fechaPago": "2026-11-30", "contacto": 637,
                    "medio": "galicia", "mov": 3629}
        if "ConciliacionesTesoreria" in sql:
            return {"x": 1} if conciliado else None
        return None

    monkeypatch.setattr(eventos, "fetch_one", one)
    monkeypatch.setattr(eventos, "medio_del_echeq", lambda *a: medio)
    monkeypatch.setattr(eventos, "_contacto_fecha_importe_mov", lambda m, i: (None, None, -2292468.4))
    from src.features.conciliacion_tesoreria import repository as tes
    import src.db.connection as conn
    monkeypatch.setattr(tes, "aplicar_conciliacion", lambda *a: llamadas["conciliar"].append(a))
    monkeypatch.setattr(conn, "execute_write", lambda sql, p=(): llamadas["writes"].append(p))
    return llamadas


def test_echeq_de_una_orden_se_concilia_solo_y_guarda_el_numero(monkeypatch):
    ll = _comprobante(monkeypatch, medio={"idMedio": 10, "numero": None})
    assert eventos.echeq_acreditado(1) == {"idMovimiento": 3629, "idMedio": 10}
    assert ll["writes"] == [("128", 10)]
    assert ll["conciliar"] == [("galicia", 3629, 637, 2292468.4, "sistema")]


def test_echeq_sin_orden_no_hace_nada(monkeypatch):
    ll = _comprobante(monkeypatch, medio=None)
    assert eventos.echeq_acreditado(1) is None and not ll["conciliar"]


def test_echeq_ya_conciliado_a_mano_no_se_toca(monkeypatch):
    ll = _comprobante(monkeypatch, conciliado=True, medio={"idMedio": 10, "numero": "128"})
    assert eventos.echeq_acreditado(1) is None and not ll["conciliar"]


def test_el_numero_desempata_dos_echeqs_del_mismo_importe():
    m1 = reglas.Medio(1, 6, D("100"), "128", False)
    m2 = reglas.Medio(2, 6, D("100"), "129", False)
    ctx = reglas.Contexto(D("100"), date(2026, 12, 1), numero_valor="129", medios=[m1, m2])
    assert reglas.elegir_medio(ctx) is m2


def test_demorados_no_aparecen_sin_extracto(monkeypatch):
    from src.features.ordenes_pago import comprobantes_emitidos as c
    monkeypatch.setattr(c, "fetch_all", lambda sql, p=(): [{"f": None}])
    assert c.demorados() == []


def test_transferencia_de_una_orden_tambien_se_concilia_sola(monkeypatch):
    ll = _comprobante(monkeypatch, medio={"idMedio": 20, "numero": None})
    real = eventos.fetch_one
    monkeypatch.setattr(eventos, "fetch_one", lambda sql, p=(): {**real(sql, p), "tipo": "transferencia", "numero": None}
                        if "PagosEmitidosComprobantes" in sql else real(sql, p))
    assert eventos.echeq_acreditado(1)["idMedio"] == 20
    assert ll["writes"] == [] and len(ll["conciliar"]) == 1  # sin número que guardar
