"""056 T005: tablas de la integración de pagos en `WC`.

Crea las tablas de propagación (lo que el sistema hizo solo, revisable y reversible), el vínculo N:M medio de orden de
pago ↔ renglón, y dos columnas: `OrdenesPago_Medios.NumeroValor` y
`AplicacionesPago.IdPropagacion`. Sin índice único en `AplicacionesPago` (hay imputaciones partidas legítimas:
`specs/056-integracion-pagos-conciliacion/duplicados-vigentes.md`).

Idempotente (cada sentencia con IF NOT EXISTS). Toma backup verificado antes: el DDL no se simula. Nunca corre contra
`LaHerencia`. Reversión: DROP de las 3 tablas nuevas y de las 2 columnas (están vacías hasta que la propagación escriba).
Cuentas cerradas: no hay tabla propia; se lee `dbo.RevisionFichas` (036: Estado cerrada / cerrada-con-excepcion y
Corte). `CuentasCerradas` se creó y se borró vacía el 11/12/2026 al encontrar esa fuente.
Uso (desde backend/):  .venv\\Scripts\\python.exe -m scripts.crear_tablas_integracion_pagos
"""

import pyodbc

from src.db.connection import CONNECTION_STRING, DATABASE, _assert_target_is_wc
from src.features.vinculos.backup import backup_verificado

SENTENCIAS = [
    """IF OBJECT_ID('dbo.IntegracionPropagaciones', 'U') IS NULL
CREATE TABLE dbo.IntegracionPropagaciones (
    IdPropagacion      int IDENTITY(1,1) NOT NULL CONSTRAINT PK_IntegracionPropagaciones PRIMARY KEY,
    Evento             varchar(40)   NOT NULL CONSTRAINT CK_IntProp_Evento CHECK (Evento IN (
                           'conciliar-renglon','desconciliar-renglon','pagar-resumen','emitir-orden','anular-orden',
                           'echeq-acreditado','vincular-linea-tarjeta','historico')),
    MedioOrigen        varchar(30)   NULL,
    IdMovimientoOrigen int           NULL,
    IdOrdenPago        int           NULL,
    IdResumen          int           NULL,
    IdLote             int           NULL,
    Estado             varchar(20)   NOT NULL CONSTRAINT CK_IntProp_Estado CHECK (Estado IN ('Aplicada','Revertida','Pendiente','Propuesta')),
    Motivo             nvarchar(300) NULL,
    RequiereRevision   bit           NOT NULL CONSTRAINT DF_IntProp_Revision DEFAULT 0,
    Revisado           bit           NOT NULL CONSTRAINT DF_IntProp_Revisado DEFAULT 0,
    Usuario            nvarchar(100) NULL,
    Fecha              datetime2     NOT NULL CONSTRAINT DF_IntProp_Fecha DEFAULT SYSUTCDATETIME(),
    UsuarioReversion   nvarchar(100) NULL,
    FechaReversion     datetime2     NULL
)""",
    """IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'UX_IntProp_EventoOrigenAplicada')
CREATE UNIQUE INDEX UX_IntProp_EventoOrigenAplicada ON dbo.IntegracionPropagaciones (Evento, MedioOrigen, IdMovimientoOrigen)
    WHERE Estado = 'Aplicada' AND MedioOrigen IS NOT NULL AND IdMovimientoOrigen IS NOT NULL""",
    """IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_IntProp_EstadoFecha')
CREATE INDEX IX_IntProp_EstadoFecha ON dbo.IntegracionPropagaciones (Estado, Fecha)""",
    """IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_IntProp_Orden')
CREATE INDEX IX_IntProp_Orden ON dbo.IntegracionPropagaciones (IdOrdenPago) WHERE IdOrdenPago IS NOT NULL""",
    """IF OBJECT_ID('dbo.IntegracionPropagacionesEfectos', 'U') IS NULL
CREATE TABLE dbo.IntegracionPropagacionesEfectos (
    IdEfecto      int IDENTITY(1,1) NOT NULL CONSTRAINT PK_IntegracionPropagacionesEfectos PRIMARY KEY,
    IdPropagacion int            NOT NULL CONSTRAINT FK_IntEfecto_Prop REFERENCES dbo.IntegracionPropagaciones (IdPropagacion),
    Modulo        varchar(30)    NOT NULL CONSTRAINT CK_IntEfecto_Modulo CHECK (Modulo IN ('cuenta-corriente','orden-pago','resumen-tarjeta','conciliacion')),
    Accion        varchar(20)    NOT NULL CONSTRAINT CK_IntEfecto_Accion CHECK (Accion IN ('crear','anular','reactivar','cambiar-estado')),
    Tabla         varchar(60)    NOT NULL,
    IdRegistro    int            NOT NULL,
    ValorAnterior nvarchar(max)  NULL,
    IdContacto    int            NULL,
    Importe       decimal(18,2)  NULL,
    Moneda        varchar(10)    NULL,
    TC            decimal(18,6)  NULL,
    ImportePesos  decimal(18,2)  NULL
)""",
    """IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_IntEfecto_Prop')
CREATE INDEX IX_IntEfecto_Prop ON dbo.IntegracionPropagacionesEfectos (IdPropagacion)""",
    """IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_IntEfecto_Registro')
CREATE INDEX IX_IntEfecto_Registro ON dbo.IntegracionPropagacionesEfectos (Tabla, IdRegistro)""",
    """IF OBJECT_ID('dbo.OrdenesPago_MediosMovimientos', 'U') IS NULL
CREATE TABLE dbo.OrdenesPago_MediosMovimientos (
    IdMedioMovimiento int IDENTITY(1,1) NOT NULL CONSTRAINT PK_OrdenesPago_MediosMovimientos PRIMARY KEY,
    IdMedio           int           NOT NULL CONSTRAINT FK_OPMedMov_Medio REFERENCES dbo.OrdenesPago_Medios (IdMedio),
    OrigenMovimiento  varchar(30)   NOT NULL,
    IdMovimiento      int           NOT NULL,
    Importe           decimal(18,2) NOT NULL,
    IdPropagacion     int           NULL CONSTRAINT FK_OPMedMov_Prop REFERENCES dbo.IntegracionPropagaciones (IdPropagacion)
)""",
    """IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_OPMedMov_Movimiento')
CREATE INDEX IX_OPMedMov_Movimiento ON dbo.OrdenesPago_MediosMovimientos (OrigenMovimiento, IdMovimiento)""",
    """IF COL_LENGTH('dbo.OrdenesPago_Medios', 'NumeroValor') IS NULL
ALTER TABLE dbo.OrdenesPago_Medios ADD NumeroValor varchar(30) NULL""",
    """IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name = 'IX_OPMedios_NumeroValor')
CREATE INDEX IX_OPMedios_NumeroValor ON dbo.OrdenesPago_Medios (NumeroValor) WHERE NumeroValor IS NOT NULL""",
    """IF COL_LENGTH('dbo.AplicacionesPago', 'IdPropagacion') IS NULL
ALTER TABLE dbo.AplicacionesPago ADD IdPropagacion int NULL""",
]


def main() -> None:
    _assert_target_is_wc()
    ruta = backup_verificado("antes_056_ddl")
    print(f"Backup verificado: {ruta}")
    conn = pyodbc.connect(CONNECTION_STRING, autocommit=True)
    try:
        cursor = conn.cursor()
        for sentencia in SENTENCIAS:
            cursor.execute(sentencia)
    finally:
        conn.close()
    print(f"OK: tablas de integración de pagos listas en {DATABASE}.")


if __name__ == "__main__":
    main()
