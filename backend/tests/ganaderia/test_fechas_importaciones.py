"""052 T047/T048: fechas como día y helper de importaciones (sin base)."""

from datetime import date, datetime

import pytest

from src.features.ganaderia import fechas, importaciones


def test_fechas_normaliza_a_dia_y_rango_exclusivo():
    assert fechas.normalizar_fecha("31/03/2025") == date(2025, 3, 31)
    assert fechas.normalizar_fecha("2025-03-31T17:42:00") == date(2025, 3, 31)
    assert fechas.normalizar_fecha("31/02/2025") is None
    assert fechas.rango_consulta(date(2025, 3, 1), date(2025, 3, 31)) == (datetime(2025, 3, 1), datetime(2025, 4, 1))
    assert fechas.rango_consulta(date(2025, 3, 1), date(9999, 12, 31))[1] is None
    assert fechas.mes_de_cierre(date(2024, 2, 10)) == (date(2024, 2, 1), date(2024, 2, 29))
    assert fechas.iso("31/03/2025") == "2025-03-31" and fechas.iso("x") is None


def test_huella_reconoce_el_mismo_contenido_aunque_cambie_el_nombre():
    assert importaciones.huella(b"acta") == importaciones.huella(b"acta")
    assert importaciones.huella(b"acta") != importaciones.huella(b"acta ")


def test_emparejar_uno_a_uno_y_fundamentos():
    clave = lambda f: (f["categoria"], f["cabezas"]) if f.get("categoria") and f.get("cabezas") else None
    existentes = [{"categoria": "Vacas", "cabezas": 10}]
    filas = [{"categoria": "Vacas", "cabezas": 10}, {"categoria": "Vacas", "cabezas": 10}, {"categoria": None, "cabezas": 3}]
    r = importaciones.emparejar(filas, existentes, clave)
    assert [f["estado"] for f in r] == ["existente", "nueva", "incompleta"]
    assert all(f["fundamento"] for f in r) and [f["fila"] for f in r] == [1, 2, 3]
    assert importaciones.conteos(r) == {"nuevos": 1, "existentes": 1, "incompletos": 1, "total": 3}


def test_buscar_original_devuelve_respuesta_con_reprocesado(monkeypatch):
    monkeypatch.setattr(importaciones, "fetch_one", lambda *a, **k: {"id": 7, "respuesta": '{"nuevos": 2}'})
    assert importaciones.buscar_original("Acta", "h") == {"nuevos": 2, "idImportacion": 7, "reprocesado": True}
    monkeypatch.setattr(importaciones, "fetch_one", lambda *a, **k: None)
    assert importaciones.buscar_original("Acta", "h") is None
    with pytest.raises(ValueError):
        importaciones.buscar_original("Otro", "h")


def test_statement_registro_guarda_conteos_y_fundamentos():
    filas = importaciones.emparejar([{"a": 1}], [], lambda f: f["a"])
    sql, params = importaciones.statement_registro("Precios", "h" * 64, "marzo.html", filas, {"nuevos": 1}, "sergio")
    assert sql.startswith("INSERT INTO dbo.GanImportacion") and params[3:6] == (1, 0, 0)
