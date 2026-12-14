"""013 · TEC-004/005/006 contra SQL Server real en una instancia PRIVADA de LocalDB.

Solo datos sintéticos. Nunca toca `WC` de producción: la prueba se salta si no
se define `LA_HERENCIA_LOCALDB_013` con el nombre de una instancia LocalDB, y
reemplaza `CONNECTION_STRING` por `(localdb)\\<instancia>` (base `WC` creada acá).

    sqllocaldb create LaHerenciaClaude013 && sqllocaldb start LaHerenciaClaude013
    $env:LA_HERENCIA_LOCALDB_013 = "LaHerenciaClaude013"
    python -m pytest -q tests/localdb/test_carga_resumenes_013_localdb.py

BNA: sin `xlwt` no se puede generar un `.xls`; se reemplaza solo el lector
(`excel_import.validar_y_previsualizar`, con tests propios) y todo lo demás
(bloqueo, lectura de existentes, INSERT, carga, vínculos) corre contra SQL real.
Galicia va de punta a punta con `.xlsx` reales por la API.
"""

from __future__ import annotations

import io
import os
import threading
import time
from contextlib import contextmanager
from datetime import date, datetime

import pyodbc
import pytest

INSTANCIA = os.environ.get("LA_HERENCIA_LOCALDB_013")
pytestmark = pytest.mark.skipif(not INSTANCIA, reason="definir LA_HERENCIA_LOCALDB_013 (instancia LocalDB privada)")

DRIVER = "ODBC Driver 17 for SQL Server"


def _cs(base: str) -> str:
    return f"Driver={{{DRIVER}}};Server=(localdb)\\{INSTANCIA};Database={base};Trusted_Connection=Yes"


DDL = [
    "IF OBJECT_ID('dbo.CargasResumenBancario_Movimientos') IS NOT NULL DROP TABLE dbo.CargasResumenBancario_Movimientos",
    "IF OBJECT_ID('dbo.CargasResumenBancario') IS NOT NULL DROP TABLE dbo.CargasResumenBancario",
    "IF OBJECT_ID('dbo.[Movimientos BNA]') IS NOT NULL DROP TABLE dbo.[Movimientos BNA]",
    "IF OBJECT_ID('dbo.[Movimientos Galicia]') IS NOT NULL DROP TABLE dbo.[Movimientos Galicia]",
    "IF OBJECT_ID('dbo.CuentasBancarias') IS NOT NULL DROP TABLE dbo.CuentasBancarias",
    "IF OBJECT_ID('dbo.Contactos') IS NOT NULL DROP TABLE dbo.Contactos",
    """CREATE TABLE dbo.[Movimientos BNA] (IdMovimientoBNA int IDENTITY PRIMARY KEY,
        [Fecha / Hora Mov#] datetime, [Nro# Comprobante] float, Concepto nvarchar(200), Importe money,
        IdContacto int, IdCuentaBancaria int, CertezaCuenta varchar(20))""",
    """CREATE TABLE dbo.[Movimientos Galicia] (IdMovimiento int IDENTITY PRIMARY KEY, Fecha datetime,
        [Descripción] nvarchar(200), [Débitos] money, [Créditos] money, [Número de Comprobante] float,
        Saldo money, IdContacto int, Contacto nvarchar(200))""",
    "CREATE TABLE dbo.CuentasBancarias (IdCuentaBancaria int PRIMARY KEY, Banco varchar(20), FechaBaja datetime)",
    "INSERT INTO dbo.CuentasBancarias VALUES (7, 'BNA', NULL)",
    "CREATE TABLE dbo.Contactos (IdContacto int PRIMARY KEY, [Razon Social] nvarchar(200))",
    """CREATE TABLE dbo.CargasResumenBancario (IdCarga int NOT NULL IDENTITY PRIMARY KEY, Banco varchar(20) NOT NULL,
        NombreArchivo nvarchar(260) NOT NULL, FechaHoraCarga datetime2 NOT NULL DEFAULT SYSUTCDATETIME(),
        CantidadCargados int NOT NULL, CantidadOmitidosDuplicado int NOT NULL, CantidadOmitidosIncompletos int NOT NULL,
        Origen varchar(10) NULL, Cuenta varchar(50) NULL, HuellaSha256 char(64) NULL, ResultadoJson nvarchar(max) NULL)""",
    # TEC-007: identidad única del archivo (banco+cuenta+formato+huella) como en la migración real.
    """CREATE UNIQUE INDEX UX_CargasResumenBancario_Identidad
        ON dbo.CargasResumenBancario (Banco, Cuenta, Origen, HuellaSha256) WHERE HuellaSha256 IS NOT NULL""",
    """CREATE TABLE dbo.CargasResumenBancario_Movimientos (
        IdCarga int NOT NULL REFERENCES dbo.CargasResumenBancario(IdCarga), Banco varchar(20) NOT NULL,
        IdMovimiento int NOT NULL, Fundamento nvarchar(400) NULL,
        CONSTRAINT PK_CRBM PRIMARY KEY (Banco, IdMovimiento))""",
]


