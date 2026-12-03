"""Verificación aislada en LocalDB desechable · Recorrido operativo completo de un borrador
fechado del Plan Sanitario 2027 (Cobre inyectable · Vacas, IdProducto 1008 del catálogo propio).

NO conecta a `WC` productivo ni a `LaHerencia`, ni toca archivos Access.
Prueba sobre una instancia privada desechable (`LaHerencia053RevOp2027`):
1. Catálogo propio (`sanidad.productos()`): expone `notaClinica` y rubros para los insumos
   «A confirmar» (Sales Minerales, Ricobendazol, Bio-Carbogen 2, Kit Dispocel).
2. Ciclo completo de permisos sobre un borrador fechado generado por plantilla v1:
   prevista → validada (Veterinario/Admin; 403 Campo/Lectura) → aprobada (Admin; 403 Campo/Vet)
   → ejecución con baja de stock (Campo/Admin; 403 Vet/Lectura).
3. Ejecución con producto del catálogo sanitario propio (disjunto de `vw_ProductosBase`):
   - `sanidad.frascos()` y `sanidad.aplicaciones()` resuelven el nombre real del producto.
   - `stock_repo.crear_baja(..., sanitario=True)` descuenta stock FIFO imputado al rubro
     exacto «Sanidad animal» y centro Ganadería (mientras `sanitario=False` conserva la
     restricción agrícola sobre `vw_ProductosBase`).
   - `stock_repo.kardex(1008)` y `existencias()` muestran el nombre real y saldo `300 ml`.
4. Reintento con la misma `ClaveIdempotencia`: devuelve `reprocesado=True` sin duplicar la
   ejecución, la aplicación ni la baja de stock.

Ejecutar con:
    RUN_LOCALDB_REVOP2027=1 pytest tests/ganaderia/test_plan_2027_ejecucion_localdb.py -v
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pyodbc
import pytest
from fastapi.testclient import TestClient

from scripts import (
    ganaderia_agenda_20261201 as ddl_053,
    ganaderia_catalogo_sanitario_20261203 as ddl_cat,
    ganaderia_tablas_20261125 as ddl_052_e1,
    ganaderia_tablas_e2_20261127 as ddl_052_e2,
    ganaderia_tablero_jornadas_20261202 as ddl_tb05,
    ganaderia_tablero_plantilla_20261202 as ddl_tb06,
)
from src.auth.tokens import crear_token
from src.db import connection
from src.features.ganaderia import carga_plan_2027, plantilla, sanidad
from src.features.remitos import stock_repo
from src.main import app
from tests.ganaderia.test_jornadas_localdb import _crear_tablas_base_sinteticas

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LOCALDB_REVOP2027") != "1",
    reason="Prueba aislada LocalDB recorrido operativo Plan 2027 (RUN_LOCALDB_REVOP2027=1).",
)

INSTANCE = "LaHerencia053RevOp2027"
DRIVER = "{ODBC Driver 17 for SQL Server}"


def _conn_str(database: str = "WC") -> str:
    return f"DRIVER={DRIVER};SERVER=(localdb)\\{INSTANCE};DATABASE={database};Trusted_Connection=yes;"


def _cliente(rol: str) -> TestClient:
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol=rol))
    return c


@pytest.fixture(scope="module")
def localdb_revop():
    subprocess.run(["sqllocaldb", "stop", INSTANCE, "-k"], capture_output=True)
    subprocess.run(["sqllocaldb", "delete", INSTANCE], capture_output=True)
    r = subprocess.run(["sqllocaldb", "create", INSTANCE, "-s"], capture_output=True)
    assert r.returncode == 0, f"No se pudo crear LocalDB: {r.stderr}"

    tmpdir = tempfile.mkdtemp(prefix="lh_revop_")
    old_cs, old_db = connection.CONNECTION_STRING, connection.DATABASE
    try:
        mdf = str(Path(tmpdir) / "WC_revop.mdf")
        ldf = str(Path(tmpdir) / "WC_revop_log.ldf")
        with pyodbc.connect(_conn_str("master"), autocommit=True) as cn_m:
            cn_m.cursor().execute(
                f"CREATE DATABASE [WC] ON (NAME = N'WC_revop', FILENAME = N'{mdf}') "
                f"LOG ON (NAME = N'WC_revop_log', FILENAME = N'{ldf}')"
            )
        with pyodbc.connect(_conn_str("WC"), autocommit=False) as cn:
            cur = cn.cursor()
            _crear_tablas_base_sinteticas(cur)
            cur.execute("INSERT INTO dbo.Establecimientos (Id, Establecimiento) VALUES (1, N'La Herencia')")
            cur.execute("INSERT INTO dbo.[Centro de costos] (IdCentro, [Centro de costos]) VALUES (2, N'Ganadería')")
            cur.execute("SET IDENTITY_INSERT dbo.Rubros ON")
            cur.execute(
                "INSERT INTO dbo.Rubros (IdRubro, Rubro) VALUES "
                "(2047893466, N'Vacunas'), (2047893453, N'Productos Veterinarios'), "
                "(639489777, N'Inseminacion'), (2047896509, N'Sanidad animal'), "
                "(2047895510, N'Pérdidas y bajas de insumos')"
            )
            cur.execute("SET IDENTITY_INSERT dbo.Rubros OFF")
            ddl_052_e1.aplicar(cur)
            ddl_052_e2.aplicar(cur)
            ddl_053.aplicar(cur)
            ddl_tb05.aplicar(cur)
            ddl_tb06.aplicar(cur)
            ddl_cat.aplicar(cur)
            # Stock inicial sintético de Cobrexilin Plus (IdProducto=1008, 500 ml)
            cur.execute("INSERT INTO dbo.Producto_Unidad (IdProducto, UnidadBase) VALUES (1008, N'ml')")
            cur.execute("INSERT INTO dbo.Remitos (IdRemito, Fecha, NroRemito) VALUES (1, '2027-04-01', N'R-0001')")
            cur.execute(
                "INSERT INTO dbo.Remitos_Detalles (IdDetalleRemito, IdRemito, IdFormulado, Cantidad, [Unidad Medida]) "
                "VALUES (1, 1, 1008, 500, N'ml')"
            )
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


def test_recorrido_completo_borrador_fechado_catalogo_propio_y_reintento(localdb_revop):
    carga_plan_2027.aplicar_carga_plan_2027("sergio")
    plantilla.publicar_version(1, "sergio")
    gen = plantilla.generar_mes(1, 2027, 4, "sergio")

    # 1. Los 4 insumos «A confirmar» exponen `notaClinica` en `sanidad.productos()`
    prods = {p["idProducto"]: p for p in sanidad.productos()}
    for pid, palabra in (
        (1002, "marbete"),
        (1009, "marca"),
        (1011, "15%"),
        (1014, "inyectables"),
    ):
        assert palabra in (prods[pid].get("notaClinica") or "").lower(), f"Falta notaClinica en {pid}"

    # 2. Tomar borrador fechado de abril: Cobre inyectable · Vacas (20/04/2027)
    cobre = next(x for x in gen["creados"] if x["claveActividad"] == "cobre_vacas")
    id_t, id_j = cobre["idTarea"], cobre["idJornada"]
    assert cobre["fechaProgramada"] == "2027-04-20"

    c_admin = _cliente("Administrador")
    c_campo = _cliente("Campo")
    c_vet = _cliente("Veterinario")
    c_lec = _cliente("Lectura")

    # Permisos de revisión -> validación -> aprobación
    assert c_lec.post(f"/api/ganaderia/agenda/{id_t}/estado", json={"estado": "validada"}).status_code == 403
    assert c_campo.post(f"/api/ganaderia/agenda/{id_t}/estado", json={"estado": "validada"}).status_code == 403
    assert c_vet.post(f"/api/ganaderia/agenda/{id_t}/estado", json={"estado": "validada"}).status_code == 200
    assert c_vet.post(f"/api/ganaderia/agenda/{id_t}/estado", json={"estado": "aprobada"}).status_code == 403
    assert c_campo.post(f"/api/ganaderia/agenda/{id_t}/estado", json={"estado": "aprobada"}).status_code == 403
    assert c_admin.post(f"/api/ganaderia/agenda/{id_t}/estado", json={"estado": "aprobada"}).status_code == 200

    # 3. Alta de frasco para Cobrexilin Plus (IdProducto=1008, fuera de vw_ProductosBase)
    rf = c_campo.post("/api/ganaderia/sanidad/frascos", json={
        "idProducto": 1008, "serie": "COB-2027-A", "vencimiento": "2028-04-01", "dosisIniciales": 500,
    })
    assert rf.status_code in (200, 201), rf.text
    id_frasco = rf.json()["idFrasco"]
    frasco_antes = sanidad.frascos()[0]
    assert frasco_antes["producto"] == "Cobre inyectable (Cobrexilin Plus)"

    # 4. Ejecución de jornada + baja de stock con rubro Sanidad animal + centro Ganadería
    payload_ej = {
        "idTarea": id_t,
        "fechaEjecucion": "2027-04-20",
        "cabezasEjecutadas": 40,
        "esParcial": False,
        "claveIdempotencia": "revop-cobre-vacas-001",
        "aplicacion": {
            "fecha": "2027-04-20",
            "establecimiento": 1,
            "idFrasco": id_frasco,
            "detalle": [{"categoria": 11, "dueno": "propio", "cabezas": 40}],
        },
    }
    assert c_vet.post(f"/api/ganaderia/sanidad/jornadas/{id_j}/ejecuciones", json=payload_ej).status_code == 403
    assert c_lec.post(f"/api/ganaderia/sanidad/jornadas/{id_j}/ejecuciones", json=payload_ej).status_code == 403

    ej1 = c_campo.post(f"/api/ganaderia/sanidad/jornadas/{id_j}/ejecuciones", json=payload_ej)
    assert ej1.status_code in (200, 201), ej1.text
    b1 = ej1.json()
    assert b1["reprocesado"] is False
    assert b1["idAplicacion"] is not None

    # 5. Reintento con la misma clave de idempotencia -> 0 duplicados
    ej2 = c_campo.post(f"/api/ganaderia/sanidad/jornadas/{id_j}/ejecuciones", json=payload_ej)
    assert ej2.status_code in (200, 201), ej2.text
    b2 = ej2.json()
    assert b2["reprocesado"] is True
    assert b2["idEjecucion"] == b1["idEjecucion"]
    assert b2["idAplicacion"] == b1["idAplicacion"]

    # 6. Verificar trazabilidad, stock FIFO, rubro exacto Sanidad animal y nombres de producto
    apls = sanidad.aplicaciones()
    assert len(apls) == 1
    assert apls[0]["producto"] == "Cobre inyectable (Cobrexilin Plus)"

    bajas = connection.fetch_all("SELECT IdBaja, Motivo, IdRubro, IdCentro FROM dbo.Stock_Bajas WHERE Anulada = 0")
    assert len(bajas) == 1
    assert bajas[0]["Motivo"] == "Aplicación sanitaria"
    assert int(bajas[0]["IdRubro"]) == 2047896509  # Sanidad animal
    assert int(bajas[0]["IdCentro"]) == 2  # Ganadería

    det = connection.fetch_all("SELECT IdProducto, Cantidad FROM dbo.Stock_Bajas_Detalle")
    assert len(det) == 1
    assert int(det[0]["IdProducto"]) == 1008
    assert float(det[0]["Cantidad"]) == 200.0  # 40 cab * 5 ml

    frasco_post = sanidad.frascos()[0]
    assert frasco_post["dosisDisponibles"] == 300.0

    k = stock_repo.kardex(1008)
    assert k is not None
    assert k["producto"]["producto"] == "Cobre inyectable (Cobrexilin Plus)"
    assert k["existencia"] == 300.0

    exist_1008 = next(x for x in stock_repo.existencias()["items"] if x["idProducto"] == 1008)
    assert exist_1008["producto"] == "Cobre inyectable (Cobrexilin Plus)"
    assert exist_1008["existencia"] == 300.0

    # Una baja ordinaria NO sanitaria sigue exigiendo el catálogo agrícola (`vw_ProductosBase`)
    motivo_ord = next(iter(stock_repo.MOTIVOS_BAJA))
    with pytest.raises(ValueError, match="no existe"):
        stock_repo.crear_baja(
            {
                "fecha": "2027-04-20",
                "motivo": motivo_ord,
                "detalle": "Prueba de separación agrícola",
                "idRubro": 2047895510,
                "idCentro": 2,
                "renglones": [{"idProducto": 1008, "cantidad": 10, "unidad": "ml"}],
            },
            sanitario=False,
        )

    # Trazabilidad de eventos y jornada cerrada/ejecutada
    eventos = connection.fetch_all(
        "SELECT Tipo, EstadoAnterior, EstadoNuevo FROM dbo.GanTareaEvento WHERE IdTarea = ? ORDER BY IdEvento",
        (id_t,),
    )
    assert any(ev["EstadoNuevo"] == "validada" for ev in eventos)
    assert any(ev["EstadoNuevo"] == "aprobada" for ev in eventos)
    jornada_post = c_admin.get(f"/api/ganaderia/sanidad/jornadas/{id_j}").json()
    assert jornada_post["estadoJornada"] == "ejecutada"
    assert jornada_post["cabezasEjecutadas"] == 40
    assert len(jornada_post["ejecuciones"]) == 1
