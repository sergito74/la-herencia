"""Cuentas con documentos en dólares y en pesos: un solo criterio — 035 (FR-024). Fixtures puros y lectura de ArPov."""

from datetime import date

from src.features.auditoria_cuentas import bimonetaria as b

SERIE = {date(2021, 8, 16): 98.0, date(2021, 7, 30): 97.0, date(2021, 8, 2): 97.5}


def _fila(fecha, documento, nro, deuda, credito, origen, id_origen):
    return {"Fecha": fecha, "Documento": documento, "Nro Documento": nro, "Deuda": deuda, "Credito": credito, "Origen": origen, "IdOrigen": id_origen}


def test_cotizacion_del_dia_anterior():
    c = b.CotizacionBNA(SERIE)
    assert c.dia_anterior(date(2021, 8, 17)) == 98.0
    assert c.dia_anterior(date(2021, 8, 16)) == 97.5       # la del día anterior, no la del mismo día
    assert c.dia_anterior(date(2021, 7, 1)) is None
    assert c.dia_anterior(None) is None


def test_factura_en_dolares_y_pago_en_pesos_cierran_en_pesos():
    filas = [_fila(date(2021, 8, 1), "Factura", "F1", 216.6972, 0, "Compras", 1),
             _fila(date(2021, 8, 17), "Resumen Bancario", "R1", 0, 20952.45, "Galicia", 7)]
    r = b.construir(filas, {1: {"moneda": "Dolares", "tc": 96.69}}, b.CotizacionBNA(SERIE))
    assert r["saldoPesos"] == 0.0 and r["tieneDolares"] and not r["bimonetaria"]
    assert r["filas"][0]["moneda"] == "Dolares" and r["filas"][0]["deudaPesos"] == 20952.45
    assert r["filas"][1]["moneda"] == "Pesos" and r["filas"][1]["creditoPesos"] == 20952.45       # el pago NO es en dólares
    # en dólares: el pago se divide por el dólar BNA del día anterior; la diferencia es diferencia de cambio
    assert round(r["saldoDolares"], 2) == round(-216.6972 + 20952.45 / 98.0, 2)


def test_cuenta_bimonetaria_con_documentos_en_las_dos_monedas():
    filas = [_fila(date(2021, 8, 1), "Factura", "F1", 100.0, 0, "Compras", 1),
             _fila(date(2021, 8, 2), "Factura", "F2", 5000.0, 0, "Compras", 2),
             _fila(date(2021, 8, 17), "Pago", "P", 0, 15000.0, "Galicia", 7)]
    r = b.construir(filas, {1: {"moneda": "Dolares", "tc": 100.0}, 2: {"moneda": "Pesos", "tc": 1}}, b.CotizacionBNA(SERIE))
    assert r["bimonetaria"] is True
    assert r["saldoPesos"] == 0.0            # 100 US$ x 100 + 5.000 $ = 15.000 $
    assert [f["saldoPesos"] for f in r["filas"]] == [-10000.0, -15000.0, 0.0]


def test_documento_en_dolares_sin_tipo_de_cambio_usa_el_bna_y_avisa():
    filas = [_fila(date(2021, 8, 17), "Factura", "SIN-TC", 10.0, 0, "Compras", 1)]
    r = b.construir(filas, {1: {"moneda": "Dolares", "tc": 1.0}}, b.CotizacionBNA(SERIE))
    assert r["filas"][0]["tcEstimado"] is True and r["filas"][0]["tipoDeCambio"] == 98.0 and r["filas"][0]["deudaPesos"] == 980.0
    assert r["avisos"] and "no tiene tipo de cambio" in r["avisos"][0]


def test_cuenta_solo_en_pesos_no_cambia():
    filas = [_fila(date(2021, 8, 1), "Factura", "F1", 1000.0, 0, "Compras", 1), _fila(date(2021, 8, 5), "Pago", "P", 0, 400.0, "Banco Nacion", 3)]
    r = b.construir(filas, {1: {"moneda": "Pesos", "tc": 1.0}}, b.CotizacionBNA(SERIE))
    assert not r["tieneDolares"] and r["saldoPesos"] == -600.0 and [f["saldoPesos"] for f in r["filas"]] == [-1000.0, -600.0]


