"""Verificación aislada en LocalDB desechable · Carga reproducible del catálogo
sanitario propio y plantilla versionada 2027 (TB06).

NO conecta a `WC` productivo ni a `LaHerencia`, ni toca archivos Access.
Prueba sobre una instancia privada desechable (`LaHerencia053Carga2027`):
1. DDL aditivo (`ganaderia_catalogo_sanitario_20261203`): idempotente, sin tocar
   `GanProductoSanitario` ni `vw_ProductosBase`, reversión limpia vacío y rechazo con datos.
2. Simulación solo lectura: informa qué se crearía, reutilizaría, conflictos y pendientes.
3. Rollback atómico ante fallo a mitad de carga: cero carga parcial.
4. Carga reproducible + repetición idempotente: 0 productos/vínculos/versiones duplicados,
   separación estricta de `vw_ProductosBase` y preservación de ajustes manuales.
5. Generación de los 12 meses en LocalDB y comparación exacta contra la vista previa aprobada
   (36 borradores en v1, 0 duplicados al regenerar, 4 campañas en «Por ubicar», ambas
   opciones de vacunador, IATF de octubre configurable).

Ejecutar con:
    RUN_LOCALDB_CARGA2027=1 pytest tests/ganaderia/test_carga_plan_2027_localdb.py -v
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

from scripts import (
    ganaderia_agenda_20261201 as ddl_053,
    ganaderia_catalogo_sanitario_20261203 as ddl_cat,
    ganaderia_tablas_20261125 as ddl_052_e1,
    ganaderia_tablas_e2_20261127 as ddl_052_e2,
    ganaderia_tablero_jornadas_20261202 as ddl_tb05,
    ganaderia_tablero_plantilla_20261202 as ddl_tb06,
)
from src.db import connection
from src.features.ganaderia import agenda, carga_plan_2027, plantilla, sanidad, tablero

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LOCALDB_CARGA2027") != "1",
    reason="Prueba aislada LocalDB carga Plan 2027 (ejecutar con RUN_LOCALDB_CARGA2027=1).",
)

INSTANCE = "LaHerencia053Carga2027"
DRIVER = "{ODBC Driver 17 for SQL Server}"


def _conn_str(database: str = "WC") -> str:
    return f"DRIVER={DRIVER};SERVER=(localdb)\\{INSTANCE};DATABASE={database};Trusted_Connection=yes;"


def _crear_base_minima(cur) -> None:
    for ddl in (
        "CREATE TABLE dbo.Establecimientos (Id int NOT NULL PRIMARY KEY, Establecimiento nvarchar(120) NOT NULL)",
        "CREATE TABLE dbo.Contactos (IdContacto int NOT NULL PRIMARY KEY, [Razon Social] nvarchar(120) NOT NULL)",
        "CREATE TABLE dbo.Rubros (IdRubro int NOT NULL PRIMARY KEY, Rubro nvarchar(120) NOT NULL)",
        "CREATE TABLE dbo.Map_CultivoResultado (Id int IDENTITY(1,1) NOT NULL PRIMARY KEY, IdCultivo int NULL, Cultivo nvarchar(60) NULL)",
        "CREATE TABLE dbo.AuthRoles (IdRol int NOT NULL PRIMARY KEY, Nombre nvarchar(40) NOT NULL)",
        "CREATE TABLE dbo.AuthUsuarios (IdUsuario int NOT NULL PRIMARY KEY, NombreUsuario nvarchar(60) NOT NULL, PasswordHash nvarchar(200) NOT NULL, Nombre nvarchar(120) NOT NULL, Activo bit NOT NULL DEFAULT 1, IdRol int NOT NULL)",
        "CREATE TABLE dbo.vw_ProductosBase (IdProducto float NOT NULL, Producto nvarchar(200) NULL, TipoProducto nvarchar(80) NULL, IngredienteActivo nvarchar(200) NULL)",
    ):
        cur.execute(ddl)
    cur.execute("INSERT INTO dbo.Establecimientos (Id, Establecimiento) VALUES (1, N'La Herencia')")
    cur.execute(
        "INSERT INTO dbo.Rubros (IdRubro, Rubro) VALUES "
        "(2047893466, N'Vacunas'), "
        "(2047893453, N'Productos Veterinarios'), "
        "(639489777, N'Inseminacion')"
    )
    # Insumos agrícolas sintéticos en vw_ProductosBase para probar separación estricta
    cur.execute(
        "INSERT INTO dbo.vw_ProductosBase (IdProducto, Producto, TipoProducto, IngredienteActivo) VALUES "
        "(10004, N'GLIFOSATO 48%', N'Herbicida', N'GLIFOSATO'), "
        "(100005711, N'CACIQUE', N'Semilla', N'TOMATE'), "
        "(100011800, N'SEMENTAL', N'Semilla', N'SORGO')"
    )
    cur.execute("INSERT INTO dbo.AuthRoles (IdRol, Nombre) VALUES (1, N'Administrador'), (2, N'Campo'), (3, N'Veterinario')")
    cur.execute(
        "INSERT INTO dbo.AuthUsuarios (IdUsuario, NombreUsuario, PasswordHash, Nombre, Activo, IdRol) VALUES "
        "(1, N'sergio', N'x', N'Sergio', 1, 1), "
        "(2, N'sierra', N'x', N'Antonio Marcelo Sierra', 1, 2)"
    )


@pytest.fixture(scope="module")
def localdb_carga2027():
    subprocess.run(["sqllocaldb", "stop", INSTANCE, "-k"], capture_output=True)
    subprocess.run(["sqllocaldb", "delete", INSTANCE], capture_output=True)
    r = subprocess.run(["sqllocaldb", "create", INSTANCE, "-s"], capture_output=True)
    assert r.returncode == 0, f"No se pudo crear LocalDB: {r.stderr}"

    tmpdir = tempfile.mkdtemp(prefix="lh_carga2027_")
    old_cs = connection.CONNECTION_STRING
    old_db = connection.DATABASE
    try:
        mdf = str(Path(tmpdir) / "WC_carga2027.mdf")
        ldf = str(Path(tmpdir) / "WC_carga2027_log.ldf")
        with pyodbc.connect(_conn_str("master"), autocommit=True) as cn_m:
            cn_m.cursor().execute(
                f"CREATE DATABASE [WC] ON (NAME = N'WC_carga2027', FILENAME = N'{mdf}') "
                f"LOG ON (NAME = N'WC_carga2027_log', FILENAME = N'{ldf}')"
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


def test_ddl_catalogo_idempotente_y_reversion(localdb_carga2027):
    with pyodbc.connect(localdb_carga2027, autocommit=False) as cn:
        cur = cn.cursor()
        ddl_cat.aplicar(cur)
        ddl_cat.aplicar(cur)  # idempotente
        ddl_cat.revertir(cur)  # reversión limpia sin datos
        ddl_cat.aplicar(cur)  # reaplica para pruebas siguientes
        cn.commit()

    # Verificar que GanProductoSanitario NO fue alterada (8 columnas originales)
    cols = connection.fetch_all(
        "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = 'GanProductoSanitario'"
    )
    assert len(cols) == 8


def test_rollback_atomico_ante_fallo_sin_carga_parcial(localdb_carga2027):
    def _explotar():
        raise RuntimeError("Fallo simulado tras cargar catálogo y antes de plantilla")

    with pytest.raises(RuntimeError, match="Fallo simulado"):
        carga_plan_2027.aplicar_carga_plan_2027("sergio", hook_post_catalogo=_explotar)

    # Cero carga parcial en todas las tablas
    assert connection.fetch_one("SELECT COUNT(*) AS n FROM dbo.GanProductoSanitario")["n"] == 0
    assert connection.fetch_one("SELECT COUNT(*) AS n FROM dbo.GanProductoSanitarioCatalogo")["n"] == 0
    assert connection.fetch_one("SELECT COUNT(*) AS n FROM dbo.GanProductoSanitarioRubro")["n"] == 0
    assert connection.fetch_one("SELECT COUNT(*) AS n FROM dbo.GanPlantillaSanitaria")["n"] == 0


def test_simulacion_carga_idempotencia_ajustes_manuales_y_12_meses(localdb_carga2027):
    # 1. Simulación previa (solo lectura)
    sim1 = carga_plan_2027.simular_carga_plan_2027()
    assert sim1["resumen"] == {
        "productosACrear": 16,
        "productosAReutilizar": 0,
        "vinculosACrear": 15,
        "vinculosAReutilizar": 0,
        "plantillaACrear": 1,
        "plantillaAReutilizar": 0,
        "totalConflictos": 0,
        "totalPendientes": 8,  # 4 productos con puntos a confirmar + 4 campañas Bolívar por ubicar
    }

    # 2. Primera carga atómica (plantilla nace en borrador, NO publicada)
    res1 = carga_plan_2027.aplicar_carga_plan_2027("sergio")
    assert res1["productosCreados"] == 16
    assert res1["productosReutilizados"] == 0
    assert res1["vinculosCreados"] == 15
    assert res1["vinculosReutilizados"] == 0
    assert res1["plantillaCreada"] is True
    assert res1["versionPlantilla"] == 1
    assert res1["estadoPlantilla"] == "borrador"

    # Verificar que la reversión del DDL ahora se bloquea por tener datos cargados
    with pyodbc.connect(localdb_carga2027, autocommit=False) as cn:
        with pytest.raises(RuntimeError, match="No se revierte con datos cargados"):
            ddl_cat.revertir(cn.cursor())
        cn.rollback()

    # Verificar separación estricta con vw_ProductosBase (siguen los 3 agrícolas intactos)
    assert connection.fetch_one("SELECT COUNT(*) AS n FROM dbo.vw_ProductosBase")["n"] == 3

    # Verificar lectura integrada en sanidad.productos()
    lista_prods = sanidad.productos()
    assert len(lista_prods) == 16
    por_clave = {p["claveSanitaria"]: p for p in lista_prods}
    assert por_clave["sales_minerales_invierno"]["estadoDefinicion"] == "a_confirmar"
    assert por_clave["sales_minerales_invierno"]["sinCarencia"] is True
    assert por_clave["sales_minerales_invierno"]["rubros"] == []
    assert por_clave["kit_iatf_pack_dispocel"]["estadoDefinicion"] == "a_confirmar"
    assert por_clave["kit_iatf_pack_dispocel"]["sinCarencia"] is True
    assert por_clave["kit_iatf_pack_dispocel"]["rubros"][0]["idRubro"] == carga_plan_2027.RUBRO_INSEMINACION
    assert por_clave["aftosa_bioaftogen"]["rubros"][0]["idRubro"] == carga_plan_2027.RUBRO_VACUNAS
    assert por_clave["cobre_cobrexilin_plus"]["rubros"][0]["idRubro"] == carga_plan_2027.RUBRO_PROD_VETERINARIOS

    # 3. Aplicar ajuste manual en un producto y en un ítem de plantilla
    sanidad.guardar_producto(
        1010,  # Ivermectina 1%
        {
            "tipo": "antiparasitario",
            "dosisPorCabeza": 4.5,
            "unidadDosis": "ml",
            "carenciaDias": 35,
            "fuenteCarencia": "Ajuste manual por peso real del lote 2027",
        },
        "sergio",
    )
    connection.execute_write(
        "UPDATE dbo.GanPlantillaItem SET Nota = N'Ajuste manual preservado · Elegibilidad: vacas adultas' "
        "WHERE IdPlantilla = ? AND ClaveActividad = N'tacto_vacas'",
        (res1["idPlantilla"],),
    )

    # 4. Segunda simulación + segunda carga: 0 duplicados y ajustes manuales preservados
    sim2 = carga_plan_2027.simular_carga_plan_2027()
    assert sim2["resumen"]["productosACrear"] == 0
    assert sim2["resumen"]["productosAReutilizar"] == 16
    assert sim2["resumen"]["vinculosACrear"] == 0
    assert sim2["resumen"]["vinculosAReutilizar"] == 15
    assert sim2["resumen"]["plantillaACrear"] == 0
    assert sim2["resumen"]["plantillaAReutilizar"] == 1
    iverm_re = [x for x in sim2["reutilizar"] if x.get("idProducto") == 1010 and x["tipo"] == "producto"][0]
    assert "Ajuste manual preservado" in iverm_re["motivo"]

    res2 = carga_plan_2027.aplicar_carga_plan_2027("sergio")
    assert res2["productosCreados"] == 0
    assert res2["productosReutilizados"] == 16
    assert res2["productosPreservadosManual"] == 1
    assert res2["vinculosCreados"] == 0
    assert res2["vinculosReutilizados"] == 15
    assert res2["plantillaCreada"] is False
    assert res2["idPlantilla"] == res1["idPlantilla"]

    # Confirmar que los ajustes manuales siguen intactos
    iverm_db = connection.fetch_one("SELECT DosisPorCabeza FROM dbo.GanProductoSanitario WHERE IdProducto = 1010")
    assert float(iverm_db["DosisPorCabeza"]) == 4.5
    tacto_db = connection.fetch_one(
        "SELECT Nota FROM dbo.GanPlantillaItem WHERE IdPlantilla = ? AND ClaveActividad = N'tacto_vacas'",
        (res1["idPlantilla"],),
    )
    assert tacto_db["Nota"].startswith("Ajuste manual preservado")

    # 5. Publicar SOLO en esta LocalDB desechable, generar los 12 meses y comparar con vista previa aprobada
    plantilla.publicar_version(res1["idPlantilla"], "sergio")
    esperados_por_mes = {1: 0, 2: 0, 3: 1, 4: 8, 5: 1, 6: 8, 7: 2, 8: 3, 9: 3, 10: 1, 11: 7, 12: 2}
    creados_por_mes: dict[int, int] = {}
    for m in range(1, 13):
        gm = plantilla.generar_mes(1, 2027, m, "sergio")
        creados_por_mes[m] = len(gm["creados"])
        assert len(gm["omitidos"]) == 0
    assert creados_por_mes == esperados_por_mes
    assert sum(creados_por_mes.values()) == 36

    # Regenerar todos los 12 meses: 0 duplicados
    for m in range(1, 13):
        gm_re = plantilla.generar_mes(1, 2027, m, "sergio")
        assert len(gm_re["creados"]) == 0
        assert len(gm_re["omitidos"]) == esperados_por_mes[m]

    # Verificar campañas Bolívar «Por ubicar» y ambas opciones de vacunador en el Tablero
    tab = tablero.tablero(2027, "calendario", hoy=date(2027, 4, 1), id_establecimiento=1)
    assert len(tab["porUbicar"]) == 4

    tareas = agenda.tareas(ejercicio=2027, id_establecimiento=1)["items"]
    assert len(tareas) == 36
    campanias = [t for t in tareas if t["tipoRecorrido"] == "campania"]
    assert len(campanias) == 4
    for c in campanias:
        assert c["fechaProgramada"] is None
        assert "FUNDEBO" in c["responsable"] and "Vacunador privado acreditado" in c["responsable"]
    for t in tareas:
        assert "Elegibilidad:" in (t["nota"] or "")
        assert t["estado"] == "prevista"
