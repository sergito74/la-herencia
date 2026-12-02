"""053 Tablero de Sanidad · TB06: verificación real en LocalDB desechable con datos sintéticos.

Crea una instancia privada desechable de SQL Server LocalDB (`LaHerencia053TB06Dec02`),
aplica los DDL reales 052, 053, TB05 y TB06, y verifica:
1. Migración TB06 idempotente, `GanTarea` y `GanJornada` intactas, reversión limpia y rechazo con datos.
2. Piloto sintético (destete en abril, tacto en abril/mayo, revisación de toros en junio):
   - Repetir o ejecutar en paralelo `generar-mes` no duplica borradores.
   - Reintentar no pisa ajustes manuales.
   - Publicar v2 no reescribe borradores generados por v1.
   - Borradores nacen en `prevista`, sujetos a validación clínica (Veterinario) y aprobación (Admin).
   - Dosis y fechas clínicas pendientes quedan en «A confirmar».
3. Arrastre de un pendiente al año siguiente (2027 → 2028) conserva `IdTarea`, `GanTarea.Ejercicio = 2027`,
   historial previo y registra quién lo movió, desde cuándo y hacia qué fecha.

NO conecta a `WC` productivo ni a `LaHerencia`, ni toca archivos Access.
Ejecutar con: `RUN_LOCALDB_TB06=1 pytest tests/ganaderia/test_plantilla_localdb.py -v`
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
    ganaderia_tablero_plantilla_20261202 as ddl_tb06,
)
from src.auth.tokens import crear_token
from src.db import connection
from src.features.ganaderia import agenda, tablero
from src.main import app

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LOCALDB_TB06") != "1",
    reason="Prueba de integración LocalDB desechable TB06 (ejecutar con RUN_LOCALDB_TB06=1).",
)

INSTANCE = "LaHerencia053TB06Dec02"
DRIVER = "{ODBC Driver 17 for SQL Server}"


def _conn_str(database: str = "WC") -> str:
    return f"DRIVER={DRIVER};SERVER=(localdb)\\{INSTANCE};DATABASE={database};Trusted_Connection=yes;"


def _cliente(rol: str = "Administrador", id_usuario: int = 0) -> TestClient:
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
def localdb_tb06():
    subprocess.run(["sqllocaldb", "stop", INSTANCE, "-k"], capture_output=True)
    subprocess.run(["sqllocaldb", "delete", INSTANCE], capture_output=True)
    r = subprocess.run(["sqllocaldb", "create", INSTANCE, "-s"], capture_output=True)
    assert r.returncode == 0, f"No se pudo crear LocalDB: {r.stderr}"

    tmpdir = tempfile.mkdtemp(prefix="lh_tb06_")
    old_cs = connection.CONNECTION_STRING
    old_db = connection.DATABASE
    try:
        mdf = str(Path(tmpdir) / "WC_tb06.mdf")
        ldf = str(Path(tmpdir) / "WC_tb06_log.ldf")
        with pyodbc.connect(_conn_str("master"), autocommit=True) as cn_m:
            cn_m.cursor().execute(
                f"CREATE DATABASE [WC] ON (NAME = N'WC_tb06', FILENAME = N'{mdf}') "
                f"LOG ON (NAME = N'WC_tb06_log', FILENAME = N'{ldf}')"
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


def _piloto_v1() -> dict:
    return {
        "idEstablecimiento": 1,
        "nombre": "Plan base piloto 2027 · La Herencia",
        "nota": "Piloto sintético abril–junio 2027 (sin aprobar plan real)",
        "items": [
            {
                "claveActividad": "destete",
                "actividad": "Destete",
                "titulo": "Destete general e identificación electrónica",
                "tipoRecorrido": "destete",
                "mesDesde": 4,
                "mesHasta": 4,
                "diaTentativo": 15,
                "certezaInicial": "tentativo",
                "responsable": "Antonio Marcelo Sierra",
                "fuentePlan": "Respuestas de Sergio (01/12/2026) + SENASA identificación electrónica",
                "estadoConsenso": "confirmado",
                "dosisClinica": "A confirmar",
                "fechaClinicaEstado": "A confirmar",
            },
            {
                "claveActividad": "tacto",
                "actividad": "Tacto",
                "titulo": "Tacto diagnóstico de preñez",
                "tipoRecorrido": "trabajo",
                "subtipoTrabajo": "Tacto",
                "mesDesde": 4,
                "mesHasta": 5,
                "diaTentativo": 20,
                "certezaInicial": "tentativo",
                "responsable": "Miguel Basterrechea",
                "fuentePlan": "Respuestas de Sergio (01/12/2026); fechas exactas por lote con Miguel",
                "estadoConsenso": "pendiente_miguel",
            },
            {
                "claveActividad": "revisacion_toros",
                "actividad": "RevisiónToros",
                "titulo": "Revisación de toros",
                "tipoRecorrido": "trabajo",
                "subtipoTrabajo": "RevisiónToros",
                "mesDesde": 6,
                "mesHasta": 6,
                "diaTentativo": 10,
                "certezaInicial": "tentativo",
                "responsable": "Miguel Basterrechea",
                "fuentePlan": "Respuestas de Sergio (01/12/2026); controles venéreos a confirmar con Miguel",
                "estadoConsenso": "pendiente_miguel",
            },
        ],
    }


def test_01_migracion_reejecucion_y_reversion_tb06(localdb_tb06):
    """Aplica TB06 dos veces (idempotente), verifica GanTarea/GanJornada intactas, revierte vacío y bloquea con datos."""
    with pyodbc.connect(localdb_tb06, autocommit=False) as cn:
        cur = cn.cursor()
        cols_tarea_antes = [
            r[0]
            for r in cur.execute(
                "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'GanTarea' ORDER BY ORDINAL_POSITION"
            ).fetchall()
        ]
        cols_jornada_antes = [
            r[0]
            for r in cur.execute(
                "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'GanJornada' ORDER BY ORDINAL_POSITION"
            ).fetchall()
        ]

        ddl_tb06.aplicar(cur)
        ddl_tb06.aplicar(cur)
        cn.commit()

        assert cols_tarea_antes == [
            r[0]
            for r in cur.execute(
                "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'GanTarea' ORDER BY ORDINAL_POSITION"
            ).fetchall()
        ]
        assert cols_jornada_antes == [
            r[0]
            for r in cur.execute(
                "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'GanJornada' ORDER BY ORDINAL_POSITION"
            ).fetchall()
        ]
        for tabla in ddl_tb06.TABLAS:
            assert cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is not None

        # Reversión limpia sin datos
        ddl_tb06.revertir(cur)
        cn.commit()
        for tabla in ddl_tb06.TABLAS:
            assert cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is None

        # Re-aplicar para el resto de la suite
        ddl_tb06.aplicar(cur)
        cn.commit()

        # Bloqueo de reversión cuando existen datos
        cur.execute(
            "INSERT INTO dbo.GanPlantillaSanitaria (IdEstablecimiento, Nombre, Version, Estado) "
            "VALUES (1, N'Prueba', 1, N'borrador')"
        )
        with pytest.raises(RuntimeError, match="datos operativos"):
            ddl_tb06.revertir(cur)
        cn.rollback()


def test_02_generacion_mensual_idempotente_paralela_y_preserva_cambios_manuales(localdb_tb06):
    """Generar abril en paralelo no duplica borradores y un reintento no pisa ajustes manuales."""
    cli = _cliente("Campo")
    r_v1 = cli.post("/api/ganaderia/sanidad/plantillas", json=_piloto_v1())
    assert r_v1.status_code == 201, r_v1.text
    id_v1 = r_v1.json()["idPlantilla"]
    assert r_v1.json()["version"] == 1

    r_pub = cli.post(f"/api/ganaderia/sanidad/plantillas/{id_v1}/publicar")
    assert r_pub.status_code == 200 and r_pub.json()["estado"] == "publicada"

    # Ejecutar generación de abril 2027 en paralelo (2 hilos simultáneos)
    def gen_abril():
        return _cliente("Campo").post(
            "/api/ganaderia/sanidad/plantillas/generar-mes",
            json={"idEstablecimiento": 1, "anio": 2027, "mes": 4},
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1, r2 = [f.result() for f in (pool.submit(gen_abril), pool.submit(gen_abril))]

    assert r1.status_code == 200 and r2.status_code == 200
    b1, b2 = r1.json(), r2.json()
    # Uno crea 2 (destete + tacto) y el otro omite 2; total exactamente 2 borradores creados en DB
    assert sorted([len(b1["creados"]), len(b2["creados"])]) == [0, 2]
    assert sorted([len(b1["omitidos"]), len(b2["omitidos"])]) == [0, 2]

    creados = b1["creados"] or b2["creados"]
    claves = {c["claveActividad"] for c in creados}
    assert claves == {"destete", "tacto"}
    id_destete = next(c["idTarea"] for c in creados if c["claveActividad"] == "destete")
    id_j_destete = next(c["idJornada"] for c in creados if c["claveActividad"] == "destete")

    # Verificar que los borradores llevan «A confirmar» en su nota y nacen en «prevista»
    t_dest = agenda.tarea(id_destete)
    assert t_dest["estado"] == "prevista"
    assert "A confirmar" in (t_dest["nota"] or "")

    # Ajuste manual del borrador de Destete (título y fecha)
    r_edit = cli.put(
        f"/api/ganaderia/agenda/{id_destete}",
        json={
            "tipoRecorrido": "destete",
            "titulo": "Destete lote 3 ajustado manualmente",
            "alcance": "propia",
            "establecimiento": 1,
            "cabezas": 120,
            "ejercicio": 2027,
            "fechaProgramada": "2027-04-18",
            "responsable": "Antonio Marcelo Sierra",
            "nota": "Ajuste manual preservado",
        },
    )
    assert r_edit.status_code == 200, r_edit.text

    # Reintentar generación de abril → NO duplica ni pisa el ajuste manual
    r_re = gen_abril()
    assert r_re.status_code == 200
    assert r_re.json()["creados"] == []
    assert len(r_re.json()["omitidos"]) == 2

    t_dest_despues = agenda.tarea(id_destete)
    assert t_dest_despues["titulo"] == "Destete lote 3 ajustado manualmente"
    assert t_dest_despues["cabezas"] == 120
    assert t_dest_despues["fechaProgramada"] == "2027-04-18"
    assert t_dest_despues["nota"] == "Ajuste manual preservado"

    # Generar mayo (tacto) y junio (revisación de toros)
    r_may = cli.post(
        "/api/ganaderia/sanidad/plantillas/generar-mes",
        json={"idEstablecimiento": 1, "anio": 2027, "mes": 5},
    )
    assert r_may.status_code == 200
    assert [c["claveActividad"] for c in r_may.json()["creados"]] == ["tacto"]

    r_jun = cli.post(
        "/api/ganaderia/sanidad/plantillas/generar-mes",
        json={"idEstablecimiento": 1, "anio": 2027, "mes": 6},
    )
    assert r_jun.status_code == 200
    assert [c["claveActividad"] for c in r_jun.json()["creados"]] == ["revisacion_toros"]
    assert r_jun.json()["creados"][0]["actividad"] == "Revisación de toros"
    assert id_j_destete is not None


def test_03_publicar_nueva_version_no_reescribe_borradores_de_version_anterior(localdb_tb06):
    """Publicar v2 archiva v1, no reescribe lo ya generado por v1 y genera nuevos ítems con v2."""
    cli = _cliente("Campo")
    v2_data = _piloto_v1()
    v2_data["nota"] = "Versión 2 con título actualizado de destete y nueva actividad en junio"
    v2_data["items"][0]["titulo"] = "Destete v2 (NO debe pisar abril v1)"
    v2_data["items"].append({
        "claveActividad": "diarrea_neonatal_preparto",
        "actividad": "Diarrea neonatal",
        "titulo": "Vacunación preparto diarrea neonatal",
        "tipoRecorrido": "aplicacion",
        "mesDesde": 6,
        "mesHasta": 6,
        "diaTentativo": 22,
        "certezaInicial": "tentativo",
        "responsable": "Miguel Basterrechea",
        "fuentePlan": "Plan Sanitario Miguel.pptx y Excel 2026; producto/dosis a confirmar con Miguel",
        "estadoConsenso": "pendiente_miguel",
    })
    r_v2 = cli.post("/api/ganaderia/sanidad/plantillas", json=v2_data)
    assert r_v2.status_code == 201
    assert r_v2.json()["version"] == 2
    id_v2 = r_v2.json()["idPlantilla"]

    r_pub2 = cli.post(f"/api/ganaderia/sanidad/plantillas/{id_v2}/publicar")
    assert r_pub2.status_code == 200 and r_pub2.json()["version"] == 2

    # Verificar que v1 quedó archivada y v2 publicada
    estados = {
        r["version"]: r["estado"]
        for r in cli.get("/api/ganaderia/sanidad/plantillas", params={"idEstablecimiento": 1}).json()["items"]
    }
    assert estados[1] == "archivada" and estados[2] == "publicada"

    # Re-generar abril con v2 publicada → omite lo generado por v1 y conserva su título y versión 1
    r_abr = cli.post(
        "/api/ganaderia/sanidad/plantillas/generar-mes",
        json={"idEstablecimiento": 1, "anio": 2027, "mes": 4},
    )
    assert r_abr.status_code == 200
    assert r_abr.json()["creados"] == []
    dest_omit = next(o for o in r_abr.json()["omitidos"] if o["claveActividad"] == "destete")
    assert dest_omit["versionPlantilla"] == 1
    assert agenda.tarea(dest_omit["idTarea"])["titulo"] == "Destete lote 3 ajustado manualmente"

    # Generar junio con v2 publicada → omite revisacion_toros (v1) y crea solo diarrea_neonatal_preparto (v2)
    r_jun2 = cli.post(
        "/api/ganaderia/sanidad/plantillas/generar-mes",
        json={"idEstablecimiento": 1, "anio": 2027, "mes": 6},
    )
    assert r_jun2.status_code == 200
    assert [c["claveActividad"] for c in r_jun2.json()["creados"]] == ["diarrea_neonatal_preparto"]
    assert r_jun2.json()["creados"][0]["versionPlantilla"] == 2
    assert [o["claveActividad"] for o in r_jun2.json()["omitidos"]] == ["revisacion_toros"]
    assert r_jun2.json()["omitidos"][0]["versionPlantilla"] == 1


def test_04_borradores_quedan_sujetos_a_validacion_y_aprobacion_vigentes(localdb_tb06):
    """Un borrador generado nace en `prevista`: Campo no valida ni aprueba (403), Vet valida, Admin aprueba."""
    row = connection.fetch_one(
        "SELECT IdTarea AS idTarea FROM dbo.GanPlantillaGeneracion "
        "WHERE Anio = 2027 AND Mes = 6 AND ClaveActividad = N'revisacion_toros'"
    )
    id_toros = row["idTarea"]

    # Campo no puede validar ni aprobar
    assert _cliente("Campo").post(f"/api/ganaderia/agenda/{id_toros}/estado", json={"estado": "validada"}).status_code == 403
    assert _cliente("Campo").post(f"/api/ganaderia/agenda/{id_toros}/estado", json={"estado": "aprobada"}).status_code == 403
    # No se puede cerrar sin aprobar
    assert _cliente("Campo").post(f"/api/ganaderia/agenda/{id_toros}/cerrar", json={"fechaEfectiva": "2027-06-10"}).status_code == 422

    # Veterinario valida (prevista → validada), pero NO aprueba (403)
    assert _cliente("Veterinario").post(f"/api/ganaderia/agenda/{id_toros}/estado", json={"estado": "validada"}).status_code == 200
    assert _cliente("Veterinario").post(f"/api/ganaderia/agenda/{id_toros}/estado", json={"estado": "aprobada"}).status_code == 403

    # Administrador (Sergio) aprueba (validada → aprobada)
    r_apr = _cliente("Administrador").post(f"/api/ganaderia/agenda/{id_toros}/estado", json={"estado": "aprobada"})
    assert r_apr.status_code == 200 and r_apr.json()["estado"] == "aprobada"


def test_05_arrastre_al_anio_siguiente_conserva_identidad_ejercicio_e_historial(localdb_tb06):
    """Arrastrar un pendiente de 2027 a 2028 conserva IdTarea, GanTarea.Ejercicio=2027, historial y audita autor/fechas."""
    row = connection.fetch_one(
        "SELECT IdTarea AS idTarea, IdJornada AS idJornada FROM dbo.GanPlantillaGeneracion "
        "WHERE Anio = 2027 AND Mes = 5 AND ClaveActividad = N'tacto'"
    )
    id_tacto = row["idTarea"]
    id_j_tacto = row["idJornada"]

    eventos_antes = len(agenda.tarea(id_tacto)["eventos"])
    r_arr = _cliente("Campo", id_usuario=2).post(
        f"/api/ganaderia/sanidad/jornadas/{id_j_tacto}/arrastrar",
        json={"fechaNueva": "2028-04-25", "motivo": "Diferido por exceso de lluvia en otoño"},
    )
    assert r_arr.status_code == 200, r_arr.text
    b = r_arr.json()
    assert b["idJornada"] == id_j_tacto
    assert b["ejercicioHistorico"] == 2027
    assert b["fechaAnterior"] == "2027-05-20"
    assert b["fechaNueva"] == "2028-04-25"
    assert b["tareasArrastradas"] == 1

    # Verificar que IdTarea y GanTarea.Ejercicio (2027) NO cambiaron, pero FechaProgramada sí pasó a 2028-04-25
    t_desp = agenda.tarea(id_tacto)
    assert t_desp["idTarea"] == id_tacto
    assert t_desp["ejercicio"] == 2027  # significado histórico de GanTarea.Ejercicio preservado
    assert t_desp["fechaProgramada"] == "2028-04-25"
    assert t_desp["estado"] == "reprogramada"
    assert len(t_desp["eventos"]) == eventos_antes + 1

    ult_ev = t_desp["eventos"][-1]
    assert ult_ev["tipo"] == "reprograma"
    assert ult_ev["fechaAnterior"] == "2027-05-20"
    assert ult_ev["fechaNueva"] == "2028-04-25"
    assert "Arrastre 2027→2028" in ult_ev["motivo"]
    assert ult_ev["usuario"] == "sierra"
    assert ult_ev["fechaAlta"] is not None

    # En el tablero 2028 aparece la jornada arrastrada sin duplicar la tarea
    tab_2028 = tablero.tablero(2028, "calendario", hoy=date(2028, 4, 1))
    burbs_2028 = [x for f in tab_2028["banda"] for m in f["meses"] for x in m["jornadas"]]
    assert any(x["idJornada"] == id_j_tacto and x["fechaProgramada"] == "2028-04-25" for x in burbs_2028)