def _sql(sql: str, params: tuple = ()):
    conn = pyodbc.connect(_cs("WC"), autocommit=True)
    try:
        cur = conn.cursor()
        cur.execute(sql, params)
        return cur.fetchall() if cur.description else None
    finally:
        conn.close()


def _escalar(sql: str, params: tuple = ()):
    return _sql(sql, params)[0][0]


@pytest.fixture
def db(monkeypatch):
    from src.db import connection
    from src.features.tesoreria import auto_conciliacion

    # Archivos propios: no reutilizar ni pisar el WC.mdf de otra instancia.
    carpeta = os.path.join(os.environ.get("TEMP", "."), f"laherencia-localdb-013-{INSTANCIA}")
    os.makedirs(carpeta, exist_ok=True)
    mdf, ldf = (os.path.join(carpeta, n) for n in ("WC013.mdf", "WC013_log.ldf"))
    master = pyodbc.connect(_cs("master"), autocommit=True)
    if master.cursor().execute("SELECT DB_ID('WC')").fetchone()[0] is None:
        master.cursor().execute(
            f"CREATE DATABASE WC ON (NAME = WC013, FILENAME = '{mdf}') LOG ON (NAME = WC013_log, FILENAME = '{ldf}')"
        )
    master.close()
    for stmt in DDL:
        _sql(stmt)
    assert connection.DATABASE == "WC"
    monkeypatch.setattr(connection, "CONNECTION_STRING", _cs("WC"))
    assert "(localdb)" in connection.CONNECTION_STRING.lower()

    llamadas = []

    def _post_commit():
        # Debe correr con la transacción ya confirmada: el bloqueo está libre y
        # los movimientos ya se ven desde otra sesión.
        libre = _escalar("SELECT APPLOCK_TEST('public', 'LaHerencia:carga-resumen:bna', 'Exclusive', 'Session')")
        llamadas.append((libre, _escalar("SELECT COUNT(*) FROM dbo.[Movimientos BNA]")))

    monkeypatch.setattr(auto_conciliacion, "conciliar_en_segundo_plano", _post_commit)
    return llamadas


ARCHIVOS_BNA: dict[str, list[dict]] = {}


@pytest.fixture
def lector_bna(monkeypatch):
    from src.features.tesoreria import excel_import

    real = excel_import.validar_y_previsualizar

    def fake(filename, contenido):
        if filename in ARCHIVOS_BNA:
            movs = [dict(m) for m in ARCHIVOS_BNA[filename]]
            return {"medioDetectado": "bna", "valido": True, "errores": [], "movimientosPrevisualizados": movs}
        return real(filename, contenido)

    monkeypatch.setattr(excel_import, "validar_y_previsualizar", fake)


def _mov(dia: int, importe: float, concepto: str, comp: str | None = None) -> dict:
    return {"fecha": date(2026, 11, dia), "comprobante": comp, "concepto": concepto, "importe": importe, "saldo": None}


@pytest.fixture
def concurrencia(monkeypatch):
    """Sincroniza las dos solicitudes ANTES del bloqueo y alarga la ventana entre
    la lectura de duplicados y la escritura, para que sin serialización ambas lean
    "no existe"."""
    from src.features.tesoreria import confirmacion_carga

    barrera = threading.Barrier(2, timeout=20)
    real_tx = confirmacion_carga.bank_statement_import_transaction
    real_emp = confirmacion_carga.emparejar

    @contextmanager
    def tx(banco):
        barrera.wait()
        with real_tx(banco):
            yield

    def emp(banco, movs, formato="excel", cuenta=None):
        r = real_emp(banco, movs, formato, cuenta)
        time.sleep(1.0)  # alarga la ventana entre leer existentes y escribir
        return r

    monkeypatch.setattr(confirmacion_carga, "bank_statement_import_transaction", tx)
    monkeypatch.setattr(confirmacion_carga, "emparejar", emp)
    return tx


