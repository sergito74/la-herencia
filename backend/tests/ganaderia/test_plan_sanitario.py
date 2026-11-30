"""052 T066: plan sanitario por ejercicio/categoría/mes/producto/obligatoriedad, campañas oficiales e
importación del Plan Sanitario Valorizado. Todo con datos sintéticos y aislados: sin base real ni red.
"""

import contextlib
import io

import openpyxl
import pytest

from src.db import connection
from src.features.ganaderia import importaciones, sanidad


# ---------------------------------------------------------------- helpers de los campos sueltos

def test_mes_desde_numero_y_nombre():
    assert sanidad._mes(4) == 4
    assert sanidad._mes("Abril") == 4
    assert sanidad._mes("setiembre") == 9
    assert sanidad._mes(0) is None and sanidad._mes(13) is None
    assert sanidad._mes("cualquiera") is None and sanidad._mes(None) is None
    assert sanidad._mes(True) is None


# ---------------------------------------------------------------- lectura del Excel sintético (TEC-019)
#
# Fixture fiel al layout real: tres solapas relacionadas por el IdProducto *interno del libro*.
#   · PlanAplicacionSanitario → Producto, IdProducto, MesNum, Categoria, AplicacionesMes, Referencia
#   · DosisPorCategoria       → Producto, IdProducto, Categoria, DosisPorAnimal
#   · ProductosSanitarios     → IdProducto, Producto, NombreComercial, Unidad, PrincipioActivo, UsoSanitario,
#                               TipoConcepto, PrecioUSD

_PLAN_COLS = ("Producto", "IdProducto", "MesNum", "Categoria", "AplicacionesMes", "Referencia")
_DOSIS_COLS = ("Producto", "IdProducto", "Categoria", "DosisPorAnimal")
_PROD_COLS = ("IdProducto", "Producto", "NombreComercial", "Unidad", "PrincipioActivo",
              "UsoSanitario", "TipoConcepto", "PrecioUSD")


def _libro(plan, dosis, productos, plan_cols=_PLAN_COLS, con_auxiliares=True) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "PlanAplicacionSanitario"
    ws.append(["Plan Sanitario Valorizado 2026"])  # título antes del encabezado, se saltea
    ws.append(list(plan_cols))
    for f in plan:
        ws.append(list(f))
    if con_auxiliares:
        wd = wb.create_sheet("DosisPorCategoria")
        wd.append(list(_DOSIS_COLS))
        for f in dosis:
            wd.append(list(f))
        wp = wb.create_sheet("ProductosSanitarios")
        wp.append(list(_PROD_COLS))
        for f in productos:
            wp.append(list(f))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# Catálogo sintético reutilizable: 4 conceptos (Producto, Insumo, Servicio) + 1 Producto sin dosis cruzada.
_PLAN = [
    ("Aftosa", 10, "Abril", "Vacas", 1, "ref-A"),       # Producto, cruza → dosis 2
    ("Mancha", 11, "Mayo", "Terneros", 2, ""),           # Insumo, cruza, frecuencia 2 → dosis mensual 3.0
    ("Revisación", 20, "Junio", "Vacas", 1, "arancel"),  # Servicio: no se carga
    ("Carbunclo", 12, "Julio", "Toros", 1, ""),          # Producto pero sin dosis cruzada → incompleta
]
_DOSIS = [
    ("Aftosa", 10, "Vacas", 2),
    ("Mancha", 11, "Terneros", 1.5),
]
_PRODUCTOS = [
    (10, "Aftosa", "Aftogan", "ml", "pa", "si", "Producto", 1.0),
    (11, "Mancha", "Manchagan", "cc", "pa", "si", "Insumo", 0.5),
    (20, "Revisación", "", "", "", "no", "Servicio", 3.0),
    (12, "Carbunclo", "Carbugan", "ml", "pa", "si", "Producto", 2.0),
]


