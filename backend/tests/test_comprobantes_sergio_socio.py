"""Transferencias al CUIT de Sergio: nunca se toman como pago de su sueldo (29/12/2026)."""
from src.features.ordenes_pago import comprobantes_emitidos as ce


def test_cuit_de_sergio_va_a_su_cuenta_de_socio(monkeypatch):
    monkeypatch.setattr(ce, "fetch_all", lambda *a, **k: [
        {"id": 375, "cuit": "23-23859810-9"}, {"id": 46, "cuit": "27-14401702-7"}])
    m = ce._contactos_por_cuit()
    assert m["23238598109"] == 5670
    assert m["27144017027"] == 46  # el resto de los empleados no cambia


def test_empleado_socio_no_suma_pagos_en_camino(monkeypatch):
    filas = [{"tipo": "transferencia", "operacion": "x", "cheque": None, "fecha": "2026-12-17", "fechaPago": "2026-12-17",
              "importe": 1100000, "destinatario": "Sergio", "concepto": "", "idContacto": 375, "archivo": "a.pdf"}]
    from datetime import date
    llamadas = iter([[{"f": date(2026, 12, 20)}], filas])
    monkeypatch.setattr(ce, "fetch_all", lambda *a, **k: next(llamadas))
    assert ce.esperando_banco() == {}
