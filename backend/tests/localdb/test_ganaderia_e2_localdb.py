"""052 etapa 2 contra SQL Server real en una instancia PRIVADA de LocalDB (FR-027). Solo datos sintéticos.

Se salta si no se define `LA_HERENCIA_LOCALDB_052`. Antes de cargar el esquema verifica que la instancia sea LocalDB
y que la base `WC` de esa instancia no tenga tablas ajenas a la prueba; usa archivos .mdf propios en %TEMP%.
Nunca se conecta a WC de producción: reemplaza `connection.CONNECTION_STRING` por `(localdb)\\<instancia>`.

    sqllocaldb create LaHerencia052E2 && sqllocaldb start LaHerencia052E2
    $env:LA_HERENCIA_LOCALDB_052 = "LaHerencia052E2"
    python -m pytest -q tests/localdb/test_ganaderia_e2_localdb.py
"""

from __future__ import annotations

import os

import pyodbc
import pytest

INSTANCIA = os.environ.get("LA_HERENCIA_LOCALDB_052")
pytestmark = pytest.mark.skipif(not INSTANCIA, reason="definir LA_HERENCIA_LOCALDB_052 (instancia LocalDB privada)")
DRIVER = "ODBC Driver 17 for SQL Server"

# Tablas que crea esta prueba: lo único que puede haber en la base antes de empezar.
PROPIAS = {"GanCategoria"}


def _cs(base: str) -> str:
    return f"Driver={{{DRIVER}}};Server=(localdb)\\{INSTANCIA};Database={base};Trusted_Connection=Yes"


def _sql(sql: str, params: tuple = ()):
    conn = pyodbc.connect(_cs("WC"), autocommit=True)
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else None
    finally:
        conn.close()


def _tablas() -> set[str]:
    return {r[0] for r in _sql("SELECT name FROM sys.tables")}


@pytest.fixture
def localdb(monkeypatch):
    from scripts import ganaderia_tablas_20261125 as e1
    from scripts import ganaderia_tablas_e2_20261127 as e2
    from src.db import connection

    master = pyodbc.connect(_cs("master"), autocommit=True)
    cur = master.cursor()
    assert cur.execute("SELECT CAST(SERVERPROPERTY('IsLocalDB') AS int)").fetchone()[0] == 1
    if cur.execute("SELECT DB_ID('WC')").fetchone()[0] is None:
        carpeta = os.path.join(os.environ.get("TEMP", "."), f"laherencia-localdb-052-{INSTANCIA}")
        os.makedirs(carpeta, exist_ok=True)
        mdf, ldf = (os.path.join(carpeta, n) for n in ("WC052.mdf", "WC052_log.ldf"))
        cur.execute(f"CREATE DATABASE WC ON (NAME = WC052, FILENAME = '{mdf}') LOG ON (NAME = WC052_log, FILENAME = '{ldf}')")
    master.close()
    ajenas = _tablas() - PROPIAS - set(e2.TABLAS)
    assert not ajenas, f"La base WC de la instancia tiene tablas ajenas a la prueba: {sorted(ajenas)}"
    # Esquema limpio en cada prueba: primero las tablas E2 (dependen de GanCategoria), en orden inverso.
    for t in reversed(list(e2.TABLAS)):
        _sql(f"IF OBJECT_ID('dbo.{t}') IS NOT NULL DROP TABLE dbo.[{t}]")
    _sql("IF OBJECT_ID('dbo.GanCategoria') IS NOT NULL DROP TABLE dbo.GanCategoria")
    _sql(e1.TABLAS["GanCategoria"])
    for nombre, tipo, sexo, ev, kg, orden, _sig, repr_ in e1.CATEGORIAS:
        _sql("INSERT INTO dbo.GanCategoria (Nombre, IdTipoHacienda, Sexo, CoefEV, PesoTipicoKg, Orden, EsReproductor) "
             "VALUES (?, ?, ?, ?, ?, ?, ?)", (nombre, tipo, sexo, ev, kg, orden, repr_))
    monkeypatch.setattr(connection, "CONNECTION_STRING", _cs("WC"))
    assert "(localdb)" in connection.CONNECTION_STRING.lower() and connection.DATABASE == "WC"
    return e2