def test_leer_plan_valorizado_cruza_dosis_y_conserva_frecuencia():
    filas = sanidad.leer_plan_valorizado(_libro(_PLAN, _DOSIS, _PRODUCTOS))
    assert len(filas) == 4
    aftosa, mancha, servicio, sin_dosis = filas
    assert aftosa["producto"] == "Aftosa" and aftosa["idLibro"] == 10 and aftosa["mes"] == 4
    assert aftosa["dosisPorAnimal"] == 2.0 and aftosa["aplicacionesMes"] == 1
    assert aftosa["dosisPorCabeza"] == 2.0 and aftosa["cargable"] is True and aftosa["obligatoria"] is False
    # frecuencia 2 conservada: dosis mensual total = 1.5 × 2
    assert mancha["aplicacionesMes"] == 2 and mancha["dosisPorAnimal"] == 1.5
    assert mancha["dosisPorCabeza"] == 3.0 and mancha["cargable"] is True
    # servicio: no se carga como dosis
    assert servicio["tipoConcepto"] == "servicio" and servicio["cargable"] is False
    # producto sin cruce: sin dosis
    assert sin_dosis["cargable"] is True and sin_dosis["dosisPorAnimal"] is None
    assert sin_dosis["dosisPorCabeza"] is None


def test_leer_plan_valorizado_rechaza_bytes_que_no_son_excel():
    # Bytes que no son un .xlsx (openpyxl: BadZipFile / InvalidFileException) → error de negocio (422), no 500.
    for basura in (b"", b"no soy un excel", b"%PDF-1.4 cualquier cosa"):
        with pytest.raises(sanidad.PlanValorizadoIncompatible):
            sanidad.leer_plan_valorizado(basura)


def test_leer_plan_valorizado_frecuencia_ausente_o_invalida_no_se_inventa():
    # AplicacionesMes vacío, 0, negativo o no numérico → frecuencia None y sin dosis mensual (no se asume 1).
    plan = [("Aftosa", 10, "Abril", "Vacas", None, ""),   # ausente
            ("Aftosa", 10, "Abril", "Vacas", 0, ""),       # cero
            ("Aftosa", 10, "Abril", "Vacas", -2, ""),      # negativa
            ("Aftosa", 10, "Abril", "Vacas", "x", "")]     # no numérica
    filas = sanidad.leer_plan_valorizado(_libro(plan, _DOSIS, _PRODUCTOS))
    for f in filas:
        assert f["aplicacionesMes"] is None
        assert f["dosisPorAnimal"] == 2.0  # la dosis por animal cruza, pero sin frecuencia no se valoriza
        assert f["dosisPorCabeza"] is None


def test_leer_plan_valorizado_dosis_no_positiva_o_no_finita_queda_sin_dosis():
    plan = [("Aftosa", 10, "Abril", "Vacas", 1, "")]
    for mala in (0, -1.5, float("inf"), float("nan"), "no"):
        filas = sanidad.leer_plan_valorizado(_libro(plan, [("Aftosa", 10, "Vacas", mala)], _PRODUCTOS))
        assert filas[0]["dosisPorAnimal"] is None and filas[0]["dosisPorCabeza"] is None


def test_leer_plan_valorizado_rechaza_libro_incompatible():
    # Un libro con otra estructura (sin la solapa del plan) se rechaza, no devuelve 0 filas.
    wb = openpyxl.Workbook()
    wb.active.title = "Otra cosa"
    wb.active.append(["a", "b", "c"])
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(sanidad.PlanValorizadoIncompatible):
        sanidad.leer_plan_valorizado(buf.getvalue())
    # También si la solapa existe pero le faltan columnas.
    malo = _libro([("x", 1, "Abril", "Vacas", 1, "")], [], [],
                  plan_cols=("Producto", "Mes", "Categoria"))
    with pytest.raises(sanidad.PlanValorizadoIncompatible):
        sanidad.leer_plan_valorizado(malo)


# ---------------------------------------------------------------- resolución e importación

_CATS = {"vacas": 1, "terneros": 2, "toros": 3}
_PRODS = {"aftosa": 50, "mancha": 51, "carbunclo": 52, "revisación": 53}
# Unidad del catálogo de cada producto resuelto, igual a la del libro en _PRODUCTOS (en real, un producto
# sanitario siempre tiene unidad cargada: `guardar_producto` la exige). Un test puede pasar su propio mapa
# para forzar unidades distintas o sin declarar (TEC-022).
_UNIDADES = {50: "ml", 51: "cc", 52: "ml", 53: "ml"}


def _resolucion(monkeypatch, cats, prods, existentes=(), unidades=None):
    monkeypatch.setattr(sanidad, "_categorias_por_nombre", lambda: cats)
    monkeypatch.setattr(sanidad, "_productos_sanitarios_por_nombre", lambda: prods)
    monkeypatch.setattr(sanidad, "_unidades_producto_sanitario",
                        lambda: dict(_UNIDADES if unidades is None else unidades))
    monkeypatch.setattr(sanidad, "_plan_claves", lambda ej: list(existentes))


