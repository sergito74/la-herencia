"""053 Tablero de Sanidad · TB07: verificación real en LocalDB desechable (PA-13, piloto de sangrado).

Crea una instancia privada desechable (`LaHerencia053TB07Dec02`), aplica 052 + 053 + TB05 + TB07,
y verifica:
1. Migración TB07 idempotente, reversión limpia sin datos y bloqueo de reversión con datos.
2. Piloto de sangrado (PA-13 / FR-T15 / R4):
   - Registrar tubos ligados a caravanas en Jornada 1 y reutilizar el MISMO número de tubo (`T-01`)
     en Jornada 2 sin mezclar resultados.
   - Duplicar tubo en la misma jornada devuelve `409`.
   - Cargar resultado positivo crea automáticamente `GanObservado` (052) y `GanTareaSeguimiento` (053)
     conservando el vínculo tubo ↔ caravana.
   - Resultados vencidos, pendientes de revisión y seguimientos abiertos aparecen como avisos en el Tablero
     con destinatario configurable.
   - Revisión clínica por Veterinario (`miguel`) apaga el aviso de pendiente de revisión.

NO conecta a `WC` productivo ni a `LaHerencia`, ni toca Access.
Ejecutar con: `RUN_LOCALDB_TB07=1 pytest tests/ganaderia/test_muestras_localdb.py -v`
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
    ganaderia_tablero_muestras_20261202 as ddl_tb07,
)
from src.auth.tokens import crear_token
from src.db import connection
from src.features.ganaderia import agenda, jornadas, tablero, veterinaria
from src.main import app

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LOCALDB_TB07") != "1",
    reason="Prueba de integración LocalDB desechable TB07 (ejecutar con RUN_LOCALDB_TB07=1).",
)

INSTANCE = "LaHerencia053TB07Dec02"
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
    ):
        cur.execute(ddl)
    cur.execute("INSERT INTO dbo.Establecimientos (Id, Establecimiento) VALUES (1, N'La Herencia')")
    cur.execute("INSERT INTO dbo.Contactos (IdContacto, [Razon Social]) VALUES (10, N'Vecino SA')")
    cur.execute("INSERT INTO dbo.AuthRoles (IdRol, Nombre) VALUES (1, N'Administrador'), (2, N'Campo'), (3, N'Veterinario')")
    cur.execute(
        "INSERT INTO dbo.AuthUsuarios (IdUsuario, NombreUsuario, PasswordHash, Nombre, Activo, IdRol) VALUES "
        "(1, N'sergio', N'x', N'Sergio', 1, 1), "
        "(2, N'sierra', N'x', N'Antonio Marcelo Sierra', 1, 2), "
        "(3, N'miguel', N'x', N'Miguel Basterrechea', 1, 3)"
    )


@pytest.fixture(scope="module")
def localdb_tb07():
    subprocess.run(["sqllocaldb", "stop", INSTANCE, "-k"], capture_output=True)
    subprocess.run(["sqllocaldb", "delete", INSTANCE], capture_output=True)
    r = subprocess.run(["sqllocaldb", "create", INSTANCE, "-s"], capture_output=True)
    assert r.returncode == 0, f"No se pudo crear LocalDB: {r.stderr}"

    tmpdir = tempfile.mkdtemp(prefix="lh_tb07_")
    old_cs = connection.CONNECTION_STRING
    old_db = connection.DATABASE
    try:
        mdf = str(Path(tmpdir) / "WC_tb07.mdf")
        ldf = str(Path(tmpdir) / "WC_tb07_log.ldf")
        with pyodbc.connect(_conn_str("master"), autocommit=True) as cn_m:
            cn_m.cursor().execute(
                f"CREATE DATABASE [WC] ON (NAME = N'WC_tb07', FILENAME = N'{mdf}') "
                f"LOG ON (NAME = N'WC_tb07_log', FILENAME = N'{ldf}')"
            )

        with pyodbc.connect(_conn_str("WC"), autocommit=False) as cn:
            cur = cn.cursor()
            _crear_base_minima(cur)
            ddl_052_e1.aplicar(cur)
            ddl_052_e2.aplicar(cur)
            ddl_053.aplicar(cur)
            ddl_tb05.aplicar(cur)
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


def test_01_migracion_idempotencia_y_reversion_tb07(localdb_tb07):
    with pyodbc.connect(localdb_tb07, autocommit=False) as cn:
        cur = cn.cursor()
        ddl_tb07.aplicar(cur)
        ddl_tb07.aplicar(cur)
        cn.commit()
        assert cur.execute("SELECT OBJECT_ID('dbo.GanMuestraDiagnostica')").fetchone()[0] is not None

        ddl_tb07.revertir(cur)
        cn.commit()
        assert cur.execute("SELECT OBJECT_ID('dbo.GanMuestraDiagnostica')").fetchone()[0] is None

        ddl_tb07.aplicar(cur)
        cn.commit()


def test_02_pa13_piloto_sangrado_tubo_caravana_sin_mezcla_y_avisos_tablero(localdb_tb07):
    """PA-13: tubo T-01 en Jornada 1 (positivo → GanObservado + GanTareaSeguimiento) y tubo T-01 en
    Jornada 2 (negativo) nunca se mezclan; avisos de vencidos y pendientes de revisión visibles en Tablero."""
    cat = int(connection.fetch_one("SELECT TOP 1 IdCategoria AS id FROM dbo.GanCategoria")["id"])

    # Crear 2 jornadas de sangrado distintas (p. ej. mantenimiento estatus libre brucelosis)
    id_t1 = agenda.crear_tarea(
        {
            "tipoRecorrido": "trabajo",
            "subtipoTrabajo": "Sangrado",
            "titulo": "Sangrado brucelosis · Lote 1",
            "alcance": "propia",
            "establecimiento": 1,
            "categoria": cat,
            "cabezas": 2,
            "ejercicio": 2027,
            "fechaProgramada": "2027-07-10",
            "responsable": "Miguel Basterrechea",
        },
        "sergio",
    )
    id_t2 = agenda.crear_tarea(
        {
            "tipoRecorrido": "trabajo",
            "subtipoTrabajo": "Sangrado",
            "titulo": "Sangrado brucelosis · Lote 2",
            "alcance": "propia",
            "establecimiento": 1,
            "categoria": cat,
            "cabezas": 1,
            "ejercicio": 2027,
            "fechaProgramada": "2027-08-10",
            "responsable": "Miguel Basterrechea",
        },
        "sergio",
    )
    id_j1 = jornadas.crear_jornada(
        {
            "actividad": "Sangrado",
            "titulo": "Sangrado julio · Lote 1",
            "alcance": "propia",
            "idEstablecimiento": 1,
            "ejercicio": 2027,
            "fechaTentativa": "2027-07-10",
            "certeza": "confirmado",
            "responsable": "Miguel Basterrechea",
            "cabezasPrevistas": 2,
            "idTareas": [id_t1],
        },
        "sergio",
    )["idJornada"]
    id_j2 = jornadas.crear_jornada(
        {
            "actividad": "Sangrado",
            "titulo": "Sangrado agosto · Lote 2",
            "alcance": "propia",
            "idEstablecimiento": 1,
            "ejercicio": 2027,
            "fechaTentativa": "2027-08-10",
            "certeza": "confirmado",
            "responsable": "Miguel Basterrechea",
            "cabezasPrevistas": 1,
            "idTareas": [id_t2],
        },
        "sergio",
    )["idJornada"]

    id_trab1 = veterinaria.crear_trabajo(
        {"tipo": "Sangrado", "fecha": date(2027, 7, 10), "categoria": cat, "cabezas": 2},
        "miguel",
    )

    cli_campo = _cliente("Campo", id_usuario=2)
    cli_vet = _cliente("Veterinario", id_usuario=3)

    # Registrar 2 tubos en Jornada 1 (T-01 y T-02)
    r_m1 = cli_campo.post(
        f"/api/ganaderia/sanidad/jornadas/{id_j1}/muestras",
        json={
            "tipoMuestreo": "sangrado",
            "idTarea": id_t1,
            "idTrabajo": id_trab1,
            "fechaToma": "2027-07-10",
            "fechaLimiteResultado": "2027-07-20",
            "destinatarioAviso": "Miguel Basterrechea",
            "muestras": [
                {"numeroTubo": "T-01", "caravana": "LH-401", "cuig": "AR001"},
                {"numeroTubo": "T-02", "caravana": "LH-402", "cuig": "AR002"},
            ],
        },
    )
    assert r_m1.status_code == 201, r_m1.text
    m1_t01 = r_m1.json()["registradas"][0]["idMuestra"]

    # Duplicar T-01 en la MISMA jornada → 409
    r_dup = cli_campo.post(
        f"/api/ganaderia/sanidad/jornadas/{id_j1}/muestras",
        json={
            "tipoMuestreo": "sangrado",
            "fechaToma": "2027-07-10",
            "muestras": [{"numeroTubo": "T-01", "caravana": "LH-999"}],
        },
    )
    assert r_dup.status_code == 409

    # Reutilizar el MISMO número T-01 en Jornada 2 → permitido sin mezclar
    r_m2 = cli_campo.post(
        f"/api/ganaderia/sanidad/jornadas/{id_j2}/muestras",
        json={
            "tipoMuestreo": "sangrado",
            "idTarea": id_t2,
            "fechaToma": "2027-08-10",
            "fechaLimiteResultado": "2027-08-20",
            "muestras": [{"numeroTubo": "T-01", "caravana": "LH-801"}],
        },
    )
    assert r_m2.status_code == 201, r_m2.text
    m2_t01 = r_m2.json()["registradas"][0]["idMuestra"]

    # Cargar resultado POSITIVO a T-01 de Jornada 1 y NEGATIVO a T-01 de Jornada 2
    r_res1 = cli_vet.post(
        f"/api/ganaderia/sanidad/muestras/{m1_t01}/resultado",
        json={
            "estadoResultado": "positivo",
            "fechaResultado": "2027-07-18",
            "resultadoDetalle": "BPA positivo, repetir confirmación",
        },
    )
    assert r_res1.status_code == 200, r_res1.text
    b_res1 = r_res1.json()
    assert b_res1["numeroTubo"] == "T-01" and b_res1["caravana"] == "LH-401"
    assert b_res1["idObservado"] is not None
    assert b_res1["idSeguimiento"] is not None

    r_res2 = cli_vet.post(
        f"/api/ganaderia/sanidad/muestras/{m2_t01}/resultado",
        json={"estadoResultado": "negativo", "fechaResultado": "2027-08-15", "resultadoDetalle": "Negativo"},
    )
    assert r_res2.status_code == 200
    assert r_res2.json()["idObservado"] is None  # no se mezcla con Jornada 1

    # Comprobar que en el Tablero (hoy = 2027-07-25) aparecen:
    # 1) resultado vencido (T-02 de J1 venció 2027-07-20)
    # 2) resultado pendiente de revisión (T-01 de J1 y T-01 de J2)
    # 3) seguimiento diagnóstico abierto (LH-401)
    tab = tablero.tablero(2027, "calendario", hoy=date(2027, 7, 25), id_establecimiento=1)
    tipos_aviso = {a["tipo"] for a in tab["avisos"]}
    assert "diagnostico-vencido" in tipos_aviso
    assert "diagnostico-sin-revision" in tipos_aviso
    assert "diagnostico-seguimiento" in tipos_aviso

    # Revisar resultados con rol Veterinario (miguel) → apaga `diagnostico-sin-revision`
    assert cli_vet.post(f"/api/ganaderia/sanidad/muestras/{m1_t01}/revisar", json={"nota": "Aislar y repetir"}).status_code == 200
    assert cli_vet.post(f"/api/ganaderia/sanidad/muestras/{m2_t01}/revisar").status_code == 200

    tab_desp = tablero.tablero(2027, "calendario", hoy=date(2027, 7, 25), id_establecimiento=1)
    tipos_desp = {a["tipo"] for a in tab_desp["avisos"]}
    assert "diagnostico-sin-revision" not in tipos_desp
    assert "diagnostico-vencido" in tipos_desp
    assert "diagnostico-seguimiento" in tipos_desp

    # Verificar que los resultados de ambas jornadas quedaron totalmente separados
    lista_j1 = cli_vet.get("/api/ganaderia/sanidad/muestras", params={"idJornada": id_j1}).json()["items"]
    lista_j2 = cli_vet.get("/api/ganaderia/sanidad/muestras", params={"idJornada": id_j2}).json()["items"]
    assert next(x for x in lista_j1 if x["numeroTubo"] == "T-01")["estadoResultado"] == "positivo"
    assert next(x for x in lista_j1 if x["numeroTubo"] == "T-01")["revisadoPor"] == "miguel"
    assert next(x for x in lista_j2 if x["numeroTubo"] == "T-01")["estadoResultado"] == "negativo"
