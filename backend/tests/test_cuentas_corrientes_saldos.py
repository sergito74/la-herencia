import io

import openpyxl
from fastapi.testclient import TestClient

from src.auth.tokens import crear_token

from src.features.cuentas_corrientes import exportacion, repository
from src.main import app

client = TestClient(app)
client.cookies.set(
    "la_herencia_session",
    crear_token(id_usuario=0, rol="Administrador"),
)  # 016-autenticacion: la API ahora exige sesión; estos tests preexistentes
# simulan un Administrador para no cambiar su comportamiento (SC-003).


def test_get_saldos_todos_ordena_por_razon_social_por_defecto(monkeypatch):
    filas = []

    def fake_fetch_all(sql, params=()):
        filas.append(sql)
        return [{"idContacto": 1, "razonSocial": "B", "saldoParcial": 0.0}]

    monkeypatch.setattr(repository, "fetch_all", fake_fetch_all)
    monkeypatch.setattr("src.features.auditoria_cuentas.bimonetaria.cargar_cuentas", lambda ids: {})
    resultado = repository.get_saldos_todos("razonSocial")
    assert resultado == [{"idContacto": 1, "razonSocial": "B", "saldoParcial": 0.0}]
    assert "GROUP BY IdContacto" in filas[0]
    assert "razonSocial" in filas[0].split("ORDER BY")[-1]


def test_get_saldos_todos_usa_saldo_bimonetario(monkeypatch):
    """Cuenta en US$ cerrada en US$ 0: la vista suma pesos con diferencias de pesificación; el listado muestra la valuación."""
    monkeypatch.setattr(repository, "fetch_all", lambda sql, params=(): [{"idContacto": 17, "razonSocial": "ASP", "saldoParcial": 581115.43}])
    monkeypatch.setattr("src.features.auditoria_cuentas.bimonetaria.cargar_cuentas",
                        lambda ids: {17: {"saldoPesos": 0.0, "saldoDolares": 0.0, "tieneDolares": True, "gobierna": "Mixta"}})
    [fila] = repository.get_saldos_todos("razonSocial")
    assert fila["saldoParcial"] == 0.0 and fila["saldoDolares"] == 0.0 and fila["moneda"] == "Mixta"
    assert fila["saldoVista"] == 581115.43


def test_get_saldos_todos_orden_por_saldo_pone_mayor_deuda_primero(monkeypatch):
    capturado = {}

    def fake_fetch_all(sql, params=()):
        capturado["sql"] = sql
        return []

    monkeypatch.setattr(repository, "fetch_all", fake_fetch_all)
    repository.get_saldos_todos("saldo")
    assert "saldoParcial ASC" in capturado["sql"].split("ORDER BY")[-1]


def test_endpoint_saldos_incluye_saldo_cero(monkeypatch):
    monkeypatch.setattr(
        repository,
        "get_saldos_todos",
        lambda orden: [
            {"idContacto": 1, "razonSocial": "Con deuda", "saldoParcial": -100.0},
            {"idContacto": 2, "razonSocial": "Saldado", "saldoParcial": 0.0},
        ],
    )
    r = client.get("/api/cuentas-corrientes/saldos")
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 2
    assert any(i["saldoParcial"] == 0.0 for i in items)


def test_saldos_xlsx_genera_un_archivo_valido(monkeypatch):
    monkeypatch.setattr(
        repository,
        "get_saldos_todos",
        lambda orden: [
            {"idContacto": 1, "razonSocial": "Proveedor A", "saldoParcial": -1234.56},
            {"idContacto": 2, "razonSocial": "Proveedor B", "saldoParcial": 0.0},
        ],
    )
    contenido = exportacion.saldos_xlsx("razonSocial")
    wb = openpyxl.load_workbook(io.BytesIO(contenido))
    ws = wb["Saldos"]
    assert ws["A1"].value == "Razón Social"
    assert ws["A2"].value == "Proveedor A"
    assert ws["B2"].value == -1234.56


def test_cuenta_corriente_xlsx_sin_movimientos_no_falla(monkeypatch):
    monkeypatch.setattr(repository, "get_movimientos", lambda *a, **k: ([], 0))
    monkeypatch.setattr(repository, "get_saldo", lambda id_contacto: None)
    contenido = exportacion.cuenta_corriente_xlsx(999, None, None)
    wb = openpyxl.load_workbook(io.BytesIO(contenido))
    ws = wb["Movimientos"]
    assert ws["A1"].value == "Fecha"
    assert ws.max_row == 2  # solo encabezado + fila de saldo


def test_exportar_endpoints_devuelven_xlsx(monkeypatch):
    monkeypatch.setattr(exportacion, "saldos_xlsx", lambda orden: b"contenido")
    r = client.get("/api/cuentas-corrientes/saldos/exportar")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats")

    monkeypatch.setattr(exportacion, "cuenta_corriente_xlsx", lambda *a, **k: b"contenido")
    r2 = client.get("/api/cuentas-corrientes/contactos/1/exportar")
    assert r2.status_code == 200


def test_get_movimientos_incluye_origentipo_e_idorigen_crudos(monkeypatch, consulta_vista_cuenta):
    fila, = consulta_vista_cuenta("""
        SELECT Fecha AS fecha, Documento AS documento, [Nro Documento] AS numeroDocumento,
               Deuda AS deudaPesos, Credito AS creditoPesos, Origen AS origenTipo, IdOrigen AS idOrigen
        FROM dbo.vw_MovimientosCuenta_Base WHERE IdContacto = 700 AND Origen = 'Compras'
    """)
    cuenta = {"filas": [{**fila, "saldoPesos": -60, "moneda": "Pesos"}], "tieneDolares": False}
    monkeypatch.setattr("src.features.auditoria_cuentas.bimonetaria.cargar_cuenta", lambda _: cuenta)
    filas, total = repository.get_movimientos(700, None, None, 1, 5)
    assert total == 1
    assert (filas[0]["origenTipo"], filas[0]["idOrigen"]) == ("Compras", 100)


def test_vw_movimientos_cuenta_no_regresion_tras_agregar_conciliacion_tesoreria(consulta_vista_cuenta):
    totales = consulta_vista_cuenta("""
        SELECT IdContacto, SUM(Credito - Deuda) AS saldo,
               SUM(CASE WHEN Origen <> N'Conciliación Tesorería' THEN Credito - Deuda ELSE 0 END) AS saldo_anterior
        FROM dbo.vw_MovimientosCuenta_Base WHERE IdContacto IN (315, 700)
        GROUP BY IdContacto ORDER BY IdContacto
    """)
    assert totales == [
        {"IdContacto": 315, "saldo": -280, "saldo_anterior": 20},
        {"IdContacto": 700, "saldo": 40, "saldo_anterior": 40},
    ]


def test_vw_movimientos_cuenta_incluye_origen_tarjetas(consulta_vista_cuenta):
    assert consulta_vista_cuenta("""
        SELECT IdContacto, Credito FROM dbo.vw_MovimientosCuenta_Base WHERE Origen = 'Tarjetas'
    """) == [{"IdContacto": 700, "Credito": 60}]


def test_saldo_factura_cierra_tras_incluir_pago_con_tarjeta(consulta_vista_cuenta):
    fila, = consulta_vista_cuenta("""
        SELECT SUM(Credito - Deuda) AS saldo
        FROM dbo.vw_MovimientosCuenta_Base WHERE IdContacto = 700 AND Origen IN ('Compras', 'Tarjetas')
    """)
    assert fila["saldo"] == 0