def test_importar_plan_vista_previa_marca_estados_y_fundamentos(monkeypatch):
    # Aftosa nueva; Mancha ya cargada; Revisación servicio (no carga); Carbunclo sin dosis.
    contenido = _libro(_PLAN, _DOSIS, _PRODUCTOS)
    _resolucion(monkeypatch, _CATS, _PRODS,
                existentes=[{"idCategoria": 2, "mes": 5, "idProducto": 51}])
    monkeypatch.setattr(importaciones, "buscar_original", lambda tipo, h: None)

    r = sanidad.importar_plan(2025, contenido, "plan.xlsx", "sergio", confirmar=False)
    assert r["reprocesado"] is False
    assert [f["estado"] for f in r["filas"]] == ["nueva", "existente", "incompleta", "incompleta"]
    assert r["conteos"] == {"nuevos": 1, "existentes": 1, "incompletos": 2, "total": 4}
    assert "no se carga como dosis" in r["filas"][2]["fundamento"]
    assert "Sin dosis" in r["filas"][3]["fundamento"]


def test_importar_plan_vista_previa_no_escribe(monkeypatch):
    contenido = _libro(_PLAN, _DOSIS, _PRODUCTOS)
    _resolucion(monkeypatch, _CATS, _PRODS)
    monkeypatch.setattr(importaciones, "buscar_original", lambda tipo, h: None)

    def no_escribir(stmts):
        raise AssertionError("la vista previa no debe escribir")

    monkeypatch.setattr(connection, "execute_write_transaction", no_escribir)
    r = sanidad.importar_plan(2025, contenido, "plan.xlsx", "sergio", confirmar=False)
    assert r["conteos"]["nuevos"] == 2  # Aftosa y Mancha (sin plan previo)


def test_importar_plan_confirmar_inserta_solo_las_nuevas(monkeypatch):
    contenido = _libro(_PLAN, _DOSIS, _PRODUCTOS)
    _resolucion(monkeypatch, _CATS, _PRODS,
                existentes=[{"idCategoria": 2, "mes": 5, "idProducto": 51}])  # Mancha ya cargada
    monkeypatch.setattr(importaciones, "buscar_original", lambda tipo, h: None)
    monkeypatch.setattr(connection, "ganaderia_transaction",
                        lambda *a, **k: contextlib.nullcontext())

    capturado = {}

    def fake_write(stmts):
        capturado["stmts"] = stmts
        return [99] + [1] * (len(stmts) - 1)

    monkeypatch.setattr(connection, "execute_write_transaction", fake_write)

    r = sanidad.importar_plan(2025, contenido, "plan.xlsx", "sergio", confirmar=True)
    assert r["idImportacion"] == 99 and r["reprocesado"] is False
    assert r["conteos"] == {"nuevos": 1, "existentes": 1, "incompletos": 2, "total": 4}
    inserts = [s for s in capturado["stmts"] if not callable(s)
               and s[0].startswith("INSERT INTO dbo.GanPlanSanitario")]
    assert len(inserts) == 1
    # Aftosa (cat vacas=1, abril=4, prod 50), dosis 2.0, Obligatoria 0 (la Referencia no la prueba)
    assert inserts[0][1] == (2025, 1, 4, 50, 2.0, 0, "sergio")


def test_importar_plan_reprocesado_devuelve_la_respuesta_original_con_filas(monkeypatch):
    contenido = _libro(_PLAN, _DOSIS, _PRODUCTOS)
    _resolucion(monkeypatch, _CATS, _PRODS)
    original = {"ejercicio": 2025, "conteos": {"nuevos": 2}, "filas": [{"estado": "nueva"}],
                "idImportacion": 7, "reprocesado": True}
    monkeypatch.setattr(importaciones, "buscar_original", lambda tipo, h: original)
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())

    def no_escribir(stmts):
        raise AssertionError("un archivo ya importado no debe escribir de nuevo")

    monkeypatch.setattr(connection, "execute_write_transaction", no_escribir)
    r = sanidad.importar_plan(2025, contenido, "plan.xlsx", "sergio", confirmar=True)
    assert r == original and "filas" in r  # respuesta original completa, con filas


