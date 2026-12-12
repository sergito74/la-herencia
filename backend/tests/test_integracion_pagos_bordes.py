"""056 T040: casos borde."""
from datetime import date
from decimal import Decimal as D

from src.features.integracion_pagos import eventos, reglas
from src.features.integracion_pagos.reglas import Contexto, Factura, Medio, decidir


def _ctx(importe, **k):
    return Contexto(D(importe), date(2026, 12, 1), **k)


def test_pago_agrupado_unico_acredita_todas_las_ordenes():
    m1, m2, m3 = Medio(1, 10, D("300"), None, False), Medio(2, 11, D("700"), None, False), Medio(3, 12, D("450"), None, False)
    d = decidir(_ctx("1000", medios=[m1, m2, m3], reparto_orden={10: [(5, D("300"))], 11: [(6, D("700"))]},
                     facturas=[Factura(5, D("300"), date(2026, 11, 1)), Factura(6, D("700"), date(2026, 11, 1))]))
    assert (d.accion, d.id_medio, d.otros_medios) == ("aplicar", 1, [(11, 2)])
    assert d.imputaciones == [(5, D("300")), (6, D("700"))]


def test_pago_agrupado_con_dos_combinaciones_no_se_adivina():
    ms = [Medio(1, 10, D("300"), None, False), Medio(2, 11, D("700"), None, False),
          Medio(3, 12, D("500"), None, False), Medio(4, 13, D("500"), None, False)]
    d = decidir(_ctx("1000", medios=ms, facturas=[Factura(5, D("5000"), date(2026, 11, 1))]))
    assert d.otros_medios == [] and d.id_medio is None  # sin orden: imputa por vencimiento, no vincula órdenes


def test_socio_no_se_imputa():
    assert decidir(_ctx("100", categoria="socio")).accion == "nada"


def test_consignatario_no_se_imputa():
    assert decidir(_ctx("100", categoria="consignatario")).accion == "nada"


def test_sancor_manda_su_portal():
    d = decidir(_ctx("347.07", resumen_propio=True, facturas=[Factura(1, D("9"), date(2026, 9, 1))] * 3))
    assert d.accion == "proponer"


def test_factura_de_canje_no_recibe_pagos_en_plata(monkeypatch):
    import src.features.aplicaciones_pago.documentos as docs
    monkeypatch.setattr(docs, "documentos_pendientes", lambda c, t: [
        {"tipoDocumento": "CompraDeuda", "idDocumento": 1, "saldoPendiente": 100, "fecha": "2026-10-01"},
        {"tipoDocumento": "CompraDeuda", "idDocumento": 2, "saldoPendiente": 200, "fecha": "2026-10-01"}])
    monkeypatch.setattr(eventos, "fetch_all", lambda sql, p=(): [] if "Vencimiento" in sql else [
        {"id": 1, "m": "Pesos", "canje": None}, {"id": 2, "m": "Pesos", "canje": "Soja"}])
    assert [f.id_compra for f in eventos.facturas_pendientes(7)] == [1]


def test_corte_de_cuenta_cerrada_llega_como_texto(monkeypatch):
    from src.features.integracion_pagos import propagacion
    monkeypatch.setattr(propagacion, "fetch_one", lambda sql, p=(): {"corte": "2026-09-30"})
    assert propagacion._corte(7) == date(2026, 9, 30)
    assert reglas.en_periodo_cerrado(date(2026, 9, 1), propagacion._corte(7))
