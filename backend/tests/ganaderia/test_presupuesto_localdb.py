"""053 Tablero de Sanidad · TB08: verificación real en LocalDB privada desechable (Piloto 3, PA-07 y PA-08).

Crea una instancia privada desechable (`LaHerencia053TB08Dec02`), aplica 052 + 053 + TB05 + TB06
(sin aplicar TB07), carga datos sintéticos de stock 052, compras/remitos, tareas 053, necesidades,
jornadas TB05 y ejecuciones, y verifica de punta a punta:
1. Piloto 3 + PA-07:
   - Cantidad prevista = dosis × cabezas con unidad y detección de datos pendientes (unidad incompatible,
     moneda faltante, dosis/cabezas faltantes).
   - Estimado vs. real por jornada (insumos con factura del frasco + honorarios con factura veterinaria),
     y costo real marcado como pendiente cuando falta factura.
   - Total anual por moneda (`ARS` y `USD` sin mezclar) y separación `propia` vs. `terceros`.
2. PA-08 y fronteras de 10 vs. 11 días:
   - A 10 días con stock insuficiente aparece aviso `faltante-insumo` en el tablero; a 11 días no aparece.
   - Con stock suficiente no aparece faltante.
   - La consulta del tablero y del presupuesto no escribe nada en `Compras` ni en otras tablas.
   - `POST /api/ganaderia/sanidad/pedidos`: 403 para Campo, Veterinario y Lectura; 201 para Sergio (Administrador),
     sin crear filas en `dbo.Compras`, registrando constancia auditada en `GanTareaEvento`.

NO conecta a `WC` productivo ni a `LaHerencia`, ni toca Access.
Ejecutar con: `RUN_LOCALDB_TB08=1 pytest tests/ganaderia/test_presupuesto_localdb.py -v`
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

import pyodbc
import pytest
from fastapi.testclient import TestClient

from scripts import (
    ganaderia_agenda_20261201 as ddl_053,
    ganaderia_tablas_20261125 as ddl_052_e1,
    ganaderia_tablas_e2_20261127 as ddl_052_e2,
    ganaderia_tablero_jornadas_20261202 as ddl_tb05,
    ganaderia_tablero_plantilla_20261202 as ddl_tb06,
)
from src.auth.tokens import crear_token
from src.db import connection
from src.features.ganaderia import agenda, jornadas, presupuesto, sanidad, tablero, veterinaria
from src.main import app

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LOCALDB_TB08") != "1",
    reason="Prueba de integración LocalDB desechable TB08 (ejecutar con RUN_LOCALDB_TB08=1).",
)

INSTANCE = "LaHerencia053TB08Dec02"
DRIVER = "{ODBC Driver 17 for SQL Server}"


def _conn_str(database: str = "WC") -> str:
    return f"DRIVER={DRIVER};SERVER=(localdb)\\{INSTANCE};DATABASE={database};Trusted_Connection=yes;"


def _cliente(rol: str = "Administrador", id_usuario: int = 1) -> TestClient:
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=id_usuario, rol=rol))
    return c


def _crear_base_minima(cur) -> None:
    for ddl in (
        "CREATE TABLE dbo.Establecimientos (Id int NOT NULL PRIMARY KEY, Establecimiento nvarchar(120) NOT NULL)",
        "CREATE TABLE dbo.Contactos (IdContacto int NOT NULL PRIMARY KEY, [Razon Social] nvarchar(120) NOT NULL)",
        "CREATE TABLE dbo.Rubros (IdRubro int IDENTITY(1,1) NOT NULL PRIMARY KEY, Rubro nvarchar(120) NOT NULL)",
        "CREATE TABLE dbo.Map_CultivoResultado (Id int IDENTITY(1,1) NOT NULL PRIMARY KEY, IdCultivo int NULL, Cultivo nvarchar(60) NULL)",
        "CREATE TABLE dbo.AuthRoles (IdRol int NOT NULL PRIMARY KEY, Nombre nvarchar(40) NOT NULL)",
        "CREATE TABLE dbo.AuthUsuarios (IdUsuario int NOT NULL PRIMARY KEY, NombreUsuario nvarchar(60) NOT NULL, PasswordHash nvarchar(200) NOT NULL, Nombre nvarchar(120) NOT NULL, Activo bit NOT NULL DEFAULT 1, IdRol int NOT NULL)",
        "CREATE TABLE dbo.vw_ProductosBase (IdProducto int NOT NULL PRIMARY KEY, Producto nvarchar(120) NOT NULL, TipoProducto nvarchar(40) NULL, IngredienteActivo nvarchar(120) NULL)",
        "CREATE TABLE dbo.Compras (IdDeuda int NOT NULL PRIMARY KEY, IdContacto int NOT NULL, Fecha date NOT NULL, [Tipo documento] nvarchar(30) NULL, [Nro Documento] nvarchar(40) NULL, Moneda nvarchar(20) NULL, [Tipo de Cambio] decimal(14,4) NULL)",
        "CREATE TABLE dbo.Det_Compras (IdDetalleCompra int NOT NULL PRIMARY KEY, IdCompra int NOT NULL, Cantidad decimal(14,3) NULL, [Precio Unitario] decimal(16,4) NULL, Unidad nvarchar(20) NULL)",
        "CREATE TABLE dbo.Remitos_Detalles (IdDetalleRemito int NOT NULL PRIMARY KEY, IdFormulado int NOT NULL, Cantidad decimal(14,3) NULL, Unidad nvarchar(20) NULL)",
        "CREATE TABLE dbo.tblRemitoCompra (Id int IDENTITY(1,1) NOT NULL PRIMARY KEY, IdDetalleRemito int NOT NULL, IdDetalleCompra int NOT NULL, CantidadRemitida decimal(14,3) NOT NULL)",
        "CREATE VIEW dbo.vw_Compras_ImporteDocumento AS SELECT IdCompra AS IdDeuda, SUM(ISNULL(Cantidad, 0) * ISNULL([Precio Unitario], 0)) AS ImporteDocumento FROM dbo.Det_Compras GROUP BY IdCompra",
    ):
        cur.execute(ddl)

    cur.execute("INSERT INTO dbo.Establecimientos (Id, Establecimiento) VALUES (1, N'La Herencia')")
    cur.execute(
        "INSERT INTO dbo.Contactos (IdContacto, [Razon Social]) VALUES "
        "(10, N'Vecino SA'), (220, N'Miguel Basterrechea'), (300, N'Veterinaria Proveedor')"
    )
    cur.execute("INSERT INTO dbo.Rubros (Rubro) VALUES (N'Sanidad animal')")
    cur.execute(
        "INSERT INTO dbo.AuthRoles (IdRol, Nombre) VALUES "
        "(1, N'Administrador'), (2, N'Campo'), (3, N'Veterinario'), (4, N'Lectura')"
    )
    cur.execute(
        "INSERT INTO dbo.AuthUsuarios (IdUsuario, NombreUsuario, PasswordHash, Nombre, Activo, IdRol) VALUES "
        "(1, N'sergio', N'x', N'Sergio', 1, 1), "
        "(2, N'sierra', N'x', N'Antonio Marcelo Sierra', 1, 2), "
        "(3, N'miguel', N'x', N'Miguel Basterrechea', 1, 3), "
        "(4, N'lectura', N'x', N'Solo Lectura', 1, 4)"
    )
    # Catálogo sintético de productos sanitarios
    cur.execute(
        "INSERT INTO dbo.vw_ProductosBase (IdProducto, Producto, TipoProducto) VALUES "
        "(101, N'Vacuna Aftosa', N'Sanidad'), "
        "(102, N'Antiparasitario IVM', N'Sanidad'), "
        "(103, N'Vacuna Carbunclo', N'Sanidad')"
    )


@pytest.fixture(scope="module")
def localdb_tb08():
    subprocess.run(["sqllocaldb", "stop", INSTANCE, "-k"], capture_output=True)
    subprocess.run(["sqllocaldb", "delete", INSTANCE], capture_output=True)
    r = subprocess.run(["sqllocaldb", "create", INSTANCE, "-s"], capture_output=True)
    assert r.returncode == 0, f"No se pudo crear LocalDB: {r.stderr}"

    tmpdir = tempfile.mkdtemp(prefix="lh_tb08_")
    old_cs = connection.CONNECTION_STRING
    old_db = connection.DATABASE
    try:
        mdf = str(Path(tmpdir) / "WC_tb08.mdf")
        ldf = str(Path(tmpdir) / "WC_tb08_log.ldf")
        with pyodbc.connect(_conn_str("master"), autocommit=True) as cn_m:
            cn_m.cursor().execute(
                f"CREATE DATABASE [WC] ON (NAME = N'WC_tb08', FILENAME = N'{mdf}') "
                f"LOG ON (NAME = N'WC_tb08_log', FILENAME = N'{ldf}')"
            )

        with pyodbc.connect(_conn_str("WC"), autocommit=False) as cn:
            cur = cn.cursor()
            _crear_base_minima(cur)
            ddl_052_e1.aplicar(cur)
            ddl_052_e2.aplicar(cur)
            ddl_053.aplicar(cur)
            ddl_tb05.aplicar(cur)
            ddl_tb06.aplicar(cur)
            cn.commit()

        connection.CONNECTION_STRING = _conn_str("WC")
        connection.DATABASE = "WC"
        yield _conn_str("WC")
    finally:
        connection.CONNECTION_STRING = old_cs
        connection.DATABASE = old_db
        subprocess.run(["sqllocaldb", "stop", INSTANCE, "-k"], capture_output=True)
        subprocess.run(["sqllocaldb", "delete", INSTANCE], capture_output=True)
        shutil.rmtree(tmpdir, ignore_errors=True)


def test_piloto3_presupuesto_faltantes_y_pedido_manual_localdb(localdb_tb08):
    # 1. Cargar productos sanitarios 052, compras de referencia (ARS y USD), y frascos
    with pyodbc.connect(localdb_tb08, autocommit=False) as cn:
        cur = cn.cursor()
        # Productos sanitarios: Aftosa (2 dosis/cab), IVM (5 ml/cab), Carbunclo (1 dosis/cab)
        cur.execute(
            "INSERT INTO dbo.GanProductoSanitario (IdProducto, Tipo, DosisPorCabeza, UnidadDosis, Usuario) VALUES "
            "(101, N'vacuna', 2.0, N'dosis', N'sergio'), "
            "(102, N'antiparasitario', 5.0, N'ml', N'sergio'), "
            "(103, N'vacuna', 1.0, N'dosis', N'sergio')"
        )
        # Compras de referencia + remitos:
        # - Compra 1 (ARS): Vacuna Aftosa a $1.000 / dosis (unidad compatible)
        # - Compra 2 (USD): Antiparasitario IVM a US$ 2 / ml (unidad compatible)
        # - Compra 3 (ARS): Vacuna Carbunclo en unidad 'frasco' (INCOMPATIBLE con 'dosis')
        # - Compra 4 (USD): Honorarios veterinario Miguel Basterrechea (US$ 500)
        cur.execute(
            "INSERT INTO dbo.Compras (IdDeuda, IdContacto, Fecha, [Tipo documento], [Nro Documento], Moneda, [Tipo de Cambio]) VALUES "
            "(1, 300, '2027-05-01', N'Factura', N'0001-00001001', N'Pesos', NULL), "
            "(2, 300, '2027-05-05', N'Factura', N'0001-00001002', N'Dolares', 1200.0), "
            "(3, 300, '2027-05-06', N'Factura', N'0001-00001003', N'Pesos', NULL), "
            "(4, 220, '2027-06-02', N'Factura', N'0002-00000201', N'Dolares', 1200.0)"
        )
        cur.execute(
            "INSERT INTO dbo.Det_Compras (IdDetalleCompra, IdCompra, Cantidad, [Precio Unitario], Unidad) VALUES "
            "(11, 1, 500, 1000.0, N'dosis'), "
            "(12, 2, 1000, 2.0, N'ml'), "
            "(13, 3, 10, 50000.0, N'frasco'), "
            "(14, 4, 1, 500.0, N'visita')"
        )
        cur.execute(
            "INSERT INTO dbo.Remitos_Detalles (IdDetalleRemito, IdFormulado, Cantidad, Unidad) VALUES "
            "(21, 101, 500, N'dosis'), "
            "(22, 102, 1000, N'ml'), "
            "(23, 103, 10, N'frasco')"
        )
        cur.execute(
            "INSERT INTO dbo.tblRemitoCompra (IdDetalleRemito, IdDetalleCompra, CantidadRemitida) VALUES "
            "(21, 11, 500), (22, 12, 1000), (23, 13, 10)"
        )
        # Frascos 052:
        # - Aftosa: 300 dosis vigentes (insuficiente para 520 dosis en J1)
        # - IVM: 1000 ml vigentes (suficiente para 500 ml)
        cur.execute(
            "INSERT INTO dbo.GanFrasco (IdProducto, Serie, Vencimiento, DosisIniciales, IdRemitoDetalle, Usuario) VALUES "
            "(101, N'AFT-2027-A', '2027-12-31', 300.0, 21, N'sierra'), "
            "(102, N'IVM-2027-A', '2027-12-31', 1000.0, 22, N'sierra')"
        )
        cn.commit()

    # 2. Crear tareas 053, necesidades y jornadas TB05
    # J1: Propia, fecha 2027-06-11 (a 10 días de hoy=2027-06-01), Aftosa 260 cab × 2 dosis = 520 dosis (stock 300 → faltan 220)
    t1 = agenda.crear_tarea({
        "tipoRecorrido": "campania", "titulo": "Aftosa 1ª", "alcance": "propia",
        "establecimiento": 1, "cabezas": 260, "ejercicio": 2027,
        "fechaProgramada": "2027-06-11", "responsable": "Sierra",
    }, "sierra")
    agenda.agregar_necesidad(t1, {"concepto": "Vacuna Aftosa", "unidad": "dosis"}, "sierra")
    j1 = jornadas.crear_jornada({
        "actividad": "Aftosa 1ª", "titulo": "Aftosa 1ª · Jornada 1", "alcance": "propia",
        "idEstablecimiento": 1, "ejercicio": 2027, "fechaTentativa": "2027-06-11",
        "certeza": "oficial", "responsable": "Sierra", "cabezasPrevistas": 260, "idTareas": [t1],
    }, "sierra")

    # J2: Propia, fecha 2027-06-12 (a 11 días → fuera de ventana de 10 días), Aftosa 200 cab × 2 = 400 dosis (faltan 100)
    t2 = agenda.crear_tarea({
        "tipoRecorrido": "campania", "titulo": "Aftosa 1ª J2", "alcance": "propia",
        "establecimiento": 1, "cabezas": 200, "ejercicio": 2027,
        "fechaProgramada": "2027-06-12", "responsable": "Sierra",
    }, "sierra")
    agenda.agregar_necesidad(t2, {"concepto": "Vacuna Aftosa", "unidad": "dosis"}, "sierra")
    j2 = jornadas.crear_jornada({
        "actividad": "Aftosa 1ª", "titulo": "Aftosa 1ª · Jornada 2", "alcance": "propia",
        "idEstablecimiento": 1, "ejercicio": 2027, "fechaTentativa": "2027-06-12",
        "certeza": "tentativo", "responsable": "Sierra", "cabezasPrevistas": 200, "idTareas": [t2],
    }, "sierra")

    # J3: Terceros, fecha 2027-06-05 (a 4 días), IVM 100 cab × 5 ml = 500 ml (USD 1000 estimado, sin alerta de compra propia)
    t3 = agenda.crear_tarea({
        "tipoRecorrido": "aplicacion", "titulo": "Desparasitación terceros", "alcance": "terceros",
        "idContactoDueno": 10, "establecimiento": 1, "cabezas": 100, "ejercicio": 2027,
        "fechaProgramada": "2027-06-05", "responsable": "Sierra",
    }, "sierra")
    agenda.agregar_necesidad(t3, {"concepto": "Antiparasitario IVM", "unidad": "ml"}, "sierra")
    jornadas.crear_jornada({
        "actividad": "Desparasitación", "titulo": "Desparasitación Vecino", "alcance": "terceros",
        "idContactoDueno": 10, "idEstablecimiento": 1, "ejercicio": 2027, "fechaTentativa": "2027-06-05",
        "certeza": "confirmado", "responsable": "Sierra", "cabezasPrevistas": 100, "idTareas": [t3],
    }, "sierra")

    # J4: Propia, Carbunclo con unidad incompatible ('dosis' vs compra 'frasco') → cantidad 150 dosis, costo estimado pendiente
    t4 = agenda.crear_tarea({
        "tipoRecorrido": "aplicacion", "titulo": "Carbunclo 2027", "alcance": "propia",
        "establecimiento": 1, "cabezas": 150, "ejercicio": 2027,
        "fechaProgramada": "2027-06-20", "responsable": "Sierra",
    }, "sierra")
    agenda.agregar_necesidad(t4, {"concepto": "Vacuna Carbunclo", "unidad": "dosis"}, "sierra")
    j4 = jornadas.crear_jornada({
        "actividad": "Carbunclo", "titulo": "Carbunclo anual", "alcance": "propia",
        "idEstablecimiento": 1, "ejercicio": 2027, "fechaTentativa": "2027-06-20",
        "certeza": "tentativo", "responsable": "Sierra", "cabezasPrevistas": 150, "idTareas": [t4],
    }, "sierra")

    # J5: Propia, Revisación de toros ejecutada con factura real de honorarios en USD (US$ 500)
    t5 = agenda.crear_tarea({
        "tipoRecorrido": "trabajo", "subtipoTrabajo": "RevisiónToros", "titulo": "Revisación de toros",
        "alcance": "propia", "establecimiento": 1, "cabezas": 24, "ejercicio": 2027,
        "fechaProgramada": "2027-06-02", "responsable": "Miguel Basterrechea",
    }, "sierra")
    agenda.agregar_necesidad(t5, {"concepto": "Honorarios veterinario", "cantidadEstimada": 1, "unidad": "visita"}, "sierra")
    j5 = jornadas.crear_jornada({
        "actividad": "RevisiónToros", "titulo": "Revisación de toros · Junio", "alcance": "propia",
        "idEstablecimiento": 1, "ejercicio": 2027, "fechaTentativa": "2027-06-02",
        "certeza": "confirmado", "responsable": "Miguel Basterrechea", "cabezasPrevistas": 24, "idTareas": [t5],
    }, "sierra")
    # Ejecutar J5 vinculando la factura real de Miguel (IdCompra=4, US$ 500)
    jornadas.registrar_ejecucion(j5["idJornada"], {
        "idTarea": t5,
        "fechaEjecucion": "2027-06-02",
        "cabezasEjecutadas": 24,
        "claveIdempotencia": "tb08-ej-toros-1",
        "trabajo": {"tipo": "RevisiónToros", "fecha": "2027-06-02", "cabezas": 24, "idCompra": 4},
    }, "sierra")

    # Contar compras antes de consultar el tablero/presupuesto
    with pyodbc.connect(localdb_tb08) as cn:
        compras_antes = cn.cursor().execute("SELECT COUNT(*) FROM dbo.Compras").fetchone()[0]

    # 3. Consultar tablero y presupuesto a fecha de referencia 2027-06-01
    hoy = date(2027, 6, 1)
    tab = tablero.tablero(2027, "calendario", hoy=hoy, id_establecimiento=1)

    # Frontera 10 vs 11 días: SOLO J1 (10 días) avisa faltante; J2 (11 días) NO; J3 (terceros) NO
    avisos_falt = [a for a in tab["avisos"] if a["tipo"] == "faltante-insumo"]
    assert len(avisos_falt) == 1
    assert avisos_falt[0]["idJornada"] == j1["idJornada"]
    assert avisos_falt[0]["faltante"] == 220.0
    assert avisos_falt[0]["diasHasta"] == 10

    # Resumen anual: ARS y USD separados, propios vs. terceros separados
    anual = tab["presupuesto"]["resumenAnual"]
    assert anual["monedas"] == ["ARS", "USD"]
    assert anual["propia"]["ARS"]["estimado"] == 920000.0  # J1 (520k) + J2 (400k); J4 Carbunclo excluido por unidad incompatible
    assert anual["propia"]["USD"]["real"] == 500.0
    assert anual["propia"]["USD"]["honorariosReal"] == 500.0
    assert anual["terceros"]["USD"]["estimado"] == 1000.0
    assert "ARS" not in anual["terceros"]

    # Detalle de J4: unidad incompatible detectada y costo estimado = None
    por_j = {u["idJornada"]: u for u in tab["presupuesto"]["jornadas"]}
    assert por_j[j4["idJornada"]]["items"][0]["cantidadPrevista"] == 150.0
    assert por_j[j4["idJornada"]]["items"][0]["costoEstimado"] is None
    assert any("incompatible" in m.lower() for m in por_j[j4["idJornada"]]["datosPendientes"])
    assert por_j[j1["idJornada"]]["estadoCostoReal"] == "pendiente"
    assert por_j[j5["idJornada"]]["estadoCostoReal"] == "verificado"

    # 4. Permisos del pedido manual (PA-08): Campo, Veterinario y Lectura → 403; Sergio (Administrador) → 201
    payload_pedido = {
        "idJornada": j1["idJornada"],
        "ejercicio": 2027,
        "hoy": "2027-06-01",
        "nota": "Prioridad campaña aftosa",
    }
    assert _cliente("Campo", 2).post("/api/ganaderia/sanidad/pedidos", json=payload_pedido).status_code == 403
    assert _cliente("Veterinario", 3).post("/api/ganaderia/sanidad/pedidos", json=payload_pedido).status_code == 403
    assert _cliente("Lectura", 4).post("/api/ganaderia/sanidad/pedidos", json=payload_pedido).status_code == 403

    r_sergio = _cliente("Administrador", 1).post("/api/ganaderia/sanidad/pedidos", json=payload_pedido)
    assert r_sergio.status_code == 201
    ped = r_sergio.json()
    assert ped["estado"] == "borrador_manual"
    assert ped["creoCompra"] is False
    assert ped["envioComunicacion"] is False
    assert ped["constanciaRegistrada"] is True
    assert ped["items"][0]["cantidad"] == 220.0
    assert ped["totalesEstimadosPorMoneda"] == {"ARS": 220000.0}

    # Verificar en SQL Server que NO se creó ninguna compra y SÍ quedó constancia auditada en GanTareaEvento
    with pyodbc.connect(localdb_tb08) as cn:
        cur = cn.cursor()
        compras_despues = cur.execute("SELECT COUNT(*) FROM dbo.Compras").fetchone()[0]
        assert compras_despues == compras_antes
        ev = cur.execute(
            "SELECT TOP 1 Tipo, Motivo, Usuario FROM dbo.GanTareaEvento "
            "WHERE IdTarea = ? AND Tipo = N'nota' ORDER BY IdEvento DESC",
            (t1,),
        ).fetchone()
        assert ev is not None
        assert "Pedido manual preparado" in ev[1]
        assert "Vacuna Aftosa" in ev[1]
        assert ev[2] == "sergio"