def _en_paralelo(*trabajos):
    """Cada trabajo: (banco, nombre, contenido). El contenido define la identidad
    (huella SHA-256): mismo contenido = mismo archivo (reintento idempotente),
    contenido distinto = archivos distintos."""
    from src.features.tesoreria import confirmacion_carga

    res, errs = [None] * len(trabajos), []

    def run(i, banco, nombre, contenido):
        try:
            res[i] = confirmacion_carga.confirmar_carga(banco, nombre, contenido)
        except Exception as exc:  # pragma: no cover - se reporta abajo
            errs.append(exc)

    hilos = [threading.Thread(target=run, args=(i, *t)) for i, t in enumerate(trabajos)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(30)
    assert not errs, errs
    return res


def _conteos(banco="BNA"):
    tabla = "dbo.[Movimientos BNA]" if banco == "BNA" else "dbo.[Movimientos Galicia]"
    return (
        _escalar(f"SELECT COUNT(*) FROM {tabla}"),
        _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario_Movimientos WHERE Banco = ?", (banco,)),
        sorted(tuple(r) for r in _sql(
            "SELECT CantidadCargados, CantidadOmitidosDuplicado FROM dbo.CargasResumenBancario WHERE Banco = ?", (banco,)
        )),
    )


# --- TEC-004 ------------------------------------------------------------------------


def test_tec004_mismo_archivo_simultaneo_idempotente(db, lector_bna, concurrencia):
    """FR-020/FR-021: mismos bytes del mismo banco, en paralelo. El bloqueo serializa y
    la identidad hace que una sola haga la inserción; la otra devuelve el resultado original."""
    ARCHIVOS_BNA["a.xls"] = [_mov(20, -100.0, "COMISION", "1")]
    r = _en_paralelo(("bna", "a.xls", b"AAA"), ("bna", "a.xls", b"AAA"))
    assert sorted(x["reprocesado"] for x in r) == [False, True]
    assert all(x["insertados"] == 1 for x in r)
    assert _conteos() == (1, 1, [(1, 0)])  # un solo historial
    assert [n for _, n in db] == [1]  # solo la carga nueva dispara el segundo plano


def test_tec004_control_sin_bloqueo_el_indice_unico_evita_el_duplicado(db, lector_bna, monkeypatch):
    """Control: con el bloqueo anulado, el índice único de identidad igual impide el duplicado."""
    from src.features.tesoreria import confirmacion_carga

    barrera = threading.Barrier(2, timeout=20)

    @contextmanager
    def sin_bloqueo(banco):
        barrera.wait()
        yield

    monkeypatch.setattr(confirmacion_carga, "bank_statement_import_transaction", sin_bloqueo)
    ARCHIVOS_BNA["a.xls"] = [_mov(20, -100.0, "COMISION", "1")]
    res, errs = [None, None], []

    def run(i):
        try:
            res[i] = confirmacion_carga.confirmar_carga("bna", "a.xls", b"AAA")
        except Exception as exc:  # pragma: no cover - una de las dos puede chocar con el índice
            errs.append(exc)

    hilos = [threading.Thread(target=run, args=(i,)) for i in (0, 1)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(30)
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos BNA]") == 1
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario WHERE Banco = 'BNA'") == 1


def test_tec004_archivos_parcialmente_superpuestos(db, lector_bna, concurrencia):
    comun = _mov(21, -5.0, "IMPUESTO LEY 25413", "9")
    ARCHIVOS_BNA["p1.xls"] = [comun, _mov(21, -7.0, "SOLO P1")]
    ARCHIVOS_BNA["p2.xls"] = [comun, _mov(22, -8.0, "SOLO P2")]
    r = _en_paralelo(("bna", "p1.xls", b"P1"), ("bna", "p2.xls", b"P2"))
    assert sorted((x["insertados"], x["omitidosDuplicado"]) for x in r) == [(1, 1), (2, 0)]
    assert _conteos() == (3, 3, [(1, 1), (2, 0)])


def test_tec004_bancos_distintos_no_se_bloquean(db, lector_bna, concurrencia):
    from src.features.tesoreria import confirmacion_carga

    ARCHIVOS_BNA["b.xls"] = [_mov(20, -100.0, "COMISION")]
    contenido = _xlsx_galicia([(datetime(2026, 11, 20), "TRF", 100.0, None)])
    res, errs = [], []

    def galicia():
        try:
            res.append(confirmacion_carga.confirmar_carga("galicia", "g.xlsx", contenido))
        except Exception as exc:  # pragma: no cover
            errs.append(exc)

    hilo = threading.Thread(target=galicia)
    t0 = time.monotonic()
    hilo.start()
    res.append(confirmacion_carga.confirmar_carga("bna", "b.xls", b"BBB"))
    hilo.join(30)
    assert not errs
    assert time.monotonic() - t0 < 1.9  # ambas ventanas de 1 s se solaparon: no se serializaron
    assert sorted(x["insertados"] for x in res) == [1, 1]
    assert _conteos("BNA")[:2] == (1, 1) and _conteos("Galicia")[:2] == (1, 1)


def test_tec007_repeticion_secuencial_reprocesa(db, lector_bna):
    """FR-020: el mismo archivo confirmado dos veces devuelve el resultado original, 0 inserciones nuevas."""
    from src.features.tesoreria import confirmacion_carga

    ARCHIVOS_BNA["s.xls"] = [_mov(20, -1.0, "A"), _mov(20, -1.0, "A"), _mov(21, -2.0, "B")]
    # Renombrado = mismos bytes, otro nombre: en producción el lector real
    # parsea igual; acá el lector simulado va por nombre, así que lo registramos
    # con el mismo contenido (FR-020: la identidad es la huella, no el nombre).
    ARCHIVOS_BNA["s-renombrado.xls"] = ARCHIVOS_BNA["s.xls"]
    primero = confirmacion_carga.confirmar_carga("bna", "s.xls", b"SSS")
    segundo = confirmacion_carga.confirmar_carga("bna", "s.xls", b"SSS")  # mismos bytes
    tercero = confirmacion_carga.confirmar_carga("bna", "s-renombrado.xls", b"SSS")  # renombrado, mismos bytes
    assert (primero["insertados"], primero["reprocesado"]) == (3, False)
    assert (segundo["insertados"], segundo["reprocesado"]) == (3, True)
    assert segundo["idCarga"] == primero["idCarga"] and tercero["idCarga"] == primero["idCarga"]
    assert _conteos() == (3, 3, [(3, 0)])  # un solo historial
    assert db == [(1, 3)]  # solo la primera dispara el segundo plano


def test_tec004_fallo_al_vincular_revierte_todo(db, lector_bna):
    from src.features.tesoreria import confirmacion_carga

    ARCHIVOS_BNA["f.xls"] = [_mov(20, -1.0, "A"), _mov(20, -2.0, "B")]
    # Choque real de clave primaria en el 2.º vínculo: el próximo IdMovimientoBNA será 2.
    _sql("INSERT INTO dbo.CargasResumenBancario (Banco, NombreArchivo, CantidadCargados, CantidadOmitidosDuplicado, CantidadOmitidosIncompletos) VALUES ('X','previo',0,0,0)")
    _sql("INSERT INTO dbo.CargasResumenBancario_Movimientos (IdCarga, Banco, IdMovimiento) VALUES (1, 'BNA', 2)")
    with pytest.raises(pyodbc.IntegrityError):
        confirmacion_carga.confirmar_carga("bna", "f.xls", b"FFF")
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos BNA]") == 0
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario WHERE Banco = 'BNA'") == 0
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario_Movimientos") == 1  # solo el previo
    assert db == []  # sin trabajos en segundo plano si no hubo commit
    assert _escalar("SELECT APPLOCK_TEST('public', 'LaHerencia:carga-resumen:bna', 'Exclusive', 'Session')") == 1
    # El rollback deja la identidad disponible para reintentar (FR-020).
    reintento = confirmacion_carga.confirmar_carga("bna", "f.xls", b"FFF")
    assert reintento["reprocesado"] is False


