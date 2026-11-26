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
        IdCuentaBancaria int, CertezaCuenta varchar(20))""",
    """CREATE TABLE dbo.[Movimientos Galicia] (IdMovimiento int IDENTITY PRIMARY KEY, Fecha datetime,
        [Descripción] nvarchar(200), [Débitos] money, [Créditos] money, [Número de Comprobante] float,
        Saldo money, IdContacto int, Contacto nvarchar(200))""",
    "CREATE TABLE dbo.CuentasBancarias (IdCuentaBancaria int PRIMARY KEY, Banco varchar(20), FechaBaja datetime)",
    "INSERT INTO dbo.CuentasBancarias VALUES (7, 'BNA', NULL)",
    "CREATE TABLE dbo.Contactos (IdContacto int PRIMARY KEY, [Razon Social] nvarchar(200))",
    """CREATE TABLE dbo.CargasResumenBancario (IdCarga int NOT NULL IDENTITY PRIMARY KEY, Banco varchar(20) NOT NULL,
        NombreArchivo nvarchar(260) NOT NULL, FechaHoraCarga datetime2 NOT NULL DEFAULT SYSUTCDATETIME(),
        CantidadCargados int NOT NULL, CantidadOmitidosDuplicado int NOT NULL, CantidadOmitidosIncompletos int NOT NULL)""",
    """CREATE TABLE dbo.CargasResumenBancario_Movimientos (
        IdCarga int NOT NULL REFERENCES dbo.CargasResumenBancario(IdCarga), Banco varchar(20) NOT NULL,
        IdMovimiento int NOT NULL, CONSTRAINT PK_CRBM PRIMARY KEY (Banco, IdMovimiento))""",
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
    real_det = confirmacion_carga.detectar_duplicados

    @contextmanager
    def tx(banco):
        barrera.wait()
        with real_tx(banco):
            yield

    def det(banco, movs):
        r = real_det(banco, movs)
        time.sleep(1.0)
        return r

    monkeypatch.setattr(confirmacion_carga, "bank_statement_import_transaction", tx)
    monkeypatch.setattr(confirmacion_carga, "detectar_duplicados", det)
    return tx


def _en_paralelo(*trabajos):
    from src.features.tesoreria import confirmacion_carga

    res, errs = [None] * len(trabajos), []

    def run(i, banco, nombre):
        try:
            res[i] = confirmacion_carga.confirmar_carga(banco, nombre, b"x")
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


def test_tec004_mismo_archivo_simultaneo_un_movimiento_un_vinculo_dos_cargas(db, lector_bna, concurrencia):
    ARCHIVOS_BNA["a.xls"] = [_mov(20, -100.0, "COMISION", "1")]
    r = _en_paralelo(("bna", "a.xls"), ("bna", "a.xls"))
    assert sorted((x["insertados"], x["omitidosDuplicado"]) for x in r) == [(0, 1), (1, 0)]
    assert _conteos() == (1, 1, [(0, 1), (1, 0)])
    # Cada trabajo en segundo plano ve el movimiento ya confirmado desde otra sesión
    # (el bloqueo puede estar tomado por la otra solicitud, que esperaba).
    assert [n for _, n in db] == [1, 1]


def test_tec004_control_sin_bloqueo_duplica(db, lector_bna, concurrencia, monkeypatch):
    """Control negativo: con el bloqueo anulado, la misma prueba reproduce TEC-004."""
    from src.features.tesoreria import confirmacion_carga

    barrera = threading.Barrier(2, timeout=20)

    @contextmanager
    def sin_bloqueo(banco):
        barrera.wait()
        yield

    monkeypatch.setattr(confirmacion_carga, "bank_statement_import_transaction", sin_bloqueo)
    ARCHIVOS_BNA["a.xls"] = [_mov(20, -100.0, "COMISION", "1")]
    _en_paralelo(("bna", "a.xls"), ("bna", "a.xls"))
    assert _conteos()[0] == 2


def test_tec004_archivos_parcialmente_superpuestos(db, lector_bna, concurrencia):
    comun = _mov(21, -5.0, "IMPUESTO LEY 25413", "9")
    ARCHIVOS_BNA["p1.xls"] = [comun, _mov(21, -7.0, "SOLO P1")]
    ARCHIVOS_BNA["p2.xls"] = [comun, _mov(22, -8.0, "SOLO P2")]
    r = _en_paralelo(("bna", "p1.xls"), ("bna", "p2.xls"))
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
    res.append(confirmacion_carga.confirmar_carga("bna", "b.xls", b"x"))
    hilo.join(30)
    assert not errs
    assert time.monotonic() - t0 < 1.9  # ambas ventanas de 1 s se solaparon: no se serializaron
    assert sorted(x["insertados"] for x in res) == [1, 1]
    assert _conteos("BNA")[:2] == (1, 1) and _conteos("Galicia")[:2] == (1, 1)


def test_tec004_repeticion_secuencial(db, lector_bna):
    from src.features.tesoreria import confirmacion_carga

    ARCHIVOS_BNA["s.xls"] = [_mov(20, -1.0, "A"), _mov(20, -1.0, "A"), _mov(21, -2.0, "B")]
    primero = confirmacion_carga.confirmar_carga("bna", "s.xls", b"x")
    segundo = confirmacion_carga.confirmar_carga("bna", "s.xls", b"x")
    assert (primero["insertados"], primero["omitidosDuplicado"]) == (3, 0)
    assert (segundo["insertados"], segundo["omitidosDuplicado"]) == (0, 3)
    assert _conteos() == (3, 3, [(0, 3), (3, 0)])
    assert db == [(1, 3), (1, 3)]  # segundo plano tras el commit: bloqueo libre y filas visibles


def test_tec004_fallo_al_vincular_revierte_todo(db, lector_bna):
    from src.features.tesoreria import confirmacion_carga

    ARCHIVOS_BNA["f.xls"] = [_mov(20, -1.0, "A"), _mov(20, -2.0, "B")]
    # Choque real de clave primaria en el 2.º vínculo: el próximo IdMovimientoBNA será 2.
    _sql("INSERT INTO dbo.CargasResumenBancario (Banco, NombreArchivo, CantidadCargados, CantidadOmitidosDuplicado, CantidadOmitidosIncompletos) VALUES ('X','previo',0,0,0)")
    _sql("INSERT INTO dbo.CargasResumenBancario_Movimientos VALUES (1, 'BNA', 2)")
    with pytest.raises(pyodbc.IntegrityError):
        confirmacion_carga.confirmar_carga("bna", "f.xls", b"x")
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos BNA]") == 0
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario WHERE Banco = 'BNA'") == 0
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario_Movimientos") == 1  # solo el previo
    assert db == []  # sin trabajos en segundo plano si no hubo commit
    assert _escalar("SELECT APPLOCK_TEST('public', 'LaHerencia:carga-resumen:bna', 'Exclusive', 'Session')") == 1


# --- TEC-006 ------------------------------------------------------------------------


def test_tec006_bna_existente_1520_del_ultimo_dia_se_omite(db, lector_bna):
    from src.features.tesoreria import confirmacion_carga

    _sql("INSERT INTO dbo.[Movimientos BNA] ([Fecha / Hora Mov#], [Nro# Comprobante], Concepto, Importe, IdCuentaBancaria) "
         "VALUES ('2026-11-29T15:20:00', 4321, 'TRANSFERENCIA', -2500, 7)")
    ARCHIVOS_BNA["u.xls"] = [_mov(28, -1.0, "OTRO"), _mov(29, -2500.0, "TRANSFERENCIA", "4321")]
    r = confirmacion_carga.confirmar_carga("bna", "u.xls", b"x")
    assert (r["insertados"], r["omitidosDuplicado"]) == (1, 1)
    assert _escalar("SELECT COUNT(*) FROM dbo.[Movimientos BNA] WHERE Concepto = 'TRANSFERENCIA'") == 1
    assert _escalar("SELECT COUNT(*) FROM dbo.CargasResumenBancario_Movimientos") == 1  # solo el de "OTRO"


def test_tec006_cambio_de_dia_y_limite_9999(db, lector_bna):
    from src.features.tesoreria import confirmacion_carga

    _sql("INSERT INTO dbo.[Movimientos BNA] ([Fecha / Hora Mov#], Concepto, Importe, IdCuentaBancaria) VALUES "
         "('2026-11-30T00:00:00', 'DIA SIGUIENTE', -3, 7), ('9999-12-31T23:59:59', 'FIN', -4, 7)")
    ARCHIVOS_BNA["d.xls"] = [{**_mov(29, -3.0, "DIA SIGUIENTE")}]
    r = confirmacion_carga.confirmar_carga("bna", "d.xls", b"x")
    assert r["insertados"] == 1  # el 30/11 00:00 no es del 29/11
    ARCHIVOS_BNA["m.xls"] = [{"fecha": date(9999, 12, 31), "comprobante": None, "concepto": "FIN", "importe": -4.0, "saldo": None}]
    r = confirmacion_carga.confirmar_carga("bna", "m.xls", b"x")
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
    assert again.json()["insertados"] == 0 and again.json()["omitidosDuplicado"] == 2
