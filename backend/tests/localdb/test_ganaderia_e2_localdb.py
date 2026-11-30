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


# --- T075: sanidad (aplicación + baja de stock), casos de T064/T065/T067 ------------------------------
# La existencia FIFO y la conversión de unidades se simulan (pertenecen a Compras/remitos); lo transaccional
# (baja real en Stock_Bajas, aplicación y detalle, bloqueo por `ganaderia_transaction("sanidad")`) usa SQL real.

_STOCK_BAJAS_DDL = (
    "CREATE TABLE dbo.Stock_Bajas (IdBaja int IDENTITY(1,1) PRIMARY KEY, Fecha date NOT NULL, "
    "Motivo nvarchar(30) NOT NULL, Detalle nvarchar(255) NULL, IdRubro int NOT NULL, IdCentro int NOT NULL, "
    "Anulada bit NOT NULL DEFAULT 0, MotivoAnulacion nvarchar(255) NULL)",
    "CREATE TABLE dbo.Stock_Bajas_Detalle (IdBajaDetalle int IDENTITY(1,1) PRIMARY KEY, IdBaja int NOT NULL, "
    "IdProducto int NOT NULL, Cantidad float NOT NULL)",
)


# Referencia al resolvedor REAL de rubro, capturada por el fixture ANTES de instalar el stub. Sin esto, un
# `from ...sanidad import _rubro_baja_sanitaria` posterior tomaría el stub (lambda: 1) ya instalado en el módulo.
_rubro_baja_sanitaria_real = None


@pytest.fixture
def sanidad_stock(localdb, monkeypatch):
    """Esquema de bajas (propio de Compras) + stubs de existencia/conversión/rubro. Las tablas se borran al terminar."""
    from src.features.ganaderia import sanidad
    from src.features.remitos import stock_repo

    _aplicar(localdb)
    for ddl in _STOCK_BAJAS_DDL:
        _sql(ddl)
    monkeypatch.setattr(stock_repo.catalogo, "existe_producto", lambda pid: True)
    monkeypatch.setattr(stock_repo, "_convertir_a_base", lambda pid, cant, unidad: float(cant))
    monkeypatch.setattr(stock_repo, "_existencia", lambda pid: 100000.0)
    global _rubro_baja_sanitaria_real
    _rubro_baja_sanitaria_real = sanidad._rubro_baja_sanitaria  # referencia real, antes del patch
    monkeypatch.setattr(sanidad, "_rubro_baja_sanitaria", lambda: 1)
    try:
        yield sanidad
    finally:
        _rubro_baja_sanitaria_real = None
        # Tabla sintética que crean los casos TEC-017 vía `_con_rubros`: se borra siempre, aunque un assert falle.
        _sql("IF OBJECT_ID('dbo.Rubros') IS NOT NULL DROP TABLE dbo.Rubros")
        _sql("IF OBJECT_ID('dbo.Stock_Bajas_Detalle') IS NOT NULL DROP TABLE dbo.Stock_Bajas_Detalle")
        _sql("IF OBJECT_ID('dbo.Stock_Bajas') IS NOT NULL DROP TABLE dbo.Stock_Bajas")


def _producto_y_frasco(sanidad, dosis_iniciales=100, dosis_por_cabeza=1.0, vencimiento=date(2030, 1, 1)):
    _sql("INSERT INTO dbo.GanProductoSanitario (IdProducto, Tipo, DosisPorCabeza, UnidadDosis) VALUES (?, ?, ?, ?)",
         (5000, "vacuna", dosis_por_cabeza, "ml"))
    return _sql("INSERT INTO dbo.GanFrasco (IdProducto, Serie, Vencimiento, DosisIniciales) "
                "OUTPUT INSERTED.IdFrasco VALUES (?, ?, ?, ?)", (5000, "S1", vencimiento, dosis_iniciales))[0][0]


def test_t075_aplicacion_con_baja_en_centro_2(sanidad_stock):
    sanidad = sanidad_stock
    frasco = _producto_y_frasco(sanidad)
    vacas = _id("Vacas")
    r = sanidad.registrar_aplicacion(
        {"fecha": date(2026, 5, 1), "establecimiento": 1, "idFrasco": frasco,
         "detalle": [{"categoria": vacas, "dueno": "propio", "cabezas": 10}]}, "prueba")
    assert r["bajaStock"] is True and r["dosis"] == 10
    apl = _sql("SELECT IdBaja FROM dbo.GanAplicacionSanitaria")
    assert len(apl) == 1 and apl[0][0] is not None
    baja = _sql("SELECT Motivo, IdCentro FROM dbo.Stock_Bajas")[0]
    assert baja[0] == "Aplicación sanitaria" and baja[1] == 2
    # Invariante: Σ dosis propias = cantidad de la baja.
    assert float(_sql("SELECT SUM(Cantidad) FROM dbo.Stock_Bajas_Detalle")[0][0]) == 10.0
    assert float(_sql("SELECT SUM(Dosis) FROM dbo.GanAplicacionDetalle WHERE DosisPropia = 1")[0][0]) == 10.0


_RUBROS_DDL = (
    "CREATE TABLE dbo.Rubros (IdRubro int IDENTITY(1,1) PRIMARY KEY, Rubro nvarchar(100) NOT NULL)"
)


def _con_rubros(sanidad, monkeypatch, nombres: list[str]):
    """Crea una dbo.Rubros sintética con esos nombres y usa el resolvedor REAL (sin el stub del fixture)."""
    _sql("IF OBJECT_ID('dbo.Rubros') IS NOT NULL DROP TABLE dbo.Rubros")
    _sql(_RUBROS_DDL)
    for n in nombres:
        _sql("INSERT INTO dbo.Rubros (Rubro) VALUES (?)", (n,))
    monkeypatch.setattr(sanidad, "_rubro_baja_sanitaria", _rubro_baja_sanitaria_real)


def _aplicacion_propia(sanidad, frasco, vacas):
    return sanidad.registrar_aplicacion(
        {"fecha": date(2026, 5, 1), "establecimiento": 1, "idFrasco": frasco,
         "detalle": [{"categoria": vacas, "dueno": "propio", "cabezas": 10}]}, "prueba")


def test_t075_tec017_rubro_sanidad_animal_exacto(sanidad_stock, monkeypatch):
    """TEC-017: con el rubro exacto «Sanidad animal» la baja se imputa a ese IdRubro y centro Ganadería (2)."""
    sanidad = sanidad_stock
    _con_rubros(sanidad, monkeypatch, ["Pérdidas y bajas de insumos", "Sanidad animal"])
    idrubro = _sql("SELECT IdRubro FROM dbo.Rubros WHERE Rubro = 'Sanidad animal'")[0][0]
    frasco = _producto_y_frasco(sanidad)
    _aplicacion_propia(sanidad, frasco, _id("Vacas"))
    baja = _sql("SELECT IdRubro, IdCentro FROM dbo.Stock_Bajas")[0]
    assert baja[0] == idrubro and baja[1] == 2