def _cuentas_sinteticas(monkeypatch):
    filas = {
        454: [_fila(date(2021, 8, 1), "Factura", "F", 10, 0, "Compras", 1),
              _fila(date(2021, 8, 17), "Pago", "P", 0, 1000, "Galicia", 3)],
        450: [_fila(date(2021, 8, 1), "Factura", "G", 25, 0, "Compras", 2)],
    }
    compras = {1: {"moneda": "Dolares", "tc": 100, "ajusta": False},
               2: {"moneda": "Pesos", "tc": 1, "ajusta": False}}
    monkeypatch.setattr(b, "_vista_en_memoria", lambda *_: (filas, compras, {}))
    monkeypatch.setattr(b, "_VISTA", {})
    monkeypatch.setattr(b, "cotizacion_bna", lambda: b.CotizacionBNA(SERIE))
    monkeypatch.setattr(b, "cuentas_con_tc_pactado", set)
    monkeypatch.setattr(b, "cuentas_usd_tc_comprobante", set)


def test_pago_en_pesos_cierra_factura_en_dolares(monkeypatch):
    _cuentas_sinteticas(monkeypatch)
    r = b.cargar_cuenta(454)
    assert abs(r["saldoPesos"]) < 1.0 and r["tieneDolares"]
    assert [f["moneda"] for f in r["filas"]] == ["Dolares", "Pesos"]


def test_moneda_que_gobierna():
    f = lambda n: [_fila(date(2021, 8, 1), "Factura", "F", 10.0, 0, "Compras", i) for i in range(1, n + 1)]
    usd = {"moneda": "Dolares", "tc": 100.0, "ajusta": False}
    pesos = {"moneda": "Pesos", "tc": 1.0, "ajusta": False}
    nota = {"moneda": "Pesos", "tc": 1.0, "ajusta": True}
    sin_tc = b.CotizacionBNA(SERIE)
    assert b.construir(f(2), {1: usd, 2: usd}, sin_tc)["gobierna"] == "Dolares"
    assert b.construir(f(2), {1: pesos, 2: pesos}, sin_tc)["gobierna"] == "Pesos"
    assert b.construir(f(2), {1: usd, 2: pesos}, sin_tc)["gobierna"] == "Mixta"
    # una nota de ajuste de tipo de cambio en pesos no vuelve mixta a una cuenta de dólares
    assert b.construir(f(2), {1: usd, 2: nota}, sin_tc)["gobierna"] == "Dolares"
    assert b.construir([_fila(date(2021, 8, 17), "Pago", "P", 0, 5.0, "Galicia", 9)], {}, sin_tc)["gobierna"] == "Pesos"


def test_saldo_que_gobierna_es_el_de_la_moneda():
    filas = [_fila(date(2021, 8, 1), "Factura", "F1", 216.6972, 0, "Compras", 1), _fila(date(2021, 8, 17), "Pago", "R1", 0, 20952.45, "Galicia", 7)]
    r = b.construir(filas, {1: {"moneda": "Dolares", "tc": 96.69, "ajusta": False}}, b.CotizacionBNA(SERIE))
    assert r["gobierna"] == "Dolares" and r["saldoGobierna"] == r["saldoDolares"]


def test_cargar_varias_cuentas_da_lo_mismo_que_una_por_una(monkeypatch):
    _cuentas_sinteticas(monkeypatch)
    varias = b.cargar_cuentas([454, 450])
    for i in (454, 450):
        una = b.cargar_cuenta(i)
        assert varias[i]["saldoPesos"] == una["saldoPesos"] and varias[i]["saldoDolares"] == una["saldoDolares"] and varias[i]["gobierna"] == una["gobierna"]
    assert b.cargar_cuentas([]) == {}


def test_un_pago_con_cheque_se_pasa_a_dolares_con_el_dolar_del_dia_de_entrega():
    serie = {date(2023, 4, 23): 218.0, date(2023, 5, 15): 230.0}
    filas = [_fila(date(2023, 4, 13), "Factura", "F", 2129.6, 0, "Compras", 1), _fila(date(2023, 5, 16), "Resumen Bancario", "R", 0, 456245.52, "Galicia", 9)]
    compras = {1: {"moneda": "Dolares", "tc": 214.24, "ajusta": False}}
    sin = b.construir(filas, compras, b.CotizacionBNA(serie))
    con = b.construir(filas, compras, b.CotizacionBNA(serie), {("Galicia", 9): date(2023, 4, 24)})
    assert round(sin["saldoDolares"], 2) == round(-2129.6 + 456245.52 / 230.0, 2)       # con el día del débito
    assert round(con["saldoDolares"], 2) == round(-2129.6 + 456245.52 / 218.0, 2)       # con el día de la entrega
    assert con["filas"][1]["fechaEntrega"] == date(2023, 4, 24)