def _aplicar(e2) -> None:
    conn = pyodbc.connect(_cs("WC"), autocommit=False)
    try:
        e2.aplicar(conn.cursor())
        conn.commit()
    finally:
        conn.close()


def test_t045_ddl_idempotente_dos_corridas(localdb):
    _aplicar(localdb)
    _aplicar(localdb)  # segunda corrida: no falla ni duplica
    assert set(localdb.TABLAS) <= _tablas()
    assert _sql("SELECT COUNT(*) FROM dbo.GanPrecioFuenteMapa")[0][0] == len(localdb.MAPA)


def test_t045_restricciones(localdb):
    _aplicar(localdb)
    with pytest.raises(pyodbc.IntegrityError):  # Estado fuera de la lista
        _sql("INSERT INTO dbo.GanValuacionCierre (Ejercicio, FechaCierre, Estado, Origen) VALUES (2025, '2026-03-31', 'X', 'Calculada')")
    _sql("INSERT INTO dbo.GanValuacionCierre (Ejercicio, FechaCierre, Estado, Origen) VALUES (2025, '2026-03-31', 'Borrador', 'Calculada')")
    with pytest.raises(pyodbc.IntegrityError):  # una sola vigente por ejercicio
        _sql("INSERT INTO dbo.GanValuacionCierre (Ejercicio, FechaCierre, Estado, Origen) VALUES (2025, '2026-03-31', 'Borrador', 'Calculada')")
    _sql("INSERT INTO dbo.GanValuacionCierre (Ejercicio, FechaCierre, Estado, Origen, Vigente) VALUES (2025, '2026-03-31', 'Borrador', 'Calculada', 0)")
    with pytest.raises(pyodbc.IntegrityError):  # misma página leída dos veces
        for _ in range(2):
            _sql("INSERT INTO dbo.GanPrecioCierreFuente (Fuente, FechaDesde, FechaHasta, FechaLectura, Huella, Contenido) "
                 "VALUES ('Cañuelas', '2026-03-01', '2026-03-31', SYSDATETIME(), REPLICATE('a', 64), 0x00)")


# --- T062: valuación al cierre con SQL real ---------------------------------------------------------

import threading  # noqa: E402
import time  # noqa: E402
from contextlib import contextmanager  # noqa: E402
from datetime import date  # noqa: E402
from pathlib import Path  # noqa: E402

FIX = Path(__file__).resolve().parents[1] / "ganaderia" / "fixtures"


def _id(nombre: str) -> int:
    return _sql("SELECT IdCategoria FROM dbo.GanCategoria WHERE Nombre = ?", (nombre,))[0][0]


def _lectura_2023():
    from src.features.ganaderia import precios_cierre as pc

    mapas = [{"idCategoria": _id("Vacas"), "categoria": "Vacas", "fuente": "Cañuelas", "subcategoria": "VACAS Buenas",
              "kgFijo": None},
             {"idCategoria": _id("Terneras"), "categoria": "Terneras", "fuente": "ESyC", "subcategoria": "Terneras",
              "kgFijo": None}]
    return pc.leer(date(2023, 3, 31), mapas, {_id("Vacas"): 480, _id("Terneras"): 190},
                   lambda d, h: ("canuelas", (FIX / "canuelas_ruca_202303.html").read_bytes()),
                   lambda m, d, h: ("esyc", (FIX / f"esyc_{m}_202303.html").read_bytes()))