def test_importar_plan_huella_distingue_ejercicio(monkeypatch):
    # El mismo archivo en otro ejercicio no se confunde: la huella consultada es distinta.
    contenido = _libro(_PLAN, _DOSIS, _PRODUCTOS)
    _resolucion(monkeypatch, _CATS, _PRODS)
    vistas = []
    monkeypatch.setattr(importaciones, "buscar_original", lambda tipo, h: vistas.append(h) or None)
    sanidad.importar_plan(2025, contenido, "plan.xlsx", "sergio", confirmar=False)
    sanidad.importar_plan(2026, contenido, "plan.xlsx", "sergio", confirmar=False)
    assert vistas[0] != vistas[1]


def test_importar_plan_claves_repetidas_en_el_archivo(monkeypatch):
    _resolucion(monkeypatch, _CATS, _PRODS)
    monkeypatch.setattr(importaciones, "buscar_original", lambda tipo, h: None)
    prod = [(10, "Aftosa", "Aftogan", "ml", "pa", "si", "Producto", 1.0)]

    # Repetida con los mismos datos: se carga una sola vez (la copia pasa a «existente»).
    dup = _libro([("Aftosa", 10, "Abril", "Vacas", 1, ""),
                  ("Aftosa", 10, "Abril", "Vacas", 1, "")],
                 [("Aftosa", 10, "Vacas", 2)], prod)
    r = sanidad.importar_plan(2025, dup, "plan.xlsx", "sergio", confirmar=False)
    assert [f["estado"] for f in r["filas"]] == ["nueva", "existente"]
    assert r["conteos"] == {"nuevos": 1, "existentes": 1, "incompletos": 0, "total": 2}

    # Misma clave con dosis distinta: conflicto, ambas quedan «incompleta» (no se decide cuál vale).
    conf = _libro([("Aftosa", 10, "Abril", "Vacas", 1, ""),
                   ("Aftosa", 10, "Abril", "Vacas", 2, "")],   # frecuencia 2 → dosis mensual distinta
                  [("Aftosa", 10, "Vacas", 2)], prod)
    r = sanidad.importar_plan(2025, conf, "plan.xlsx", "sergio", confirmar=False)
    assert [f["estado"] for f in r["filas"]] == ["incompleta", "incompleta"]
    assert all("dosis distinta" in f["fundamento"] for f in r["filas"])


def test_unicos_por_nombre_deja_sin_asignar_los_ambiguos():
    # Un nombre con un solo id se asigna; con dos ids distintos queda sin asignación (no se pisa ni se elige).
    m = sanidad._unicos_por_nombre([("Aftosa", 10), ("Mancha", 11), ("Mancha", 12), (None, 99), ("", 98)])
    assert m == {"aftosa": 10}
    # El id repetido para el mismo nombre no lo vuelve ambiguo.
    assert sanidad._unicos_por_nombre([("Aftosa", 10), ("aftosa", 10)]) == {"aftosa": 10}


def test_importar_plan_producto_con_nombre_ambiguo_queda_incompleta(monkeypatch):
    # «Aftosa» coincide con dos productos sanitarios: _unicos_por_nombre no la asigna → fila incompleta.
    contenido = _libro([("Aftosa", 10, "Abril", "Vacas", 1, "")],
                       [("Aftosa", 10, "Vacas", 2)],
                       [(10, "Aftosa", "Aftogan", "ml", "pa", "si", "Producto", 1.0)])
    monkeypatch.setattr(sanidad, "_categorias_por_nombre", lambda: _CATS)
    monkeypatch.setattr(sanidad, "_productos_sanitarios_por_nombre",
                        lambda: sanidad._unicos_por_nombre([("Aftosa", 50), ("Aftosa", 55)]))
    monkeypatch.setattr(sanidad, "_unidades_producto_sanitario", lambda: {})
    monkeypatch.setattr(sanidad, "_plan_claves", lambda ej: [])
    monkeypatch.setattr(importaciones, "buscar_original", lambda tipo, h: None)

    r = sanidad.importar_plan(2025, contenido, "plan.xlsx", "sergio", confirmar=False)
    assert r["filas"][0]["estado"] == "incompleta"
    assert "no coincide" in r["filas"][0]["fundamento"]


# ---------------------------------------------------------------- TEC-022: unidades sin equivalencia inventada

def test_unidades_compatibles_no_inventa_equivalencias():
    # Coinciden normalizadas (mayúsculas/espacios) → compatibles; distintas → no (ml ≠ cc, no se convierte).
    assert sanidad._unidades_compatibles({"unidad": "ml", "unidadCatalogo": "ML"})
    assert sanidad._unidades_compatibles({"unidad": " ml ", "unidadCatalogo": "ml"})
    assert not sanidad._unidades_compatibles({"unidad": "ml", "unidadCatalogo": "cc"})


