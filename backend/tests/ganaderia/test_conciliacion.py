"""052 E2 FR-023 (T078/T079): conciliación resultado ganadero ↔ flujo neto del centro Ganadería.

Solo datos sintéticos, sin base de datos ni red. Cubre:
- identidad contable del método indirecto y signo de cada partida de R15;
- separación de forraje propio/reservas vs amortización/baja de pasturas (excluyendo ventas de forraje);
- saldos de créditos a fecha de corte (cuentas bimonetarias) y deudas por vencimiento (cuotas, contado, NC);
- diferencia visible sin ajuste y marca `aproximado: true`;
- contrato HTTP de `GET /api/ganaderia/conciliacion-flujo`.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.features.ganaderia import conciliacion, costos, resultado
from src.main import app


def _cliente(rol: str = "Lectura") -> TestClient:
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol=rol))
    return c


def _partida(res: dict, concepto_sub: str) -> dict:
    return next(p for p in res["partidas"] if concepto_sub.lower() in p["concepto"].lower())


# ---------------------------------------------------------------- identidad contable y signos (R15)

def test_conciliacion_cerrada_reproduce_flujo_al_centavo():
    """Escenario sintético completo: sin IVA ni descalces de centro, flujoEsperado == flujoCentro y diferencia == 0."""
    # Flujo real = +100.000 (venta contado) + 10.000 (cobro pastaje anterior) − 25.000 (vacunas contado) − 5.000 (pago vet anterior) = +80.000
    # Resultado  = +100.000 + 40.000 (venta a cobrar) + 50.000 (Δ inv) − 25.000 − 15.000 (alimento a plazo) − 12.000 (silo) − 8.000 (amort pastura) = +130.000
    r = conciliacion.construir_conciliacion(
        anio=2024,
        moneda="ARS",
        resultado_ganadero=130_000.0,
        diferencia_inventario=50_000.0,
        forraje_y_reservas=12_000.0,
        amortizacion_pasturas=8_000.0,
        creditos_inicio=10_000.0,
        creditos_cierre=40_000.0,
        deudas_inicio=5_000.0,
        deudas_cierre=15_000.0,
        flujo_centro=80_000.0,
        estado_valuacion="confirmada",
    )
    assert r["ejercicio"] == "2024/25"
    assert r["desde"] == "2024-04-01" and r["hasta"] == "2025-03-31"
    assert r["flujoEsperado"] == 80_000.0
    assert r["flujoCentro"] == 80_000.0
    assert r["diferencia"] == 0.0
    assert r["aproximado"] is True
    assert round(sum(p["importe"] for p in r["partidas"]), 2) == r["flujoEsperado"]
    assert _partida(r, "inventario")["importe"] == -50_000.0
    assert _partida(r, "forraje")["importe"] == 12_000.0
    assert _partida(r, "pasturas")["importe"] == 8_000.0
    assert _partida(r, "créditos")["importe"] == -30_000.0
    assert _partida(r, "deudas")["importe"] == 10_000.0


def test_signo_individual_de_cada_partida():
    """Cada partida en aislamiento lleva el resultado al flujo real exacto."""
    base = dict(anio=2024, moneda="ARS", resultado_ganadero=0.0, diferencia_inventario=0.0,
                forraje_y_reservas=0.0, amortizacion_pasturas=0.0, creditos_inicio=0.0, creditos_cierre=0.0,
                deudas_inicio=0.0, deudas_cierre=0.0, flujo_centro=0.0, estado_valuacion="confirmada")

    # 1. Baja de inventario (−300 en resultado, 0 en caja) → revierte sumando +300
    r_inv = conciliacion.construir_conciliacion(**{**base, "resultado_ganadero": -300.0, "diferencia_inventario": -300.0})
    assert _partida(r_inv, "inventario")["importe"] == 300.0 and r_inv["flujoEsperado"] == 0.0

    # 2. Consumo de silo/forraje propio (−500 en resultado, 0 en caja) → revierte sumando +500
    r_for = conciliacion.construir_conciliacion(**{**base, "resultado_ganadero": -500.0, "forraje_y_reservas": 500.0})
    assert _partida(r_for, "forraje")["importe"] == 500.0 and r_for["flujoEsperado"] == 0.0

    # 3. Amortización de pasturas (−250 en resultado, 0 en caja) → revierte sumando +250
    r_amo = conciliacion.construir_conciliacion(**{**base, "resultado_ganadero": -250.0, "amortizacion_pasturas": 250.0})
    assert _partida(r_amo, "pasturas")["importe"] == 250.0 and r_amo["flujoEsperado"] == 0.0

    # 4. Cobro de crédito del ejercicio anterior (resultado 0, caja +400, créditos bajan 400→0) → +400
    r_cob = conciliacion.construir_conciliacion(**{**base, "creditos_inicio": 400.0, "creditos_cierre": 0.0, "flujo_centro": 400.0})
    assert _partida(r_cob, "créditos")["importe"] == 400.0 and r_cob["diferencia"] == 0.0

    # 5. Pago de deuda del ejercicio anterior (resultado 0, caja −350, deudas bajan 350→0) → −350
    r_pag = conciliacion.construir_conciliacion(**{**base, "deudas_inicio": 350.0, "deudas_cierre": 0.0, "flujo_centro": -350.0})
    assert _partida(r_pag, "deudas")["importe"] == -350.0 and r_pag["diferencia"] == 0.0


def test_diferencia_queda_visible_sin_ajuste():
    """Nunca se agrega una línea de ajuste para forzar la diferencia a cero (R15)."""
    r = conciliacion.construir_conciliacion(
        anio=2024, moneda="ARS", resultado_ganadero=1000.0, diferencia_inventario=0.0,
        forraje_y_reservas=0.0, amortizacion_pasturas=0.0, creditos_inicio=0.0, creditos_cierre=0.0,
        deudas_inicio=0.0, deudas_cierre=0.0, flujo_centro=875.5, estado_valuacion="estimada",
    )
    assert r["flujoEsperado"] == 1000.0
    assert r["flujoCentro"] == 875.5
    assert r["diferencia"] == 124.5
    assert r["aproximado"] is True
    assert len(r["partidas"]) == 6
    assert not any("ajuste" in p["concepto"].lower() for p in r["partidas"])


# ---------------------------------------------------------------- helpers puros

def test_desglosar_forrajes_separa_amortizacion_y_excluye_ventas():
    items = [
        {"periodo": 2024, "rubro": "Maíz silo", "pesos": 10_000.0, "usd": 10.0},
        {"periodo": 2024, "rubro": "Avena", "pesos": 4_000.0, "usd": 4.0},
        {"periodo": 2024, "rubro": "Amortización pasturas", "pesos": 3_000.0, "usd": 3.0},
        {"periodo": 2024, "rubro": "Baja de pastura", "pesos": 2_000.0, "usd": 2.0},
        {"periodo": 2024, "grupo": "Ventas", "rubro": "Venta de forraje o grano", "pesos": 7_000.0, "usd": 7.0},
        {"periodo": 2023, "rubro": "Avena", "pesos": 9_999.0, "usd": 9.9},  # otro ejercicio
    ]
    assert conciliacion.desglosar_forrajes(items, 2024, "ARS") == {
        "forrajeYReservas": 14_000.0,
        "amortizacionPasturas": 5_000.0,
    }
    assert conciliacion.desglosar_forrajes(items, 2024, "USD") == {
        "forrajeYReservas": 14.0,
        "amortizacionPasturas": 5.0,
    }


def test_saldo_creditos_ganaderia_cuenta_mixta_ignora_granos_y_usa_vinculos():
    """TEC-026: cuenta mixta con $100 de Venta Hacienda inicial y $250 de Venta Granos en el ejercicio."""
    filas = [
        {"fecha": "2026-03-01", "origenTipo": "Venta Hacienda", "idOrigen": 10,
         "creditoPesos": 100.0, "deudaPesos": 0.0, "saldoPesos": 100.0},
        {"fecha": "2026-10-01", "origenTipo": "Venta Granos", "idOrigen": 20,
         "creditoPesos": 250.0, "deudaPesos": 0.0, "saldoPesos": 350.0},
    ]
    ini = conciliacion.saldo_creditos_ganaderia_al(filas, date(2026, 3, 31), "ARS")
    fin = conciliacion.saldo_creditos_ganaderia_al(
        filas, date(2027, 3, 31), "ARS", desde_exclusivo=date(2026, 3, 31)
    )
    assert ini == {"saldo": 100.0, "sinVinculo": {"cantidad": 0, "importe": 0.0}}
    assert fin == {"saldo": 100.0, "sinVinculo": {"cantidad": 0, "importe": 0.0}}


def test_saldo_creditos_ganaderia_cobro_vinculado_parcial_ajeno_y_sin_vinculo():
    """TEC-026: cobros vinculados (total/parcial/conciliación), cobros ajenos y cobros sin vínculo (sin adivinar)."""
    filas = [
        {"fecha": date(2026, 3, 1), "origenTipo": "Venta Hacienda", "idOrigen": 10,
         "creditoPesos": 100.0, "deudaPesos": 0.0, "saldoPesos": 100.0},
        {"fecha": date(2026, 3, 15), "origenTipo": "Pastaje", "idOrigen": 11,
         "creditoPesos": 200.0, "deudaPesos": 0.0, "saldoPesos": 300.0},
        {"fecha": date(2026, 3, 20), "origenTipo": "Ret. Ventas Hacienda", "idOrigen": 12,
         "creditoPesos": 0.0, "deudaPesos": 10.0, "saldoPesos": 290.0},
        {"fecha": date(2026, 5, 1), "origenTipo": "Venta Granos", "idOrigen": 20,
         "creditoPesos": 250.0, "deudaPesos": 0.0, "saldoPesos": 540.0},
        # Cobro mixto ($350): $100 aplicados a VentaHacienda + $250 a VentaGranos
        {"fecha": date(2026, 6, 1), "origenTipo": "Banco Nacion", "idOrigen": 500,
         "creditoPesos": 0.0, "deudaPesos": 350.0, "saldoPesos": 190.0},
        # Conciliación Tesorería vinculada a Pastaje ($120)
        {"fecha": date(2026, 7, 1), "origenTipo": "Conciliación Tesorería", "idOrigen": 90,
         "creditoPesos": 0.0, "deudaPesos": 120.0, "saldoPesos": 70.0},
        # Cobro aplicado 100 % a VentaGranos ($50): no toca Ganadería ni cuenta como sin vínculo
        {"fecha": date(2026, 8, 1), "origenTipo": "Galicia", "idOrigen": 501,
         "creditoPesos": 0.0, "deudaPesos": 50.0, "saldoPesos": 20.0},
        # Cobro sin ninguna aplicación ($40): NO se adivina, queda en sinVinculo
        {"fecha": date(2026, 9, 1), "origenTipo": "Galicia", "idOrigen": 502,
         "creditoPesos": 0.0, "deudaPesos": 40.0, "saldoPesos": -20.0},
        # Conciliación Tesorería sin documento asociado ($30): NO se adivina, queda en sinVinculo
        {"fecha": date(2026, 9, 15), "origenTipo": "Conciliación Tesorería", "idOrigen": 91,
         "creditoPesos": 0.0, "deudaPesos": 30.0, "saldoPesos": -50.0},
        # Movimiento posterior al cierre: ignorado
        {"fecha": date(2027, 4, 2), "origenTipo": "Venta Hacienda", "idOrigen": 15,
         "creditoPesos": 999.0, "deudaPesos": 0.0, "saldoPesos": 949.0},
    ]
    ap_mov = {
        ("bna", 500): {"ganaderia": 100.0, "otros": 250.0},
        ("galicia", 501): {"ganaderia": 0.0, "otros": 50.0},
    }
    ap_conc = {
        90: {"ganaderia": 120.0, "otros": 0.0},
    }
    ini = conciliacion.saldo_creditos_ganaderia_al(
        filas, date(2026, 3, 31), "ARS", aplicaciones_mov=ap_mov, aplicaciones_conc=ap_conc
    )
    fin = conciliacion.saldo_creditos_ganaderia_al(
        filas, date(2027, 3, 31), "ARS", aplicaciones_mov=ap_mov, aplicaciones_conc=ap_conc,
        desde_exclusivo=date(2026, 3, 31),
    )
    # Al inicio: +100 (hacienda) + 200 (pastaje) - 10 (retención hacienda) = 290
    assert ini["saldo"] == 290.0
    # Al cierre: 290 - 100 (parte ganadera de BNA 500) - 120 (Conciliación 90) = 70
    # Sin vínculo del ejercicio: Galicia 502 ($40) + Conciliación 91 ($30) = 2 cobros por $70
    assert fin == {"saldo": 70.0, "sinVinculo": {"cantidad": 2, "importe": 70.0}}


def test_saldo_creditos_ganaderia_en_usd_conserva_cortes_y_excluye_granos():
    """TEC-026 en USD: usa deltas de saldoDolares de cada fila ganadera y no arrastra granos."""
    filas = [
        {"fecha": date(2026, 3, 1), "origenTipo": "Venta Hacienda", "idOrigen": 10,
         "creditoPesos": 100_000.0, "deudaPesos": 0.0, "saldoPesos": 100_000.0, "saldoDolares": 100.0},
        {"fecha": date(2026, 10, 1), "origenTipo": "Venta Granos", "idOrigen": 20,
         "creditoPesos": 250_000.0, "deudaPesos": 0.0, "saldoPesos": 350_000.0, "saldoDolares": 300.0},
        {"fecha": datetime(2026, 11, 1, 14, 0), "origenTipo": "Galicia", "idOrigen": 600,
         "creditoPesos": 0.0, "deudaPesos": 100_000.0, "saldoPesos": 250_000.0, "saldoDolares": 220.0},
    ]
    ap_mov = {("galicia", 600): {"ganaderia": 100_000.0, "otros": 0.0}}
    ini = conciliacion.saldo_creditos_ganaderia_al(filas, date(2026, 3, 31), "USD", aplicaciones_mov=ap_mov)
    fin = conciliacion.saldo_creditos_ganaderia_al(
        filas, date(2027, 3, 31), "USD", aplicaciones_mov=ap_mov, desde_exclusivo=date(2026, 3, 31)
    )
    assert ini["saldo"] == 100.0
    # Venta Hacienda (+100 USD) + Galicia vinculado (220 - 300 = -80 USD) = 20 USD; Granos (+200 USD) excluido.
    assert fin == {"saldo": 20.0, "sinVinculo": {"cantidad": 0, "importe": 0.0}}


def test_creditos_ganaderia_cuenta_mixta_sin_cobros_devuelve_100_en_ambos_cortes(monkeypatch):
    """Regresión directa TEC-026 (mismo contrato que auditoria/052-conciliacion-credito.py)."""
    from src.features.auditoria_cuentas import bimonetaria

    cuenta = {
        7: {
            "filas": [
                {"fecha": "2026-03-01", "origenTipo": "Venta Hacienda", "idOrigen": 10,
                 "creditoPesos": 100, "deudaPesos": 0, "saldoPesos": 100},
                {"fecha": "2026-10-01", "origenTipo": "Venta Granos", "idOrigen": 20,
                 "creditoPesos": 250, "deudaPesos": 0, "saldoPesos": 350},
            ],
        },
    }
    respuestas = iter([[{"id": 7}], []])
    monkeypatch.setattr(conciliacion, "fetch_all", lambda sql, params=(): next(respuestas))
    monkeypatch.setattr(bimonetaria, "cargar_cuentas", lambda ids: cuenta)
    assert conciliacion._creditos_ganaderia(date(2026, 3, 31), date(2027, 3, 31), "ARS") == (100.0, 100.0)


def test_cargar_aplicaciones_cobros_deduplica_aplicaciones_y_conciliaciones(monkeypatch):
    """Un mismo vínculo (galicia 500 → VentaHacienda 10) en AplicacionesPago y ConciliacionesTesoreria cuenta una sola vez."""
    cuentas = {
        7: {
            "filas": [
                {"fecha": "2026-03-01", "origenTipo": "Venta Hacienda", "idOrigen": 10,
                 "creditoPesos": 100.0, "deudaPesos": 0.0, "saldoPesos": 100.0},
                {"fecha": "2026-05-01", "origenTipo": "Galicia", "idOrigen": 500,
                 "creditoPesos": 0.0, "deudaPesos": 100.0, "saldoPesos": 0.0},
            ],
        },
    }

    def fake_fetch(sql, params=()):
        if "FROM dbo.AplicacionesPago" in sql:
            return [{"origen": "galicia", "idMovimiento": 500, "tipoDocumento": "VentaHacienda",
                     "idDocumento": 10, "importe": 100.0}]
        if "FROM dbo.ConciliacionesTesoreria" in sql:
            return [{"idConciliacion": 99, "medio": "galicia", "idMovimiento": 500,
                     "tipoDocumento": "Venta Hacienda", "idDocumento": 10, "importe": 100.0}]
        raise AssertionError(f"Consulta inesperada: {sql}")

    monkeypatch.setattr(conciliacion, "fetch_all", fake_fetch)
    ap_mov, ap_conc = conciliacion._cargar_aplicaciones_cobros(cuentas, date(2027, 3, 31))
    assert ap_mov == {("galicia", 500): {"ganaderia": 100.0, "otros": 0.0}}
    assert ap_conc == {}


def test_saldo_deudas_impagas_vencida_anticipada_parcial_y_nc():
    """TEC-027 (Sergio, 30/11/2026): mide saldo real impago a cada corte (incluidas vencidas),
    descontando pagos por fecha efectiva y NC verificables; el vencimiento solo desglosa."""
    compras = [
        # 1: vencida impaga ($500, venció 01/02/2027, sin pagos al 31/03/2027) -> $500 vencido
        {"idCompra": 1, "fecha": date(2027, 1, 1), "pesos": 500.0, "usd": 0.5, "totalDocArs": 500.0},
        # 2: anticipada pagada ($500, vence 15/05/2027, pagada $500 el 10/03/2027) -> $0 al 31/03/2027
        {"idCompra": 2, "fecha": date(2027, 1, 1), "pesos": 500.0, "usd": 0.5, "totalDocArs": 500.0},
        # 3: pago parcial en el ejercicio ($500 en 2 cuotas de $250: 01/02 y 15/05; pagados $200 el 20/02)
        #    -> $300 impago ($50 vencido + $250 a vencer)
        {"idCompra": 3, "fecha": date(2027, 1, 1), "pesos": 500.0, "usd": 0.5, "totalDocArs": 500.0},
        # 4: NC verificable vinculada ($500 menos NC #40 de $150 emitida 15/03/2027) -> $350 impago
        {"idCompra": 4, "fecha": date(2027, 1, 1), "pesos": 500.0, "usd": 0.5, "totalDocArs": 500.0},
        # 40: misma NC presente como renglón negativo -> NO se descuenta dos veces
        {"idCompra": 40, "fecha": date(2027, 3, 15), "pesos": -150.0, "usd": -0.15, "totalDocArs": 150.0},
        # 5: pagada DESPUÉS del corte (10/04/2027) -> sigue impaga al 31/03/2027 ($400 vencido)
        {"idCompra": 5, "fecha": date(2027, 1, 15), "pesos": 400.0, "usd": 0.4, "totalDocArs": 400.0},
        # 6: emitida después del corte (02/04/2027) -> no entra al 31/03/2027
        {"idCompra": 6, "fecha": date(2027, 4, 2), "pesos": 900.0, "usd": 0.9, "totalDocArs": 900.0},
    ]
    cuotas = {
        1: [{"fechaVto": date(2027, 2, 1), "importe": 500.0}],
        2: [{"fechaVto": date(2027, 5, 15), "importe": 500.0}],
        3: [{"fechaVto": date(2027, 2, 1), "importe": 250.0}, {"fechaVto": date(2027, 5, 15), "importe": 250.0}],
        4: [{"fechaVto": date(2027, 2, 1), "importe": 500.0}],
        5: [{"fechaVto": date(2027, 2, 15), "importe": 400.0}],
    }
    pagos = {
        2: [{"fecha": date(2027, 3, 10), "importeArs": 500.0}],
        3: [{"fecha": date(2027, 2, 20), "importeArs": 200.0}],
        5: [{"fecha": date(2027, 4, 10), "importeArs": 400.0}],
    }
    ncs = {
        4: [{"idCompraNc": 40, "fecha": date(2027, 3, 15), "importeArs": 150.0}],
    }
    res = conciliacion.saldo_deudas_impagas_al(
        compras, cuotas, date(2027, 3, 31), "ARS", pagos_por_compra=pagos, ncs_por_compra=ncs
    )
    # 500 (vencida #1) + 0 (anticipada #2) + 300 (parcial #3) + 350 (NC #4) + 400 (pago post-corte #5) = 1550
    assert res["saldo"] == 1550.0
    # Vencido: 500 (#1) + 50 (#3) + 350 (#4) + 400 (#5) = 1300; a vencer: 250 (#3)
    assert res["desglose"] == {"vencido": 1300.0, "aVencer": 250.0, "sinVencimiento": 0.0}

    # En USD conserva exacta proporcionalidad
    res_usd = conciliacion.saldo_deudas_impagas_al(
        compras, cuotas, date(2027, 3, 31), "USD", pagos_por_compra=pagos, ncs_por_compra=ncs
    )
    assert res_usd["saldo"] == 1.55
    assert res_usd["desglose"] == {"vencido": 1.3, "aVencer": 0.25, "sinVencimiento": 0.0}


def test_saldo_deudas_impagas_conserva_proporcionalidad_por_centro_y_sin_vencimiento():
    """TEC-027: factura mixta (60 % Ganadería / 40 % Agricultura) pagada al 50 % conserva 50 % impago de Ganadería."""
    compras = [
        # Total factura $1000 (Ganadería $600 / US$ 0.60); sin cuotas cargadas en Vencimiento Compras
        {"idCompra": 10, "fecha": date(2027, 1, 10), "pesos": 600.0, "usd": 0.6, "totalDocArs": 1000.0},
    ]
    pagos = {10: [{"fecha": date(2027, 2, 10), "importeArs": 500.0}]}
    res_ars = conciliacion.saldo_deudas_impagas_al(compras, {}, date(2027, 3, 31), "ARS", pagos_por_compra=pagos)
    res_usd = conciliacion.saldo_deudas_impagas_al(compras, {}, date(2027, 3, 31), "USD", pagos_por_compra=pagos)
    assert res_ars == {"saldo": 300.0, "desglose": {"vencido": 0.0, "aVencer": 0.0, "sinVencimiento": 300.0}}
    assert res_usd == {"saldo": 0.3, "desglose": {"vencido": 0.0, "aVencer": 0.0, "sinVencimiento": 0.3}}


def test_cargar_pagos_y_nc_compras_deduplica_y_declara_vinculos_sin_fecha(monkeypatch):
    """TEC-027: reutiliza vinculos.fuente, deduplica AplicacionesPago/ConciliacionesTesoreria,
    cuenta vínculos sin fecha verificable y carga NC desde CompraDocumentosRelacionados."""
    from src.features.vinculos import fuente as vinculos_fuente

    monkeypatch.setattr(vinculos_fuente, "vinculos_de_documentos", lambda docs: [
        {"via": "aplicacion", "origenMovimiento": "galicia", "idMovimiento": 700, "tipoDocumento": "CompraDeuda",
         "idDocumento": 1, "importeArs": 200.0, "enDocumento": True, "redundante": False},
        {"via": "tesoreria", "origenMovimiento": "galicia", "idMovimiento": 700, "tipoDocumento": "CompraDeuda",
         "idDocumento": 1, "importeArs": 200.0, "enDocumento": True, "redundante": False},
        {"via": "aplicacion", "origenMovimiento": "bna", "idMovimiento": 701, "tipoDocumento": "CompraDeuda",
         "idDocumento": 1, "importeArs": 50.0, "enDocumento": True, "redundante": False},
    ])

    def fake_fetch(sql, params=()):
        if "FROM dbo.[Movimientos Galicia]" in sql:
            return [{"id": 700, "fecha": date(2027, 2, 20)}]
        if "FROM dbo.[Movimientos BNA]" in sql:
            return []  # movimiento 701 sin fecha verificable -> sin_fecha += 1
        if "FROM dbo.CompraDocumentosRelacionados" in sql:
            return [{"a": 1, "b": 40}]
        if "FROM dbo.Compras c" in sql:
            return [{"id": 40, "fecha": date(2027, 3, 15), "moneda": "Pesos", "tc": None, "granTotal": -150.0}]
        raise AssertionError(f"SQL inesperado: {sql}")

    monkeypatch.setattr(conciliacion, "fetch_all", fake_fetch)
    pagos, ncs, sin_fecha = conciliacion._cargar_pagos_y_nc_compras(
        [1], {1: {"totalDocArs": 500.0, "granTotal": 500.0}}
    )
    assert len(pagos[1]) == 1 and pagos[1][0]["importeArs"] == 200.0 and pagos[1][0]["fecha"] == date(2027, 2, 20)
    assert sin_fecha == 1
    assert ncs[1] == [{"idCompraNc": 40, "fecha": date(2027, 3, 15), "importeArs": 150.0}]


def test_parsear_ejercicio_acepta_anio_y_etiqueta_y_rechaza_invalidos():
    assert conciliacion.parsear_ejercicio("2024") == 2024
    assert conciliacion.parsear_ejercicio(2024) == 2024
    assert conciliacion.parsear_ejercicio("2024/25") == 2024
    assert conciliacion.parsear_ejercicio("2024/2025") == 2024
    assert conciliacion.parsear_ejercicio(None, hoy=date(2026, 5, 10)) == 2026
    assert conciliacion.parsear_ejercicio(None, hoy=date(2026, 2, 10)) == 2025
    for malo in ("abc", "1800", "2024/27", "2024/25/26", True):
        with pytest.raises(ValueError):
            conciliacion.parsear_ejercicio(malo)


# ---------------------------------------------------------------- orquestación sin DB

def test_conciliacion_flujo_integra_resultado_forrajes_saldos_y_flujo(monkeypatch):
    celdas = defaultdict(lambda: {"pesos": 0.0, "usd": 0.0, "detalle": []})
    celdas[("Ventas", "Terneros (A)")] = {"pesos": 200_000.0, "usd": 200.0, "detalle": []}
    celdas[("Inventario", "Stock al cierre (confirmado)")] = {"pesos": 60_000.0, "usd": 60.0, "detalle": []}
    celdas[("Inventario", "Stock al inicio (confirmado)")] = {"pesos": -40_000.0, "usd": -40.0, "detalle": []}
    celdas[("Directos", "Personal permanente")] = {"pesos": 10_000.0, "usd": 10.0, "detalle": []}
    celdas[("Alimentacion", "Maíz silo")] = {"pesos": 15_000.0, "usd": 15.0, "detalle": []}
    celdas[("Alimentacion", "Amortización pasturas")] = {"pesos": 5_000.0, "usd": 5.0, "detalle": []}

    fcache = [
        {"periodo": 2024, "rubro": "Maíz silo", "pesos": 15_000.0, "usd": 15.0},
        {"periodo": 2024, "rubro": "Amortización pasturas", "pesos": 5_000.0, "usd": 5.0},
    ]
    monkeypatch.setattr(costos, "forrajes", lambda d, h, v="ejercicio": list(fcache))
    monkeypatch.setattr(resultado, "periodo", lambda a, v="ejercicio", fc=None, establecimiento=None: {
        "celdas": celdas,
        "inventario": {"inicio": {"confirmada": True}, "cierre": {"confirmada": True}},
    })
    monkeypatch.setattr(conciliacion, "_creditos_ganaderia_detalle", lambda ini, fin, m: {
        "inicio": 0.0, "cierre": 25_000.0, "sinVinculo": {"cantidad": 1, "importe": 4_500.0},
    })
    monkeypatch.setattr(conciliacion, "_deudas_proveedores_ganaderia_detalle", lambda ini, fin, m: {
        "inicio": 0.0,
        "cierre": 5_000.0,
        "desgloseInicio": {"vencido": 0.0, "aVencer": 0.0, "sinVencimiento": 0.0},
        "desgloseCierre": {"vencido": 2_000.0, "aVencer": 3_000.0, "sinVencimiento": 0.0},
        "sinVinculo": {"cantidad": 1, "importe": 1_250.0},
        "vinculosSinFecha": 0,
    })
    monkeypatch.setattr(conciliacion, "_flujo_centro_ganaderia", lambda d, h, m: (170_000.0, []))

    r = conciliacion.conciliacion_flujo(2024, "ARS")
    # Resultado operativo = 200.000 + 20.000 − 10.000 − 15.000 − 5.000 = 190.000
    # Flujo esperado = 190.000 − 20.000 + 15.000 + 5.000 − 25.000 + 5.000 = 170.000
    assert r["valuacion"] == "confirmada"
    assert r["flujoEsperado"] == 170_000.0
    assert r["flujoCentro"] == 170_000.0
    assert r["diferencia"] == 0.0
    assert r["desgloseDeudas"]["cierre"] == {"vencido": 2_000.0, "aVencer": 3_000.0, "sinVencimiento": 0.0}
    assert any("personal permanente" in a.lower() for a in r["avisos"])
    assert any("sin aplicación a comprobantes" in a.lower() and "4.500,00" in a for a in r["avisos"])
    assert any("pago(s) del ejercicio" in a.lower() and "1.250,00" in a for a in r["avisos"])


# ---------------------------------------------------------------- contrato HTTP (T079)

def test_contrato_api_conciliacion_flujo(monkeypatch):
    capt = {}

    def fake(anio, moneda="ARS"):
        capt.update(anio=anio, moneda=moneda)
        return conciliacion.construir_conciliacion(
            anio=anio, moneda=moneda, resultado_ganadero=100_000.0, diferencia_inventario=20_000.0,
            forraje_y_reservas=5_000.0, amortizacion_pasturas=3_000.0, creditos_inicio=0.0,
            creditos_cierre=10_000.0, deudas_inicio=0.0, deudas_cierre=2_000.0, flujo_centro=75_000.0,
            estado_valuacion="estimada",
        )

    monkeypatch.setattr(conciliacion, "conciliacion_flujo", fake)

    r = _cliente("Lectura").get("/api/ganaderia/conciliacion-flujo", params={"ejercicio": "2024/25"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert {"partidas", "flujoEsperado", "flujoCentro", "diferencia", "aproximado"} <= set(d)
    assert d["aproximado"] is True
    assert d["ejercicio"] == "2024/25" and capt == {"anio": 2024, "moneda": "ARS"}
    assert len(d["partidas"]) == 6
    assert all({"concepto", "importe", "origen"} <= set(p) for p in d["partidas"])
    assert d["flujoEsperado"] == 80_000.0 and d["flujoCentro"] == 75_000.0 and d["diferencia"] == 5_000.0

    # También acepta año numérico y moneda USD
    r2 = _cliente("Administrador").get("/api/ganaderia/conciliacion-flujo", params={"ejercicio": "2024", "moneda": "USD"})
    assert r2.status_code == 200 and capt == {"anio": 2024, "moneda": "USD"}

    # Sin parámetro usa el ejercicio actual
    r3 = _cliente("Lectura").get("/api/ganaderia/conciliacion-flujo")
    assert r3.status_code == 200 and isinstance(capt["anio"], int)

    # Sin términos internos en textos visibles
    textos = " ".join([p["concepto"] + " " + p["origen"] for p in d["partidas"]] + d["avisos"]).lower()
    for prohibido in ("idcompra", "idcontacto", "vw_", "det_compras", "centrocosto"):
        assert prohibido not in textos


def test_contrato_api_conciliacion_flujo_parametros_invalidos():
    c = _cliente("Lectura")
    assert c.get("/api/ganaderia/conciliacion-flujo", params={"ejercicio": "abc"}).status_code == 422
    assert c.get("/api/ganaderia/conciliacion-flujo", params={"ejercicio": "1800"}).status_code == 422
    assert c.get("/api/ganaderia/conciliacion-flujo", params={"ejercicio": "2024/28"}).status_code == 422
    assert c.get("/api/ganaderia/conciliacion-flujo", params={"ejercicio": "2024", "moneda": "EUR"}).status_code == 422