def test_tolerancia_en_dolares_es_el_mayor_entre_un_dolar_y_el_medio_por_ciento():
    chica = b.construir([_fila(date(2021, 8, 1), "Factura", "F", 100.0, 0, "Compras", 1)], {1: {"moneda": "Dolares", "tc": 100.0, "ajusta": False}}, b.CotizacionBNA(SERIE))
    grande = b.construir([_fila(date(2021, 8, 1), "Factura", "F", 5251.42, 0, "Compras", 1)], {1: {"moneda": "Dolares", "tc": 95.0, "ajusta": False}}, b.CotizacionBNA(SERIE))
    assert chica["toleranciaDolares"] == 1.0 and grande["toleranciaDolares"] == 26.26


def test_tc_pactado_pasa_los_pagos_a_dolares_con_el_tipo_de_cambio_de_la_factura():
    """Seguros Galicia: US$ 1.795,54 a $ 1.200 pagados con $ 2.154.648. Sin declarar el tipo de cambio pactado se usa el dólar BNA
    (diferencia de cambio); declarado por Sergio no hay diferencia. Nunca se deduce solo: el caso Palaversich tiene la misma forma."""
    serie = {date(2024, 9, 10): 960.0}
    filas = [_fila(date(2024, 9, 16), "Factura", "F", 1795.54, 0, "Compras", 1), _fila(date(2024, 9, 16), "Tarjeta", "T", 0, 2154648.0, "Tarjetas", 5)]
    compras = {1: {"moneda": "Dolares", "tc": 1200.0, "ajusta": False}}
    sin = b.construir(filas, compras, b.CotizacionBNA(serie))
    con = b.construir(filas, compras, b.CotizacionBNA(serie), None, True)
    assert sin["tcPactado"] is False and abs(sin["saldoDolares"] - (-1795.54 + 2154648.0 / 960.0)) < 0.02
    assert con["tcPactado"] is True and abs(con["saldoDolares"]) < 0.01 and con["saldoGobierna"] == con["saldoDolares"]
    assert con["saldoPesos"] == sin["saldoPesos"]  # el saldo en pesos no cambia


def test_tc_pactado_no_aplica_si_la_cuenta_tiene_documentos_en_pesos():
    filas = [_fila(date(2021, 8, 1), "Factura", "F1", 10.0, 0, "Compras", 1), _fila(date(2021, 8, 1), "Factura", "F2", 1000.0, 0, "Compras", 2)]
    compras = {1: {"moneda": "Dolares", "tc": 100.0, "ajusta": False}, 2: {"moneda": "Pesos", "tc": 1.0, "ajusta": False}}
    r = b.construir(filas, compras, b.CotizacionBNA(SERIE), None, True)
    assert r["gobierna"] == "Mixta" and r["tcPactado"] is False


def test_una_nota_de_diferencia_de_cambio_en_pesos_no_mueve_los_dolares():
    """Los documentos en pesos marcados como ajuste de tipo de cambio corrigen solo la cuenta en pesos (Sergio, 08/10/2026)."""
    filas = [_fila(date(2021, 8, 1), "Factura", "F1", 100.0, 0, "Compras", 1),
             _fila(date(2021, 8, 2), "Nota de Débito", "ND", 3000.0, 0, "Compras", 2),
             _fila(date(2021, 8, 17), "Pago", "P", 0, 13000.0, "Galicia", 7)]
    compras = {1: {"moneda": "Dolares", "tc": 100.0}, 2: {"moneda": "Pesos", "tc": 1, "ajusta": True}}
    r = b.construir(filas, compras, b.CotizacionBNA(SERIE))
    assert r["saldoPesos"] == 0.0
    assert r["filas"][1]["deudaPesos"] == 3000.0 and r["filas"][1]["saldoDolares"] == -100.0        # la nota no suma deuda en dólares
    assert round(r["saldoDolares"], 2) == round(-100.0 + 13000.0 / 98.0, 2)