def test_t075_tec017_rubro_faltante_no_escribe_nada(sanidad_stock, monkeypatch):
    """TEC-017: sin el rubro exacto no hay coincidencia parcial ni alternativa «Pérdidas»; nada se escribe."""
    sanidad = sanidad_stock
    # Hay un parcial («Sanidad animal vacunas») y la vieja alternativa, pero NO el exacto: es configuración inválida.
    _con_rubros(sanidad, monkeypatch, ["Pérdidas y bajas de insumos", "Sanidad animal vacunas"])
    frasco = _producto_y_frasco(sanidad)
    with pytest.raises(sanidad.ConfiguracionSanitariaInvalida):
        _aplicacion_propia(sanidad, frasco, _id("Vacas"))
    assert _sql("SELECT COUNT(*) FROM dbo.GanAplicacionSanitaria")[0][0] == 0
    assert _sql("SELECT COUNT(*) FROM dbo.GanAplicacionDetalle")[0][0] == 0
    assert _sql("SELECT COUNT(*) FROM dbo.Stock_Bajas")[0][0] == 0
    assert _sql("SELECT APPLOCK_TEST('public', 'LaHerencia:ganaderia:sanidad', 'Exclusive', 'Session')")[0][0] == 1


def test_t075_tec017_rubro_ambiguo_es_configuracion_invalida(sanidad_stock, monkeypatch):
    """TEC-017: dos filas «Sanidad animal» son ambiguas → se trata como configuración inválida, sin escritura."""
    sanidad = sanidad_stock
    _con_rubros(sanidad, monkeypatch, ["Sanidad animal", "Sanidad animal"])
    frasco = _producto_y_frasco(sanidad)
    with pytest.raises(sanidad.ConfiguracionSanitariaInvalida):
        _aplicacion_propia(sanidad, frasco, _id("Vacas"))
    assert _sql("SELECT COUNT(*) FROM dbo.Stock_Bajas")[0][0] == 0


def test_t075_tec017_tercero_con_producto_externo_no_requiere_rubro_ni_baja(sanidad_stock, monkeypatch):
    """TEC-017: hacienda de terceros con su propio producto no toca stock, no necesita rubro: sin baja y sin error.

    Ni siquiera existe dbo.Rubros: igual registra la aplicación porque no se resuelve rubro sin dosis propia."""
    sanidad = sanidad_stock
    _sql("IF OBJECT_ID('dbo.Rubros') IS NOT NULL DROP TABLE dbo.Rubros")
    monkeypatch.setattr(sanidad, "_rubro_baja_sanitaria", _rubro_baja_sanitaria_real)
    frasco = _producto_y_frasco(sanidad)
    r = sanidad.registrar_aplicacion(
        {"fecha": date(2026, 5, 1), "establecimiento": 1, "idFrasco": frasco,
         "detalle": [{"categoria": _id("Vacas"), "dueno": "tercero", "cabezas": 10}]}, "prueba")
    assert r["bajaStock"] is False and r["dosis"] == 0 and r["recuperoAFacturar"] is False
    assert _sql("SELECT COUNT(*) FROM dbo.GanAplicacionSanitaria")[0][0] == 1
    assert _sql("SELECT COUNT(*) FROM dbo.Stock_Bajas")[0][0] == 0


def test_t075_fallo_en_la_baja_revierte_la_aplicacion(sanidad_stock):
    sanidad = sanidad_stock
    frasco = _producto_y_frasco(sanidad)
    # Categoría inexistente: falla la FK del detalle y debe revertir también la baja, en la misma transacción.
    with pytest.raises(pyodbc.IntegrityError):
        sanidad.registrar_aplicacion(
            {"fecha": date(2026, 5, 1), "establecimiento": 1, "idFrasco": frasco,
             "detalle": [{"categoria": 999999, "dueno": "propio", "cabezas": 10}]}, "prueba")
    assert _sql("SELECT COUNT(*) FROM dbo.GanAplicacionSanitaria")[0][0] == 0
    assert _sql("SELECT COUNT(*) FROM dbo.GanAplicacionDetalle")[0][0] == 0
    assert _sql("SELECT COUNT(*) FROM dbo.Stock_Bajas")[0][0] == 0
    assert _sql("SELECT APPLOCK_TEST('public', 'LaHerencia:ganaderia:sanidad', 'Exclusive', 'Session')")[0][0] == 1


