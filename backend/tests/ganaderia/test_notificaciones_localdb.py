"""053 Tablero de Sanidad · TB09: verificación real en LocalDB privada desechable (sin envíos reales).

Crea una instancia privada desechable (`LaHerencia053TB09Dec02`), aplica 052 + 053 + TB05 + TB06 + TB09
(sin aplicar el DDL pendiente de TB07), y verifica con datos sintéticos y `AdaptadorCelularSimulado`:
1. Aplicación idempotente y reversión limpia del DDL TB09 (más bloqueo de reversión con datos cargados).
2. Recorrido completo sobre faltante de insumos a 10 días (destinatario previsto: Sergio):
   - Sin consentimiento → `sin_consentimiento`, 0 envíos, aviso sigue visible en el tablero.
   - Canal por defecto (`AdaptadorSoloPantalla`) → `canal_indisponible`, 0 envíos reales, aviso visible (PA-09).
   - Consentimiento verificable otorgado (SHA-256) + fallas transitorias → reintentos acotados con backoff → `enviado`.
   - Deduplicación ante reintento posterior → `duplicado=True`, no reenvía.
   - Confirmación de entrega + confirmaciones repetidas → `entregado`, `confirmacionDuplicada=True` sin duplicar bitácora.
   - Falla permanente → `fallido`, aviso sigue visible en el tablero.
   - Revocación de consentimiento → bloquea envíos posteriores y conserva aviso en el tablero.
   - Permisos 053 y pedido manual de Sergio intactos (cero escrituras en `Compras`).
3. Concurrencia multihilo real:
   - 4 hilos simultáneos despachando el mismo aviso de faltante a 10 días → exactamente 1 envío y 1 fila.
   - 4 hilos simultáneos enviando la misma confirmación de entrega → exactamente 1 fila de confirmación.

NO conecta a `WC` productivo ni a `LaHerencia`, no toca Access y no realiza envíos reales.
Ejecutar con: `RUN_LOCALDB_TB09=1 pytest tests/ganaderia/test_notificaciones_localdb.py -v`
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

import pyodbc
import pytest
from fastapi.testclient import TestClient

from scripts import (
    ganaderia_agenda_20261201 as ddl_053,
    ganaderia_tablas_20261125 as ddl_052_e1,
    ganaderia_tablas_e2_20261127 as ddl_052_e2,
    ganaderia_tablero_jornadas_20261202 as ddl_tb05,
    ganaderia_tablero_notificaciones_20261202 as ddl_tb09,
    ganaderia_tablero_plantilla_20261202 as ddl_tb06,
)
from src.auth.tokens import crear_token
from src.db import connection
from src.features.ganaderia import agenda, jornadas, notificaciones, tablero
from src.main import app

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LOCALDB_TB09") != "1",
    reason="Prueba de integración LocalDB desechable TB09 (ejecutar con RUN_LOCALDB_TB09=1).",
)

INSTANCE = "LaHerencia053TB09Dec02"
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
    ):
        cur.execute(ddl)

    cur.execute("INSERT INTO dbo.Establecimientos (Id, Establecimiento) VALUES (1, N'La Herencia')")
    cur.execute("INSERT INTO dbo.Contactos (IdContacto, [Razon Social]) VALUES (300, N'Veterinaria Proveedor')")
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
    cur.execute(
        "INSERT INTO dbo.vw_ProductosBase (IdProducto, Producto, TipoProducto) VALUES "
        "(101, N'Vacuna Aftosa', N'Sanidad')"
    )


@pytest.fixture(scope="module")
def localdb_tb09():
    subprocess.run(["sqllocaldb", "stop", INSTANCE, "-k"], capture_output=True)
    subprocess.run(["sqllocaldb", "delete", INSTANCE], capture_output=True)
    r = subprocess.run(["sqllocaldb", "create", INSTANCE, "-s"], capture_output=True)
    assert r.returncode == 0, f"No se pudo crear LocalDB: {r.stderr}"

    tmpdir = tempfile.mkdtemp(prefix="lh_tb09_")
    old_cs = connection.CONNECTION_STRING
    old_db = connection.DATABASE
    try:
        mdf = str(Path(tmpdir) / "WC_tb09.mdf")
        ldf = str(Path(tmpdir) / "WC_tb09_log.ldf")
        with pyodbc.connect(_conn_str("master"), autocommit=True) as cn_m:
            cn_m.cursor().execute(
                f"CREATE DATABASE [WC] ON (NAME = N'WC_tb09', FILENAME = N'{mdf}') "
                f"LOG ON (NAME = N'WC_tb09_log', FILENAME = N'{ldf}')"
            )

        with pyodbc.connect(_conn_str("WC"), autocommit=False) as cn:
            cur = cn.cursor()
            _crear_base_minima(cur)
            ddl_052_e1.aplicar(cur)
            ddl_052_e2.aplicar(cur)
            ddl_053.aplicar(cur)
            ddl_tb05.aplicar(cur)
            ddl_tb06.aplicar(cur)
            # TB07 NO se aplica deliberadamente: TB09 no debe depender de TB07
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


def test_ddl_tb09_idempotencia_y_reversion(localdb_tb09):
    with pyodbc.connect(localdb_tb09, autocommit=False) as cn:
        cur = cn.cursor()
        # Aplicación idempotente (dos veces seguidas)
        ddl_tb09.aplicar(cur)
        ddl_tb09.aplicar(cur)
        for tabla in ddl_tb09.TABLAS:
            assert cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is not None
        # Confirmar que TB07 sigue sin aplicarse
        assert cur.execute("SELECT OBJECT_ID('dbo.GanMuestraDiagnostica')").fetchone()[0] is None
        cn.commit()

        # Reversión limpia sin datos
        ddl_tb09.revertir(cur)
        for tabla in ddl_tb09.TABLAS:
            assert cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is None
        cn.commit()

        # Reaplicar y probar bloqueo de reversión cuando hay datos cargados
        ddl_tb09.aplicar(cur)
        cn.commit()

    notificaciones.registrar_consentimiento(
        {
            "destinatarioClave": "sierra",
            "destinatarioNombre": "Antonio Marcelo Sierra",
            "canal": "celular_simulado",
            "estado": "pendiente",
            "fuenteVerificacion": "prueba_ddl",
        },
        "sierra",
    )
    with pyodbc.connect(localdb_tb09, autocommit=False) as cn:
        cur = cn.cursor()
        with pytest.raises(RuntimeError, match="No se revierte con datos operativos cargados"):
            ddl_tb09.revertir(cur)
        # Limpiar la fila de prueba para dejar base limpia a los siguientes tests
        cur.execute("DELETE FROM dbo.GanNotificacionConsentimiento")
        cn.commit()


def test_recorrido_tb09_faltante_10_dias_consentimiento_reintentos_y_deduplicacion(localdb_tb09):
    # 1. Cargar stock insuficiente para Aftosa (300 dosis) + jornada propia a 10 días (necesita 520 → faltan 220)
    with pyodbc.connect(localdb_tb09, autocommit=False) as cn:
        cur = cn.cursor()
        cur.execute(
            "INSERT INTO dbo.GanProductoSanitario (IdProducto, Tipo, DosisPorCabeza, UnidadDosis, Usuario) "
            "VALUES (101, N'vacuna', 2.0, N'dosis', N'sergio')"
        )
        cur.execute(
            "INSERT INTO dbo.GanFrasco (IdProducto, Serie, Vencimiento, DosisIniciales, Usuario) "
            "VALUES (101, N'AFT-SIM-01', '2027-12-31', 300.0, N'sierra')"
        )
        cn.commit()

    hoy = date(2027, 6, 1)
    t1 = agenda.crear_tarea(
        {
            "tipoRecorrido": "campania",
            "titulo": "Aftosa 1ª",
            "alcance": "propia",
            "establecimiento": 1,
            "cabezas": 260,
            "ejercicio": 2027,
            "fechaProgramada": "2027-06-11",  # exactamente a 10 días
            "responsable": "Sierra",
        },
        "sierra",
    )
    agenda.agregar_necesidad(t1, {"concepto": "Vacuna Aftosa", "unidad": "dosis"}, "sierra")
    j1 = jornadas.crear_jornada(
        {
            "actividad": "Aftosa 1ª",
            "titulo": "Aftosa 1ª · Jornada 1",
            "alcance": "propia",
            "idEstablecimiento": 1,
            "ejercicio": 2027,
            "fechaTentativa": "2027-06-11",
            "certeza": "oficial",
            "responsable": "Sierra",
            "cabezasPrevistas": 260,
            "idTareas": [t1],
        },
        "sierra",
    )

    # También una campaña con ventana oficial abierta sin fecha (aviso ventana-sin-fecha → Sergio)
    agenda.crear_tarea(
        {
            "tipoRecorrido": "campania",
            "titulo": "Aftosa 2ª sin fecha",
            "alcance": "propia",
            "establecimiento": 1,
            "cabezas": 260,
            "ejercicio": 2027,
            "fechaProgramada": None,
            "ventanaOficialDesde": "2027-06-01",
            "ventanaOficialHasta": "2027-06-30",
            "responsable": "Sierra",
        },
        "sierra",
    )

    # 2. Verificar que el aviso de faltante a 10 días aparece en el tablero dirigido a Sergio (PA-09)
    tab0 = tablero.tablero(2027, "calendario", hoy=hoy, id_establecimiento=1)
    avisos_falt = [a for a in tab0["avisos"] if a["tipo"] == "faltante-insumo"]
    assert len(avisos_falt) == 1
    aviso_faltante = avisos_falt[0]
    assert aviso_faltante["destinatario"] == "Sergio"
    assert aviso_faltante["destinatarioClave"] == "sergio"
    assert aviso_faltante["faltante"] == 220.0
    assert aviso_faltante["visibleEnTablero"] is True
    assert aviso_faltante["estadoCelular"] == "canal_indisponible"

    # 3. Sin consentimiento de Sergio → retenido (`sin_consentimiento`), 0 envíos, aviso sigue visible en tablero
    t0 = datetime(2027, 6, 1, 9, 0, 0)
    adp_sin_cons = notificaciones.AdaptadorCelularSimulado("aceptado")
    r_sin_cons = notificaciones.despachar_aviso(
        aviso_faltante,
        canal="celular_simulado",
        adaptador=adp_sin_cons,
        fecha_ref=hoy,
        id_establecimiento=1,
        usuario="sergio",
        ahora=t0,
    )
    assert r_sin_cons["estadoEntrega"] == "sin_consentimiento"
    assert r_sin_cons["envioRealizado"] is False
    assert r_sin_cons["visibleEnTablero"] is True
    assert adp_sin_cons.llamadas == []

    tab_sin_cons = tablero.tablero(2027, "calendario", hoy=hoy, id_establecimiento=1)
    av_sc = next(a for a in tab_sin_cons["avisos"] if a["tipo"] == "faltante-insumo")
    assert av_sc["estadoCelular"] == "sin_consentimiento"
    assert av_sc["visibleEnTablero"] is True

    # 4. Registrar consentimiento verificable para Sergio en `celular_simulado`
    cons = notificaciones.registrar_consentimiento(
        {
            "destinatarioClave": "sergio",
            "destinatarioNombre": "Sergio",
            "canal": "celular_simulado",
            "destinoRef": "cel-sim-sergio-***4321",
            "estado": "otorgado",
            "fuenteVerificacion": "confirmacion_usuario",
        },
        "sergio",
        ahora=t0 + timedelta(minutes=1),
    )
    assert cons["verificado"] is True
    assert len(cons["comprobanteHash"]) == 64

    # 5. Canal indisponible (simulado) conserva aviso visible sin agotar reintentos
    adp_indisp = notificaciones.AdaptadorCelularSimulado("canal_indisponible")
    r_indisp = notificaciones.reintentar_notificacion(
        r_sin_cons["idNotificacion"],
        adaptador=adp_indisp,
        usuario="sergio",
        ahora=t0 + timedelta(minutes=2),
    )
    assert r_indisp["estadoEntrega"] == "canal_indisponible"
    assert r_indisp["intentos"] == 0
    assert r_indisp["visibleEnTablero"] is True

    # 6. Fallas transitorias + backoff + reintento exitoso en el 3er intento
    adp_reintentos = notificaciones.AdaptadorCelularSimulado(
        ["falla_transitoria", "falla_transitoria", "aceptado"],
        prefijo_ref="SIMAFT",
    )
    r_i1 = notificaciones.reintentar_notificacion(
        r_sin_cons["idNotificacion"],
        adaptador=adp_reintentos,
        usuario="sergio",
        ahora=t0 + timedelta(minutes=3),
    )
    assert r_i1["estadoEntrega"] == "reintento_pendiente"
    assert r_i1["intentos"] == 1
    assert r_i1["envioRealizado"] is False
    assert len(adp_reintentos.llamadas) == 1

    # Reintento prematuro (antes de vencer backoff de 5 min) no invoca al adaptador
    r_prem = notificaciones.reintentar_notificacion(
        r_sin_cons["idNotificacion"],
        adaptador=adp_reintentos,
        usuario="sergio",
        ahora=t0 + timedelta(minutes=5),
    )
    assert r_prem["pendienteBackoff"] is True
    assert len(adp_reintentos.llamadas) == 1

    # Intento 2 tras backoff (+6 min) → segunda falla transitoria
    r_i2 = notificaciones.reintentar_notificacion(
        r_sin_cons["idNotificacion"],
        adaptador=adp_reintentos,
        usuario="sergio",
        ahora=t0 + timedelta(minutes=10),
    )
    assert r_i2["estadoEntrega"] == "reintento_pendiente"
    assert r_i2["intentos"] == 2
    assert len(adp_reintentos.llamadas) == 2

    # Intento 3 tras backoff (+15 min) → aceptado (`enviado`)
    r_i3 = notificaciones.reintentar_notificacion(
        r_sin_cons["idNotificacion"],
        adaptador=adp_reintentos,
        usuario="sergio",
        ahora=t0 + timedelta(minutes=25),
    )
    assert r_i3["estadoEntrega"] == "enviado"
    assert r_i3["intentos"] == 3
    assert r_i3["envioRealizado"] is True
    assert r_i3["referenciaProveedor"] == "SIMAFT-0003"
    assert len(adp_reintentos.llamadas) == 3

    # 7. Deduplicación ante reintento / nuevo despacho del mismo aviso ya enviado
    r_dup1 = notificaciones.despachar_aviso(
        aviso_faltante,
        canal="celular_simulado",
        adaptador=adp_reintentos,
        fecha_ref=hoy,
        id_establecimiento=1,
        usuario="sergio",
        ahora=t0 + timedelta(minutes=26),
    )
    r_dup2 = notificaciones.reintentar_notificacion(
        r_sin_cons["idNotificacion"],
        adaptador=adp_reintentos,
        usuario="sergio",
        ahora=t0 + timedelta(minutes=27),
        forzar=True,
    )
    assert r_dup1["duplicado"] is True and r_dup1["envioRealizado"] is False
    assert r_dup2["duplicado"] is True and r_dup2["envioRealizado"] is False
    assert len(adp_reintentos.llamadas) == 3  # cero envíos duplicados

    # 8. Confirmación de entrega + deduplicación de confirmaciones repetidas
    c1 = notificaciones.confirmar_entrega(
        "SIMAFT-0003", "ack-001", estado_final="entregado", usuario="sergio", ahora=t0 + timedelta(minutes=30)
    )
    c2 = notificaciones.confirmar_entrega(
        "SIMAFT-0003", "ack-001", estado_final="entregado", usuario="sergio", ahora=t0 + timedelta(minutes=31)
    )
    c3 = notificaciones.confirmar_entrega(
        "SIMAFT-0003", "ack-002", estado_final="entregado", usuario="sergio", ahora=t0 + timedelta(minutes=32)
    )
    assert c1["estadoEntrega"] == "entregado" and c1["confirmacionDuplicada"] is False
    assert c2["estadoEntrega"] == "entregado" and c2["confirmacionDuplicada"] is True
    assert c3["estadoEntrega"] == "entregado" and c3["confirmacionDuplicada"] is True

    with pyodbc.connect(localdb_tb09) as cn:
        n_conf = cn.cursor().execute(
            "SELECT COUNT(*) FROM dbo.GanNotificacionIntento "
            "WHERE IdNotificacion = ? AND TipoEvento = N'confirmacion'",
            (r_sin_cons["idNotificacion"],),
        ).fetchone()[0]
        assert n_conf == 1

    # 9. Falla permanente sobre aviso ventana-sin-fecha → `fallido` pero sigue visible en el tablero
    aviso_ventana = next(a for a in tab0["avisos"] if a["tipo"] == "ventana-sin-fecha")
    assert aviso_ventana["destinatarioClave"] == "sergio"
    adp_fail = notificaciones.AdaptadorCelularSimulado("falla_permanente")
    r_fail = notificaciones.despachar_aviso(
        aviso_ventana,
        canal="celular_simulado",
        adaptador=adp_fail,
        fecha_ref=hoy,
        id_establecimiento=1,
        usuario="sergio",
        ahora=t0 + timedelta(minutes=35),
    )
    assert r_fail["estadoEntrega"] == "fallido"
    assert r_fail["visibleEnTablero"] is True
    tab_post = tablero.tablero(2027, "calendario", hoy=hoy, id_establecimiento=1)
    av_v = next(a for a in tab_post["avisos"] if a["tipo"] == "ventana-sin-fecha")
    assert av_v["estadoCelular"] == "fallido"
    assert av_v["visibleEnTablero"] is True

    # 10. Revocación de consentimiento bloquea envíos futuros
    notificaciones.registrar_consentimiento(
        {
            "destinatarioClave": "sergio",
            "destinatarioNombre": "Sergio",
            "canal": "celular_simulado",
            "estado": "revocado",
            "fuenteVerificacion": "panel_tablero",
        },
        "sergio",
        ahora=t0 + timedelta(minutes=40),
    )
    adp_rev = notificaciones.AdaptadorCelularSimulado("aceptado")
    r_rev = notificaciones.despachar_aviso(
        aviso_faltante,
        canal="celular_simulado",
        adaptador=adp_rev,
        fecha_ref=date(2027, 6, 2),  # nuevo día → nueva clave
        id_establecimiento=1,
        usuario="sergio",
        ahora=t0 + timedelta(minutes=41),
    )
    assert r_rev["estadoEntrega"] == "sin_consentimiento"
    assert adp_rev.llamadas == []

    # 11. Permisos 053 y pedido manual de Sergio siguen intactos (0 escrituras en Compras)
    with pyodbc.connect(localdb_tb09) as cn:
        compras_antes = cn.cursor().execute("SELECT COUNT(*) FROM dbo.Compras").fetchone()[0]
    assert _cliente("Campo", 2).post(
        "/api/ganaderia/sanidad/pedidos", json={"idJornada": j1["idJornada"], "ejercicio": 2027, "hoy": "2027-06-01"}
    ).status_code == 403
    r_ped = _cliente("Administrador", 1).post(
        "/api/ganaderia/sanidad/pedidos", json={"idJornada": j1["idJornada"], "ejercicio": 2027, "hoy": "2027-06-01"}
    )
    assert r_ped.status_code == 201
    assert r_ped.json()["creoCompra"] is False
    with pyodbc.connect(localdb_tb09) as cn:
        assert cn.cursor().execute("SELECT COUNT(*) FROM dbo.Compras").fetchone()[0] == compras_antes


def test_concurrencia_multihilo_deduplicacion_envio_y_confirmacion(localdb_tb09):
    """4 hilos simultáneos despachando el mismo aviso y 4 hilos confirmando la misma entrega."""
    ts = datetime(2027, 6, 3, 10, 0, 0)
    notificaciones.registrar_consentimiento(
        {
            "destinatarioClave": "sergio",
            "destinatarioNombre": "Sergio",
            "canal": "celular_simulado",
            "destinoRef": "cel-sim-sergio-***4321",
            "estado": "otorgado",
            "fuenteVerificacion": "confirmacion_usuario",
        },
        "sergio",
        ahora=ts,
    )

    adp = notificaciones.AdaptadorCelularSimulado("aceptado", prefijo_ref="SIMCONC")
    aviso = {
        "tipo": "faltante-insumo",
        "texto": "Faltan 220 dosis de Vacuna Aftosa para «Aftosa 1ª · Jornada 1» (en 8 días).",
        "destinatario": "Sergio",
        "idProducto": 101,
        "claveDeduplicacion": "faltante-insumo:est1:conc-test:2027-06-03:sergio",
    }

    def _despachar(_i: int) -> dict:
        return notificaciones.despachar_aviso(
            aviso,
            canal="celular_simulado",
            adaptador=adp,
            fecha_ref=date(2027, 6, 3),
            id_establecimiento=1,
            usuario="sergio",
            ahora=ts + timedelta(seconds=1),
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        resultados = list(pool.map(_despachar, range(4)))

    # Exactamente 1 envío real al adaptador y 3 deduplicados
    assert len(adp.llamadas) == 1
    assert sum(1 for r in resultados if r["envioRealizado"]) == 1
    assert sum(1 for r in resultados if r["duplicado"]) == 3
    ids = {r["idNotificacion"] for r in resultados}
    assert len(ids) == 1
    ref_prov = resultados[0]["referenciaProveedor"]
    assert ref_prov is not None

    # 4 hilos concurrentes confirmando exactamente la misma entrega
    def _confirmar(_i: int) -> dict:
        return notificaciones.confirmar_entrega(
            ref_prov,
            "ack-conc-001",
            estado_final="entregado",
            usuario="sergio",
            ahora=ts + timedelta(seconds=5),
        )

    with ThreadPoolExecutor(max_workers=4) as pool:
        confs = list(pool.map(_confirmar, range(4)))

    assert sum(1 for c in confs if not c["confirmacionDuplicada"]) == 1
    assert sum(1 for c in confs if c["confirmacionDuplicada"]) == 3
    assert all(c["estadoEntrega"] == "entregado" for c in confs)

    with pyodbc.connect(localdb_tb09) as cn:
        cur = cn.cursor()
        n_env = cur.execute(
            "SELECT COUNT(*) FROM dbo.GanNotificacionEnvio WHERE ClaveDeduplicacion = ?",
            (aviso["claveDeduplicacion"],),
        ).fetchone()[0]
        n_conf = cur.execute(
            "SELECT COUNT(*) FROM dbo.GanNotificacionIntento WHERE ClaveEvento = ?",
            (f"conf:{ref_prov}:ack-conc-001",),
        ).fetchone()[0]
        assert n_env == 1
        assert n_conf == 1


def test_webpush_suscripcion_envio_reintento_y_expiracion_localdb(localdb_tb09):
    """Verifica AdaptadorWebPush de punta a punta en LocalDB (con transporte HTTP inyectado, sin red)."""
    import os
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from src.features.ganaderia import webpush

    pub_v, priv_v = webpush.generar_claves_vapid()
    vapid_cfg = {"publicKey": pub_v, "privateKey": priv_v, "subject": "mailto:admin@laherencia.local"}

    # Claves sintéticas del navegador del celular de Sergio
    ua_priv = ec.generate_private_key(ec.SECP256R1())
    p256dh = webpush._b64u_encode(
        ua_priv.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    )
    auth = webpush._b64u_encode(os.urandom(16))
    endpoint = "https://fcm.googleapis.com/fcm/send/demo-sergio-celular"

    # 1. Suscribir celular → persiste suscripción y otorga consentimiento verificable `push`
    sub = notificaciones.registrar_suscripcion_push(
        {
            "destinatarioClave": "sergio",
            "destinatarioNombre": "Sergio",
            "endpoint": endpoint,
            "p256dh": p256dh,
            "auth": auth,
            "dispositivoLabel": "Celular Sergio",
        },
        "sergio",
    )
    assert sub["activa"] is True
    assert sub["consentimientoVerificado"] is True

    # 2. Enviar con HTTP inyectado: 1er intento 503 (transitoria) → 2do intento 201 (aceptado)
    respuestas = [
        type("Resp", (), {"status_code": 503, "headers": {}})(),
        type("Resp", (), {"status_code": 201, "headers": {"location": "push-msg-001"}})(),
        type("Resp", (), {"status_code": 410, "headers": {}})(),
    ]
    llamadas_http: list[dict] = []

    def fake_post(url, *, content, headers, timeout):
        llamadas_http.append({"url": url, "len": len(content), "headers": headers})
        return respuestas.pop(0)

    adp_push = notificaciones.AdaptadorWebPush(http_post=fake_post, vapid_cfg=vapid_cfg)
    ts = datetime(2027, 6, 4, 9, 0, 0)
    aviso1 = {
        "tipo": "faltante-insumo",
        "texto": "Faltan 220 dosis de Vacuna Aftosa para «Aftosa 1ª · Jornada 1» (en 7 días).",
        "destinatario": "Sergio",
        "claveDeduplicacion": "faltante-insumo:est1:push-test-1:2027-06-04:sergio",
    }
    r1 = notificaciones.despachar_aviso(
        aviso1, canal="push", adaptador=adp_push, fecha_ref=date(2027, 6, 4), id_establecimiento=1, usuario="sergio", ahora=ts
    )
    assert r1["estadoEntrega"] == "reintento_pendiente"
    assert r1["visibleEnTablero"] is True

    r2 = notificaciones.reintentar_notificacion(
        r1["idNotificacion"], adaptador=adp_push, usuario="sergio", ahora=ts + timedelta(minutes=10)
    )
    assert r2["estadoEntrega"] == "enviado"
    assert r2["referenciaProveedor"] == "push-msg-001"
    assert llamadas_http[1]["headers"]["Content-Encoding"] == "aes128gcm"
    assert llamadas_http[1]["headers"]["Authorization"].startswith("vapid t=")

    # 3. Suscripción expirada (HTTP 410) → desactiva suscripción, marca `fallido` y conserva aviso visible
    aviso2 = {
        "tipo": "faltante-insumo",
        "texto": "Faltan 100 dosis de Vacuna Aftosa (prueba 410).",
        "destinatario": "Sergio",
        "claveDeduplicacion": "faltante-insumo:est1:push-test-2:2027-06-05:sergio",
    }
    r3 = notificaciones.despachar_aviso(
        aviso2, canal="push", adaptador=adp_push, fecha_ref=date(2027, 6, 5), id_establecimiento=1, usuario="sergio", ahora=ts + timedelta(days=1)
    )
    assert r3["estadoEntrega"] == "fallido"
    assert r3["visibleEnTablero"] is True

    # Verificar que la suscripción quedó inactiva y el siguiente envío degrada a `canal_indisponible`
    cfg = notificaciones.config_push_para_usuario("sergio")
    assert cfg["dispositivosActivos"] == 0
    rev = notificaciones.revocar_suscripcion_push("sergio", endpoint, "sergio")
    assert rev["consentimientoRevocado"] is True


def test_piloto_completo_circuito_normal_tablero_a_navegador_localdb(localdb_tb09, tmp_path, monkeypatch):
    """Prueba de punta a punta del piloto TB09 (sin endpoint de diagnóstico, sin envíos reales):
    1. Claves VAPID cargadas desde archivo local fuera de Git (`LAHERENCIA_VAPID_FILE`).
    2. Único aviso sintético preparado con `ganaderia_piloto_webpush_tb09.preparar_aviso_piloto()`.
    3. Suscripción del celular de Sergio → consentimiento verificable automático.
    4. Circuito normal (`ciclo_despacho_push`) lee `tablero.tablero(...)` y despacha el aviso cifrado
       apuntando a `/ganaderia/sanidad/tablero`, quedando en `enviado` (NO `entregado`, porque la
       respuesta HTTP 201 del proveedor no reemplaza la confirmación real en el teléfono).
    5. Segunda corrida de `ciclo_despacho_push` no duplica el envío (exactamente 1 POST HTTP).
    6. Revocar suscripción y preparar otro día → aviso sigue visible en el tablero.
    7. Limpiar piloto deja 0 tareas sintéticas activas.
    """
    import json
    import os
    import struct
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from scripts import ganaderia_piloto_webpush_tb09 as piloto_script
    from src.features.ganaderia import webpush

    # 1. Guardar claves VAPID en archivo temporal fuera de Git y verificar carga automática
    vapid_file = tmp_path / "webpush_vapid.json"
    monkeypatch.setenv("LAHERENCIA_VAPID_FILE", str(vapid_file))
    monkeypatch.delenv("LAHERENCIA_VAPID_PUBLIC_KEY", raising=False)
    monkeypatch.delenv("LAHERENCIA_VAPID_PRIVATE_KEY", raising=False)
    webpush.guardar_claves_vapid_local(ruta=vapid_file)
    assert webpush.config_vapid() is not None

    # 2. Preparar el único aviso sintético para Sergio en una fecha limpia (2028-03-10)
    hoy_piloto = date(2028, 3, 10)
    res_prep = piloto_script.preparar_aviso_piloto(hoy=hoy_piloto, id_establecimiento=1, usuario="sergio")
    assert res_prep["creada"] is True
    # Idempotencia de preparación
    assert piloto_script.preparar_aviso_piloto(hoy=hoy_piloto, id_establecimiento=1, usuario="sergio")["creada"] is False

    # 3. Suscribir celular sintético de Sergio
    ua_priv = ec.generate_private_key(ec.SECP256R1())
    ua_pub_bytes = ua_priv.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    auth_secret = os.urandom(16)
    endpoint = "https://fcm.googleapis.com/fcm/send/piloto-telefono-sergio"
    notificaciones.registrar_suscripcion_push(
        {
            "destinatarioClave": "sergio",
            "destinatarioNombre": "Sergio",
            "endpoint": endpoint,
            "p256dh": webpush._b64u_encode(ua_pub_bytes),
            "auth": webpush._b64u_encode(auth_secret),
            "dispositivoLabel": "Celular Sergio",
        },
        "sergio",
    )

    # 4. Ejecutar circuito normal (`ciclo_despacho_push`) con transporte HTTP interceptado
    enviados_raw: list[bytes] = []

    def fake_post(url, *, content, headers, timeout):
        enviados_raw.append(content)
        return type("Resp", (), {"status_code": 201, "headers": {"location": "fcm-piloto-001"}})()

    adp = notificaciones.AdaptadorWebPush(http_post=fake_post)
    ts = datetime(2028, 3, 10, 10, 0, 0)
    c1 = notificaciones.ciclo_despacho_push(hoy=hoy_piloto, ahora=ts, id_establecimiento=1, adaptador=adp)
    assert c1["activo"] is True
    assert len(enviados_raw) == 1
    item_piloto = next(it for it in c1["items"] if it["tipoAviso"] == "ventana-sin-fecha")
    # Respuesta 201 del proveedor deja estado `enviado` (NO `entregado`: falta confirmación en el teléfono)
    assert item_piloto["estadoEntrega"] == "enviado"
    assert item_piloto["destinatarioClave"] == "sergio"

    # Descifrar lo que recibiría el Service Worker del teléfono y comprobar que abre `/ganaderia/sanidad/tablero`
    paquete = enviados_raw[0]
    salt = paquete[:16]
    _, idlen = struct.unpack("!IB", paquete[16:21])
    as_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), paquete[21 : 21 + idlen])
    shared = ua_priv.exchange(ec.ECDH(), as_pub)
    ikm = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=auth_secret,
        info=b"WebPush: info\x00" + ua_pub_bytes + paquete[21 : 21 + idlen],
    ).derive(shared)
    cek = HKDF(algorithm=hashes.SHA256(), length=16, salt=salt, info=b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(algorithm=hashes.SHA256(), length=12, salt=salt, info=b"Content-Encoding: nonce\x00").derive(ikm)
    payload_sw = json.loads(AESGCM(cek).decrypt(nonce, paquete[21 + idlen :], None)[:-1].decode("utf-8"))
    assert payload_sw["url"] == "/ganaderia/sanidad/tablero"
    assert piloto_script.TITULO_PILOTO in payload_sw["body"]

    # 5. Reintento / segunda corrida del circuito normal → NO duplica el envío
    c2 = notificaciones.ciclo_despacho_push(
        hoy=hoy_piloto, ahora=ts + timedelta(minutes=5), id_establecimiento=1, adaptador=adp
    )
    assert len(enviados_raw) == 1  # sigue en 1: cero duplicados
    assert all(it["duplicado"] for it in c2["items"] if it["idNotificacion"] == item_piloto["idNotificacion"])

    # 6. Revocar suscripción → nuevo día queda sin consentimiento, pero aviso SIGUE VISIBLE en el tablero
    notificaciones.revocar_suscripcion_push("sergio", endpoint, "sergio")
    hoy_sig = date(2028, 3, 11)
    notificaciones.ciclo_despacho_push(
        hoy=hoy_sig, ahora=ts + timedelta(days=1), id_establecimiento=1, adaptador=adp
    )
    assert len(enviados_raw) == 1  # no envió nada tras revocar
    tab_post = tablero.tablero(2028, "calendario", hoy=hoy_sig, id_establecimiento=1)
    av_piloto = next(a for a in tab_post["avisos"] if piloto_script.TITULO_PILOTO in a["texto"])
    assert av_piloto["visibleEnTablero"] is True
    assert av_piloto["estadoCelular"] == "sin_consentimiento"

    # 7. Limpiar piloto
    limp = piloto_script.limpiar_aviso_piloto(usuario="sergio")
    assert limp["anuladas"] == 1
    tab_limpio = tablero.tablero(2028, "calendario", hoy=hoy_sig, id_establecimiento=1)
    assert not any(piloto_script.TITULO_PILOTO in a["texto"] for a in tab_limpio["avisos"])
