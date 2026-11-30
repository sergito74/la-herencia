"""052 T071/T072: trabajos veterinarios, observados y actas de vacunación. Datos sintéticos y aislados:
sin base real ni red (monkeypatch de la capa de datos)."""

import contextlib
import io

import openpyxl
import pytest

from src.db import connection
from src.features.ganaderia import importaciones, veterinaria


# ---------------------------------------------------------------- T071: validación del trabajo veterinario

def test_crear_trabajo_rechaza_tipo_cabezas_y_resultados(monkeypatch):
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())
    with pytest.raises(ValueError, match="tipo"):
        veterinaria.crear_trabajo({"tipo": "Pedicura", "fecha": "2026-05-01", "cabezas": 10}, "s")
    with pytest.raises(ValueError, match="cabezas"):
        veterinaria.crear_trabajo({"tipo": "Tacto", "fecha": "2026-05-01", "cabezas": 0}, "s")
    with pytest.raises(ValueError, match="fecha"):
        veterinaria.crear_trabajo({"tipo": "Tacto", "cabezas": 5}, "s")
    with pytest.raises(ValueError, match="superar"):
        veterinaria.crear_trabajo({"tipo": "Tacto", "fecha": "2026-05-01", "cabezas": 5,
                                   "resultadoPositivo": 4, "resultadoNegativo": 3}, "s")
    # TEC: un resultado por sí solo tampoco puede superar las cabezas, aunque el otro venga vacío.
    with pytest.raises(ValueError, match="superar"):
        veterinaria.crear_trabajo({"tipo": "Tacto", "fecha": "2026-05-01", "cabezas": 12,
                                   "resultadoPositivo": 20}, "s")
    with pytest.raises(ValueError, match="superar"):
        veterinaria.crear_trabajo({"tipo": "Tacto", "fecha": "2026-05-01", "cabezas": 12,
                                   "resultadoNegativo": 15}, "s")


def test_crear_trabajo_sin_factura_inserta(monkeypatch):
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())
    capturado = {}
    monkeypatch.setattr(connection, "execute_insert_returning_id",
                        lambda sql, params: capturado.update(sql=sql, params=params) or 7)
    i = veterinaria.crear_trabajo({"tipo": "IATF", "fecha": "2026-05-01", "categoria": 11, "cabezas": 120,
                                   "resultadoPositivo": 90, "resultadoNegativo": 30}, "sergio")
    assert i == 7
    assert capturado["params"][:4] == (veterinaria._d("2026-05-01"), "IATF", 11, 120)


def test_crear_trabajo_factura_de_otro_contacto_o_ya_vinculada(monkeypatch):
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())

    def fetch_one_otro(sql, params):
        return {"idContacto": 999}

    monkeypatch.setattr(connection, "fetch_one", fetch_one_otro)
    with pytest.raises(ValueError, match="no es del veterinario"):
        veterinaria.crear_trabajo({"tipo": "Tacto", "fecha": "2026-05-01", "cabezas": 5, "idCompra": 50}, "s")

    llamadas = {"n": 0}

    def fetch_one_vinculada(sql, params):
        llamadas["n"] += 1
        if "IdContacto" in sql:
            return {"idContacto": veterinaria.IDCONTACTO_VETERINARIO}
        return {"x": 1}  # ya existe un trabajo con esa factura

    monkeypatch.setattr(connection, "fetch_one", fetch_one_vinculada)
    with pytest.raises(ValueError, match="ya está vinculada"):
        veterinaria.crear_trabajo({"tipo": "Tacto", "fecha": "2026-05-01", "cabezas": 5, "idCompra": 50}, "s")


# ---------------------------------------------------------------- T071: observados

def test_crear_observado_valida_caravana_motivo_fecha(monkeypatch):
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())
    with pytest.raises(ValueError, match="caravana"):
        veterinaria.crear_observado({"motivo": "Paratuberculosis", "fecha": "2026-05-01"}, "s")
    with pytest.raises(ValueError, match="motivo"):
        veterinaria.crear_observado({"caravana": "123", "fecha": "2026-05-01"}, "s")
    with pytest.raises(ValueError, match="fecha"):
        veterinaria.crear_observado({"caravana": "123", "motivo": "x"}, "s")