def test_t062_guardar_lectura_releer_y_corregir_a_mano(localdb):
    from src.db.connection import ganaderia_transaction
    from src.features.ganaderia import precios_cierre as pc

    _aplicar(localdb)
    with ganaderia_transaction("valuacion", 2022):
        r = pc.guardar_lectura(2022, _lectura_2023(), "prueba")
    assert sorted(r["leidos"]) == ["Terneras", "Vacas"]
    assert _sql("SELECT COUNT(*) FROM dbo.GanPrecioCierreFuente")[0][0] == 2
    assert _sql("SELECT COUNT(*) FROM dbo.GanImportacion WHERE Tipo = 'Precios'")[0][0] == 1  # FR-026: registro trazable
    # Releer la misma página (TEC-015): idempotente. No duplica el respaldo, no crea filas de precio nuevas (el total
    # queda en 2, no 4) y no agrega otro registro de importación.
    with ganaderia_transaction("valuacion", 2022):
        pc.guardar_lectura(2022, _lectura_2023(), "prueba")
    assert _sql("SELECT COUNT(*) FROM dbo.GanPrecioCierreFuente")[0][0] == 2
    assert _sql("SELECT COUNT(*) FROM dbo.GanPrecioCierre")[0][0] == 2
    assert _sql("SELECT COUNT(*) FROM dbo.GanPrecioCierre WHERE Vigente = 1")[0][0] == 2
    assert _sql("SELECT COUNT(*) FROM dbo.GanImportacion WHERE Tipo = 'Precios'")[0][0] == 1
    # Corregir un precio leído exige motivo; corregido, una relectura no lo pisa.
    vacas = _id("Vacas")
    with pytest.raises(ValueError, match="motivo"):
        with ganaderia_transaction("valuacion", 2022):
            pc.corregir_precio(2022, vacas, 300.0, date(2023, 3, 31), None, None, None, "prueba")
    with ganaderia_transaction("valuacion", 2022):
        pc.corregir_precio(2022, vacas, 300.0, date(2023, 3, 31), "remate propio", None, None, "prueba")
    with ganaderia_transaction("valuacion", 2022):
        r = pc.guardar_lectura(2022, _lectura_2023(), "prueba")
    # Relectura idéntica (misma huella) tras la corrección a mano: se devuelve la importación original sin reprocesar,
    # sin escrituras, y el precio corregido a mano queda intacto (no se pisa).
    assert r["reprocesado"] is True and sorted(r["leidos"]) == ["Terneras", "Vacas"]
    assert _sql("SELECT COUNT(*) FROM dbo.GanImportacion WHERE Tipo = 'Precios'")[0][0] == 1
    assert float(_sql("SELECT PrecioKg FROM dbo.GanPrecioCierre WHERE Vigente = 1 AND IdCategoria = ?", (vacas,))[0][0]) == 300.0
    # Sin lectura previa, la carga manual exige respaldo.
    toros = _id("Toros")
    with pytest.raises(ValueError, match="respaldo"):
        with ganaderia_transaction("valuacion", 2022):
            pc.corregir_precio(2022, toros, 450.0, date(2023, 3, 31), "x", None, None, "prueba")
    with ganaderia_transaction("valuacion", 2022):
        pc.corregir_precio(2022, toros, 450.0, date(2023, 3, 31), None, b"%PDF captura", "captura.pdf", "prueba")
    assert _sql("SELECT COUNT(*) FROM dbo.GanPrecioCierreFuente WHERE Fuente = 'Manual'")[0][0] == 1


def test_t062_cambio_real_de_fuente_regraba_y_otro_ejercicio_es_otra_importacion(localdb):
    import hashlib

    from src.db.connection import ganaderia_transaction
    from src.features.ganaderia import precios_cierre as pc

    _aplicar(localdb)
    with ganaderia_transaction("valuacion", 2022):
        pc.guardar_lectura(2022, _lectura_2023(), "prueba")
    # Mismo HTML pero otro ejercicio: otra importación con sus propias filas de precio (no colisiona por la huella).
    with ganaderia_transaction("valuacion", 2023):
        pc.guardar_lectura(2023, _lectura_2023(), "prueba")
    assert _sql("SELECT COUNT(*) FROM dbo.GanImportacion WHERE Tipo = 'Precios'")[0][0] == 2
    assert _sql("SELECT COUNT(DISTINCT Ejercicio) FROM dbo.GanPrecioCierre")[0][0] == 2
    # Cambio real en la página de Cañuelas: nueva huella y nuevo precio ⇒ se regraba esa categoría y hay otra importación.
    lec = _lectura_2023()
    f = next(x for x in lec["fuentes"] if x["fuente"] == "Cañuelas")
    f["contenido"] = f["contenido"] + b"<!-- cambio -->"
    f["huella"] = hashlib.sha256(f["contenido"]).hexdigest()
    next(p for p in lec["precios"] if p["categoria"] == "Vacas")["precioKg"] += 10
    with ganaderia_transaction("valuacion", 2022):
        r = pc.guardar_lectura(2022, lec, "prueba")
    vacas = _id("Vacas")
    assert "Vacas" in r["leidos"]
    assert _sql("SELECT COUNT(*) FROM dbo.GanPrecioCierre WHERE Ejercicio = 2022 AND IdCategoria = ?", (vacas,))[0][0] == 2
    assert _sql("SELECT COUNT(*) FROM dbo.GanPrecioCierre WHERE Ejercicio = 2022 AND Vigente = 1 AND IdCategoria = ?", (vacas,))[0][0] == 1
    assert _sql("SELECT COUNT(*) FROM dbo.GanImportacion WHERE Tipo = 'Precios'")[0][0] == 3


