"""056: Valores propios desde la carpeta de cheques."""
from datetime import date, timedelta

from src.features.tesoreria import cheques_entregados as ce


def _fila(**k):
    base = {"tipo": "emitido", "numero": "1", "importe": 100, "fechaEntrega": None, "estimada": 0, "fechaPago": None,
            "beneficiario": "X", "cuit": None, "descripcion": None, "documento": None, "importeUsd": None,
            "estadoBanco": "Emitido", "mov": None, "fechaDebito": None}
    return {**base, **k}


def test_estados(monkeypatch):
    hoy = date.today()
    filas = [_fila(mov=5, fechaDebito=str(hoy)), _fila(fechaPago=str(hoy + timedelta(days=3))),
             _fila(fechaPago=str(hoy - timedelta(days=20))), _fila(fechaPago="2022-01-01"),
             _fila(tipo="endoso"), _fila(estadoBanco="Anulado")]
    monkeypatch.setattr(ce, "fetch_all", lambda sql, p=(): [] if "Contactos" in sql else filas)
    r = ce.listar()
    assert [i["estado"] for i in r["items"]] == ["Debitado", "A debitar", "Demorado", "Sin débito identificado",
                                                  "Endosado", "Anulado"]
    assert r["cantidadADebitar"] == 1
    assert [i["estado"] for i in ce.listar(pendientes=True)["items"]] == ["A debitar", "Demorado"]


def test_lectura_vacia_no_borra(monkeypatch, tmp_path):
    monkeypatch.setattr(ce, "RAIZ", tmp_path)
    monkeypatch.setattr(ce, "_firma", lambda r: (1,))
    monkeypatch.setattr(ce, "armar", lambda: ([], ["x.pdf"], {}))
    monkeypatch.setattr(ce, "grabar", lambda f: (_ for _ in ()).throw(AssertionError("no debe grabar")))
    assert ce.actualizar(forzar=True)["cheques"] == 0
