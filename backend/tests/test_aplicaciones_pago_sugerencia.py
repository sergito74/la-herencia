"""Pruebas de sugerencia FIFO y documentos pendientes con datos sintéticos."""

from datetime import date

import pytest

from src.features.aplicaciones_pago import documentos, sugerencia


@pytest.fixture
def compras_pendientes(monkeypatch):
    def consultar(sql, params):
        assert "dbo.Compras" in sql
        assert params == (48,)
        return [
            {"idDocumento": 2, "fecha": date(2026, 1, 2), "importeTotal": 100,
             "numeroDocumento": "002", "moneda": "Pesos", "tc": None},
            {"idDocumento": 1, "fecha": date(2026, 1, 1), "importeTotal": 80,
             "numeroDocumento": "001", "moneda": "Pesos", "tc": None},
        ]

    monkeypatch.setattr(documentos, "fetch_all", consultar)
    monkeypatch.setattr(documentos, "_pagados", lambda tipo, ids: {1: 20, 2: 0})


def test_documentos_pendientes_compra_ordenados_por_fecha_ascendente(compras_pendientes):
    docs = documentos.documentos_pendientes(48, "compra")
    assert [(d["idDocumento"], d["saldoPendiente"]) for d in docs] == [(1, 60), (2, 100)]


def test_documentos_pendientes_incluye_hacienda_y_granos_para_venta(monkeypatch):
    monkeypatch.setattr(documentos, "_ventas_hacienda_pendientes", lambda _: [
        {"tipoDocumento": "VentaHacienda", "fecha": date(2026, 1, 2)},
    ])
    monkeypatch.setattr(documentos, "_ventas_granos_pendientes", lambda _: [
        {"tipoDocumento": "VentaGranos", "fecha": date(2026, 1, 1)},
    ])
    monkeypatch.setattr(documentos, "_alquileres_pendientes", lambda _: [])
    monkeypatch.setattr(documentos, "_pastaje_pendientes", lambda _: [])
    docs = documentos.documentos_pendientes(48, "venta")
    assert [d["tipoDocumento"] for d in docs] == ["VentaGranos", "VentaHacienda"]


def test_sugerencia_fifo_cubre_el_importe_del_movimiento(monkeypatch, compras_pendientes):
    monkeypatch.setattr(sugerencia, "_contacto_fecha_importe", lambda *_: (48, date(2026, 1, 3), -110))
    resultado = sugerencia.sugerir("bna", 1)
    assert [(s["idDocumento"], s["importeSugerido"]) for s in resultado["sugerencias"]] == [(1, 60), (2, 50)]
    assert resultado["saldoSinAsignar"] == 0


def test_sugerir_sin_contacto_conocido_devuelve_vacio(monkeypatch):
    monkeypatch.setattr(sugerencia, "_contacto_fecha_importe", lambda *_: (None, None, None))
    assert sugerencia.sugerir("bna", -1)["sugerencias"] == []


def test_031_movimiento_de_2019_no_sugiere_factura_de_2023(monkeypatch):
    """Causa raíz de 031: el FIFO tomaba facturas años posteriores al pago."""
    from datetime import date

    monkeypatch.setattr(sugerencia, "_contacto_fecha_importe", lambda o, i: (48, date(2019, 4, 11), -42930.0))
    monkeypatch.setattr(sugerencia, "documentos_pendientes", lambda c, t: [
        {"tipoDocumento": "CompraDeuda", "idDocumento": 1, "fecha": date(2023, 5, 1), "saldoPendiente": 255600.0},
        {"tipoDocumento": "CompraDeuda", "idDocumento": 2, "fecha": date(2019, 5, 20), "saldoPendiente": 42930.0}])
    resultado = sugerencia.sugerir("bna", 14980)
    assert [s["idDocumento"] for s in resultado["sugerencias"]] == [2]


def test_031_fecha_coherente_margen_60_dias():
    from datetime import date

    assert sugerencia.fecha_coherente(date(2026, 3, 1), date(2026, 1, 1))
    assert not sugerencia.fecha_coherente(date(2026, 3, 3), date(2026, 1, 1))