# --- TEC-006 ------------------------------------------------------------------------


def test_tec006_bna_existente_1520_del_ultimo_dia_se_omite(db, lector_bna):
    from src.features.tesoreria import confirmacion_carga

    _sql("INSERT INTO dbo.[Movimientos BNA] ([Fecha / Hora Mov#], [Nro# Comprobante], Concepto, Importe, IdCuentaBancaria) "
         "VALUES ('2026-11-29T15:20:00', 4321, 'TRANSFERENCIA', -2500, 7)")
    ARCHIVOS_BNA["u.xls"] = [_mov(28, -1.0, "OTRO"), _mov(29, -2500.0, "TRANSFERENCIA", "4321")]
    r = confirmacion_carga.confirmar_carga("bna", "u.xls", b"UUU")
    assert (r["insertados"], r["omitidosDuplicado"]) == (1, 1)
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos BNA] WHERE Concepto = 'TRANSFERENCIA'") == 1
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario_Movimientos") == 1  # solo el de "OTRO"


def test_tec006_cambio_de_dia_y_limite_9999(db, lector_bna):
    from src.features.tesoreria import confirmacion_carga

    _sql("INSERT INTO dbo.[Movimientos BNA] ([Fecha / Hora Mov#], Concepto, Importe, IdCuentaBancaria) VALUES "
         "('2026-11-30T00:00:00', 'DIA SIGUIENTE', -3, 7), ('9999-12-31T23:59:59', 'FIN', -4, 7)")
    ARCHIVOS_BNA["d.xls"] = [{**_mov(29, -3.0, "DIA SIGUIENTE")}]
    r = confirmacion_carga.confirmar_carga("bna", "d.xls", b"DDD")
    assert r["insertados"] == 1  # el 30/11 00:00 no es del 29/11
    ARCHIVOS_BNA["m.xls"] = [{"fecha": date(9999, 12, 31), "comprobante": None, "concepto": "FIN", "importe": -4.0, "saldo": None}]
    r = confirmacion_carga.confirmar_carga("bna", "m.xls", b"MMM")
    assert (r["insertados"], r["omitidosDuplicado"]) == (0, 1)


