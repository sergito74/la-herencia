from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace

import pytest

from src.features.tarjetas_resumenes import importacion


@pytest.fixture
def resumen(monkeypatch):
    class Pdf:
        pages = [SimpleNamespace(extract_text=lambda: "Resumen Nº VI123 Galicia Giamigli")]

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(importacion.pdfplumber, "open", lambda _: Pdf())
    datos = {
        "codigo": "VI123",
        "cierre": datetime(2026, 11, 28),
        "vencimiento": datetime(2026, 12, 5),
        "cargos": {"ImpuestoSellos": Decimal("5"), "IVA21": Decimal("0")},
        "lineas": [{"fechaCompra": datetime(2026, 11, 10), "detalle": "WAGEN",
                    "importe": Decimal("100"), "cuota": None}],
        "totalPagar": Decimal("105"),
    }
    monkeypatch.setattr(importacion.visa_galicia, "leer", lambda _: datos)
    return datos


@pytest.mark.parametrize(("cantidad", "documento"), [(0, None), (1, "A-1"), (2, None)])
def test_precarga_documento_solo_ante_coincidencia_unica(resumen, monkeypatch, cantidad, documento):
    compra = {"fecha": date(2026, 11, 10), "moneda": "Pesos", "importePesos": 100,
              "saldoPendiente": 100, "numeroDocumento": "A-1", "vinculosPrevios": 0}
    monkeypatch.setattr(importacion.repository, "get_documentos_candidatos",
                        lambda *args: [dict(compra, idCompra=i) for i in range(cantidad)])

    vista = importacion.previsualizar_pdf(b"%PDF-sintetico")

    assert vista.impuestoSellos == 5
    assert "iva21" in vista.model_fields_set
    assert vista.lineas[0].nroDocumento == documento


def test_rechaza_total_distinto_antes_de_consultar_compras(resumen, monkeypatch):
    resumen["totalPagar"] = Decimal("104")
    monkeypatch.setattr(importacion.repository, "get_documentos_candidatos",
                        lambda *args: pytest.fail("No debe consultar Compras"))
    with pytest.raises(ValueError, match="no coinciden"):
        importacion.previsualizar_pdf(b"%PDF-sintetico")


def test_deja_sin_asignar_compra_repetida_en_dos_consumos(resumen, monkeypatch):
    resumen["lineas"].append(dict(resumen["lineas"][0]))
    resumen["totalPagar"] = Decimal("205")
    monkeypatch.setattr(importacion.repository, "get_documentos_candidatos", lambda *args: [{
        "idCompra": 1, "fecha": date(2026, 11, 10), "moneda": "Pesos", "importePesos": 100,
        "saldoPendiente": 100, "numeroDocumento": "A-1", "vinculosPrevios": 0,
    }])

    vista = importacion.previsualizar_pdf(b"%PDF-sintetico")

    assert [linea.nroDocumento for linea in vista.lineas] == [None, None]