def test_unidades_compatibles_fila_de_archivo_sin_unidad_declarada_es_incompatible():
    # TEC-022: una fila del archivo trae SIEMPRE los dos campos (aunque sean None). Si falta la unidad en
    # cualquiera de los dos orígenes, no se sabe en qué unidad está la dosis → no compatible (quedará «incompleta»).
    assert not sanidad._unidades_compatibles({"unidad": "ml", "unidadCatalogo": None})
    assert not sanidad._unidades_compatibles({"unidad": None, "unidadCatalogo": "ml"})
    assert not sanidad._unidades_compatibles({"unidad": None, "unidadCatalogo": None})
    assert not sanidad._unidades_compatibles({"unidad": "  ", "unidadCatalogo": "ml"})  # vacía = sin declarar


def test_unidades_compatibles_clave_de_plan_vigente_pasa_sin_unidad():
    # Las claves del plan vigente (`_plan_claves`) no traen los campos unidad/unidadCatalogo: no se les aplica
    # el control, siguen siendo válidas.
    assert sanidad._unidades_compatibles({})
    assert sanidad._unidades_compatibles({"idCategoria": 1, "mes": 4, "idProducto": 50,
                                          "dosisPorCabeza": 2.0, "obligatoria": False})


def test_importar_plan_unidad_incompatible_queda_incompleta(monkeypatch):
    # TEC-022: la unidad del libro (ml) no coincide con la del catálogo (cc): no se valoriza, queda incompleta.
    contenido = _libro([("Aftosa", 10, "Abril", "Vacas", 1, "")],
                       [("Aftosa", 10, "Vacas", 2)],
                       [(10, "Aftosa", "Aftogan", "ml", "pa", "si", "Producto", 1.0)])
    _resolucion(monkeypatch, _CATS, {"aftosa": 50}, unidades={50: "cc"})
    monkeypatch.setattr(importaciones, "buscar_original", lambda tipo, h: None)

    r = sanidad.importar_plan(2025, contenido, "plan.xlsx", "sergio", confirmar=False)
    assert r["filas"][0]["estado"] == "incompleta"
    assert "unidad" in r["filas"][0]["fundamento"].lower()
    assert r["conteos"]["incompletos"] == 1 and r["conteos"]["nuevos"] == 0

    # Misma unidad (normalizada, ML vs ml): no se bloquea por unidad, la fila es «nueva».
    _resolucion(monkeypatch, _CATS, {"aftosa": 50}, unidades={50: "ML"})
    r = sanidad.importar_plan(2025, contenido, "plan.xlsx", "sergio", confirmar=False)
    assert r["filas"][0]["estado"] == "nueva"


def test_importar_plan_unidad_sin_declarar_queda_incompleta(monkeypatch):
    # TEC-022: la unidad sin declarar en cualquiera de los dos orígenes deja la fila «incompleta» (no se sabe
    # en qué unidad está la dosis), no se valoriza. Acá el producto del catálogo no tiene unidad cargada.
    contenido = _libro([("Aftosa", 10, "Abril", "Vacas", 1, "")],
                       [("Aftosa", 10, "Vacas", 2)],
                       [(10, "Aftosa", "Aftogan", "ml", "pa", "si", "Producto", 1.0)])
    _resolucion(monkeypatch, _CATS, {"aftosa": 50}, unidades={50: None})
    monkeypatch.setattr(importaciones, "buscar_original", lambda tipo, h: None)
    r = sanidad.importar_plan(2025, contenido, "plan.xlsx", "sergio", confirmar=False)
    assert r["filas"][0]["estado"] == "incompleta"
    assert "falta la unidad" in r["filas"][0]["fundamento"].lower()
    assert r["conteos"]["incompletos"] == 1 and r["conteos"]["nuevos"] == 0

    # Y la del libro sin declarar (Unidad vacía en ProductosSanitarios), con la del catálogo presente: igual queda.
    sin_libro = _libro([("Aftosa", 10, "Abril", "Vacas", 1, "")],
                       [("Aftosa", 10, "Vacas", 2)],
                       [(10, "Aftosa", "Aftogan", "", "pa", "si", "Producto", 1.0)])
    _resolucion(monkeypatch, _CATS, {"aftosa": 50}, unidades={50: "ml"})
    r = sanidad.importar_plan(2025, sin_libro, "plan.xlsx", "sergio", confirmar=False)
    assert r["filas"][0]["estado"] == "incompleta"
    assert "falta la unidad" in r["filas"][0]["fundamento"].lower()