def _dos_aplicaciones(sanidad, frasco, vacas):
    resultados, errores = [], []

    def run():
        try:
            resultados.append(sanidad.registrar_aplicacion(
                {"fecha": date(2026, 5, 1), "establecimiento": 1, "idFrasco": frasco,
                 "detalle": [{"categoria": vacas, "dueno": "propio", "cabezas": 10}]}, "prueba"))
        except Exception as exc:  # noqa: BLE001
            errores.append(exc)

    hilos = [threading.Thread(target=run) for _ in range(2)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(30)
    return resultados, errores


def test_t075_dos_aplicaciones_que_agotan_el_frasco_una_pide_confirmacion(sanidad_stock, monkeypatch):
    sanidad = sanidad_stock
    from src.db import connection

    frasco = _producto_y_frasco(sanidad, dosis_iniciales=10)  # solo alcanza para una aplicación de 10 dosis
    vacas = _id("Vacas")
    barrera = threading.Barrier(2, timeout=20)
    real = connection.ganaderia_transaction

    @contextmanager
    def tx(op, ejercicio=None):
        barrera.wait()  # las dos arrancan juntas ANTES del bloqueo
        with real(op, ejercicio):
            yield

    monkeypatch.setattr(connection, "ganaderia_transaction", tx)
    resultados, errores = _dos_aplicaciones(sanidad, frasco, vacas)
    # Con el bloqueo: una aplica, la otra relee dosis agotadas y pide confirmación (409).
    assert len(resultados) == 1 and len(errores) == 1
    assert isinstance(errores[0], sanidad.SinStockOConfirmar)
    assert _sql("SELECT COUNT(*) FROM dbo.GanAplicacionSanitaria")[0][0] == 1


def test_t075_control_negativo_sin_bloqueo_sobreaplica_el_frasco(sanidad_stock, monkeypatch):
    """Sin el bloqueo las dos leen el frasco lleno y ninguna pide confirmación: el frasco queda sobreaplicado."""
    sanidad = sanidad_stock
    from src.db import connection

    frasco = _producto_y_frasco(sanidad, dosis_iniciales=10)
    vacas = _id("Vacas")
    barrera = threading.Barrier(2, timeout=20)

    @contextmanager
    def sin_bloqueo(op, ejercicio=None):
        barrera.wait()
        yield

    monkeypatch.setattr(connection, "ganaderia_transaction", sin_bloqueo)
    resultados, errores = _dos_aplicaciones(sanidad, frasco, vacas)
    assert not any(isinstance(e, sanidad.SinStockOConfirmar) for e in errores)
    assert _sql("SELECT COUNT(*) FROM dbo.GanAplicacionSanitaria")[0][0] == 2
    assert float(_sql("SELECT SUM(Dosis) FROM dbo.GanAplicacionDetalle WHERE DosisPropia = 1")[0][0]) == 20.0


def test_t075_baja_ordinaria_y_sanitaria_del_mismo_insumo_se_serializan(sanidad_stock, monkeypatch):
    """TEC-016: una baja ordinaria y una aplicación sanitaria del MISMO insumo, concurrentes, comparten el
    bloqueo de stock (`stock_baja_transaction` ↔ `ganaderia_transaction("sanidad")`). Con 10 unidades y dos
    bajas de 10, una graba y la otra relee existencia agotada y pide confirmación: nunca quedan las dos
    (saldo -10). Determinístico en el resultado: exactamente una baja de 10 persiste.

    Las dos arrancan juntas ANTES del bloqueo (barrera en el recurso exterior de cada vía) y la existencia
    se calcula de las bajas confirmadas, para que el control vea el descuento de la otra sesión."""
    sanidad = sanidad_stock
    from src.db import connection
    from src.features.remitos import stock_repo

    frasco = _producto_y_frasco(sanidad, dosis_iniciales=100)  # el frasco no limita: limita el stock (10)
    vacas = _id("Vacas")

    def exist(pid):
        usado = _sql("SELECT ISNULL(SUM(Cantidad), 0) FROM dbo.Stock_Bajas_Detalle WHERE IdProducto = ?", (pid,))[0][0]
        return 10.0 - float(usado)

    monkeypatch.setattr(stock_repo, "_existencia", exist)
    # El mensaje de confirmación resuelve el nombre del producto contra dbo.vw_ProductosBase, que no existe en
    # LocalDB; se simula solo esa lectura (no muta stock ni altera el camino que TEC-016 serializa).
    monkeypatch.setattr(stock_repo, "_productos_por_id",
                        lambda ids: {pid: {"producto": f"P{pid}"} for pid in ids})
    monkeypatch.setattr(stock_repo, "opciones_bajas",
                        lambda: {"rubros": [{"idRubro": 1}], "centros": [{"idCentro": 2}]})

    barrera = threading.Barrier(2, timeout=20)
    real_g, real_b = connection.ganaderia_transaction, connection.stock_baja_transaction

    @contextmanager
    def g(op, ejercicio=None):
        barrera.wait()  # vía sanitaria: recurso exterior
        with real_g(op, ejercicio):
            yield

    @contextmanager
    def b():
        # Solo la baja ordinaria (recurso exterior) espera en la barrera; la baja anidada de la aplicación
        # sanitaria reutiliza la transacción y no debe volver a sincronizarse.
        if connection._reconciliation_connection.get() is None:
            barrera.wait()
        with real_b():
            yield

    monkeypatch.setattr(connection, "ganaderia_transaction", g)
    monkeypatch.setattr(connection, "stock_baja_transaction", b)

    resultados, errores = [], []

    def sanitaria():
        try:
            resultados.append(sanidad.registrar_aplicacion(
                {"fecha": date(2026, 5, 1), "establecimiento": 1, "idFrasco": frasco,
                 "detalle": [{"categoria": vacas, "dueno": "propio", "cabezas": 10}]}, "prueba"))
        except Exception as exc:  # noqa: BLE001
            errores.append(exc)

    def ordinaria():
        try:
            resultados.append(stock_repo.crear_baja(
                {"fecha": date(2026, 5, 1), "motivo": "Deterioro", "idRubro": 1, "idCentro": 2,
                 "renglones": [{"idProducto": 5000, "cantidad": 10, "unidad": "ml"}]}))
        except Exception as exc:  # noqa: BLE001
            errores.append(exc)

    hilos = [threading.Thread(target=sanitaria), threading.Thread(target=ordinaria)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(30)

    assert len(resultados) == 1 and len(errores) == 1
    assert isinstance(errores[0], (sanidad.SinStockOConfirmar, stock_repo.RequiereConfirmacion))
    # Una sola baja de 10 persiste: el stock no quedó en -10.
    assert float(_sql("SELECT ISNULL(SUM(Cantidad), 0) FROM dbo.Stock_Bajas_Detalle")[0][0]) == 10.0


# --- T068: anular la aplicación y su baja en la misma transacción -------------------------------------

def test_t068_anular_revierte_aplicacion_y_baja(sanidad_stock):
    """Anular marca la aplicación y su baja (conserva el historial, no borra) y devuelve las dosis del frasco."""
    sanidad = sanidad_stock
    frasco = _producto_y_frasco(sanidad)
    r = _aplicacion_propia(sanidad, frasco, _id("Vacas"))
    assert r["bajaStock"] is True
    # Antes de anular: la dosis sale del frasco (10 aplicadas).
    assert sanidad._dosis_aplicadas().get(frasco) == 10.0

    out = sanidad.anular_aplicacion(r["idAplicacion"], "cargada por error")
    assert out == {"idAplicacion": r["idAplicacion"], "bajaAnulada": True, "bajaYaAnulada": False}
    # Historial conservado: la fila sigue, marcada con su motivo.
    apl = _sql("SELECT Anulado, MotivoAnulacion FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion = ?",
               (r["idAplicacion"],))[0]
    assert apl[0] == 1 and apl[1] == "cargada por error"
    assert _sql("SELECT COUNT(*) FROM dbo.GanAplicacionDetalle WHERE IdAplicacion = ?", (r["idAplicacion"],))[0][0] == 1
    # La baja queda anulada (su stock vuelve) y las dosis del frasco quedan de nuevo disponibles.
    baja = _sql("SELECT Anulada, MotivoAnulacion FROM dbo.Stock_Bajas")[0]
    assert baja[0] == 1 and baja[1] == "cargada por error"
    assert sanidad._dosis_aplicadas().get(frasco, 0.0) == 0.0


def test_t068_anular_sin_baja_para_terceros(sanidad_stock, monkeypatch):
    """Aplicación a terceros con producto propio del dueño: no tiene baja; anular solo marca la aplicación."""
    sanidad = sanidad_stock
    _sql("IF OBJECT_ID('dbo.Rubros') IS NOT NULL DROP TABLE dbo.Rubros")
    monkeypatch.setattr(sanidad, "_rubro_baja_sanitaria", _rubro_baja_sanitaria_real)
    frasco = _producto_y_frasco(sanidad)
    r = sanidad.registrar_aplicacion(
        {"fecha": date(2026, 5, 1), "establecimiento": 1, "idFrasco": frasco,
         "detalle": [{"categoria": _id("Vacas"), "dueno": "tercero", "cabezas": 10}]}, "prueba")
    assert r["bajaStock"] is False

    out = sanidad.anular_aplicacion(r["idAplicacion"], "revisar con el PDF")
    assert out == {"idAplicacion": r["idAplicacion"], "bajaAnulada": False, "bajaYaAnulada": False}
    assert _sql("SELECT Anulado FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion = ?", (r["idAplicacion"],))[0][0] == 1
    assert _sql("SELECT COUNT(*) FROM dbo.Stock_Bajas")[0][0] == 0


def test_t068_reintento_sin_motivo_y_doble_anulacion(sanidad_stock):
    """Motivo obligatorio y reintento: anular dos veces la misma aplicación se rechaza, sin tocar el stock."""
    sanidad = sanidad_stock
    frasco = _producto_y_frasco(sanidad)
    r = _aplicacion_propia(sanidad, frasco, _id("Vacas"))
    with pytest.raises(ValueError, match="motivo"):
        sanidad.anular_aplicacion(r["idAplicacion"], "   ")
    with pytest.raises(LookupError):
        sanidad.anular_aplicacion(999999, "no existe")
    sanidad.anular_aplicacion(r["idAplicacion"], "cargada por error")
    with pytest.raises(ValueError, match="ya está anulada"):
        sanidad.anular_aplicacion(r["idAplicacion"], "otra vez")
    # Una sola baja anulada (el reintento no agregó ni volvió a tocar nada).
    assert _sql("SELECT COUNT(*) FROM dbo.Stock_Bajas WHERE Anulada = 1")[0][0] == 1


def test_t068_fallo_al_marcar_la_aplicacion_revierte_la_baja(sanidad_stock, monkeypatch):
    """Si falla la escritura de la aplicación después de anular la baja, se revierten las dos (misma transacción)."""
    sanidad = sanidad_stock
    from src.db import connection

    frasco = _producto_y_frasco(sanidad)
    r = _aplicacion_propia(sanidad, frasco, _id("Vacas"))

    def boom(sql, params=()):
        raise RuntimeError("fallo inducido al marcar la aplicación")

    monkeypatch.setattr(connection, "execute_write", boom)
    with pytest.raises(RuntimeError):
        sanidad.anular_aplicacion(r["idAplicacion"], "cargada por error")
    # Nada quedó anulado: ni la baja ni la aplicación, y el bloqueo se liberó.
    assert _sql("SELECT Anulado FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion = ?", (r["idAplicacion"],))[0][0] == 0
    assert _sql("SELECT Anulada FROM dbo.Stock_Bajas")[0][0] == 0
    assert _sql("SELECT APPLOCK_TEST('public', 'LaHerencia:ganaderia:sanidad', 'Exclusive', 'Session')")[0][0] == 1


# --- TEC-018: la baja sanitaria solo se anula desde Sanidad -------------------------------------------

def test_tec018_stock_no_puede_anular_baja_sanitaria(sanidad_stock):
    """El flujo ordinario de Stock rechaza anular una baja «Aplicación sanitaria» y deja ambas activas."""
    from src.features.remitos import stock_repo
    sanidad = sanidad_stock
    frasco = _producto_y_frasco(sanidad)
    r = _aplicacion_propia(sanidad, frasco, _id("Vacas"))
    id_baja = _sql("SELECT IdBaja FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion = ?",
                   (r["idAplicacion"],))[0][0]

    # Vía ordinaria de Stock: se niega y avisa que se anula desde Sanidad.
    with pytest.raises(ValueError, match="Sanidad"):
        stock_repo.anular_baja(id_baja, "limpieza de bajas")
    # Nada se tocó: la aplicación sigue activa, la baja sin anular y el frasco con sus dosis consumidas.
    assert _sql("SELECT Anulado FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion = ?", (r["idAplicacion"],))[0][0] == 0
    assert _sql("SELECT Anulada FROM dbo.Stock_Bajas WHERE IdBaja = ?", (id_baja,))[0][0] == 0
    assert sanidad._dosis_aplicadas().get(frasco) == 10.0

    # La vía interna sanitaria sí las anula juntas.
    out = sanidad.anular_aplicacion(r["idAplicacion"], "cargada por error")
    assert out == {"idAplicacion": r["idAplicacion"], "bajaAnulada": True, "bajaYaAnulada": False}
    assert _sql("SELECT Anulada FROM dbo.Stock_Bajas WHERE IdBaja = ?", (id_baja,))[0][0] == 1


def test_tec018_baja_anulada_de_antes_no_se_repara(sanidad_stock):
    """Si la baja ya estaba anulada de antes, anular la aplicación no repara el dato ni vuelve a tocar el stock."""
    from src.features.remitos import stock_repo
    sanidad = sanidad_stock
    frasco = _producto_y_frasco(sanidad)
    r = _aplicacion_propia(sanidad, frasco, _id("Vacas"))
    id_baja = _sql("SELECT IdBaja FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion = ?",
                   (r["idAplicacion"],))[0][0]
    # Estado previo inconsistente: la baja ya quedó anulada (p. ej. corrección de datos anterior).
    stock_repo.anular_baja(id_baja, "anulada antes", sanitario=True)

    out = sanidad.anular_aplicacion(r["idAplicacion"], "cargada por error")
    assert out == {"idAplicacion": r["idAplicacion"], "bajaAnulada": False, "bajaYaAnulada": True}
    # La aplicación queda anulada; el motivo de la baja NO se pisó (no hubo reparación automática).
    assert _sql("SELECT Anulado FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion = ?", (r["idAplicacion"],))[0][0] == 1
    assert _sql("SELECT MotivoAnulacion FROM dbo.Stock_Bajas WHERE IdBaja = ?", (id_baja,))[0][0] == "anulada antes"


def test_tec018_motivo_demasiado_largo(sanidad_stock):
    """El motivo debe entrar en ambos registros (máx. 255, la columna más corta): se rechaza si no cabe."""
    sanidad = sanidad_stock
    frasco = _producto_y_frasco(sanidad)
    r = _aplicacion_propia(sanidad, frasco, _id("Vacas"))
    with pytest.raises(ValueError, match="demasiado largo"):
        sanidad.anular_aplicacion(r["idAplicacion"], "x" * 256)
    # Rechazado antes de tocar nada: la aplicación sigue activa.
    assert _sql("SELECT Anulado FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion = ?", (r["idAplicacion"],))[0][0] == 0


# --- T071/T072: trabajos veterinarios, observados y actas (con SQL real) ------------------------------
# El stock a la fecha (Compras/remitos) se simula; lo transaccional (factura única del veterinario, idempotencia
# del acta por huella, bytes del archivo original, contraste vs teórica) usa SQL real.

def _acta_xlsx(filas, tilde=False) -> bytes:
    import io
    from openpyxl import Workbook

    wb = Workbook()
    wb.active.append(["Categoría" if tilde else "Categoria", "Cabezas"])
    for cat, cab in filas:
        wb.active.append([cat, cab])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def actas_fixture(localdb, monkeypatch):
    """Compras del veterinario + vista de importe + stub de stock. Tablas sintéticas borradas al terminar."""
    from scripts import ganaderia_tablas_20261125 as e1
    from src.features.ganaderia import stock, veterinaria

    _aplicar(localdb)
    _sql(e1.TABLAS["GanCategoriaAlias"])
    _sql("CREATE TABLE dbo.Compras (IdDeuda int PRIMARY KEY, IdContacto int, Fecha date, "
         "[Tipo documento] nvarchar(30), [Nro Documento] nvarchar(50), Moneda nvarchar(15))")
    _sql("CREATE VIEW dbo.vw_Compras_ImporteDocumento AS SELECT IdDeuda, 800 AS ImporteDocumento FROM dbo.Compras")
    vacas = _id("Vacas")
    monkeypatch.setattr(stock, "stock", lambda f, establecimiento=None, dueno=None: {
        "categorias": [{"idCategoria": vacas, "categoria": "Vacas", "cabezas": 11}]})
    try:
        yield veterinaria, vacas
    finally:
        _sql("IF OBJECT_ID('dbo.vw_Compras_ImporteDocumento') IS NOT NULL DROP VIEW dbo.vw_Compras_ImporteDocumento")
        _sql("IF OBJECT_ID('dbo.Compras') IS NOT NULL DROP TABLE dbo.Compras")
        _sql("IF OBJECT_ID('dbo.GanCategoriaAlias') IS NOT NULL DROP TABLE dbo.GanCategoriaAlias")


def test_t071_factura_veterinario_unica_y_lista_tildable(actas_fixture):
    veterinaria, _ = actas_fixture
    _sql("INSERT INTO dbo.Compras VALUES (17, 220, '2026-11-02', N'Factura', 'AUD-17', 'ARS'), "
         "(18, 221, '2026-11-02', N'Factura', 'AUD-18', 'ARS')")
    assert [f["idCompra"] for f in veterinaria.facturas_veterinario()] == [17]  # solo la de Basterrechea (220)
    i = veterinaria.crear_trabajo({"fecha": date(2026, 11, 2), "tipo": "Tacto", "cabezas": 12,
                                   "resultadoPositivo": 10, "resultadoNegativo": 2, "idCompra": 17}, "prueba")
    assert veterinaria.facturas_veterinario() == []  # ya vinculada: sale de la lista
    with pytest.raises(ValueError, match="ya está vinculada"):
        veterinaria.crear_trabajo({"fecha": date(2026, 11, 2), "tipo": "Tacto", "cabezas": 12, "idCompra": 17}, "x")
    with pytest.raises(ValueError, match="no es del veterinario"):
        veterinaria.crear_trabajo({"fecha": date(2026, 11, 2), "tipo": "Tacto", "cabezas": 12, "idCompra": 18}, "x")
    # Observado colgado del trabajo: caravana/CUIG quedan como texto, sin resultado ni destino.
    o = veterinaria.crear_observado({"fecha": date(2026, 11, 2), "caravana": "000123", "cuig": "0009",
                                     "motivo": "Control", "idTrabajo": i}, "prueba")
    assert tuple(_sql("SELECT Caravana, Cuig, Resultado, Destino FROM dbo.GanObservado WHERE IdObservado = ?",
                      (o,))[0]) == ("000123", "0009", None, None)


def test_t072_acta_previsualiza_sin_escribir_confirma_y_reintenta_con_idacta(actas_fixture):
    veterinaria, _ = actas_fixture
    contenido = _acta_xlsx([("Vacas", 9)], tilde=True)  # TEC-024: encabezado con tilde

    def filas():
        return tuple(_sql(f"SELECT COUNT(*) FROM dbo.{t}")[0][0]
                     for t in ("GanImportacion", "GanActaVacunacion", "GanActaDetalle"))

    previo = veterinaria.importar_acta(contenido, date(2026, 11, 2), 1, "acta.xlsx", "prueba", confirmar=False)
    assert previo["conteos"]["nuevos"] == 1 and filas() == (0, 0, 0)  # vista previa no escribe
    guardado = veterinaria.importar_acta(contenido, date(2026, 11, 2), 1, "acta.xlsx", "prueba", confirmar=True)
    assert filas() == (1, 1, 1) and guardado["idActa"] and guardado["reprocesado"] is False
    # Reintento con el archivo renombrado: misma huella, sin escrituras nuevas y MISMA referencia idActa (TEC-024).
    reintento = veterinaria.importar_acta(contenido, date(2026, 11, 2), 1, "acta-renombrada.xlsx", "prueba",
                                          confirmar=True)
    assert filas() == (1, 1, 1)
    assert reintento == {**guardado, "reprocesado": True}
    # Contraste contra la existencia teórica (stub: 11 vacas): 9 del acta - 11 = -2.
    contraste, = veterinaria.actas_vs_teorica()
    dif, = contraste["diferencias"]
    assert (dif["cabezasActa"], dif["cabezasTeorica"], dif["diferencia"]) == (9, 11, -2)


def test_t072_acta_manual_pdf_conserva_bytes_y_tipo(actas_fixture):
    veterinaria, _ = actas_fixture
    original = b"%PDF-1.4 acta escaneada sin texto"
    r = veterinaria.importar_acta(original, date(2026, 11, 2), 1, "acta.pdf", "prueba", confirmar=True,
                                  renglones=[{"categoria": "Vacas", "cabezas": 9}], tipo_archivo="pdf")
    assert r["tipoArchivo"] == "pdf" and r["idActa"]
    guardado = veterinaria.archivo_acta(r["idActa"])
    assert guardado["tipoArchivo"] == "pdf" and guardado["contenido"] == original  # bytes originales conservados
    # Reintento con el mismo PDF: idempotente por huella, sin escrituras nuevas.
    r2 = veterinaria.importar_acta(original, date(2026, 11, 2), 1, "otra.pdf", "prueba", confirmar=True,
                                   renglones=[{"categoria": "Vacas", "cabezas": 9}], tipo_archivo="pdf")
    assert r2["reprocesado"] is True and r2["idActa"] == r["idActa"]
    assert _sql("SELECT COUNT(*) FROM dbo.GanActaVacunacion")[0][0] == 1


def test_t072_acta_sin_filas_validas_no_registra(actas_fixture):
    veterinaria, _ = actas_fixture
    with pytest.raises(ValueError, match="ninguna categoría"):
        veterinaria.importar_acta(b"%PDF x", date(2026, 11, 2), 1, "acta.pdf", "prueba", confirmar=True,
                                  renglones=[{"categoria": "Categoria inexistente", "cabezas": 5}], tipo_archivo="pdf")
    assert _sql("SELECT COUNT(*) FROM dbo.GanActaVacunacion")[0][0] == 0


# --- T093: recuento de insumos desde pantalla (concurrencia + rollback con SQL real) -------------------

@pytest.fixture
def recuento_stock_fixture(localdb, monkeypatch):
    """Tablas sintéticas de Stock_Recuentos, Stock_Ajustes y Ordenes_Trabajo para T093. Borradas al terminar."""
    from src.db import connection
    from src.features.imputacion import progresivo
    from src.features.remitos import recuento, stock_repo

    _aplicar(localdb)
    _sql("""CREATE TABLE dbo.Stock_Recuentos (
            IdRecuento int IDENTITY(1,1) PRIMARY KEY, Fecha datetime NOT NULL, Motivo nvarchar(255) NOT NULL,
            Anulado bit NOT NULL DEFAULT 0, MotivoAnulacion nvarchar(255) NULL)""")
    _sql("""CREATE TABLE dbo.Stock_Ajustes (
            IdAjuste int IDENTITY(1,1) PRIMARY KEY, Fecha datetime NOT NULL, IdProducto int NOT NULL,
            Cantidad float NOT NULL, CostoUnitario float NULL, Motivo nvarchar(255) NOT NULL,
            Anulado bit NOT NULL DEFAULT 0, MotivoAnulacion nvarchar(255) NULL)""")
    _sql("""CREATE TABLE dbo.Stock_Recuentos_Detalle (
            IdRecuentoDetalle int IDENTITY(1,1) PRIMARY KEY,
            IdRecuento int NOT NULL FOREIGN KEY REFERENCES dbo.Stock_Recuentos(IdRecuento),
            IdProducto int NOT NULL, Sistema float NOT NULL, Contado float NOT NULL,
            DesdeFecha datetime NULL,
            IdAjusteSinImputar int NULL FOREIGN KEY REFERENCES dbo.Stock_Ajustes(IdAjuste),
            Observaciones nvarchar(255) NULL)""")
    _sql("""CREATE TABLE dbo.Ordenes_Trabajo (
            IdOrdenTrabajo int PRIMARY KEY, Estado nvarchar(30) NOT NULL,
            FechaEjecucion datetime NULL, FechaPedido datetime NULL)""")
    _sql("""CREATE TABLE dbo.Ordenes_Trabajo_Insumos (
            IdOrdenInsumo int PRIMARY KEY,
            IdOrdenTrabajo int NOT NULL FOREIGN KEY REFERENCES dbo.Ordenes_Trabajo(IdOrdenTrabajo),
            IdProducto int NOT NULL, CantidadTotal float NOT NULL)""")
    _sql("""CREATE TABLE dbo.Ordenes_Trabajo_AjustesRecuento (
            IdAjusteRecuento int IDENTITY(1,1) PRIMARY KEY,
            IdRecuentoDetalle int NOT NULL FOREIGN KEY REFERENCES dbo.Stock_Recuentos_Detalle(IdRecuentoDetalle),
            IdOrdenInsumo int NOT NULL FOREIGN KEY REFERENCES dbo.Ordenes_Trabajo_Insumos(IdOrdenInsumo),
            Cantidad float NOT NULL)""")

    # Escenario base: 100 LTS entrados el 01/11/2026 + orden 501 que consumió 40 LTS el 10/11/2026 => saldo 60 LTS.
    _sql("INSERT INTO dbo.Ordenes_Trabajo (IdOrdenTrabajo, Estado, FechaEjecucion, FechaPedido) "
         "VALUES (501, 'Ejecutada', '2026-11-10', '2026-11-09')")
    _sql("INSERT INTO dbo.Ordenes_Trabajo_Insumos (IdOrdenInsumo, IdOrdenTrabajo, IdProducto, CantidadTotal) "
         "VALUES (101, 501, 501, 40.0)")

    def _kardex_sql(id_producto: int) -> dict:
        """Calcula el saldo cronológico desde LocalDB (misma conexión/transacción activa bajo el bloqueo)."""
        if id_producto == 502:
            # Producto 502: 10 LTS sin órdenes (para probar Stock_Ajustes sin imputar)
            movs = [{"fecha": "2026-11-01", "cantidad": 10.0}]
        else:
            movs = [{"fecha": "2026-11-01", "cantidad": 100.0}]
        ordenes = connection.fetch_all(
            """
            SELECT COALESCE(ot.FechaEjecucion, ot.FechaPedido) AS fecha,
                   oti.CantidadTotal + ISNULL((
                       SELECT SUM(ar.Cantidad) FROM dbo.Ordenes_Trabajo_AjustesRecuento ar
                       JOIN dbo.Stock_Recuentos_Detalle rd ON rd.IdRecuentoDetalle = ar.IdRecuentoDetalle
                       JOIN dbo.Stock_Recuentos r ON r.IdRecuento = rd.IdRecuento
                       WHERE r.Anulado = 0 AND ar.IdOrdenInsumo = oti.IdOrdenInsumo), 0) AS cantidad
            FROM dbo.Ordenes_Trabajo_Insumos oti JOIN dbo.Ordenes_Trabajo ot ON ot.IdOrdenTrabajo = oti.IdOrdenTrabajo
            WHERE ot.Estado <> 'Anulada' AND oti.IdProducto = ?
            ORDER BY 1
            """,
            (id_producto,),
        )
        for o in ordenes:
            movs.append({"fecha": str(o["fecha"])[:10], "cantidad": -float(o["cantidad"])})
        ajustes = connection.fetch_all(
            "SELECT Fecha AS fecha, Cantidad AS cantidad FROM dbo.Stock_Ajustes WHERE Anulado = 0 AND IdProducto = ? ORDER BY Fecha, IdAjuste",
            (id_producto,),
        )
        for a in ajustes:
            movs.append({"fecha": str(a["fecha"])[:10], "cantidad": float(a["cantidad"])})
        movs.sort(key=lambda m: m["fecha"])
        saldo = 0.0
        for m in movs:
            saldo += m["cantidad"]
            m["saldo"] = round(saldo, 4)
        return {"movimientos": movs}

    monkeypatch.setattr(stock_repo, "existencias", lambda estado="todos": {
        "items": [
            {"idProducto": 501, "producto": "Herbicida sintético", "unidadBase": "LTS", "costoPromedio": 4000.0},
            {"idProducto": 502, "producto": "Coadyuvante sintético", "unidadBase": "LTS", "costoPromedio": 2500.0},
        ]
    })
    monkeypatch.setattr(stock_repo, "kardex", _kardex_sql)
    monkeypatch.setattr(progresivo, "recalcular_seguro", lambda fn, *a: None)
    try:
        yield recuento
    finally:
        for t in (
            "Ordenes_Trabajo_AjustesRecuento",
            "Ordenes_Trabajo_Insumos",
            "Ordenes_Trabajo",
            "Stock_Recuentos_Detalle",
            "Stock_Ajustes",
            "Stock_Recuentos",
        ):
            _sql(f"IF OBJECT_ID('dbo.{t}') IS NOT NULL DROP TABLE dbo.[{t}]")


def _dos_recuentos_insumos(recuento, cantidad_a: float, cantidad_b: float):
    resultados, errores = [], []

    def run(cant: float, etiqueta: str):
        try:
            resultados.append(recuento.aplicar_carga(
                date(2026, 11, 20),
                f"Recuento simultáneo {etiqueta}",
                [{"idProducto": 501, "cantidad": cant, "unidad": "LTS"}],
            ))
        except Exception as exc:  # noqa: BLE001
            errores.append(exc)

    hilos = [threading.Thread(target=run, args=(cantidad_a, "A")), threading.Thread(target=run, args=(cantidad_b, "B"))]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(30)
    return resultados, errores


def test_t093_dos_recuentos_simultaneos_uno_espera_y_relee(recuento_stock_fixture, monkeypatch):
    """T093: dos recuentos simultáneos del mismo producto (saldo 60, ambos cuentan 50) se serializan con
    `LaHerencia:stock:recuento`: el primero ajusta +10 en la orden y el segundo relee saldo 50 y no vuelve a ajustar."""
    recuento = recuento_stock_fixture
    from src.db import connection

    barrera = threading.Barrier(2, timeout=20)
    real_tx = connection.ganaderia_transaction
    real_eval = recuento._evaluar_carga

    @contextmanager
    def tx_con_barrera(op, ejercicio=None):
        barrera.wait()  # ambos llegan juntos ANTES del bloqueo
        with real_tx(op, ejercicio):
            yield

    def eval_lento(fecha, renglones):
        time.sleep(0.25)  # abre la ventana de carrera si no hubiese bloqueo
        return real_eval(fecha, renglones)

    monkeypatch.setattr(connection, "ganaderia_transaction", tx_con_barrera)
    monkeypatch.setattr(recuento, "_evaluar_carga", eval_lento)

    resultados, errores = _dos_recuentos_insumos(recuento, 50.0, 50.0)
    assert not errores and len(resultados) == 2
    assert sorted(r["ajustesOrden"] for r in resultados) == [0, 1]
    assert sorted(r["sinDiferencia"] for r in resultados) == [0, 1]
    assert _sql("SELECT COUNT(*) FROM dbo.Stock_Recuentos")[0][0] == 2
    assert float(_sql("SELECT SUM(Cantidad) FROM dbo.Ordenes_Trabajo_AjustesRecuento")[0][0]) == 10.0
    sistemas = sorted(float(r[0]) for r in _sql("SELECT Sistema FROM dbo.Stock_Recuentos_Detalle"))
    assert sistemas == [50.0, 60.0]  # el segundo releyó el nuevo saldo 50.0
    assert _sql("SELECT APPLOCK_TEST('public', 'LaHerencia:stock:recuento', 'Exclusive', 'Session')")[0][0] == 1


def test_t093_control_negativo_sin_bloqueo_duplica_ajuste(recuento_stock_fixture, monkeypatch):
    """Control negativo: sin el bloqueo, ambos recuentos leen saldo 60 y duplican el ajuste (+20 en vez de +10)."""
    recuento = recuento_stock_fixture
    from src.db import connection

    barrera_antes = threading.Barrier(2, timeout=20)
    barrera_despues_lectura = threading.Barrier(2, timeout=20)
    real_eval = recuento._evaluar_carga

    @contextmanager
    def sin_bloqueo(op, ejercicio=None):
        barrera_antes.wait()
        yield

    def eval_sincronizado(fecha, renglones):
        res = real_eval(fecha, renglones)
        barrera_despues_lectura.wait()  # ambos ya leyeron 60 antes de que ninguno escriba
        return res

    monkeypatch.setattr(connection, "ganaderia_transaction", sin_bloqueo)
    monkeypatch.setattr(recuento, "_evaluar_carga", eval_sincronizado)

    resultados, errores = _dos_recuentos_insumos(recuento, 50.0, 50.0)
    assert not errores and len(resultados) == 2
    # Sin bloqueo ambos aplicaron +10 (corrupción: total +20 sobre la orden)
    assert float(_sql("SELECT SUM(Cantidad) FROM dbo.Ordenes_Trabajo_AjustesRecuento")[0][0]) == 20.0
    sistemas = [float(r[0]) for r in _sql("SELECT Sistema FROM dbo.Stock_Recuentos_Detalle")]
    assert sistemas == [60.0, 60.0]


def test_t093_fallo_al_grabar_ajuste_de_orden_revierte_todo_el_recuento(recuento_stock_fixture, monkeypatch):
    """T093: un fallo al grabar el ajuste en `Ordenes_Trabajo_AjustesRecuento` (FK inválida) revierte cabecera,
    detalles y ajustes sin imputar de todo el recuento, y libera el bloqueo."""
    recuento = recuento_stock_fixture
    real_ordenes = recuento._ordenes_del_periodo

    def ordenes_con_fk_invalida(pid, desde, hasta):
        if pid == 501:
            return [{"idOrdenInsumo": 999999, "idOrdenTrabajo": 999, "fecha": "2026-11-10", "cantidad": 40.0}]
        return real_ordenes(pid, desde, hasta)

    monkeypatch.setattr(recuento, "_ordenes_del_periodo", ordenes_con_fk_invalida)

    with pytest.raises(pyodbc.IntegrityError):
        recuento.aplicar_carga(
            date(2026, 11, 20),
            "Recuento que debe revertir entero",
            [
                {"idProducto": 502, "cantidad": 13.0, "unidad": "LTS"},  # genera Stock_Ajustes (sin órdenes)
                {"idProducto": 501, "cantidad": 50.0, "unidad": "LTS"},  # falla FK al grabar ajuste de orden
            ],
        )

    assert _sql("SELECT COUNT(*) FROM dbo.Stock_Recuentos")[0][0] == 0
    assert _sql("SELECT COUNT(*) FROM dbo.Stock_Recuentos_Detalle")[0][0] == 0
    assert _sql("SELECT COUNT(*) FROM dbo.Stock_Ajustes")[0][0] == 0
    assert _sql("SELECT COUNT(*) FROM dbo.Ordenes_Trabajo_AjustesRecuento")[0][0] == 0
    assert _sql("SELECT APPLOCK_TEST('public', 'LaHerencia:stock:recuento', 'Exclusive', 'Session')")[0][0] == 1


# --- TEC-030: plazo histórico de carencia, corrección trazable y desconocido histórico ----------------

def test_tec030_plazo_historico_edicion_catalogo_y_correccion_trazable(sanidad_stock, monkeypatch):
    """TEC-030 (Sergio, 30/11/2026):
    1. Registrar aplicación con producto de 12 días persiste 12 + fuente en la aplicación.
    2. Editar el catálogo del producto a 3 días no altera la aplicación anterior (venta al día 8 sigue avisando).
    3. Una aplicación posterior toma 3 días.
    4. Corregir explícitamente la primera aplicación a 3 días cambia el aviso y conserva evidencia 12 -> 3.
    5. Un registro histórico sin plazo (`CarenciaDias IS NULL`) queda visible como `carencia_desconocida` y jamás
       imputa retroactivamente los 3 días del catálogo.
    """
    from src.features.ganaderia import stock
    from src.features.ventas_hacienda import repository as vh_repo

    sanidad = sanidad_stock
    vacas = _id("Vacas")
    _sql("CREATE VIEW dbo.vw_ProductosBase AS SELECT 5000 AS IdProducto, N'Antiparasitario sintético' AS Producto")
    monkeypatch.setattr(stock, "categoria_de_tipo_hacienda", lambda: {1: vacas})
    try:
        sanidad.guardar_producto(5000, {
            "tipo": "antiparasitario", "dosisPorCabeza": 1.0, "unidadDosis": "ml",
            "carenciaDias": 12, "fuenteCarencia": "Prospecto v1",
        }, "sergio")
        frasco = sanidad.crear_frasco({
            "idProducto": 5000, "serie": "S-TEC030", "vencimiento": date(2030, 1, 1), "dosisIniciales": 100,
        }, "sergio")

        # 1. Aplicación #1 con 12 días
        apl1 = sanidad.registrar_aplicacion({
            "fecha": date(2026, 5, 1), "establecimiento": 1, "idFrasco": frasco,
            "detalle": [{"categoria": vacas, "dueno": "propio", "cabezas": 5}],
        }, "sierra")
        assert apl1["carenciaDias"] == 12 and apl1["fuenteCarencia"] == "Prospecto v1"
        row1 = _sql("SELECT CarenciaDias, FuenteCarencia FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion = ?",
                    (apl1["idAplicacion"],))[0]
        assert row1[0] == 12 and row1[1] == "Prospecto v1"

        # 2. Editar catálogo a 3 días: NO cambia la aplicación anterior
        sanidad.guardar_producto(5000, {
            "tipo": "antiparasitario", "dosisPorCabeza": 1.0, "unidadDosis": "ml",
            "carenciaDias": 3, "fuenteCarencia": "Prospecto v2",
        }, "sergio")
        linea_venta = [{"idTipoProducto": 1, "cantidad": 5, "unidadMedida": "Cabezas",
                        "pesoTotal": 2250, "precioUnitarioA": 1000}]
        avisos_dia8 = vh_repo.avisos_carencia(date(2026, 5, 9), linea_venta)
        assert len(avisos_dia8) == 1
        assert avisos_dia8[0]["tipo"] == "carencia" and avisos_dia8[0]["carenciaDias"] == 12
        assert avisos_dia8[0]["idAplicacion"] == apl1["idAplicacion"]

        # 3. Aplicación #2 posterior usa 3 días
        apl2 = sanidad.registrar_aplicacion({
            "fecha": date(2026, 5, 1), "establecimiento": 1, "idFrasco": frasco,
            "detalle": [{"categoria": vacas, "dueno": "propio", "cabezas": 5}],
        }, "sierra")
        assert apl2["carenciaDias"] == 3 and apl2["fuenteCarencia"] == "Prospecto v2"

        # 4. Corrección administrativa explícita de apl1: 12 -> 3 con trazabilidad
        with pytest.raises(ValueError, match="motivo"):
            sanidad.corregir_carencia_aplicacion(apl1["idAplicacion"], 3, "Marbete lote S-TEC030", "", "sergio")
        corr = sanidad.corregir_carencia_aplicacion(
            apl1["idAplicacion"], 3, "Marbete lote S-TEC030", "Verificado contra marbete", "sergio"
        )
        assert corr["carenciaDiasAnterior"] == 12 and corr["carenciaDias"] == 3
        assert corr["fuenteCarenciaAnterior"] == "Prospecto v1" and corr["fuenteCarencia"] == "Marbete lote S-TEC030"
        assert corr["usuario"] == "sergio" and corr["fechaCorreccion"]

        # Venta al día 8 ya no tiene aviso (ambas aplicaciones vencieron el día 4)
        assert vh_repo.avisos_carencia(date(2026, 5, 9), linea_venta) == []

        hist = sanidad.historial_carencia_aplicacion(apl1["idAplicacion"])
        assert len(hist) == 1
        assert hist[0]["carenciaDiasAnterior"] == 12 and hist[0]["carenciaDiasNueva"] == 3
        assert hist[0]["motivo"] == "Verificado contra marbete" and hist[0]["usuario"] == "sergio"

        # 5. Registro histórico sin plazo (CarenciaDias NULL): visible y revisable, jamás imputa catálogo (3)
        id_hist = _sql(
            "INSERT INTO dbo.GanAplicacionSanitaria (Fecha, IdEstablecimiento, IdFrasco, CarenciaDias, FuenteCarencia) "
            "OUTPUT INSERTED.IdAplicacion VALUES ('2026-04-20', 1, ?, NULL, NULL)", (frasco,)
        )[0][0]
        _sql(
            "INSERT INTO dbo.GanAplicacionDetalle (IdAplicacion, IdCategoria, Dueno, Cabezas, Dosis, DosisPropia) "
            "VALUES (?, ?, 'propio', 2, 2.0, 1)", (id_hist, vacas)
        )
        sin_c = sanidad.aplicaciones_sin_carencia()
        assert [a["idAplicacion"] for a in sin_c] == [id_hist]
        avisos_hist = vh_repo.avisos_carencia(date(2026, 5, 9), linea_venta)
        assert len(avisos_hist) == 1
        assert avisos_hist[0]["tipo"] == "carencia_desconocida" and avisos_hist[0]["datoIncompleto"] is True
        assert avisos_hist[0]["carenciaDias"] is None and avisos_hist[0]["idAplicacion"] == id_hist
    finally:
        _sql("IF OBJECT_ID('dbo.vw_ProductosBase') IS NOT NULL DROP VIEW dbo.vw_ProductosBase")