# ---------------------------------------------------------------- T072: lectura del acta

_ACTA_COLS = ("Categoria", "Cabezas")


def _acta(filas, cols=_ACTA_COLS, titulo=True) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Acta"
    if titulo:
        ws.append(["Acta de vacunación Oct 2026"])
    ws.append(list(cols))
    for f in filas:
        ws.append(list(f))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_leer_acta_lee_categoria_y_cabezas():
    filas = veterinaria.leer_acta(_acta([("Vacas", 248), ("Toros", 20), ("Terneras Miguel", 70)]))
    assert filas == [{"categoria": "Vacas", "cabezas": 248},
                     {"categoria": "Toros", "cabezas": 20},
                     {"categoria": "Terneras Miguel", "cabezas": 70}]


def test_leer_acta_acepta_encabezado_categoria_con_tilde():
    """TEC-024: el acta real trae «Categoría» con tilde; antes se rechazaba como libro incompatible."""
    filas = veterinaria.leer_acta(_acta([("Vacas", 9)], cols=("Categoría", "Cabezas")))
    assert filas == [{"categoria": "Vacas", "cabezas": 9}]


def test_leer_acta_rechaza_bytes_no_excel_y_libro_incompatible():
    for basura in (b"", b"no soy excel", b"%PDF-1.4 x"):
        with pytest.raises(veterinaria.ActaIncompatible):
            veterinaria.leer_acta(basura)
    with pytest.raises(veterinaria.ActaIncompatible):
        veterinaria.leer_acta(_acta([("Vacas", 1)], cols=("Animal", "Cantidad")))


# ---------------------------------------------------------------- T072: resolución e importación del acta

_CATS = {"vacas": 11, "toros": 12, "terneras miguel": 20}


def _resolucion(monkeypatch, cats=_CATS, existente=None):
    monkeypatch.setattr(veterinaria, "_categorias_por_nombre", lambda: cats)
    monkeypatch.setattr(importaciones, "buscar_original", lambda tipo, h: existente)


def test_importar_acta_vista_previa_marca_estados(monkeypatch):
    _resolucion(monkeypatch)
    r = veterinaria.importar_acta(_acta([("Vacas", 248), ("Desconocida", 5), ("Toros", 0)]),
                                  "2026-10-26", 1, "acta.xlsx", "sergio", confirmar=False)
    assert r["reprocesado"] is False
    # Vacas resuelve con cabezas → nueva; Desconocida no resuelve → incompleta; Toros con 0 cabezas → incompleta
    assert [f["estado"] for f in r["filas"]] == ["nueva", "incompleta", "incompleta"]
    assert r["conteos"] == {"nuevos": 1, "existentes": 0, "incompletos": 2, "total": 3}


def test_importar_acta_vista_previa_no_escribe(monkeypatch):
    _resolucion(monkeypatch)
    monkeypatch.setattr(connection, "execute_write_transaction",
                        lambda stmts: (_ for _ in ()).throw(AssertionError("no debe escribir")))
    r = veterinaria.importar_acta(_acta([("Vacas", 10)]), "2026-10-26", 1, "a.xlsx", "s", confirmar=False)
    assert r["conteos"]["nuevos"] == 1


def test_importar_acta_confirmar_inserta_cabecera_y_detalle(monkeypatch):
    _resolucion(monkeypatch)
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())
    capturado = {}

    def fake_write(stmts):
        capturado["stmts"] = stmts
        # res[0]=idImportacion, res[1]=idActa, luego detalle
        return [100, 200] + [1] * (len(stmts) - 2)

    monkeypatch.setattr(connection, "execute_write_transaction", fake_write)
    r = veterinaria.importar_acta(_acta([("Vacas", 248), ("Toros", 20)]), "2026-10-26", 1, "acta.xlsx", "sergio",
                                  confirmar=True)
    assert r["idImportacion"] == 100 and r["idActa"] == 200
    resueltos = [s(( [100, 200] )) if callable(s) else s for s in capturado["stmts"]]
    sqls = [s[0] for s in resueltos]
    assert any(s.startswith("INSERT INTO dbo.GanImportacion") for s in sqls)
    assert any(s.startswith("INSERT INTO dbo.GanActaVacunacion") for s in sqls)
    assert sum(s.startswith("INSERT INTO dbo.GanActaDetalle") for s in sqls) == 2