def test_importar_plan_identidad_existente_con_otra_dosis_es_conflicto(monkeypatch):
    # Aftosa ya está en el plan (cat 1, abril, prod 50) pero con dosis 9.0: la fila del archivo (dosis 2.0) no
    # se toma como «ya cargada», se marca conflicto y NO reemplaza el valor vigente.
    contenido = _libro([("Aftosa", 10, "Abril", "Vacas", 1, "")],
                       [("Aftosa", 10, "Vacas", 2)],
                       [(10, "Aftosa", "Aftogan", "ml", "pa", "si", "Producto", 1.0)])
    _resolucion(monkeypatch, _CATS, _PRODS,
                existentes=[{"idCategoria": 1, "mes": 4, "idProducto": 50,
                             "dosisPorCabeza": 9.0, "obligatoria": False}])
    monkeypatch.setattr(importaciones, "buscar_original", lambda tipo, h: None)

    r = sanidad.importar_plan(2025, contenido, "plan.xlsx", "sergio", confirmar=False)
    assert r["filas"][0]["estado"] == "incompleta"
    assert "otra dosis" in r["filas"][0]["fundamento"]
    assert r["conteos"]["incompletos"] == 1 and r["conteos"]["existentes"] == 0

    # Misma dosis/obligatoriedad: sí es «existente» (no hay conflicto).
    _resolucion(monkeypatch, _CATS, _PRODS,
                existentes=[{"idCategoria": 1, "mes": 4, "idProducto": 50,
                             "dosisPorCabeza": 2.0, "obligatoria": False}])
    r = sanidad.importar_plan(2025, contenido, "plan.xlsx", "sergio", confirmar=False)
    assert r["filas"][0]["estado"] == "existente"


# ---------------------------------------------------------------- R14: carencia del producto (guardar_producto)

def _producto_base():
    return {"tipo": "vacuna", "dosisPorCabeza": 2, "unidadDosis": "ml"}


def _mock_guardar_producto(monkeypatch):
    """Deja pasar las validaciones previas (catálogo) y no escribe de verdad."""
    from src.features.remitos import catalogo

    monkeypatch.setattr(catalogo, "existe_producto", lambda i: True)
    capt = {}

    def _write(sql, params=None):
        capt["ultimo"] = (sql, params)
        return 1  # «1 fila actualizada» → el UPDATE basta, no cae al INSERT

    monkeypatch.setattr(connection, "execute_write", _write)
    return capt


def test_guardar_producto_exige_fuente_de_carencia_incluido_cero(monkeypatch):
    _mock_guardar_producto(monkeypatch)
    # Carencia informada (incluido 0, que afirma «sin retiro») sin fuente → error, no se escribe.
    for valor in (30, 0, "0"):
        with pytest.raises(ValueError, match="fuente"):
            sanidad.guardar_producto(5, {**_producto_base(), "carenciaDias": valor}, "sergio")


def test_guardar_producto_rechaza_carencia_negativa(monkeypatch):
    _mock_guardar_producto(monkeypatch)
    with pytest.raises(ValueError, match="negativa"):
        sanidad.guardar_producto(5, {**_producto_base(), "carenciaDias": -1,
                                     "fuenteCarencia": "prospecto"}, "sergio")


def test_guardar_producto_acepta_carencia_con_fuente_y_sin_carencia(monkeypatch):
    capt = _mock_guardar_producto(monkeypatch)
    # Sin carencia informada: no exige fuente.
    sanidad.guardar_producto(5, _producto_base(), "sergio")
    assert capt["ultimo"][1][3] is None  # CarenciaDias
    # Carencia 0 + fuente: se guarda el 0 con su respaldo.
    sanidad.guardar_producto(5, {**_producto_base(), "carenciaDias": 0, "fuenteCarencia": "marbete"}, "sergio")
    sql, params = capt["ultimo"]
    assert params[3] == 0 and params[4] == "marbete"


# ---------------------------------------------------------------- guardar plan y campañas (PUT)