# --- TEC-005 + vista previa sin escritura + listado -------------------------------


def _xlsx_galicia(filas) -> bytes:
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Movimientos"
    ws.append(["Fecha", "Descripción", "Débitos", "Créditos", "Saldo", "Número de Comprobante"])
    for fecha, desc, deb, cred in filas:
        ws.append([fecha, desc, deb, cred, 0.0, None])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient

    from src.auth.tokens import crear_token
    from src.features.tesoreria import estado_resolucion, router
    from src.main import app

    monkeypatch.setattr(router, "_actualizar_listados_en_segundo_plano", lambda: None)
    monkeypatch.setattr(estado_resolucion, "esta_resuelto", lambda *a, **k: None)
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol="Administrador"))
    return c


def test_tec005_galicia_fecha_hora_e_iso_se_guardan_a_medianoche_y_listan(db, client):
    contenido = _xlsx_galicia([
        (datetime(2026, 11, 28, 17, 42, 13), "CELDA FECHA HORA", 10.0, None),
        ("2026-11-28T17:42:13", "TEXTO ISO", 20.0, None),
        ("31/02/2026", "FECHA INVALIDA", 30.0, None),
    ])
    archivo = lambda: {"archivo": ("g.xlsx", io.BytesIO(contenido), "application/octet-stream")}

    v = client.post("/api/tesoreria/excel/validar", files=archivo())
    assert v.status_code == 200 and v.json()["valido"]
    p = client.post("/api/tesoreria/excel/previsualizar-confirmacion", files=archivo())
    assert p.status_code == 200
    assert p.json()["resumen"] == {"nuevos": 2, "omitidosDuplicado": 0, "omitidosIncompletos": 1, "total": 3}
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos Galicia]") == 0  # la vista previa no escribe
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario") == 0

    c = client.post("/api/tesoreria/excel/confirmar", files=archivo())
    assert c.status_code == 200
    assert {k: c.json()[k] for k in ("insertados", "omitidosDuplicado", "omitidosIncompletos")} == {
        "insertados": 2, "omitidosDuplicado": 0, "omitidosIncompletos": 1}
    guardadas = [r[0] for r in _sql("SELECT Fecha FROM dbo.[Movimientos Galicia] ORDER BY IdMovimiento")]
    assert guardadas == [datetime(2026, 11, 28), datetime(2026, 11, 28)]

    # Fila histórica que ya tenía hora (no se migra): el listado no debe dar 500.
    _sql("INSERT INTO dbo.[Movimientos Galicia] (Fecha, [Descripción], [Débitos]) VALUES ('2026-11-28T17:42:13', 'HISTORICA', 5)")
    lst = client.get("/api/tesoreria/galicia/movimientos", params={"fechaDesde": "2026-11-28", "fechaHasta": "2026-11-28"})
    assert lst.status_code == 200, lst.text
    items = lst.json()["items"]
    assert len(items) == 3 and {i["fecha"] for i in items} == {"2026-11-28"}

    again = client.post("/api/tesoreria/excel/confirmar", files=archivo())
    # Mismos bytes: FR-020 devuelve el resultado original (reprocesado), sin insertar de nuevo.
    assert again.json()["reprocesado"] is True and again.json()["insertados"] == 2
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos Galicia]") == 3  # 2 cargados + 1 histórica
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario WHERE Banco = 'Galicia'") == 1


# --- T039 / TEC-007: vía PDF unificada (bloqueo, historial, trazabilidad, rollback) ----


def _xlsx_gal_saldo(filas) -> bytes:
    """.xlsx de Galicia con saldo explícito por fila (fecha, desc, deb, cred, saldo)."""
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Movimientos"
    ws.append(["Fecha", "Descripción", "Débitos", "Créditos", "Saldo", "Número de Comprobante"])
    for fecha, desc, deb, cred, saldo in filas:
        ws.append([fecha, desc, deb, cred, saldo, None])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture
