"""Un PDF del Galicia (crédito vacío) no vuelve a cargar lo que ya entró por Excel (crédito 0)."""
from datetime import date, datetime

from src.features.tesoreria import confirmacion_carga as cc


def test_pdf_con_credito_vacio_empareja_con_excel_por_saldo(monkeypatch):
    existentes = [{"fecha": datetime(2026, 11, 11), "debitos": 1912280.92, "creditos": 0.0, "descripcion": "Trf Inmed Proveed",
                   "numeroComprobante": 64575063, "saldo": 5301292.89, "formato": "excel"}]
    monkeypatch.setattr(cc, "_existentes_del_rango", lambda banco, movs: existentes)
    pdf = [{"fecha": date(2026, 11, 11), "descripcion": "Trf Inmed Proveed", "debitos": 1912280.92, "creditos": None,
            "saldo": 5301292.89, "numeroComprobante": None}]
    assert cc.emparejar("galicia", pdf, "pdf", "CC79883834")[0]["estado"] == "omitido"