def test_guardar_plan_rechaza_mes_dosis_categoria_producto_y_periodo():
    with pytest.raises(ValueError, match="mes"):
        sanidad.guardar_plan(2025, {"renglones": [{"idCategoria": 1, "mes": 0, "idProducto": 5,
                                                   "dosisPorCabeza": 1}]}, "s")
    with pytest.raises(ValueError, match="dosis"):
        sanidad.guardar_plan(2025, {"renglones": [{"idCategoria": 1, "mes": 4, "idProducto": 5,
                                                   "dosisPorCabeza": 0}]}, "s")
    with pytest.raises(ValueError, match="categoría"):
        sanidad.guardar_plan(2025, {"renglones": [{"mes": 4, "idProducto": 5, "dosisPorCabeza": 1}]}, "s")
    with pytest.raises(ValueError, match="producto"):
        sanidad.guardar_plan(2025, {"renglones": [{"idCategoria": 1, "mes": 4, "dosisPorCabeza": 1}]}, "s")
    with pytest.raises(ValueError, match="período"):
        sanidad.guardar_plan(2025, {"campanias": [{"periodo": "verano", "desde": "2025-04-01",
                                                   "hasta": "2025-04-30"}]}, "s")
    with pytest.raises(ValueError, match="posterior"):
        sanidad.guardar_plan(2025, {"campanias": [{"periodo": "otoño", "desde": "2025-04-30",
                                                   "hasta": "2025-04-01"}]}, "s")


def test_guardar_plan_reemplaza_en_una_transaccion(monkeypatch):
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())
    capturado = {}
    monkeypatch.setattr(connection, "execute_write_transaction",
                        lambda stmts: capturado.setdefault("stmts", stmts) or [1] * len(stmts))

    r = sanidad.guardar_plan(2025, {
        "renglones": [{"idCategoria": 1, "mes": 4, "idProducto": 50, "dosisPorCabeza": 2, "obligatoria": True}],
        "campanias": [{"periodo": "otoño", "desde": "2025-04-01", "hasta": "2025-05-31"}],
    }, "sergio")
    assert r == {"ok": True, "renglones": 1, "campanias": 1}
    sqls = [s[0] for s in capturado["stmts"]]
    assert sqls[0].startswith("DELETE FROM dbo.GanPlanSanitario")
    assert sqls[1].startswith("DELETE FROM dbo.GanCampaniaOficial")
    assert any(s.startswith("INSERT INTO dbo.GanPlanSanitario") for s in sqls)
    assert any(s.startswith("INSERT INTO dbo.GanCampaniaOficial") for s in sqls)


# ---------------------------------------------------------------- T069: requerimiento de dosis (helper puro)

_PLAN_ROWS = [
    {"idCategoria": 1, "categoria": "Vacas", "mes": 4, "idProducto": 10, "producto": "Aftosa",
     "dosisPorCabeza": 2.0, "obligatoria": True},
    {"idCategoria": 2, "categoria": "Terneros", "mes": 4, "idProducto": 10, "producto": "Aftosa",
     "dosisPorCabeza": 2.0, "obligatoria": True},
    {"idCategoria": 1, "categoria": "Vacas", "mes": 11, "idProducto": 20, "producto": "Mancha",
     "dosisPorCabeza": 1.0, "obligatoria": False},
]


def test_requerimiento_agrupa_por_producto_y_resta_frascos():
    cabezas = {1: 100, 2: 50}
    disponibles = {10: 120.0}  # frascos no vencidos del producto 10
    unidades = {10: "ml", 20: "cc"}
    renglones = sanidad._requerimiento(cabezas, _PLAN_ROWS, disponibles, unidades)
    por_prod = {r["idProducto"]: r for r in renglones}
    # Aftosa: (100 + 50) * 2 = 300 necesarias, 120 disponibles -> faltan 180
    assert por_prod[10]["dosisNecesarias"] == 300.0
    assert por_prod[10]["dosisDisponibles"] == 120.0
    assert por_prod[10]["faltante"] == 180.0
    assert por_prod[10]["unidadDosis"] == "ml"
    assert len(por_prod[10]["detalle"]) == 2
    # Mancha: 100 * 1 = 100, sin frascos -> falta todo
    assert por_prod[20]["dosisNecesarias"] == 100.0 and por_prod[20]["faltante"] == 100.0


def test_requerimiento_sin_stock_da_cero_y_sin_faltante_negativo():
    renglones = sanidad._requerimiento({}, _PLAN_ROWS, {10: 5.0}, {})
    por_prod = {r["idProducto"]: r for r in renglones}
    assert por_prod[10]["dosisNecesarias"] == 0.0
    assert por_prod[10]["faltante"] == 0.0  # 0 - 5 no puede ser negativo