def _lectura_variante():
    """Lectura "B": mismo mapeo pero contenido distinto en Cañuelas (otra huella ⇒ otra importación) y otro precio."""
    import hashlib

    from src.features.ganaderia import precios_cierre as pc

    lec = _lectura_2023()
    f = next(x for x in lec["fuentes"] if x["fuente"] == "Cañuelas")
    f["contenido"] = f["contenido"] + b"<!-- B -->"
    f["huella"] = hashlib.sha256(f["contenido"]).hexdigest()
    next(p for p in lec["precios"] if p["categoria"] == "Vacas")["precioKg"] += 25
    next(p for p in lec["precios"] if p["categoria"] == "Terneras")["precioKg"] += 7
    assert pc._huella_importacion(2022, lec) != pc._huella_importacion(2022, _lectura_2023())
    return lec


def test_t062_idempotencia_por_huella_AA_Amanual_ABA(localdb):
    """TEC-015/FR-026 exactos: A→A, A→corrección manual→A y A→B→A. Se verifican vigentes, IDs, payload y conteos."""
    from src.db.connection import ganaderia_transaction
    from src.features.ganaderia import precios_cierre as pc

    _aplicar(localdb)
    vacas, terneras = _id("Vacas"), _id("Terneras")

    def leer(lectura):
        with ganaderia_transaction("valuacion", 2022):
            return pc.guardar_lectura(2022, lectura, "prueba")

    def vigente(cat):
        return _sql("SELECT PrecioKg, IdPrecio FROM dbo.GanPrecioCierre WHERE Vigente = 1 AND IdCategoria = ?", (cat,))[0]

    def counts():
        return tuple(_sql(f"SELECT COUNT(*) FROM dbo.{t}")[0][0] for t in (
            "GanPrecioCierre", "GanPrecioCierreFuente", "GanImportacion"))

    # --- A → A: la primera graba con reprocesado=False; la segunda devuelve la misma importación sin tocar nada.
    primera = leer(_lectura_2023())
    assert primera["reprocesado"] is False and isinstance(primera["idImportacion"], int)
    estado0, precio0_vacas = counts(), float(vigente(vacas)[0])
    repetida = leer(_lectura_2023())
    assert repetida["reprocesado"] is True and repetida["idImportacion"] == primera["idImportacion"]
    assert {k: v for k, v in repetida.items() if k not in ("reprocesado", "idImportacion")} == \
           {k: v for k, v in primera.items() if k not in ("reprocesado", "idImportacion")}
    assert counts() == estado0 and float(vigente(vacas)[0]) == precio0_vacas

    # --- A → corrección manual → A: la relectura idéntica no pisa el precio corregido a mano ni escribe.
    with ganaderia_transaction("valuacion", 2022):
        pc.corregir_precio(2022, vacas, 333.0, date(2023, 3, 31), "remate propio", None, None, "prueba")
    estado_manual = counts()
    tras_manual = leer(_lectura_2023())
    assert tras_manual["reprocesado"] is True and tras_manual["idImportacion"] == primera["idImportacion"]
    assert counts() == estado_manual and float(vigente(vacas)[0]) == 333.0
    assert _sql("SELECT CorregidoAMano FROM dbo.GanPrecioCierre WHERE Vigente = 1 AND IdCategoria = ?", (vacas,))[0][0] == 1

    # --- A → B → A: B (otro contenido) cambia el precio de Terneras y es otra importación; releer A NO lo revierte.
    terneras_a = float(vigente(terneras)[0])
    b = leer(_lectura_variante())
    assert b["reprocesado"] is False and b["idImportacion"] != primera["idImportacion"]
    precio_b_terneras, id_b_terneras = float(vigente(terneras)[0]), vigente(terneras)[1]
    assert precio_b_terneras == round(terneras_a + 7, 4)  # B efectivamente regrabó Terneras
    estado_b = counts()
    vuelta_a = leer(_lectura_2023())
    assert vuelta_a["reprocesado"] is True and vuelta_a["idImportacion"] == primera["idImportacion"]
    # Releer A no vuelve a escribir: vigentes y conteos quedan como tras B (no se revierte a los valores de A).
    assert counts() == estado_b
    assert float(vigente(terneras)[0]) == precio_b_terneras and vigente(terneras)[1] == id_b_terneras
    assert float(vigente(vacas)[0]) == 333.0  # la corrección a mano sigue en pie
    assert _sql("SELECT COUNT(*) FROM dbo.GanImportacion WHERE Tipo = 'Precios'")[0][0] == 2