def sin_canjes(monkeypatch):
    """Las tablas de caja/canjes no existen en esta LocalDB mínima; no se prueban acá."""
    from src.features.tesoreria import extractos_pdf

    monkeypatch.setattr(extractos_pdf, "canjes_pendientes", lambda banco: [])
    return extractos_pdf


def _mov_gal_pdf(dia, deb, saldo, desc):
    return {"fecha": date(2026, 11, dia), "debitos": deb, "creditos": None, "descripcion": desc,
            "saldo": saldo, "numeroComprobante": None, "idContacto": None, "leyendas": []}


def test_migracion_rehabilita_vista_previa_pdf_galicia(db, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from scripts import crear_tablas_carga_resumenes as migracion
    from src.features.tesoreria import extractos_pdf, router

    _sql("DROP INDEX UX_CargasResumenBancario_Identidad ON dbo.CargasResumenBancario")
    _sql("ALTER TABLE dbo.CargasResumenBancario DROP COLUMN Origen, Cuenta, HuellaSha256, ResultadoJson")
    _sql("ALTER TABLE dbo.CargasResumenBancario_Movimientos DROP COLUMN Fundamento")
    _sql("INSERT dbo.CargasResumenBancario "
         "(Banco, NombreArchivo, CantidadCargados, CantidadOmitidosDuplicado, CantidadOmitidosIncompletos) "
         "VALUES ('Galicia', 'previo.xlsx', 0, 0, 0)")
    monkeypatch.setattr(migracion, "CONNECTION_STRING", _cs("WC"))
    monkeypatch.setattr(extractos_pdf, "_lineas", lambda _: [
        "Resumen de Cuenta Corriente Galicia",
        "20/11/26 Transferencia 0001 -100,00 5.000,00",
        "21/11/26 Transferencia 0001 -50,00 4.950,00",
    ])
    monkeypatch.setattr(extractos_pdf, "asignar_galicia",
                        lambda rows: [dict(row, idContacto=None) for row in rows])
    monkeypatch.setattr(extractos_pdf, "nombres", lambda: {})
    app = FastAPI()
    app.include_router(router.router)
    endpoint = "/api/tesoreria/extractos-pdf/previsualizar"
    archivo = {"archivo": ("galicia.pdf", b"%PDF-sintetico", "application/pdf")}
    with TestClient(app, raise_server_exceptions=False) as client:
        assert client.post(endpoint, files=archivo).status_code == 500
        migracion.main()
        migracion.main()
        respuesta = client.post(endpoint, files=archivo)

    assert respuesta.status_code == 200
    assert len(respuesta.json()["nuevos"]) == 2
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos Galicia]") == 0
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario WHERE Origen = 'excel'") == 1


def _pdf_tx(banco, nombre, movs, huella):
    from src.db.connection import bank_statement_import_transaction
    from src.features.tesoreria import extractos_pdf

    with bank_statement_import_transaction(banco):
        return extractos_pdf._confirmar_pdf_en_transaccion(banco, nombre, movs, huella)


def test_t039_galicia_pdf_saldo_omite_y_registra_origen_pdf(db, sin_canjes):
    """SC-006 + FR-022: el PDF empareja por saldo (descripción distinta), omite el ya cargado por Excel,
    inserta lo nuevo y queda en el historial con origen='pdf'."""
    from src.features.tesoreria import repository

    # Movimiento ya cargado por la vía Excel (con su carga y vínculo, Origen='excel').
    _sql("INSERT INTO dbo.CargasResumenBancario (Banco, NombreArchivo, CantidadCargados, CantidadOmitidosDuplicado, "
         "CantidadOmitidosIncompletos, Origen, Cuenta, HuellaSha256) VALUES "
         "('Galicia','prev.xlsx',1,0,0,'excel','CC79883834','HEXCEL')")
    idc = _escalar("SELECT MAX(IdCarga) FROM dbo.CargasResumenBancario")
    _sql("INSERT INTO dbo.[Movimientos Galicia] (Fecha, [Descripción], [Débitos], [Créditos], Saldo) VALUES "
         "('2026-11-20','Trf Inmed Proveed',100,NULL,5000)")
    idm = _escalar("SELECT MAX(IdMovimiento) FROM dbo.[Movimientos Galicia]")
    _sql("INSERT INTO dbo.CargasResumenBancario_Movimientos (IdCarga, Banco, IdMovimiento) VALUES (?, 'Galicia', ?)", (idc, idm))

    movs = [_mov_gal_pdf(20, 100.0, 5000.0, "Transferencia"),  # mismo saldo que el existente -> omitido
            _mov_gal_pdf(21, 50.0, 4950.0, "Nuevo")]           # nuevo
    r = _pdf_tx("galicia", "g.pdf", movs, "HPDF1")
    assert (r["grabados"], r["reprocesado"]) == (1, False)
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos Galicia]") == 2  # no se duplicó el de 5000
    cargas = repository.listar_cargas("galicia")
    assert any(c["origen"] == "pdf" and c["insertados"] == 1 for c in cargas)