def test_la_venta_de_granos_se_pasa_a_dolares_con_su_propio_tipo_de_cambio():
    filas = [_fila(date(2021, 8, 17), "Venta Granos", "LIQ", 0, 15000.0, "Venta Granos", 5)]
    r = b.construir(filas, {}, b.CotizacionBNA(SERIE), tc_ventas={5: 100.0})
    assert r["filas"][0]["creditoPesos"] == 15000.0 and round(r["saldoDolares"], 2) == 150.0     # 15.000 / 100, no / 98
    r2 = b.construir(filas, {}, b.CotizacionBNA(SERIE))
    assert round(r2["saldoDolares"], 2) == round(15000.0 / 98.0, 2)


def test_la_valuacion_del_proveedor_manda_sobre_el_dolar_bna_y_conserva_el_signo():
    filas = [_fila(date(2021, 8, 17), "Pago", "P", 0, 15000.0, "Banco Nacion", 5),
             _fila(date(2021, 8, 17), "Cobro", "C", 0, -1000.0, "Pagos efectivo", 6),
             _fila(date(2021, 8, 17), "ND", "N", 98.0, 0, "Compras", 7)]
    compras = {7: {"moneda": "Pesos", "tc": 1, "ajusta": True}}
    r = b.construir(filas, compras, b.CotizacionBNA(SERIE), valuaciones={("Banco Nacion", 5): 151.0, ("Pagos efectivo", 6): 9.0, ("Compras", 7): 1.0})
    por = {f["origenTipo"]: f for f in r["filas"]}
    assert por["Banco Nacion"]["saldoDolares"] == 151.0 and r["filas"][1]["saldoDolares"] == 142.0       # el cobro negativo resta
    assert round(r["saldoDolares"], 2) == 141.0 and r["saldoPesos"] == 15000.0 - 1000.0 - 98.0


def test_usd_tc_comprobante_pesos_cancelan_al_tc_del_comprobante_vencido():
    """Regla usd-tc-comprobante (Cargill): la FC en US$ se cancela con pesos al TC de la FC solo vencida; la ND de
    diferencia de cambio en pesos vinculada mueve dólares al TC de su factura; la NC en US$ se aplica a su factura."""
    from datetime import date

    from src.features.auditoria_cuentas.bimonetaria import CotizacionBNA, construir

    compras = {1: {"moneda": "Dolares", "tc": 100.0, "ajusta": False, "vto": date(2026, 3, 31)},
               2: {"moneda": "Pesos", "tc": 1.0, "ajusta": True, "rel": {1}},
               3: {"moneda": "Dolares", "tc": 110.0, "ajusta": False, "rel": {1}}}
    filas = [
        {"Fecha": date(2026, 1, 10), "Documento": "Factura", "Nro Documento": "FC", "Deuda": 1000.0, "Credito": 0, "Origen": "Compras", "IdOrigen": 1},
        {"Fecha": date(2026, 1, 20), "Documento": "NC", "Nro Documento": "NC", "Deuda": 0, "Credito": 100.0, "Origen": "Compras", "IdOrigen": 3},
        {"Fecha": date(2026, 2, 1), "Documento": "LPG", "Nro Documento": "L", "Deuda": 0, "Credito": 50000.0, "Origen": "Venta Granos", "IdOrigen": 9},
        {"Fecha": date(2026, 2, 3), "Documento": "Banco", "Nro Documento": "B", "Deuda": 50000.0, "Credito": 0, "Origen": "Galicia", "IdOrigen": 7},
        {"Fecha": date(2026, 4, 1), "Documento": "LPG", "Nro Documento": "L2", "Deuda": 0, "Credito": 99000.0, "Origen": "Venta Granos", "IdOrigen": 10},
        {"Fecha": date(2026, 4, 1), "Documento": "ND", "Nro Documento": "ND", "Deuda": 10000.0, "Credito": 0, "Origen": "Compras", "IdOrigen": 2},
    ]
    r = construir(filas, compras, CotizacionBNA({date(2025, 12, 31): 200.0}), usd_tc_comprobante=True)
    por_fecha = {f["fecha"]: f["saldoDolares"] for f in r["filas"]}
    assert por_fecha[date(2026, 1, 20)] == -890.0       # NC US$ 100 x 110 = $11.000 cancela US$ 110 de la FC a 100
    assert por_fecha[date(2026, 2, 3)] == -890.0        # la FC no venció: la cosecha se paga en pesos, no la cancela
    assert r["saldoDolares"] == 0.0 and r["saldoPesos"] == 0.0  # vencida: $99.000 cancelan US$ 890 de la FC y la ND $10.000 (US$ 100 al TC 100 de su FC)
    assert r["gobierna"] == "Dolares"