def test_importar_acta_persiste_idacta_en_la_respuesta(monkeypatch):
    """TEC-024: la respuesta que queda guardada incluye `idActa`, para que el reintento devuelva la misma referencia."""
    _resolucion(monkeypatch)
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())
    capturado = {}

    def fake_write(stmts):
        res = [100, 200] + [1] * (len(stmts) - 2)
        capturado["resueltos"] = [s(res) if callable(s) else s for s in stmts]
        return res

    monkeypatch.setattr(connection, "execute_write_transaction", fake_write)
    veterinaria.importar_acta(_acta([("Vacas", 248)]), "2026-10-26", 1, "acta.xlsx", "s", confirmar=True)
    updates = [s for s in capturado["resueltos"] if s[0].startswith("UPDATE dbo.GanImportacion")]
    assert len(updates) == 1
    guardado = __import__("json").loads(updates[0][1][0])
    assert guardado["idActa"] == 200 and guardado["idImportacion"] == 100


def test_importar_acta_manual_usa_renglones_y_no_lee_el_archivo(monkeypatch):
    """TEC-024: con renglones tipeados no se lee el PDF/JPEG; se guardan los bytes originales y el tipo de archivo."""
    _resolucion(monkeypatch)
    monkeypatch.setattr(veterinaria, "leer_acta",
                        lambda c: (_ for _ in ()).throw(AssertionError("no debe leer el archivo en modo manual")))
    r = veterinaria.importar_acta(b"%PDF-1.4 escaneado", "2026-10-26", 1, "acta.pdf", "s", confirmar=False,
                                  renglones=[{"categoria": "Vacas", "cabezas": 248}, {"categoria": "Toros", "cabezas": 0}],
                                  tipo_archivo="pdf")
    assert r["tipoArchivo"] == "pdf"
    assert [f["estado"] for f in r["filas"]] == ["nueva", "incompleta"]


def test_importar_acta_sin_filas_validas_no_registra(monkeypatch):
    """TEC-024: no se registra un acta sin ninguna categoría con cabezas (todo incompleto)."""
    _resolucion(monkeypatch)
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())
    monkeypatch.setattr(connection, "execute_write_transaction",
                        lambda stmts: (_ for _ in ()).throw(AssertionError("no debe escribir sin filas válidas")))
    with pytest.raises(ValueError, match="ninguna categoría"):
        veterinaria.importar_acta(b"%PDF x", "2026-10-26", 1, "acta.pdf", "s", confirmar=True,
                                  renglones=[{"categoria": "Desconocida", "cabezas": 5}], tipo_archivo="pdf")


def test_importar_acta_reprocesado_devuelve_original(monkeypatch):
    original = {"fecha": "2026-10-26", "conteos": {"nuevos": 2}, "filas": [{"estado": "nueva"}],
                "idImportacion": 5, "reprocesado": True}
    _resolucion(monkeypatch, existente=original)
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())
    monkeypatch.setattr(connection, "execute_write_transaction",
                        lambda stmts: (_ for _ in ()).throw(AssertionError("ya importada, no escribe")))
    r = veterinaria.importar_acta(_acta([("Vacas", 10)]), "2026-10-26", 1, "a.xlsx", "s", confirmar=True)
    assert r == original


# ---------------------------------------------------------------- T072: control acta vs existencia teórica

def test_diferencias_acta_solo_las_que_no_coinciden():
    detalle = [{"idCategoria": 11, "categoria": "Vacas", "cabezas": 248},
               {"idCategoria": 12, "categoria": "Toros", "cabezas": 20}]
    # Teórica: vacas 250 (difiere), toros 20 (coincide → no aparece)
    difs = veterinaria._diferencias_acta(detalle, {11: 250, 12: 20})
    assert len(difs) == 1
    assert difs[0]["idCategoria"] == 11 and difs[0]["cabezasActa"] == 248
    assert difs[0]["cabezasTeorica"] == 250 and difs[0]["diferencia"] == -2
