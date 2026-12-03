"""053 Tablero de Sanidad · TB09: tablas aditivas de consentimiento verificable,
cola idempotente de avisos al celular y bitácora de intentos/confirmaciones.

100 % aditivo: no altera tablas del 052, 053, TB05, TB06 ni TB07 (tampoco depende de TB07).
Reutiliza `GanTarea` (053) y `GanJornada` (TB05) como referencias opcionales.
Garantiza:
- Consentimiento verificable único por `(DestinatarioClave, Canal)` (`UX_GanNotifCons_DestCanal`).
- Deduplicación física de envíos por `ClaveDeduplicacion` (`UX_GanNotifEnv_Dedup`).
- Deduplicación física de intentos y confirmaciones repetidas por `ClaveEvento` (`UX_GanNotifInt_ClaveEvento`).

Simula por defecto (sin `--aplicar` ni `--revertir`, no ejecuta DDL). Con `--aplicar`
toma un `BACKUP DATABASE` verificado antes de crear las tablas en una transacción única.
Con `--revertir` revierte en orden inverso de FKs solo si no hay datos cargados.

Prerequisitos: 053 (`GanTarea`) y TB05 (`GanJornada`).
Uso (desde backend/):
    python -m scripts.ganaderia_tablero_notificaciones_20261202 [--aplicar | --revertir]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ganaderia_tablas_20261125 import _backup  # noqa: E402
from scripts.ganaderia_tablas_e2_20261127 import _anula, _aud  # noqa: E402
from src.db.connection import fetch_all, get_connection  # noqa: E402

TABLAS = {
    "GanNotificacionConsentimiento": f"""CREATE TABLE dbo.GanNotificacionConsentimiento (
        IdConsentimiento int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanNotifCons PRIMARY KEY,
        DestinatarioClave nvarchar(60) NOT NULL,
        DestinatarioNombre nvarchar(80) NOT NULL,
        Canal nvarchar(20) NOT NULL
            CONSTRAINT CK_GanNotifCons_Canal CHECK (Canal IN ('pantalla','celular_simulado','whatsapp','sms','push')),
        DestinoRef nvarchar(80) NULL,
        Estado nvarchar(16) NOT NULL
            CONSTRAINT CK_GanNotifCons_Estado CHECK (Estado IN ('pendiente','otorgado','revocado')),
        FuenteVerificacion nvarchar(60) NOT NULL,
        ComprobanteHash nvarchar(64) NOT NULL,
        FechaConsentimiento datetime2 NOT NULL CONSTRAINT DF_GanNotifCons_Fec DEFAULT SYSDATETIME(),
        FechaRevocacion datetime2 NULL,
        Nota nvarchar(300) NULL,
        {_aud('GanNotifCons')},
        {_anula('GanNotifCons')})""",
    "GanNotificacionEnvio": f"""CREATE TABLE dbo.GanNotificacionEnvio (
        IdNotificacion int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanNotifEnv PRIMARY KEY,
        ClaveDeduplicacion nvarchar(120) NOT NULL,
        TipoAviso nvarchar(40) NOT NULL,
        IdEstablecimiento int NULL,
        IdJornada int NULL CONSTRAINT FK_GanNotifEnv_Jornada REFERENCES dbo.GanJornada(IdJornada),
        IdTarea int NULL CONSTRAINT FK_GanNotifEnv_Tarea REFERENCES dbo.GanTarea(IdTarea),
        DestinatarioClave nvarchar(60) NOT NULL,
        DestinatarioNombre nvarchar(80) NOT NULL,
        Canal nvarchar(20) NOT NULL
            CONSTRAINT CK_GanNotifEnv_Canal CHECK (Canal IN ('pantalla','celular_simulado','whatsapp','sms','push')),
        IdConsentimiento int NULL
            CONSTRAINT FK_GanNotifEnv_Cons REFERENCES dbo.GanNotificacionConsentimiento(IdConsentimiento),
        MensajeResumen nvarchar(300) NOT NULL,
        EstadoEntrega nvarchar(24) NOT NULL
            CONSTRAINT CK_GanNotifEnv_Estado CHECK (EstadoEntrega IN (
                'pendiente_envio','sin_consentimiento','canal_indisponible',
                'reintento_pendiente','enviado','entregado','fallido'
            )),
        Intentos int NOT NULL CONSTRAINT DF_GanNotifEnv_Int DEFAULT 0
            CONSTRAINT CK_GanNotifEnv_Int CHECK (Intentos >= 0),
        MaxIntentos int NOT NULL CONSTRAINT DF_GanNotifEnv_MaxInt DEFAULT 3
            CONSTRAINT CK_GanNotifEnv_MaxInt CHECK (MaxIntentos >= 1),
        UltimoResultado nvarchar(160) NULL,
        ReferenciaProveedor nvarchar(80) NULL,
        FechaProximoReintento datetime2 NULL,
        FechaUltimoIntento datetime2 NULL,
        FechaEntrega datetime2 NULL,
        {_aud('GanNotifEnv')},
        {_anula('GanNotifEnv')})""",
    "GanNotificacionIntento": """CREATE TABLE dbo.GanNotificacionIntento (
        IdIntento int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanNotifInt PRIMARY KEY,
        IdNotificacion int NOT NULL
            CONSTRAINT FK_GanNotifInt_Env REFERENCES dbo.GanNotificacionEnvio(IdNotificacion),
        NumeroIntento int NOT NULL CONSTRAINT CK_GanNotifInt_Num CHECK (NumeroIntento >= 0),
        TipoEvento nvarchar(20) NOT NULL
            CONSTRAINT CK_GanNotifInt_Tipo CHECK (TipoEvento IN ('envio','confirmacion','bloqueo')),
        ClaveEvento nvarchar(120) NOT NULL,
        Resultado nvarchar(24) NOT NULL
            CONSTRAINT CK_GanNotifInt_Res CHECK (Resultado IN (
                'aceptado','entregado','falla_transitoria','falla_permanente',
                'canal_indisponible','sin_consentimiento'
            )),
        ReferenciaProveedor nvarchar(80) NULL,
        Detalle nvarchar(200) NULL,
        FechaEvento datetime2 NOT NULL CONSTRAINT DF_GanNotifInt_Fec DEFAULT SYSDATETIME(),
        Usuario nvarchar(60) NULL)""",
    "GanNotificacionSuscripcionPush": f"""CREATE TABLE dbo.GanNotificacionSuscripcionPush (
        IdSuscripcion int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanNotifPush PRIMARY KEY,
        DestinatarioClave nvarchar(60) NOT NULL,
        EndpointHash nvarchar(64) NOT NULL,
        Endpoint nvarchar(1000) NOT NULL,
        P256dh nvarchar(200) NOT NULL,
        AuthSecret nvarchar(100) NOT NULL,
        DispositivoLabel nvarchar(80) NULL,
        Activa bit NOT NULL CONSTRAINT DF_GanNotifPush_Act DEFAULT 1,
        UltimoError nvarchar(160) NULL,
        FechaUltimoEnvio datetime2 NULL,
        {_aud('GanNotifPush')},
        {_anula('GanNotifPush')})""",
}

ORDEN_REVERSION = (
    "GanNotificacionSuscripcionPush",
    "GanNotificacionIntento",
    "GanNotificacionEnvio",
    "GanNotificacionConsentimiento",
)

INDICES = [
    "CREATE UNIQUE INDEX UX_GanNotifCons_DestCanal ON dbo.GanNotificacionConsentimiento (DestinatarioClave, Canal) WHERE Anulado = 0",
    "CREATE UNIQUE INDEX UX_GanNotifEnv_Dedup ON dbo.GanNotificacionEnvio (ClaveDeduplicacion) WHERE Anulado = 0",
    "CREATE INDEX IX_GanNotifEnv_RefProv ON dbo.GanNotificacionEnvio (ReferenciaProveedor) WHERE ReferenciaProveedor IS NOT NULL AND Anulado = 0",
    "CREATE INDEX IX_GanNotifEnv_TipoEstado ON dbo.GanNotificacionEnvio (TipoAviso, EstadoEntrega) WHERE Anulado = 0",
    "CREATE UNIQUE INDEX UX_GanNotifInt_ClaveEvento ON dbo.GanNotificacionIntento (ClaveEvento)",
    "CREATE INDEX IX_GanNotifInt_Notif ON dbo.GanNotificacionIntento (IdNotificacion, FechaEvento)",
    "CREATE UNIQUE INDEX UX_GanNotifPush_EndpointHash ON dbo.GanNotificacionSuscripcionPush (EndpointHash) WHERE Anulado = 0",
    "CREATE INDEX IX_GanNotifPush_DestActiva ON dbo.GanNotificacionSuscripcionPush (DestinatarioClave, Activa) WHERE Anulado = 0",
]


def _existe(cur, tabla: str) -> bool:
    return cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is not None


def aplicar(cur) -> None:
    if not _existe(cur, "GanTarea") or not _existe(cur, "GanJornada"):
        raise RuntimeError("Faltan tablas prerequisito (dbo.GanTarea del 053 y dbo.GanJornada de TB05).")
    for nombre, ddl in TABLAS.items():
        if not _existe(cur, nombre):
            cur.execute(ddl)
    for ix in INDICES:
        nombre = ix.split(" INDEX ")[1].split(" ON ")[0]
        if not cur.execute("SELECT 1 FROM sys.indexes WHERE name = ?", (nombre,)).fetchone():
            cur.execute(ix)


def revertir(cur, *, permitir_con_datos: bool = False) -> None:
    if not permitir_con_datos:
        con_datos = []
        for tabla in ORDEN_REVERSION:
            if _existe(cur, tabla):
                n = cur.execute(f"SELECT COUNT(*) FROM dbo.{tabla}").fetchone()[0]
                if n > 0:
                    con_datos.append(f"{tabla}={n}")
        if con_datos:
            raise RuntimeError(
                f"No se revierte con datos operativos cargados ({', '.join(con_datos)}). "
                "Congelá la escritura o restaurá respaldo verificado."
            )
    for tabla in ORDEN_REVERSION:
        cur.execute(f"DROP TABLE IF EXISTS dbo.{tabla}")


def main() -> None:
    existentes = [t for t in TABLAS if fetch_all("SELECT OBJECT_ID(?) i", (f"dbo.{t}",))[0]["i"]]
    print(f"Tablas TB09 existentes: {existentes or 'ninguna'} (total previstas: {len(TABLAS)})")
    aplicar_flag = "--aplicar" in sys.argv
    revertir_flag = "--revertir" in sys.argv
    if aplicar_flag and revertir_flag:
        raise SystemExit("Usá solo uno: --aplicar o --revertir.")
    if not aplicar_flag and not revertir_flag:
        print("Simulación (usar --aplicar o --revertir)")
        return
    ruta = _backup()
    print(f"BACKUP_VERIFICADO={ruta}")
    with get_connection(readonly=False) as cn:
        cn.autocommit = False
        cur = cn.cursor()
        try:
            if aplicar_flag:
                aplicar(cur)
            else:
                revertir(cur)
            cn.commit()
        except Exception:
            cn.rollback()
            raise
    for t in TABLAS:
        existe = fetch_all("SELECT OBJECT_ID(?) i", (f"dbo.{t}",))[0]["i"] is not None
        print(f"{t}: {'OK' if existe else 'ELIMINADA'}")


if __name__ == "__main__":
    main()
