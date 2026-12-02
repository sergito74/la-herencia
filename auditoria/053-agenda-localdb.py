"""Control independiente de la Agenda Sanitaria en una instancia LocalDB nueva.

Ejecutar desde backend con PYTHONPATH=. y LA_HERENCIA_LOCALDB_052 apuntando
a una instancia privada, iniciada y sin bases de usuario.
"""
from contextlib import closing
from pathlib import Path
import runpy

import pyodbc
from pytest import MonkeyPatch

from scripts import ganaderia_agenda_20261201 as schema
from src.db import connection
from src.features.ganaderia import agenda


suite = runpy.run_path(str(Path("tests/localdb/test_ganaderia_e2_localdb.py")))
with closing(pyodbc.connect(suite["_cs"]("master"), autocommit=True)) as conn:
    assert tuple(conn.execute(
        "SELECT CAST(SERVERPROPERTY('IsLocalDB') AS int), "
        "(SELECT COUNT(*) FROM sys.databases WHERE database_id > 4)"
    ).fetchone()) == (1, 0)

with MonkeyPatch.context() as patch:
    suite["_aplicar"](suite["localdb"].__wrapped__(patch))
    sql = suite["_sql"]
    sql("CREATE TABLE dbo.Contactos (IdContacto int PRIMARY KEY, [Razon Social] nvarchar(100))")
    sql("CREATE TABLE dbo.Establecimientos (Id int PRIMARY KEY, Establecimiento nvarchar(100))")
    sql("INSERT dbo.Establecimientos VALUES (1, 'Establecimiento sintético')")
    with closing(pyodbc.connect(suite["_cs"]("WC"), autocommit=False)) as conn:
        schema.aplicar(conn.cursor())
        schema.aplicar(conn.cursor())
        conn.commit()

    with connection.ganaderia_transaction("agenda-cierre"):
        with closing(pyodbc.connect(suite["_cs"]("WC"), autocommit=True)) as observer:
            for resource in ("LaHerencia:ganaderia:agenda", "LaHerencia:ganaderia:sanidad"):
                assert observer.execute(
                    "SELECT APPLOCK_TEST('public', ?, 'Exclusive', 'Session')", resource
                ).fetchone()[0] == 0, resource
    tarea = agenda.crear_tarea({
        "tipoRecorrido": "trabajo", "subtipoTrabajo": "RevisiónToros",
        "titulo": "Revisación sintética", "alcance": "propia", "establecimiento": 1,
        "ejercicio": 2027, "fechaProgramada": "2027-06-10", "cabezas": 2,
        "responsable": "Veterinario de prueba",
    }, "sintetico")
    agenda.cambiar_estado(tarea, "validada", None, "sintetico")
    agenda.cambiar_estado(tarea, "aprobada", None, "sintetico")

    agenda.cerrar_trabajo(tarea, {
        "fechaEfectiva": "2027-06-10", "resultadoPositivo": 1, "resultadoNegativo": 1,
        "observados": [{"caravana": "T-053", "motivo": "Seguimiento sintético",
                       "responsable": "Veterinario de prueba", "fechaObjetivo": "2027-06-20"}],
    }, "sintetico")

    detalle = agenda.tarea(tarea)
    assert detalle["estado"] == "hecha"
    assert detalle["establecimiento"] == "Establecimiento sintético"
    assert len(detalle["seguimientos"]) == 1
    assert sql("SELECT COUNT(*) FROM dbo.GanTrabajoVeterinario")[0][0] == 1
    assert sql("SELECT COUNT(*) FROM dbo.GanObservado")[0][0] == 1
    print("Agenda 053: alta, validación, aprobación, cierre, detalle y seguimiento persistidos.")

    destete = agenda.crear_tarea({
        "tipoRecorrido": "destete", "titulo": "Destete sintético", "alcance": "propia",
        "ejercicio": 2027, "fechaProgramada": "2027-04-15", "fechaPrimerMovimiento": "2027-04-10",
        "responsable": "Encargado de prueba",
    }, "sintetico")
    assert agenda.tarea(destete)["identificarAntesDe"] == "2027-04-10"
    agenda.cambiar_estado(destete, "validada", None, "sintetico")
    agenda.cambiar_estado(destete, "aprobada", None, "sintetico")
    try:
        agenda.cerrar_trabajo(destete, {
            "fechaEfectiva": "2027-04-15", "fechaIdentificacion": "2027-04-11",
            "constanciaSigsa": "PRUEBA",
        }, "sintetico")
    except ValueError:
        pass
    else:
        raise AssertionError("Se aceptó una identificación posterior al movimiento")
    assert agenda.tarea(destete)["estado"] == "aprobada"
    agenda.cerrar_trabajo(destete, {
        "fechaEfectiva": "2027-04-15", "fechaIdentificacion": "2027-04-09",
        "constanciaSigsa": "PRUEBA",
    }, "sintetico")
    detalle = agenda.tarea(destete)
    assert detalle["fechaIdentificacion"] == "2027-04-09"
    assert detalle["identificacionAdelantada"]
    assert detalle["constanciaSigsa"] == "PRUEBA"
    assert not detalle["enlace"]
    assert sql("SELECT COUNT(*) FROM dbo.GanTrabajoVeterinario")[0][0] == 1
    tacto = agenda.crear_tarea({
        "tipoRecorrido": "trabajo", "subtipoTrabajo": "Tacto",
        "titulo": "Tacto sintético", "alcance": "propia", "ejercicio": 2027,
        "fechaProgramada": "2027-05-04", "cabezas": 8, "responsable": "Veterinario de prueba",
    }, "sintetico")
    agenda.cambiar_estado(tacto, "validada", None, "sintetico")
    agenda.cambiar_estado(tacto, "aprobada", None, "sintetico")
    agenda.cerrar_trabajo(tacto, {
        "fechaEfectiva": "2027-05-04", "resultadoPositivo": 6, "resultadoNegativo": 2,
    }, "sintetico")
    assert tuple(sql("SELECT ResultadoPositivo, ResultadoNegativo "
                     "FROM dbo.GanTrabajoVeterinario WHERE Tipo = 'Tacto'")[0]) == (6, 2)
    print("Agenda 053: destete con identificación adelanta y tacto con preñadas/vacías comprobados.")

    def preparar(tipo, **campos):
        id_tarea = agenda.crear_tarea({
            "tipoRecorrido": tipo, "titulo": tipo, "alcance": "propia", "ejercicio": 2027,
            "responsable": "Prueba", "establecimiento": 1, **campos,
        }, "sintetico")
        agenda.cambiar_estado(id_tarea, "validada", None, "sintetico")
        agenda.cambiar_estado(id_tarea, "aprobada", None, "sintetico")
        return id_tarea

    from scripts import ganaderia_tablas_e2_20261127 as esquema_e2
    with closing(suite["sanidad_stock"].__wrapped__(esquema_e2, patch)) as stock_fixture:
        sanidad = next(stock_fixture)
        frasco = suite["_producto_y_frasco"](sanidad)
        categoria = suite["_id"]("Vacas")
        id_tarea = preparar("aplicacion")
        resultado = agenda.cerrar_trabajo(id_tarea, {"aplicacion": {
            "fecha": "2027-05-01", "establecimiento": 1, "idFrasco": frasco,
            "detalle": [{"categoria": categoria, "cabezas": 2}],
        }}, "sintetico")
        assert resultado["bajaStock"] and resultado["dosis"] == 2
        assert sql("SELECT COUNT(*) FROM dbo.Stock_Bajas")[0][0] == 1
        assert agenda.tarea(id_tarea)["enlace"]["id"] == resultado["idAplicacion"]

    from scripts import ganaderia_tablas_20261125 as esquema_e1
    from src.features.ganaderia import veterinaria

    sql(esquema_e1.TABLAS['GanCategoriaAlias'])
    acta = veterinaria.importar_acta(b"acta sintetica", "2027-06-17", 1, "prueba.pdf", "sintetico",
        confirmar=True, renglones=[{"categoria": "Vacas", "cabezas": 2}], tipo_archivo="pdf")
    id_tarea = preparar("campania", fechaProgramada="2027-06-18")
    agenda.cerrar_trabajo(id_tarea, {"idActa": acta["idActa"],
        "ventanaOficialDesde": "2027-06-08", "ventanaOficialHasta": "2027-07-10"}, "sintetico")
    detalle = agenda.tarea(id_tarea)
    assert (detalle["ventanaOficialDesde"], detalle["ventanaOficialHasta"], detalle["fechaProgramada"],
            detalle["fechaEfectiva"]) == ("2027-06-08", "2027-07-10", "2027-06-18", "2027-06-17")
    assert sql("SELECT COUNT(*) FROM dbo.GanActaVacunacion")[0][0] == 1
    print("Agenda 053: aplicación con una baja y campaña con acta existente comprobadas.")