def test_requerimiento_filtra_por_meses_de_campania():
    # La campaña de otoño (meses 4-5) deja fuera el renglón de mes 11
    renglones = sanidad._requerimiento({1: 10, 2: 10}, _PLAN_ROWS, {}, {}, meses={4, 5})
    assert [r["idProducto"] for r in renglones] == [10]


def test_meses_entre_cruza_fin_de_anio():
    from datetime import date
    assert sanidad._meses_entre(date(2025, 4, 1), date(2025, 5, 31)) == {4, 5}
    assert sanidad._meses_entre(date(2025, 12, 15), date(2026, 2, 10)) == {12, 1, 2}


def test_campania_vigente_o_proxima_prioriza_vigente_luego_proxima():
    from datetime import date
    hoy = date(2026, 6, 1)
    vigente = {"periodo": "otoño", "desde": "2026-05-20", "hasta": "2026-06-20"}
    proxima = {"periodo": "primavera", "desde": "2026-09-01", "hasta": "2026-10-01"}
    pasada = {"periodo": "verano", "desde": "2026-01-01", "hasta": "2026-02-01"}
    # Con una vigente al corte, gana la vigente aunque haya próxima.
    assert sanidad._campania_vigente_o_proxima([pasada, proxima, vigente], hoy)["periodo"] == "otoño"
    # Sin vigente, gana la próxima a empezar (la de inicio más cercano).
    otra_proxima = {"periodo": "invierno", "desde": "2026-07-01", "hasta": "2026-08-01"}
    assert sanidad._campania_vigente_o_proxima([pasada, proxima, otra_proxima], hoy)["periodo"] == "invierno"
    # Solo campañas terminadas: no hay con qué calcular el requerimiento.
    assert sanidad._campania_vigente_o_proxima([pasada], hoy) is None
    assert sanidad._campania_vigente_o_proxima([], hoy) is None


# ---------------------------------------------------------------- T069: avisos sanitarios (helper puro)

def test_avisos_frascos_vencidos_y_por_vencer():
    from datetime import date
    hoy = date(2026, 6, 1)
    frascos = [
        {"idFrasco": 1, "producto": "Aftosa", "vencimiento": "2026-05-01", "dosisDisponibles": 10, "vencido": True},
        {"idFrasco": 2, "producto": "Mancha", "vencimiento": "2026-06-20", "dosisDisponibles": 5, "vencido": False},
        {"idFrasco": 3, "producto": "Lejos", "vencimiento": "2026-09-01", "dosisDisponibles": 5, "vencido": False},
        {"idFrasco": 4, "producto": "Vacio", "vencimiento": "2026-05-01", "dosisDisponibles": 0, "vencido": True},
    ]
    out = sanidad._avisos(frascos, [], [], [], hoy, dias_por_vencer=30, dias_campania=30)
    tipos = {(a["idFrasco"], a["tipo"]) for a in out if "idFrasco" in a}
    assert (1, "frasco_vencido") in tipos        # vencido con dosis
    assert (2, "frasco_por_vencer") in tipos     # vence dentro de 30 dias
    assert all(a.get("idFrasco") != 3 for a in out)  # vence recien en septiembre: no avisa
    assert all(a.get("idFrasco") != 4 for a in out)  # vencido pero sin dosis: no avisa


def test_avisos_campania_proxima_atrasada_carencia_y_recupero():
    from datetime import date
    hoy = date(2026, 6, 1)
    camps = [
        {"periodo": "otoño", "desde": "2026-06-10", "hasta": "2026-07-10"},        # proxima (empieza en 9 dias)
        {"periodo": "primavera", "desde": "2026-03-01", "hasta": "2026-04-30"},    # atrasada (termino)
    ]
    sin_carencia = [{"idProducto": 99, "producto": "SinCarencia"}]
    recuperos = [{"idAplicacion": 7, "idCategoria": 1, "categoria": "Vacas", "fecha": "2026-05-20",
                  "cabezas": 3, "dosis": 6.0}]
    out = sanidad._avisos([], camps, sin_carencia, recuperos, hoy, dias_por_vencer=30, dias_campania=30)
    tipos = {a["tipo"] for a in out}
    assert "campania_proxima" in tipos and "campania_atrasada" in tipos
    assert "producto_sin_carencia" in tipos and "recupero_a_facturar" in tipos
    rec = next(a for a in out if a["tipo"] == "recupero_a_facturar")
    assert rec["idAplicacion"] == 7 and rec["dosis"] == 6.0