def test_t039_pdf_idempotente_mismos_bytes(db, sin_canjes):
    movs = [_mov_gal_pdf(20, 100.0, 5000.0, "Trf")]
    r1 = _pdf_tx("galicia", "g.pdf", movs, "IDEMPDF")
    r2 = _pdf_tx("galicia", "renombrado.pdf", movs, "IDEMPDF")  # renombrado, mismos bytes
    assert r1["reprocesado"] is False and r2["reprocesado"] is True
    assert r2["idCarga"] == r1["idCarga"]
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos Galicia]") == 1
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario WHERE Banco = 'Galicia'") == 1


def test_t039_bna_pdf_sin_saldo_importa_con_fundamento(db, sin_canjes):
    """FR-019/SC-008: BNA sin saldo ni comprobante común entre formatos -> se importa con fundamento."""
    _sql("INSERT INTO dbo.CargasResumenBancario (Banco, NombreArchivo, CantidadCargados, CantidadOmitidosDuplicado, "
         "CantidadOmitidosIncompletos, Origen, Cuenta, HuellaSha256) VALUES ('BNA','prev.xls',1,0,0,'excel','7','HBNAX')")
    idc = _escalar("SELECT MAX(IdCarga) FROM dbo.CargasResumenBancario")
    _sql("INSERT INTO dbo.[Movimientos BNA] ([Fecha / Hora Mov#], [Nro# Comprobante], Concepto, Importe, IdCuentaBancaria) "
         "VALUES ('2026-11-22', 1699, 'GASTO', -9, 7)")
    idm = _escalar("SELECT MAX(IdMovimientoBNA) FROM dbo.[Movimientos BNA]")
    _sql("INSERT INTO dbo.CargasResumenBancario_Movimientos (IdCarga, Banco, IdMovimiento) VALUES (?, 'BNA', ?)", (idc, idm))

    movs = [{"fecha": date(2026, 11, 22), "concepto": "GASTO", "comprobante": "26103001", "importe": -9.0,
             "saldo": None, "idContacto": None}]
    r = _pdf_tx("bna", "b.pdf", movs, "HBNAPDF")
    assert r["grabados"] == 1  # se importó igual (no se perdió)
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario_Movimientos WHERE Banco='BNA' AND Fundamento IS NOT NULL") == 1
    assert r["nuevos"][0]["fundamento"]


def test_fr015_bna_historica_sin_cuenta_no_absorbe_entrante_de_cuenta_7(db, lector_bna):
    """FR-015 (integración): una fila BNA histórica con cuenta desconocida (IdCuentaBancaria NULL)
    no absorbe una entrante de la cuenta conocida 7 por la vía Excel; se importa en vez de omitirse.
    Una fila histórica equivalente pero con la MISMA cuenta comprobada (7) sí deduplica (TEC-006)."""
    from src.features.tesoreria import confirmacion_carga

    # Dos históricas idénticas salvo la cuenta: una sin cuenta (NULL), otra con la cuenta 7.
    _sql("INSERT INTO dbo.[Movimientos BNA] ([Fecha / Hora Mov#], [Nro# Comprobante], Concepto, Importe, IdCuentaBancaria) "
         "VALUES ('2026-11-22', 1699, 'GASTO SIN CUENTA', -9, NULL), ('2026-11-23', 1700, 'GASTO CUENTA 7', -8, 7)")
    ARCHIVOS_BNA["fr015.xls"] = [_mov(22, -9.0, "GASTO SIN CUENTA", "1699"),
                                 _mov(23, -8.0, "GASTO CUENTA 7", "1700")]
    r = confirmacion_carga.confirmar_carga("bna", "fr015.xls", b"FR015")
    # La de cuenta desconocida NO se omite (se importa); la de cuenta 7 sí se omite.
    assert (r["insertados"], r["omitidosDuplicado"]) == (1, 1)
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos BNA] WHERE Concepto = 'GASTO SIN CUENTA'") == 2
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos BNA] WHERE Concepto = 'GASTO CUENTA 7'") == 1