def _borrador(cabezas=10, id_categoria=None):
    from src.features.ganaderia import valuacion as v

    cat = id_categoria or _id("Vacas")
    stock = [{"idCategoria": cat, "categoria": "Vacas", "orden": 41, "cabezas": cabezas, "kg": cabezas * 480.0,
              "kgEstimado": False}]
    b = v.armar_cierre(stock, {cat: {"precioKg": 290.0, "idPrecio": None, "fuente": "Cañuelas"}}, 0.05, 200.0, None)
    return {**b, "fechaCierre": "2023-03-31"}


@pytest.fixture
def barrera(monkeypatch):
    """Dos confirmaciones arrancan juntas ANTES del bloqueo; el borrador tarda 1 s para abrir la ventana."""
    from src.db import connection

    b = threading.Barrier(2, timeout=20)
    real = connection.ganaderia_transaction

    @contextmanager
    def tx(op, ejercicio=None):
        b.wait()
        with real(op, ejercicio):
            yield

    monkeypatch.setattr(connection, "ganaderia_transaction", tx)
    return b


def _dos_confirmaciones():
    from src.features.ganaderia import valuacion as v

    b0 = _borrador()
    resultados, errores = [], []

    def lento(e):
        time.sleep(1.0)
        return b0

    def run():
        try:
            resultados.append(v.confirmar_cierre(2022, b0["huellaStock"], "prueba", borrador_fn=lento))
        except Exception as exc:
            errores.append(exc)

    hilos = [threading.Thread(target=run) for _ in range(2)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(30)
    return resultados, errores


def test_t062_dos_confirmaciones_simultaneas_una_confirma_otra_409(localdb, barrera):
    from src.features.ganaderia import valuacion as v

    _aplicar(localdb)
    resultados, errores = _dos_confirmaciones()
    assert len(resultados) == 1 and len(errores) == 1 and isinstance(errores[0], v.YaConfirmada)
    assert _sql("SELECT COUNT(*) FROM dbo.GanValuacionCierre")[0][0] == 1
    assert _sql("SELECT COUNT(*) FROM dbo.GanValuacionCierreDetalle")[0][0] == 1


def test_t062_control_sin_bloqueo_reemplaza_en_silencio(localdb, monkeypatch):
    """Control negativo: sin el bloqueo, las dos pasan el control de "ya confirmada"; la segunda espera a la primera,
    la desactiva y graba la suya. Dos confirmaciones "exitosas" y la primera reemplazada sin aviso: el bloqueo es
    lo que convierte la segunda en un 409."""
    from src.db import connection

    _aplicar(localdb)
    b = threading.Barrier(2, timeout=20)

    @contextmanager
    def sin_bloqueo(op, ejercicio=None):
        b.wait()
        yield

    monkeypatch.setattr(connection, "ganaderia_transaction", sin_bloqueo)
    from src.features.ganaderia import valuacion as v

    resultados, errores = _dos_confirmaciones()
    # Según cómo se crucen las sesiones: reemplazo silencioso (2 "exitosas") o error crudo del índice único.
    # Nunca el aviso claro de "ya confirmada", que solo da el bloqueo.
    assert not any(isinstance(e, v.YaConfirmada) for e in errores)
    assert len(resultados) == 2 or (len(resultados) == 1 and isinstance(errores[0], pyodbc.IntegrityError))
    assert _sql("SELECT COUNT(*) FROM dbo.GanValuacionCierre WHERE Vigente = 1")[0][0] == 1


def test_t062_fallo_en_un_renglon_revierte_toda_la_confirmacion(localdb):
    from src.features.ganaderia import valuacion as v

    _aplicar(localdb)
    malo = _borrador(id_categoria=999999)  # categoría inexistente: falla la FK del renglón
    with pytest.raises(pyodbc.IntegrityError):
        v.confirmar_cierre(2022, malo["huellaStock"], "prueba", borrador_fn=lambda e: malo)
    assert _sql("SELECT COUNT(*) FROM dbo.GanValuacionCierre")[0][0] == 0
    assert _sql("SELECT APPLOCK_TEST('public', 'LaHerencia:ganaderia:valuacion:2022', 'Exclusive', 'Session')")[0][0] == 1


def test_t062_lectura_confirmada_y_a_reconfirmar(localdb):
    from src.features.ganaderia import valuacion as v

    _aplicar(localdb)
    b = _borrador()
    v.confirmar_cierre(2022, b["huellaStock"], "prueba", borrador_fn=lambda e: b)
    conf = v.valuacion_confirmada(date(2023, 3, 31))
    assert conf["confirmada"] and conf["valor"] == b["valorNeto"] and conf["items"][0]["cabezas"] == 10
    # Mismo stock: sigue confirmada. Cambia el stock al cierre: pasa a reconfirmar, sin borrarse.
    assert v.revisar_reconfirmar(stock_fn=lambda f: _borrador()["categorias"]) == []
    afect = v.revisar_reconfirmar(stock_fn=lambda f: _borrador(cabezas=9)["categorias"])
    assert len(afect) == 1
    assert _sql("SELECT Estado FROM dbo.GanValuacionCierre WHERE Vigente = 1")[0][0] == "AReconfirmar"
    assert v.valuacion_confirmada(date(2023, 3, 31))["estado"] == "AReconfirmar"
    # A reconfirmar sí se puede volver a confirmar; la anterior queda como historia.
    b9 = _borrador(cabezas=9)
    v.confirmar_cierre(2022, b9["huellaStock"], "prueba", borrador_fn=lambda e: b9)
    assert _sql("SELECT COUNT(*) FROM dbo.GanValuacionCierre")[0][0] == 2
    assert _sql("SELECT Estado FROM dbo.GanValuacionCierre WHERE Vigente = 1")[0][0] == "Confirmada"


# --- T060: cierre histórico informado al Estudio ------------------------------------------------------

def test_t060_cierre_historico_descuenta_gastos_y_no_pisa_confirmado(localdb):
    from scripts import ganaderia_valuaciones_historicas_20261127 as h
    from src.features.ganaderia import valuacion as v

    _aplicar(localdb)
    ids = {r[0]: r[1] for r in _sql("SELECT Nombre, IdCategoria FROM dbo.GanCategoria")}
    val = h.armar(2022, ids, 0.0393, 208.19)
    assert val["valorBruto"] == 62_332_500.0  # lo informado al Estudio
    assert val["valorNeto"] == round(sum(r["valorNeto"] for r in val["renglones"]), 2)
    assert round(val["valorNeto"], 0) == round(62_332_500 * (1 - 0.0393), 0)
    id_val = h.grabar(val, date(2023, 3, 31), "prueba")
    fila = _sql("SELECT Estado, Origen, Respaldo FROM dbo.GanValuacionCierre WHERE IdValuacion = ?", (id_val,))[0]
    assert (fila[0], fila[1]) == ("Confirmada", "InformadoEstudio") and "10/08/2023" in fila[2]
    leida = v.valuacion_confirmada(date(2023, 3, 31))
    assert leida["origen"] == "InformadoEstudio" and leida["valor"] == val["valorNeto"]
    with pytest.raises(ValueError, match="no se pisa"):
        h.grabar(val, date(2023, 3, 31), "prueba")
    assert _sql("SELECT COUNT(*) FROM dbo.GanValuacionCierre")[0][0] == 1
    # El informado no entra en "a reconfirmar" (no tiene huella de stock: sus cabezas son las informadas).
    assert v.revisar_reconfirmar(stock_fn=lambda f: []) == []
