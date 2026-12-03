"""053 Tablero de Sanidad · TB05: verificación real en LocalDB desechable con datos sintéticos.

Crea una instancia privada desechable de SQL Server LocalDB (`LaHerencia053TB05Dec02`),
aplica los DDL reales del 052, 053 y TB05, prueba migración + idempotencia + reversión,
y ejecuta PA-17 a PA-22 (incluyendo concurrencia real multihilo con `sp_getapplock`).

NO conecta a `WC` productivo ni a `LaHerencia`, ni toca archivos Access.
Se ejecuta explícitamente con `RUN_LOCALDB_TB05=1 pytest tests/ganaderia/test_jornadas_localdb.py`.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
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
)
from src.auth.tokens import crear_token
from src.db import connection
from src.features.ganaderia import agenda, jornadas, tablero
from src.main import app

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LOCALDB_TB05") != "1",
    reason="Prueba de integración LocalDB desechable (ejecutar con RUN_LOCALDB_TB05=1).",
)

INSTANCE = "LaHerencia053TB05Dec02"
DRIVER = "{ODBC Driver 17 for SQL Server}"


def _conn_str(database: str = "WC") -> str:
    return f"DRIVER={DRIVER};SERVER=(localdb)\\{INSTANCE};DATABASE={database};Trusted_Connection=yes;"


def _cliente(rol: str = "Administrador") -> TestClient:
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol=rol))
    return c


def _crear_tablas_base_sinteticas(cur) -> None:
    """Tablas mínimas externas al 052/053 que leen `sanidad.registrar_aplicacion` y `stock_repo`."""
    ddls = [
        """CREATE TABLE dbo.Establecimientos (
            Id int NOT NULL PRIMARY KEY,
            Establecimiento nvarchar(120) NOT NULL)""",
        """CREATE TABLE dbo.Contactos (
            IdContacto int NOT NULL PRIMARY KEY,
            [Razon Social] nvarchar(120) NOT NULL)""",
        """CREATE TABLE dbo.Rubros (
            IdRubro int IDENTITY(1,1) NOT NULL PRIMARY KEY,
            Rubro nvarchar(120) NOT NULL)""",
        """CREATE TABLE dbo.[Centro de costos] (
            IdCentro int NOT NULL PRIMARY KEY,
            [Centro de costos] nvarchar(120) NOT NULL)""",
        """CREATE TABLE dbo.ProductosBaseSint (
            IdProducto int NOT NULL PRIMARY KEY,
            Producto nvarchar(120) NOT NULL,
            TipoProducto nvarchar(60) NULL,
            IngredienteActivo nvarchar(120) NULL)""",
        """CREATE TABLE dbo.Producto_Unidad (
            IdProducto int NOT NULL PRIMARY KEY,
            UnidadBase nvarchar(20) NOT NULL)""",
        """CREATE TABLE dbo.Producto_Equivalencias (
            IdProducto int NOT NULL,
            Unidad nvarchar(20) NOT NULL,
            FactorABase decimal(18,6) NOT NULL)""",
        """CREATE TABLE dbo.Stock_Bajas (
            IdBaja int IDENTITY(1,1) NOT NULL PRIMARY KEY,
            Fecha datetime NOT NULL,
            Motivo nvarchar(60) NOT NULL,
            Detalle nvarchar(300) NULL,
            IdRubro int NULL,
            IdCentro int NULL,
            Anulada bit NOT NULL DEFAULT 0,
            MotivoAnulacion nvarchar(300) NULL)""",
        """CREATE TABLE dbo.Stock_Bajas_Detalle (
            IdBajaDetalle int IDENTITY(1,1) NOT NULL PRIMARY KEY,
            IdBaja int NOT NULL,
            IdProducto int NOT NULL,
            Cantidad decimal(18,4) NOT NULL)""",
        """CREATE TABLE dbo.Stock_Ajustes (
            IdAjuste int IDENTITY(1,1) NOT NULL PRIMARY KEY,
            Fecha datetime NOT NULL,
            IdProducto int NOT NULL,
            Cantidad decimal(18,4) NOT NULL,
            CostoUnitario decimal(18,4) NULL,
            Motivo nvarchar(200) NULL,
            Anulado bit NOT NULL DEFAULT 0,
            MotivoAnulacion nvarchar(300) NULL)""",
        """CREATE TABLE dbo.Remitos (
            IdRemito int NOT NULL PRIMARY KEY,
            Fecha datetime NOT NULL,
            NroRemito nvarchar(50) NULL,
            IdContacto int NULL)""",
        """CREATE TABLE dbo.Remitos_Detalles (
            IdDetalleRemito int NOT NULL PRIMARY KEY,
            IdRemito int NOT NULL,
            IdFormulado int NOT NULL,
            Cantidad decimal(18,4) NOT NULL,
            [Unidad Medida] nvarchar(20) NULL)""",
        """CREATE TABLE dbo.Remitos_Extra (
            IdRemito int NOT NULL PRIMARY KEY,
            Anulado bit NOT NULL DEFAULT 0)""",
        """CREATE TABLE dbo.tblRemitoCompra (
            IdDetalleRemito int NOT NULL,
            IdDetalleCompra int NOT NULL,
            CantidadRemitida decimal(18,4) NULL)""",
        """CREATE TABLE dbo.Det_Compras (
            IdDetalleCompra int NOT NULL PRIMARY KEY,
            IdCompra int NOT NULL,
            IdFormulado int NULL,
            IdRubro int NULL,
            [Precio Unitario] decimal(18,4) NULL,
            Cantidad decimal(18,4) NULL,
            Unidad nvarchar(20) NULL)""",
        """CREATE TABLE dbo.Compras (
            IdDeuda int NOT NULL PRIMARY KEY,
            Fecha datetime NULL,
            [Nro Documento] nvarchar(50) NULL,
            [Tipo documento] nvarchar(30) NULL,
            [Tipo de Cambio] decimal(18,4) NULL,
            Moneda nvarchar(20) NULL)""",
        """CREATE TABLE dbo.TamizRenglones (
            IdDetalleCompra int NOT NULL PRIMARY KEY,
            Vigente bit NOT NULL DEFAULT 1,
            Destino nvarchar(40) NULL,
            Estado nvarchar(40) NULL)""",
        """CREATE TABLE dbo.TamizRubroDestino (
            IdRubro int NOT NULL PRIMARY KEY,
            ReglaDepende nvarchar(40) NULL)""",
        """CREATE TABLE dbo.RemitoValorProveedor (
            IdDetalleRemito int NOT NULL PRIMARY KEY,
            PrecioUSD decimal(18,4) NULL,
            TipoCambio decimal(18,4) NULL)""",
        """CREATE TABLE dbo.Ordenes (
            IdOrden int NOT NULL PRIMARY KEY,
            [Fecha Ejecucion] datetime NULL,
            [Fecha Pedido] datetime NULL)""",
        """CREATE TABLE dbo.Ordenes_Detalles (
            IdDetalleOrden int NOT NULL PRIMARY KEY,
            IdOrden int NOT NULL,
            IdFormulado int NOT NULL,
            [Total Aplicado] decimal(18,4) NULL)""",
        """CREATE TABLE dbo.Ordenes_Trabajo (
            IdOrdenTrabajo int NOT NULL PRIMARY KEY,
            Estado nvarchar(20) NOT NULL DEFAULT N'Activa',
            FechaEjecucion datetime NULL,
            FechaPedido datetime NULL,
            Observaciones nvarchar(300) NULL)""",
        """CREATE TABLE dbo.Ordenes_Trabajo_Insumos (
            IdOrdenInsumo int NOT NULL PRIMARY KEY,
            IdOrdenTrabajo int NOT NULL,
            IdProducto int NOT NULL,
            CantidadTotal decimal(18,4) NOT NULL)""",
        """CREATE TABLE dbo.Stock_Recuentos (
            IdRecuento int NOT NULL PRIMARY KEY,
            Fecha datetime NOT NULL,
            Anulado bit NOT NULL DEFAULT 0)""",
        """CREATE TABLE dbo.Stock_Recuentos_Detalle (
            IdRecuentoDetalle int NOT NULL PRIMARY KEY,
            IdRecuento int NOT NULL,
            IdProducto int NOT NULL)""",
        """CREATE TABLE dbo.Ordenes_Trabajo_AjustesRecuento (
            IdRecuentoDetalle int NOT NULL PRIMARY KEY,
            IdOrdenInsumo int NULL,
            Cantidad decimal(18,4) NULL)""",
        """CREATE TABLE dbo.Map_CultivoResultado (
            Id int IDENTITY(1,1) NOT NULL PRIMARY KEY,
            IdCultivo int NULL,
            Cultivo nvarchar(60) NULL)""",
    ]
    for ddl in ddls:
        cur.execute(ddl)
    cur.execute(
        "CREATE VIEW dbo.vw_ProductosBase AS "
        "SELECT IdProducto, Producto, TipoProducto, IngredienteActivo FROM dbo.ProductosBaseSint"
    )


def _sembrar_datos_sinteticos(cur) -> None:
    cur.execute("INSERT INTO dbo.Establecimientos (Id, Establecimiento) VALUES (1, N'La Herencia')")
    cur.execute("INSERT INTO dbo.Contactos (IdContacto, [Razon Social]) VALUES (10, N'Vecino SA')")
    cur.execute("INSERT INTO dbo.Rubros (Rubro) VALUES (N'Sanidad animal')")
    cur.execute("INSERT INTO dbo.[Centro de costos] (IdCentro, [Centro de costos]) VALUES (2, N'Ganadería')")
    cur.execute(
        "INSERT INTO dbo.ProductosBaseSint (IdProducto, Producto, TipoProducto, IngredienteActivo) "
        "VALUES (101, N'Vacuna Aftosa Sintética', N'Sanidad', N'Aftosa'), "
        "(102, N'Antiparasitario Vencido Sint', N'Sanidad', N'Ivermectina')"
    )
    cur.execute(
        "INSERT INTO dbo.Producto_Unidad (IdProducto, UnidadBase) VALUES (101, N'DOSIS'), (102, N'DOSIS')"
    )
    cur.execute(
        "INSERT INTO dbo.Producto_Equivalencias (IdProducto, Unidad, FactorABase) "
        "VALUES (101, N'DOSIS', 1.0), (102, N'DOSIS', 1.0)"
    )
    cur.execute(
        "INSERT INTO dbo.GanProductoSanitario (IdProducto, Tipo, DosisPorCabeza, UnidadDosis, CarenciaDias, FuenteCarencia) "
        "VALUES (101, N'vacuna', 1.0, N'dosis', 0, N'Marbete sintético'), "
        "(102, N'antiparasitario', 1.0, N'dosis', 28, N'Marbete sintético')"
    )
    # Stock inicial sintético: 1000 dosis de 101 y 500 dosis de 102
    cur.execute(
        "INSERT INTO dbo.Stock_Ajustes (Fecha, IdProducto, Cantidad, CostoUnitario, Motivo) "
        "VALUES ('2027-01-01', 101, 1000, 1.5, N'Stock inicial sintético'), "
        "('2027-01-01', 102, 500, 2.0, N'Stock inicial sintético')"
    )
    # Frascos sintéticos:
    # 1: 300 dosis (vigente) -> PA-17 / PA-22
    # 2: 200 dosis (vigente) -> PA-18 concurrencia
    # 3: 100 dosis (vencido 2026-01-01) -> PA-21 rollback
    cur.execute(
        "INSERT INTO dbo.GanFrasco (IdProducto, Serie, Vencimiento, DosisIniciales, Usuario) VALUES "
        "(101, N'L-300', '2028-12-31', 300, N'test'), "
        "(101, N'L-200', '2028-12-31', 200, N'test'), "
        "(102, N'L-VENC', '2026-01-01', 100, N'test')"
    )


@pytest.fixture(scope="module")
def localdb_env():
    # Limpiar si quedó alguna instancia previa y crear una nueva privada desechable.
    subprocess.run(["sqllocaldb", "stop", INSTANCE, "-k"], capture_output=True)
    subprocess.run(["sqllocaldb", "delete", INSTANCE], capture_output=True)
    r_create = subprocess.run(["sqllocaldb", "create", INSTANCE, "-s"], capture_output=True)
    assert r_create.returncode == 0, f"No se pudo crear LocalDB: {r_create.stderr}"

    tmpdir = tempfile.mkdtemp(prefix="lh_tb05_")
    old_cs = connection.CONNECTION_STRING
    old_db = connection.DATABASE
    try:
        mdf = str(Path(tmpdir) / "WC_tb05.mdf")
        ldf = str(Path(tmpdir) / "WC_tb05_log.ldf")
        with pyodbc.connect(_conn_str("master"), autocommit=True) as cn_m:
            cn_m.cursor().execute(
                f"CREATE DATABASE [WC] ON (NAME = N'WC_tb05', FILENAME = N'{mdf}') "
                f"LOG ON (NAME = N'WC_tb05_log', FILENAME = N'{ldf}')"
            )

        with pyodbc.connect(_conn_str("WC"), autocommit=False) as cn:
            cur = cn.cursor()
            _crear_tablas_base_sinteticas(cur)
            ddl_052_e1.aplicar(cur)
            ddl_052_e2.aplicar(cur)
            ddl_053.aplicar(cur)
            _sembrar_datos_sinteticos(cur)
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


def _cat_id(nombre_like: str = "Toro") -> int:
    row = connection.fetch_one(
        "SELECT TOP 1 IdCategoria AS id FROM dbo.GanCategoria WHERE Nombre LIKE ?",
        (f"%{nombre_like}%",),
    )
    if row:
        return int(row["id"])
    return int(connection.fetch_one("SELECT TOP 1 IdCategoria AS id FROM dbo.GanCategoria")["id"])


def _frasco_id(serie: str) -> int:
    return int(connection.fetch_one("SELECT IdFrasco AS id FROM dbo.GanFrasco WHERE Serie = ?", (serie,))["id"])


# ---------------------------------------------------------------- 1. Migración y reversión TB05

def test_01_migracion_idempotencia_y_reversion_limpia(localdb_env):
    """Aplica DDL TB05, verifica idempotencia, que GanTarea no cambia, reversión vacía y re-aplicación."""
    with pyodbc.connect(localdb_env, autocommit=False) as cn:
        cur = cn.cursor()
        cols_antes = [
            r[0]
            for r in cur.execute(
                "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'GanTarea' ORDER BY ORDINAL_POSITION"
            ).fetchall()
        ]
        # Aplicar 2 veces (idempotente)
        ddl_tb05.aplicar(cur)
        ddl_tb05.aplicar(cur)
        cn.commit()

        cols_despues = [
            r[0]
            for r in cur.execute(
                "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'GanTarea' ORDER BY ORDINAL_POSITION"
            ).fetchall()
        ]
        assert cols_antes == cols_despues  # Cero ALTER TABLE sobre GanTarea

        # Verificar las 4 tablas creadas
        for tabla in ddl_tb05.TABLAS:
            assert cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is not None

        # Reversión controlada sin datos operativos
        ddl_tb05.revertir(cur)
        cn.commit()
        for tabla in ddl_tb05.TABLAS:
            assert cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is None

        # Re-aplicar para el resto de la suite PA-17..PA-22
        ddl_tb05.aplicar(cur)
        cn.commit()

        # Verificar que revertir rechaza si hay datos cargados
        cur.execute(
            "INSERT INTO dbo.GanJornada (Actividad, Titulo, Alcance, Ejercicio, Certeza, EstadoJornada, Responsable) "
            "VALUES (N'Prueba', N'Prueba', N'propia', 2027, N'tentativo', N'planificada', N'Sierra')"
        )
        with pytest.raises(RuntimeError, match="datos operativos"):
            ddl_tb05.revertir(cur)
        cn.rollback()


# ---------------------------------------------------------------- 2. PA-17: reintento idempotente parcial + stock

def test_02_pa17_reintento_idempotente_ejecucion_parcial_con_stock(localdb_env):
    """PA-17: dos POST con misma ClaveIdempotencia → 1 aplicación, 150 dosis (no 300), saldo 110."""
    cat = _cat_id("Vaca")
    frasco_300 = _frasco_id("L-300")
    id_camp = agenda.crear_tarea(
        {
            "tipoRecorrido": "campania",
            "titulo": "Aftosa 1ª PA17",
            "alcance": "propia",
            "establecimiento": 1,
            "categoria": cat,
            "cabezas": 260,
            "ejercicio": 2027,
            "fechaProgramada": "2027-04-10",
            "responsable": "Sierra",
        },
        "sergio",
    )
    cli = _cliente("Campo")
    r_j = cli.post(
        "/api/ganaderia/sanidad/jornadas",
        json={
            "actividad": "Aftosa 1ª",
            "titulo": "Aftosa 1ª · Jornada 1 PA17",
            "alcance": "propia",
            "idEstablecimiento": 1,
            "idTareaCampania": id_camp,
            "ejercicio": 2027,
            "fechaTentativa": "2027-04-10",
            "certeza": "oficial",
            "responsable": "Sierra",
            "cabezasPrevistas": 260,
            "cabezasPreparadas": 150,
            "idTareas": [id_camp],
        },
    )
    assert r_j.status_code == 201
    id_j = r_j.json()["idJornada"]

    payload_ej = {
        "idTarea": id_camp,
        "fechaEjecucion": "2027-04-10",
        "cabezasEjecutadas": 150,
        "esParcial": True,
        "claveIdempotencia": "pa17-aftosa-j1-intento1",
        "aplicacion": {
            "fecha": "2027-04-10",
            "establecimiento": 1,
            "idFrasco": frasco_300,
            "detalle": [{"categoria": cat, "cabezas": 150, "dueno": "propio"}],
        },
    }
    r1 = cli.post(f"/api/ganaderia/sanidad/jornadas/{id_j}/ejecuciones", json=payload_ej)
    assert r1.status_code == 200, r1.text
    b1 = r1.json()
    assert b1["reprocesado"] is False
    assert b1["totalEjecutadasJornada"] == 150
    assert b1["saldoCampania"] == 110
    assert b1["actaPendiente"] is True
    assert b1["bajaStock"] is True

    # Reintento consecutivo con misma ClaveIdempotencia
    r2 = cli.post(f"/api/ganaderia/sanidad/jornadas/{id_j}/ejecuciones", json=payload_ej)
    assert r2.status_code == 200, r2.text
    b2 = r2.json()
    assert b2["reprocesado"] is True
    assert b2["idEjecucion"] == b1["idEjecucion"]
    assert b2["idAplicacion"] == b1["idAplicacion"]
    assert b2["totalEjecutadasJornada"] == 150
    assert b2["saldoCampania"] == 110

    # Verificar en SQL Server: exactamente 1 GanAplicacionSanitaria, 150 dosis en Stock_Bajas_Detalle, 1 GanJornadaEjecucion
    n_ej = connection.fetch_one(
        "SELECT COUNT(*) AS n FROM dbo.GanJornadaEjecucion WHERE IdJornada = ? AND Anulado = 0", (id_j,)
    )["n"]
    dosis_bajadas = connection.fetch_one(
        "SELECT SUM(d.Cantidad) AS tot FROM dbo.Stock_Bajas_Detalle d "
        "JOIN dbo.GanAplicacionSanitaria a ON a.IdBaja = d.IdBaja "
        "WHERE a.IdAplicacion = ?",
        (b1["idAplicacion"],),
    )["tot"]
    assert n_ej == 1
    assert float(dosis_bajadas) == 150.0


# ---------------------------------------------------------------- 3. PA-18: concurrencia real sobre mismo frasco

def test_03_pa18_concurrencia_real_dos_ejecuciones_mismo_frasco(localdb_env):
    """PA-18: 2 hilos simultáneos piden 150 dosis cada uno sobre frasco de 200 → 1° ok (deja 50), 2° 409."""
    cat = _cat_id("Vaca")
    frasco_200 = _frasco_id("L-200")
    id_camp = agenda.crear_tarea(
        {
            "tipoRecorrido": "campania",
            "titulo": "Aftosa PA18",
            "alcance": "propia",
            "establecimiento": 1,
            "categoria": cat,
            "cabezas": 300,
            "ejercicio": 2027,
            "fechaProgramada": "2027-04-12",
            "responsable": "Sierra",
        },
        "sergio",
    )
    id_j = jornadas.crear_jornada(
        {
            "actividad": "Aftosa PA18",
            "titulo": "Aftosa PA18 · Concurrencia",
            "alcance": "propia",
            "idEstablecimiento": 1,
            "idTareaCampania": id_camp,
            "ejercicio": 2027,
            "fechaTentativa": "2027-04-12",
            "certeza": "confirmado",
            "responsable": "Sierra",
            "cabezasPrevistas": 300,
            "idTareas": [id_camp],
        },
        "sergio",
    )["idJornada"]

    def disparar(clave: str):
        c = _cliente("Campo")
        return c.post(
            f"/api/ganaderia/sanidad/jornadas/{id_j}/ejecuciones",
            json={
                "idTarea": id_camp,
                "fechaEjecucion": "2027-04-12",
                "cabezasEjecutadas": 150,
                "esParcial": True,
                "claveIdempotencia": clave,
                "aplicacion": {
                    "fecha": "2027-04-12",
                    "establecimiento": 1,
                    "idFrasco": frasco_200,
                    "detalle": [{"categoria": cat, "cabezas": 150, "dueno": "propio"}],
                },
            },
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(disparar, "pa18-hilo-1")
        f2 = pool.submit(disparar, "pa18-hilo-2")
        resps = [f1.result(), f2.result()]

    statuses = sorted(r.status_code for r in resps)
    assert statuses == [200, 409], [(r.status_code, r.text) for r in resps]

    # Verificar que solo se grabó 1 ejecución de 150 cabezas y quedaron 50 dosis en el frasco
    j_row = connection.fetch_one(
        "SELECT CabezasEjecutadas AS ce FROM dbo.GanJornada WHERE IdJornada = ?", (id_j,)
    )
    assert j_row["ce"] == 150
    aplicadas_frasco = connection.fetch_one(
        "SELECT SUM(d.Dosis) AS tot FROM dbo.GanAplicacionDetalle d "
        "JOIN dbo.GanAplicacionSanitaria a ON a.IdAplicacion = d.IdAplicacion "
        "WHERE a.IdFrasco = ? AND a.Anulado = 0",
        (frasco_200,),
    )["tot"]
    assert float(aplicadas_frasco) == 150.0


# ---------------------------------------------------------------- 4. PA-19: concurrencia trabajo + observados

def test_04_pa19_concurrencia_y_conflicto_trabajo_veterinario_y_observados(localdb_env):
    """PA-19: (a) misma clave concurrente → 1 trabajo, 2 observados, 2 seguimientos; (b) mismo IdTrabajo con otra clave → 409."""
    cat = _cat_id("Toro")
    id_t = agenda.crear_tarea(
        {
            "tipoRecorrido": "trabajo",
            "subtipoTrabajo": "RevisiónToros",
            "titulo": "Revisación de toros PA19",
            "alcance": "propia",
            "establecimiento": 1,
            "categoria": cat,
            "cabezas": 24,
            "ejercicio": 2027,
            "fechaProgramada": "2027-06-10",
            "responsable": "Miguel Basterrechea",
        },
        "sergio",
    )
    id_j = jornadas.crear_jornada(
        {
            "actividad": "RevisiónToros",
            "titulo": "Encierre junio · Toros PA19",
            "alcance": "propia",
            "idEstablecimiento": 1,
            "ejercicio": 2027,
            "fechaTentativa": "2027-06-10",
            "certeza": "confirmado",
            "responsable": "Miguel Basterrechea",
            "cabezasPrevistas": 24,
            "idTareas": [id_t],
        },
        "sergio",
    )["idJornada"]

    payload = {
        "idTarea": id_t,
        "fechaEjecucion": "2027-06-10",
        "cabezasEjecutadas": 24,
        "claveIdempotencia": "pa19-toros-misma-clave",
        "trabajo": {
            "tipo": "RevisiónToros",
            "fecha": "2027-06-10",
            "categoria": cat,
            "cabezas": 24,
            "resultadoPositivo": 22,
            "resultadoNegativo": 2,
            "detalle": "Revisación anual",
        },
        "observados": [
            {"caravana": "T-101", "motivo": "Raspaje pendiente", "responsable": "Miguel"},
            {"caravana": "T-102", "motivo": "Descarte", "responsable": "Miguel"},
        ],
    }

    def disparar_misma_clave():
        return _cliente("Campo").post(f"/api/ganaderia/sanidad/jornadas/{id_j}/ejecuciones", json=payload)

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1, r2 = [f.result() for f in (pool.submit(disparar_misma_clave), pool.submit(disparar_misma_clave))]

    assert r1.status_code == 200 and r2.status_code == 200
    assert sorted([r1.json()["reprocesado"], r2.json()["reprocesado"]]) == [False, True]
    id_trab = r1.json()["idTrabajo"]
    assert id_trab == r2.json()["idTrabajo"] and id_trab is not None

    n_trab = connection.fetch_one(
        "SELECT COUNT(*) AS n FROM dbo.GanTrabajoVeterinario WHERE IdTrabajo = ?", (id_trab,)
    )["n"]
    n_obs = connection.fetch_one(
        "SELECT COUNT(*) AS n FROM dbo.GanObservado WHERE IdTrabajo = ?", (id_trab,)
    )["n"]
    n_seg = connection.fetch_one(
        "SELECT COUNT(*) AS n FROM dbo.GanTareaSeguimiento WHERE IdTarea = ?", (id_t,)
    )["n"]
    assert n_trab == 1 and n_obs == 2 and n_seg == 2

    # (b) Distinta clave intentando enlazar el mismo IdTrabajo → 409
    r_dup = _cliente("Campo").post(
        f"/api/ganaderia/sanidad/jornadas/{id_j}/ejecuciones",
        json={
            "idTarea": id_t,
            "fechaEjecucion": "2027-06-10",
            "cabezasEjecutadas": 24,
            "claveIdempotencia": "pa19-otra-clave-mismo-trabajo",
            "idTrabajo": id_trab,
        },
    )
    assert r_dup.status_code == 409


# ---------------------------------------------------------------- 5. PA-21: rollback atómico multi-intervención

def test_05_pa21_rollback_atomico_fallo_en_jornada_multi_intervencion(localdb_env):
    """PA-21: jornada con trabajo + aplicación vencida sin motivo → 422 y rollback completo (0 trabajo, 0 ejecución, 0 baja)."""
    cat = _cat_id("Toro")
    frasco_venc = _frasco_id("L-VENC")
    id_t_trab = agenda.crear_tarea(
        {
            "tipoRecorrido": "trabajo",
            "subtipoTrabajo": "RevisiónToros",
            "titulo": "Toros PA21",
            "alcance": "propia",
            "establecimiento": 1,
            "categoria": cat,
            "cabezas": 20,
            "ejercicio": 2027,
            "fechaProgramada": "2027-06-15",
            "responsable": "Miguel",
        },
        "sergio",
    )
    id_t_apl = agenda.crear_tarea(
        {
            "tipoRecorrido": "aplicacion",
            "titulo": "Desparasitación PA21",
            "alcance": "propia",
            "establecimiento": 1,
            "categoria": cat,
            "cabezas": 20,
            "ejercicio": 2027,
            "fechaProgramada": "2027-06-15",
            "responsable": "Sierra",
        },
        "sergio",
    )
    id_j = jornadas.crear_jornada(
        {
            "actividad": "Revisación de toros",
            "titulo": "Encierre junio · Toros + Desparasitación PA21",
            "alcance": "propia",
            "idEstablecimiento": 1,
            "ejercicio": 2027,
            "fechaTentativa": "2027-06-15",
            "certeza": "confirmado",
            "responsable": "Miguel",
            "cabezasPrevistas": 20,
            "idTareas": [id_t_trab, id_t_apl],
        },
        "sergio",
    )["idJornada"]

    trab_antes = connection.fetch_one("SELECT COUNT(*) AS n FROM dbo.GanTrabajoVeterinario")["n"]
    bajas_antes = connection.fetch_one("SELECT COUNT(*) AS n FROM dbo.Stock_Bajas")["n"]

    r = _cliente("Campo").post(
        f"/api/ganaderia/sanidad/jornadas/{id_j}/ejecuciones",
        json={
            "fechaEjecucion": "2027-06-15",
            "cabezasEjecutadas": 20,
            "claveIdempotencia": "pa21-rollback-vencido",
            "trabajo": {
                "tipo": "RevisiónToros",
                "fecha": "2027-06-15",
                "categoria": cat,
                "cabezas": 20,
                "resultadoPositivo": 20,
                "resultadoNegativo": 0,
            },
            "aplicacion": {
                "fecha": "2027-06-15",
                "establecimiento": 1,
                "idFrasco": frasco_venc,
                "detalle": [{"categoria": cat, "cabezas": 20, "dueno": "propio"}],
            },
        },
    )
    assert r.status_code == 422
    assert "vencido" in r.json()["detail"].lower()

    # Rollback completo: ni el trabajo ni la ejecución ni bajas quedaron persistidas
    assert connection.fetch_one("SELECT COUNT(*) AS n FROM dbo.GanTrabajoVeterinario")["n"] == trab_antes
    assert connection.fetch_one("SELECT COUNT(*) AS n FROM dbo.Stock_Bajas")["n"] == bajas_antes
    assert (
        connection.fetch_one(
            "SELECT COUNT(*) AS n FROM dbo.GanJornadaEjecucion WHERE IdJornada = ?", (id_j,)
        )["n"]
        == 0
    )
    assert (
        connection.fetch_one("SELECT CabezasEjecutadas AS ce FROM dbo.GanJornada WHERE IdJornada = ?", (id_j,))["ce"]
        == 0
    )


# ---------------------------------------------------------------- 6. PA-20 & PA-22: 2 jornadas + saldo + cierre con acta + concurrencia acta

def test_06_pa22_y_pa20_saldo_campania_separacion_ejecucion_y_cierre_con_acta(localdb_env):
    """PA-22 + PA-20: 150 en J1 + 110 precargados en J2 (ambas ActaPendiente=1) → cierre con acta de 258 cab.
    sin bloqueo, conciliación «Acta 258 / Ejecutadas 260 / Previstas 260 · Dif. −2», más concurrencia y conflicto 409."""
    cat = _cat_id("Vaca")
    frasco_300 = _frasco_id("L-300")
    # Recargar 500 dosis al frasco sintético para PA-22 (creando un frasco nuevo limpio de 400 dosis)
    id_frasco_400 = connection.execute_insert_returning_id(
        "INSERT INTO dbo.GanFrasco (IdProducto, Serie, Vencimiento, DosisIniciales, Usuario) "
        "OUTPUT INSERTED.IdFrasco VALUES (101, N'L-400-PA22', '2028-12-31', 400, N'test')"
    )
    id_camp = agenda.crear_tarea(
        {
            "tipoRecorrido": "campania",
            "titulo": "Aftosa 1ª PA22",
            "alcance": "propia",
            "establecimiento": 1,
            "categoria": cat,
            "cabezas": 260,
            "ejercicio": 2027,
            "fechaProgramada": "2027-05-05",
            "responsable": "Sierra",
        },
        "sergio",
    )
    cli = _cliente("Campo")

    # Jornada 1: 150 ejecutadas sin acta
    r_j1 = cli.post(
        "/api/ganaderia/sanidad/jornadas",
        json={
            "actividad": "Aftosa 1ª",
            "titulo": "Aftosa 1ª · Jornada 1",
            "alcance": "propia",
            "idEstablecimiento": 1,
            "idTareaCampania": id_camp,
            "ejercicio": 2027,
            "fechaTentativa": "2027-05-05",
            "certeza": "oficial",
            "responsable": "Sierra",
            "cabezasPrevistas": 150,
            "cabezasPreparadas": 150,
            "idTareas": [id_camp],
        },
    )
    assert r_j1.status_code == 201
    id_j1 = r_j1.json()["idJornada"]

    r_ej1 = cli.post(
        f"/api/ganaderia/sanidad/jornadas/{id_j1}/ejecuciones",
        json={
            "idTarea": id_camp,
            "fechaEjecucion": "2027-05-05",
            "cabezasEjecutadas": 150,
            "claveIdempotencia": "pa22-j1-ej",
            "aplicacion": {
                "fecha": "2027-05-05",
                "establecimiento": 1,
                "idFrasco": id_frasco_400,
                "detalle": [{"categoria": cat, "cabezas": 150, "dueno": "propio"}],
            },
        },
    )
    assert r_ej1.status_code == 200
    assert r_ej1.json()["saldoCampania"] == 110
    assert r_ej1.json()["actaPendiente"] is True

    # Jornada 2: omite cabezasPrevistas → precarga automática del saldo de campaña (110)!
    r_j2 = cli.post(
        "/api/ganaderia/sanidad/jornadas",
        json={
            "actividad": "Aftosa 1ª",
            "titulo": "Aftosa 1ª · Jornada 2",
            "alcance": "propia",
            "idEstablecimiento": 1,
            "idTareaCampania": id_camp,
            "ejercicio": 2027,
            "fechaTentativa": "2027-05-12",
            "certeza": "oficial",
            "responsable": "Sierra",
            "idTareas": [id_camp],
        },
    )
    assert r_j2.status_code == 201
    assert r_j2.json()["cabezasPrevistas"] == 110
    id_j2 = r_j2.json()["idJornada"]

    # Reprogramar Jornada 2 en bloque con motivo obligatorio (reusa GanTareaEvento)
    r_rep = cli.post(
        f"/api/ganaderia/sanidad/jornadas/{id_j2}/reprogramar",
        json={"fechaNueva": "2027-05-14", "motivo": "Lluvia en manga"},
    )
    assert r_rep.status_code == 200
    assert r_rep.json()["tareasReprogramadas"] == 1

    # Ejecutar Jornada 2: 110 cabezas sin acta → saldo campaña = 0, ambas con ActaPendiente = 1
    r_ej2 = cli.post(
        f"/api/ganaderia/sanidad/jornadas/{id_j2}/ejecuciones",
        json={
            "idTarea": id_camp,
            "fechaEjecucion": "2027-05-14",
            "cabezasEjecutadas": 110,
            "claveIdempotencia": "pa22-j2-ej",
            "aplicacion": {
                "fecha": "2027-05-14",
                "establecimiento": 1,
                "idFrasco": id_frasco_400,
                "detalle": [{"categoria": cat, "cabezas": 110, "dueno": "propio"}],
            },
        },
    )
    assert r_ej2.status_code == 200
    assert r_ej2.json()["saldoCampania"] == 0
    assert r_ej2.json()["actaPendiente"] is True

    # Verificar tablero antes del acta: ambas jornadas aparecen con actaPendiente=True
    tab_antes = tablero.tablero(2027, "calendario", hoy=date(2027, 5, 15))
    burbs = [b for f in tab_antes["banda"] for m in f["meses"] for b in m["jornadas"] if b["idJornada"] in (id_j1, id_j2)]
    assert len(burbs) == 2 and all(b["actaPendiente"] is True for b in burbs)

    # Crear acta sintética de 258 cabezas en Sanidad (052)
    id_acta = connection.execute_insert_returning_id(
        "INSERT INTO dbo.GanActaVacunacion (Fecha, IdEstablecimiento, Usuario) "
        "OUTPUT INSERTED.IdActa VALUES ('2027-05-20', 1, N'sergio')"
    )
    connection.execute_write(
        "INSERT INTO dbo.GanActaDetalle (IdActa, IdCategoria, Cabezas) VALUES (?, ?, 258)",
        (id_acta, cat),
    )

    # PA-20(a) + PA-22: 2 hilos concurrentes cierran con la MISMA ClaveIdempotencia (acta consolidada explícita)
    def cerrar_misma_clave():
        return _cliente("Campo").post(
            f"/api/ganaderia/sanidad/jornadas/{id_j2}/cierre-acta",
            json={"idActa": id_acta, "consolidarCampania": True, "claveIdempotencia": "pa20-cierre-misma-clave"},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        rc1, rc2 = [f.result() for f in (pool.submit(cerrar_misma_clave), pool.submit(cerrar_misma_clave))]

    assert rc1.status_code == 200 and rc2.status_code == 200
    assert sorted([rc1.json()["reprocesado"], rc2.json()["reprocesado"]]) == [False, True]
    body_cierre = rc1.json()
    assert body_cierre["conciliacion"] == "Acta 258 / Ejecutadas 260 / Previstas 260 · Dif. −2"
    assert body_cierre["diferenciaContraPrevistas"] == -2
    assert body_cierre["diferenciaContraEjecutadas"] == -2
    assert body_cierre["actaPendiente"] is False

    # Ambas jornadas quedaron cerradas con ActaPendiente = 0
    estados = connection.fetch_all(
        "SELECT EstadoJornada AS ej, ActaPendiente AS ap FROM dbo.GanJornada WHERE IdJornada IN (?, ?)",
        (id_j1, id_j2),
    )
    assert all(r["ej"] == "cerrada_con_acta" and not r["ap"] for r in estados)

    # Consulta de saldo de campaña
    r_saldo = cli.get(f"/api/ganaderia/sanidad/campanias/{id_camp}/saldo")
    assert r_saldo.status_code == 200
    s = r_saldo.json()
    assert s["previstas"] == 260 and s["ejecutadas"] == 260 and s["saldo"] == 0
    assert s["cabezasActa"] == 258 and s["diferenciaActa"] == -2

    # PA-20(b): distinta clave intentando enlazar el mismo IdActa a otra jornada → 409
    r_dup_acta = cli.post(
        f"/api/ganaderia/sanidad/jornadas/{id_j1}/cierre-acta",
        json={"idActa": id_acta, "claveIdempotencia": "pa20-otra-clave-misma-acta"},
    )
    assert r_dup_acta.status_code == 409