def test_fr020_pdf_reintento_devuelve_resultado_original_sin_contactos(db, sin_canjes, monkeypatch):
    """FR-020: el reintento del mismo PDF devuelve EXACTAMENTE el resultado original
    (nuevos con fundamentos, grabados, canjesVinculados, idCarga), sin reconsultar
    contactos para reconstruirlo ni escribir nada."""
    from src.features.tesoreria import extractos_pdf

    # Histórico de la cuenta 7 (sobrevive el filtro FR-015): mismo día/importe/concepto, sin saldo ->
    # el entrante PDF queda como candidato entre formatos y se importa con fundamento (FR-019).
    _sql("INSERT INTO dbo.[Movimientos BNA] ([Fecha / Hora Mov#], [Nro# Comprobante], Concepto, Importe, IdCuentaBancaria) "
         "VALUES ('2026-11-22', 1699, 'GASTO', -9, 7)")
    # Simular canjes vinculados en la carga original: el resultado persistido debe conservar
    # `canjesVinculados` tal cual en el reintento (sin volver a vincular nada).
    monkeypatch.setattr(extractos_pdf, "_vincular_canjes", lambda banco, nuevos: 2)
    movs = [{"fecha": date(2026, 11, 22), "concepto": "GASTO", "comprobante": "26103001",
             "importe": -9.0, "saldo": None, "idContacto": None}]  # sin saldo -> importado con fundamento
    primero = _pdf_tx("bna", "b.pdf", movs, "HFR020")
    assert primero["reprocesado"] is False and primero["grabados"] == 1 and primero["nuevos"][0]["fundamento"]
    assert primero["canjesVinculados"] == 2

    movs_antes = _escalar("SELECT COUNT(*) FROM dbo.[Movimientos BNA]")
    cargas_antes = _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario")

    # En el reintento no se debe tocar la base de contactos para reconstruir.
    def _no_contactos():
        raise AssertionError("el reintento no debe consultar contactos")

    monkeypatch.setattr(extractos_pdf, "nombres", _no_contactos)
    segundo = _pdf_tx("bna", "renombrado.pdf", movs, "HFR020")

    assert segundo["reprocesado"] is True
    assert {k: v for k, v in segundo.items() if k != "reprocesado"} == \
           {k: v for k, v in primero.items() if k != "reprocesado"}
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos BNA]") == movs_antes  # sin escrituras nuevas
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario") == cargas_antes


def test_t039_pdf_rollback_revierte_todo(db, sin_canjes):
    _sql("INSERT INTO dbo.CargasResumenBancario (Banco, NombreArchivo, CantidadCargados, CantidadOmitidosDuplicado, "
         "CantidadOmitidosIncompletos) VALUES ('X','previo',0,0,0)")
    _sql("INSERT INTO dbo.CargasResumenBancario_Movimientos (IdCarga, Banco, IdMovimiento) VALUES (1, 'BNA', 2)")
    movs = [{"fecha": date(2026, 11, 22), "concepto": "A", "comprobante": None, "importe": -1.0, "saldo": None, "idContacto": None},
            {"fecha": date(2026, 11, 22), "concepto": "B", "comprobante": None, "importe": -2.0, "saldo": None, "idContacto": None}]
    with pytest.raises(pyodbc.IntegrityError):
        _pdf_tx("bna", "b.pdf", movs, "HROLLPDF")
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos BNA]") == 0
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario WHERE Banco = 'BNA'") == 0


def test_t039_excel_y_pdf_en_paralelo_mismo_movimiento(db, lector_bna, sin_canjes):
    """FR-021/SC-005/SC-006: la misma transferencia por Excel y por PDF a la vez -> un solo movimiento."""
    from src.db.connection import bank_statement_import_transaction
    from src.features.tesoreria import confirmacion_carga, extractos_pdf

    barrera = threading.Barrier(2, timeout=20)
    xlsx = _xlsx_gal_saldo([(date(2026, 11, 20), "Trf", 100.0, None, 5000.0)])
    movs_pdf = [_mov_gal_pdf(20, 100.0, 5000.0, "Transferencia")]
    res, errs = {}, []

    def excel():
        try:
            barrera.wait()
            res["excel"] = confirmacion_carga.confirmar_carga("galicia", "e.xlsx", xlsx)
        except Exception as e:  # pragma: no cover
            errs.append(e)

    def pdf():
        try:
            barrera.wait()
            with bank_statement_import_transaction("galicia"):
                res["pdf"] = extractos_pdf._confirmar_pdf_en_transaccion("galicia", "g.pdf", movs_pdf, "HPAR")
        except Exception as e:  # pragma: no cover
            errs.append(e)

    hilos = [threading.Thread(target=excel), threading.Thread(target=pdf)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join(30)
    assert not errs, errs
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos Galicia]") == 1
    assert {res["excel"]["insertados"], res["pdf"]["grabados"]} == {0, 1}
