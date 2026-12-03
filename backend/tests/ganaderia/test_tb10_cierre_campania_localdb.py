"""053 Tablero de Sanidad · TB10: piloto sintético de cierre de campaña con dos jornadas,
ejecución parcial y actas separadas en LocalDB privada desechable.

No modifica el comportamiento actual de `jornadas.py` ni aplica migraciones en producción:
documenta y verifica con evidencia reproducible:
1. Recorrido con actas separadas (`consolidarCampania=False`):
   - Campaña raíz Aftosa 1ª: 260 cabezas previstas (`GanTarea.Estado = 'aprobada'`).
   - Jornada 1: 150 previstas, 150 ejecutadas (`ejecutada`, `ActaPendiente=True`, saldo campaña = 110).
   - Jornada 2: precarga saldo 110; ejecución parcial de 60 (`ejecutada_parcial`, `ActaPendiente=True`,
     saldo J2 = 50, saldo campaña = 50).
   - Se carga **Acta 1** (148 cabezas) solo sobre Jornada 1 (`consolidarCampania=False`):
     * J1 pasa a `cerrada_con_acta` (`ActaPendiente=False`, conciliación `Acta 148 / Ejecutadas 150 / Previstas 150 · Dif. −2`).
     * J2 **permanece pendiente** (`ejecutada_parcial`, `ActaPendiente=True`, saldo J2 = 50, saldo campaña = 50).
     * `saldo_campania` informa `ejecutadas=210`, `saldo=50`, `cabezasActa=148`.
   - Reintentos sobre Acta 1:
     * Misma `claveIdempotencia` → devuelve cierre existente (`reprocesado=True`), 0 duplicados.
     * Distinta `claveIdempotencia` con el mismo `idActa` → `ConflictoJornada` (409), 0 duplicados.
   - Se ejecuta el resto de J2 (+50 cabezas → total 110 en J2, 260 en campaña, saldo = 0) y se carga
     **Acta 2** (110 cabezas) con `consolidarCampania=False`:
     * J2 pasa a `cerrada_con_acta` (`ActaPendiente=False`).
     * `saldo_campania` suma ambas actas (`cabezasActa = 258`, `diferenciaActa = -2`, `saldo = 0`).
     * Observación documentada para decisión de Sergio: `GanTarea` raíz permanece en `'aprobada'`
       (no pasa automáticamente a `'hecha'`).
2. Evidencia de la ambigüedad actual con el default `consolidarCampania=True`:
   - En una segunda campaña sintética con 2 jornadas (J1 ejecutada 150, J2 parcial 60), cargar Acta 1
     con el default `consolidarCampania=True` cierra también J2 (`cerrada_con_acta`, `ActaPendiente=False`)
     y bloquea registrar las 50 cabezas faltantes en J2.

NO conecta a `WC` productivo ni a `LaHerencia`, no toca Access y no realiza envíos reales.
Ejecutar con: `RUN_LOCALDB_TB10=1 pytest tests/ganaderia/test_tb10_cierre_campania_localdb.py -v`
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

import pyodbc
import pytest

from scripts import (
    ganaderia_agenda_20261201 as ddl_053,
    ganaderia_tablas_20261125 as ddl_052_e1,
    ganaderia_tablas_e2_20261127 as ddl_052_e2,
    ganaderia_tablero_jornadas_20261202 as ddl_tb05,
)
from src.db import connection
from src.features.ganaderia import agenda, jornadas

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LOCALDB_TB10") != "1",
    reason="Prueba de integración LocalDB desechable TB10 (ejecutar con RUN_LOCALDB_TB10=1).",
)

INSTANCE = "LaHerencia053TB10Dec02"
DRIVER = "{ODBC Driver 17 for SQL Server}"


def _conn_str(database: str = "WC") -> str:
    return f"DRIVER={DRIVER};SERVER=(localdb)\\{INSTANCE};DATABASE={database};Trusted_Connection=yes;"


def _crear_base_minima(cur) -> None:
    for ddl in (
        "CREATE TABLE dbo.Establecimientos (Id int NOT NULL PRIMARY KEY, Establecimiento nvarchar(120) NOT NULL)",
        "CREATE TABLE dbo.Contactos (IdContacto int NOT NULL PRIMARY KEY, [Razon Social] nvarchar(120) NOT NULL)",
        "CREATE TABLE dbo.Rubros (IdRubro int IDENTITY(1,1) NOT NULL PRIMARY KEY, Rubro nvarchar(120) NOT NULL)",
        "CREATE TABLE dbo.Map_CultivoResultado (Id int IDENTITY(1,1) NOT NULL PRIMARY KEY, IdCultivo int NULL, Cultivo nvarchar(60) NULL)",
        "CREATE TABLE dbo.vw_ProductosBase (IdProducto int NOT NULL PRIMARY KEY, Producto nvarchar(120) NOT NULL, TipoProducto nvarchar(40) NULL, IngredienteActivo nvarchar(120) NULL)",
    ):
        cur.execute(ddl)
    cur.execute("INSERT INTO dbo.Establecimientos (Id, Establecimiento) VALUES (1, N'La Herencia')")
    cur.execute("INSERT INTO dbo.Rubros (Rubro) VALUES (N'Sanidad animal')")


def _crear_acta(conn_str: str, numero: str, fecha: str, cabezas: int, id_cat: int) -> int:
    with pyodbc.connect(conn_str, autocommit=False) as cn:
        cur = cn.cursor()
        id_acta = int(cur.execute(
            "INSERT INTO dbo.GanActaVacunacion (Fecha, IdEstablecimiento, Usuario) "
            "OUTPUT INSERTED.IdActa VALUES (?, 1, N'sergio')",
            (fecha,),
        ).fetchone()[0])
        cur.execute(
            "INSERT INTO dbo.GanActaDetalle (IdActa, IdCategoria, Cabezas) VALUES (?, ?, ?)",
            (id_acta, id_cat, cabezas),
        )
        cn.commit()
    return id_acta


@pytest.fixture(scope="module")
def localdb_tb10():
    subprocess.run(["sqllocaldb", "stop", INSTANCE, "-k"], capture_output=True)
    subprocess.run(["sqllocaldb", "delete", INSTANCE], capture_output=True)
    r = subprocess.run(["sqllocaldb", "create", INSTANCE, "-s"], capture_output=True)
    assert r.returncode == 0, f"No se pudo crear LocalDB: {r.stderr}"

    tmpdir = tempfile.mkdtemp(prefix="lh_tb10_")
    old_cs = connection.CONNECTION_STRING
    old_db = connection.DATABASE
    try:
        mdf = str(Path(tmpdir) / "WC_tb10.mdf")
        ldf = str(Path(tmpdir) / "WC_tb10_log.ldf")
        with pyodbc.connect(_conn_str("master"), autocommit=True) as cn_m:
            cn_m.cursor().execute(
                f"CREATE DATABASE [WC] ON (NAME = N'WC_tb10', FILENAME = N'{mdf}') "
                f"LOG ON (NAME = N'WC_tb10_log', FILENAME = N'{ldf}')"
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


def test_piloto_dos_jornadas_ejecucion_parcial_y_actas_separadas(localdb_tb10):
    with pyodbc.connect(localdb_tb10) as cn:
        id_cat = int(cn.cursor().execute("SELECT TOP 1 IdCategoria FROM dbo.GanCategoria").fetchone()[0])

    # 1. Crear tarea raíz de campaña (260 cabezas), validar (Miguel) y aprobar (Sergio)
    id_camp = agenda.crear_tarea(
        {
            "tipoRecorrido": "campania",
            "titulo": "Aftosa 1ª 2027 (actas separadas)",
            "alcance": "propia",
            "establecimiento": 1,
            "cabezas": 260,
            "ejercicio": 2027,
            "fechaProgramada": "2027-04-10",
            "responsable": "Sierra",
        },
        "sierra",
    )
    agenda.cambiar_estado(id_camp, "validada", None, "miguel")
    agenda.cambiar_estado(id_camp, "aprobada", None, "sergio")

    # 2. Jornada 1: 150 previstas, se ejecutan las 150 → ejecutada, actaPendiente=True, saldo=110
    j1 = jornadas.crear_jornada(
        {
            "actividad": "Aftosa 1ª",
            "titulo": "Aftosa 1ª · Jornada 1",
            "alcance": "propia",
            "idEstablecimiento": 1,
            "idTareaCampania": id_camp,
            "ejercicio": 2027,
            "fechaTentativa": "2027-04-10",
            "certeza": "oficial",
            "responsable": "Sierra",
            "cabezasPrevistas": 150,
            "idTareas": [id_camp],
        },
        "sierra",
    )
    ej1 = jornadas.registrar_ejecucion(
        j1["idJornada"],
        {
            "idTarea": id_camp,
            "fechaEjecucion": "2027-04-10",
            "cabezasEjecutadas": 150,
            "claveIdempotencia": "tb10-j1-ej1",
        },
        "sierra",
    )
    assert ej1["estadoJornada"] == "ejecutada"
    assert ej1["actaPendiente"] is True
    assert ej1["saldoCampania"] == 110

    # 3. Jornada 2: precarga saldo 110; ejecución parcial de 60 → ejecutada_parcial, saldo J2=50, saldo campaña=50
    j2 = jornadas.crear_jornada(
        {
            "actividad": "Aftosa 1ª",
            "titulo": "Aftosa 1ª · Jornada 2",
            "alcance": "propia",
            "idEstablecimiento": 1,
            "idTareaCampania": id_camp,
            "ejercicio": 2027,
            "fechaTentativa": "2027-04-15",
            "certeza": "oficial",
            "responsable": "Sierra",
            "idTareas": [id_camp],
        },
        "sierra",
    )
    assert j2["cabezasPrevistas"] == 110
    ej2a = jornadas.registrar_ejecucion(
        j2["idJornada"],
        {
            "idTarea": id_camp,
            "fechaEjecucion": "2027-04-15",
            "cabezasEjecutadas": 60,
            "esParcial": True,
            "claveIdempotencia": "tb10-j2-ej1",
        },
        "sierra",
    )
    assert ej2a["estadoJornada"] == "ejecutada_parcial"
    assert ej2a["saldoJornada"] == 50
    assert ej2a["saldoCampania"] == 50

    # 4. Cargar Acta 1 (148 cabezas) solo para Jornada 1 (default consolidarCampania=False)
    acta1 = _crear_acta(localdb_tb10, "ACTA-TB10-001", "2027-04-10", 148, id_cat)
    c1 = jornadas.cerrar_con_acta(
        j1["idJornada"],
        {
            "idActa": acta1,
            "claveIdempotencia": "tb10-cierre-j1-a1",
        },
        "sierra",
    )
    assert c1["estadoJornada"] == "cerrada_con_acta"
    assert c1["actaPendiente"] is False
    assert c1["campaniaCerrada"] is False
    assert c1["cabezasActa"] == 148
    assert c1["diferenciaContraPrevistas"] == -2
    assert c1["diferenciaContraEjecutadas"] == -2
    assert c1["reprocesado"] is False

    # Decisión 3 (Opción 1): intentar cargar una 2ª acta distinta sobre J1 ya cerrada → 409 salvo actaComplementaria=True
    acta_extra = _crear_acta(localdb_tb10, "ACTA-TB10-EXTRA", "2027-04-11", 2, id_cat)
    with pytest.raises(jornadas.ConflictoJornada, match="acta complementaria"):
        jornadas.cerrar_con_acta(
            j1["idJornada"],
            {
                "idActa": acta_extra,
                "claveIdempotencia": "tb10-cierre-j1-extra-bloqueado",
            },
            "sierra",
        )

    # Verificar qué queda pendiente después de la 1ª acta
    det_j2 = jornadas.detalle_jornada(j2["idJornada"])
    assert det_j2["estadoJornada"] == "ejecutada_parcial"
    assert det_j2["actaPendiente"] is True
    assert det_j2["saldoJornada"] == 50

    saldo_tras_a1 = jornadas.saldo_campania(id_camp)
    assert saldo_tras_a1["previstas"] == 260
    assert saldo_tras_a1["ejecutadas"] == 210
    assert saldo_tras_a1["saldo"] == 50
    assert saldo_tras_a1["cabezasActa"] == 148
    assert len(saldo_tras_a1["actas"]) == 1

    # 5. Reintento del cierre con misma clave → reprocesado=True; con distinta clave y misma acta → 409
    c1_rep = jornadas.cerrar_con_acta(
        j1["idJornada"],
        {
            "idActa": acta1,
            "claveIdempotencia": "tb10-cierre-j1-a1",
        },
        "sierra",
    )
    assert c1_rep["reprocesado"] is True
    assert c1_rep["idJornadaActa"] == c1["idJornadaActa"]

    with pytest.raises(jornadas.ConflictoJornada):
        jornadas.cerrar_con_acta(
            j2["idJornada"],
            {
                "idActa": acta1,
                "claveIdempotencia": "tb10-cierre-otra-clave",
            },
            "sierra",
        )

    # 6. Completar las 50 cabezas restantes de J2 y cargar Acta 2 (110 cabezas)
    ej2b = jornadas.registrar_ejecucion(
        j2["idJornada"],
        {
            "idTarea": id_camp,
            "fechaEjecucion": "2027-04-16",
            "cabezasEjecutadas": 50,
            "claveIdempotencia": "tb10-j2-ej2",
        },
        "sierra",
    )
    assert ej2b["estadoJornada"] == "ejecutada"
    assert ej2b["saldoJornada"] == 0
    assert ej2b["saldoCampania"] == 0

    acta2 = _crear_acta(localdb_tb10, "ACTA-TB10-002", "2027-04-16", 110, id_cat)
    c2 = jornadas.cerrar_con_acta(
        j2["idJornada"],
        {
            "idActa": acta2,
            "claveIdempotencia": "tb10-cierre-j2-a2",
        },
        "sierra",
    )
    assert c2["estadoJornada"] == "cerrada_con_acta"
    assert c2["campaniaCerrada"] is True
    assert c2["diferenciaContraPrevistas"] == 0

    # Saldo consolidado de campaña con ambas actas separadas: 148 + 110 = 258 vs 260 previstas (Dif. -2)
    saldo_final = jornadas.saldo_campania(id_camp)
    assert saldo_final["previstas"] == 260
    assert saldo_final["ejecutadas"] == 260
    assert saldo_final["saldo"] == 0
    assert saldo_final["cabezasActa"] == 258
    assert saldo_final["diferenciaActa"] == -2
    assert saldo_final["diferenciaActaEjecutadas"] == -2
    assert len(saldo_final["actas"]) == 2
    assert all(j["estadoJornada"] == "cerrada_con_acta" and not j["actaPendiente"] for j in saldo_final["jornadas"])

    # Decisión 2 (Opción 1): la tarea raíz del 053 pasó automáticamente a 'hecha'
    t_raiz = agenda.tarea(id_camp)
    assert t_raiz["estado"] == "hecha"
    assert t_raiz["fechaEfectiva"] == "2027-04-16"


def test_regla_decision1_consolidar_bloqueado_con_parciales_y_acta_complementaria(localdb_tb10):
    """Verifica Decisión 1 (default False + bloqueo de consolidar con saldo/parciales) y Decisión 3 (complementaria)."""
    with pyodbc.connect(localdb_tb10) as cn:
        id_cat = int(cn.cursor().execute("SELECT TOP 1 IdCategoria FROM dbo.GanCategoria").fetchone()[0])

    id_camp = agenda.crear_tarea(
        {
            "tipoRecorrido": "campania",
            "titulo": "Aftosa 2ª 2027 (reglas TB10 aprobadas)",
            "alcance": "propia",
            "establecimiento": 1,
            "cabezas": 260,
            "ejercicio": 2027,
            "fechaProgramada": "2027-10-10",
            "responsable": "Sierra",
        },
        "sierra",
    )
    j1 = jornadas.crear_jornada(
        {
            "actividad": "Aftosa 2ª", "titulo": "Aftosa 2ª · J1", "alcance": "propia",
            "idEstablecimiento": 1, "idTareaCampania": id_camp, "ejercicio": 2027,
            "fechaTentativa": "2027-10-10", "certeza": "oficial", "responsable": "Sierra",
            "cabezasPrevistas": 150, "idTareas": [id_camp],
        },
        "sierra",
    )
    jornadas.registrar_ejecucion(
        j1["idJornada"],
        {"idTarea": id_camp, "fechaEjecucion": "2027-10-10", "cabezasEjecutadas": 150, "claveIdempotencia": "tb10-b-j1"},
        "sierra",
    )
    j2 = jornadas.crear_jornada(
        {
            "actividad": "Aftosa 2ª", "titulo": "Aftosa 2ª · J2", "alcance": "propia",
            "idEstablecimiento": 1, "idTareaCampania": id_camp, "ejercicio": 2027,
            "fechaTentativa": "2027-10-15", "certeza": "oficial", "responsable": "Sierra",
            "idTareas": [id_camp],
        },
        "sierra",
    )
    jornadas.registrar_ejecucion(
        j2["idJornada"],
        {
            "idTarea": id_camp, "fechaEjecucion": "2027-10-15", "cabezasEjecutadas": 60,
            "esParcial": True, "claveIdempotencia": "tb10-b-j2-p1",
        },
        "sierra",
    )

    # Decisión 1: pedir consolidarCampania=True con J2 parcial y saldo 50 → rechazado (ValueError / 422)
    acta_parcial = _crear_acta(localdb_tb10, "ACTA-TB10-B01", "2027-10-10", 148, id_cat)
    with pytest.raises(ValueError, match="mientras haya jornadas parciales o saldo pendiente"):
        jornadas.cerrar_con_acta(
            j1["idJornada"],
            {"idActa": acta_parcial, "consolidarCampania": True, "claveIdempotencia": "tb10-b-consolidar-bloqueado"},
            "sierra",
        )

    # Cerrar J1 con default (consolidarCampania=False) → J2 sigue abierta y admite las 50 cabezas restantes
    res = jornadas.cerrar_con_acta(
        j1["idJornada"],
        {"idActa": acta_parcial, "claveIdempotencia": "tb10-b-cierre-j1"},
        "sierra",
    )
    assert res["diferenciaContraPrevistas"] == -2
    assert jornadas.detalle_jornada(j2["idJornada"])["estadoJornada"] == "ejecutada_parcial"

    ej2_fin = jornadas.registrar_ejecucion(
        j2["idJornada"],
        {"idTarea": id_camp, "fechaEjecucion": "2027-10-16", "cabezasEjecutadas": 50, "claveIdempotencia": "tb10-b-j2-p2"},
        "sierra",
    )
    assert ej2_fin["estadoJornada"] == "ejecutada"

    # Decisión 3: acta complementaria explícita sobre J1 ya cerrada sí está permitida
    acta_comp = _crear_acta(localdb_tb10, "ACTA-TB10-B-COMP", "2027-10-11", 2, id_cat)
    res_comp = jornadas.cerrar_con_acta(
        j1["idJornada"],
        {
            "idActa": acta_comp,
            "actaComplementaria": True,
            "claveIdempotencia": "tb10-b-cierre-j1-comp",
        },
        "sierra",
    )
    assert res_comp["estadoJornada"] == "cerrada_con_acta"
    assert res_comp["cabezasActa"] == 2
