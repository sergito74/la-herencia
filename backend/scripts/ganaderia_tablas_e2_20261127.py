"""052 Módulo Ganadero, etapa 2 (T045): tablas de valuación al cierre, sanidad e importaciones, más el mapeo inicial
de categorías a fuentes de precio. Idempotente. Simula por defecto (no ejecuta DDL: el DDL se confirma aunque haya
rollback); con --aplicar hace BACKUP DATABASE verificado y aplica en una transacción.
Uso (desde backend/): python -m scripts.ganaderia_tablas_e2_20261127 [--aplicar]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.ganaderia_tablas_20261125 import _backup  # noqa: E402
from src.db.connection import fetch_all, get_connection  # noqa: E402

_AUD = """Usuario nvarchar(60) NULL,
        FechaAlta datetime2 NOT NULL CONSTRAINT DF_{t}_Alta DEFAULT SYSDATETIME()"""
_ANULA = """Anulado bit NOT NULL CONSTRAINT DF_{t}_Anulado DEFAULT 0,
        MotivoAnulacion nvarchar(300) NULL,
        FechaAnulacion datetime2 NULL"""


def _aud(t: str) -> str:
    return _AUD.format(t=t)


def _anula(t: str) -> str:
    return _ANULA.format(t=t)


TABLAS = {
    # R10/R11: dónde se lee el precio de cada categoría (configurable).
    "GanPrecioFuenteMapa": f"""CREATE TABLE dbo.GanPrecioFuenteMapa (
        IdCategoria int NOT NULL CONSTRAINT PK_GanPrecioFuenteMapa PRIMARY KEY
            CONSTRAINT FK_GanPFM_Cat REFERENCES dbo.GanCategoria(IdCategoria),
        Fuente nvarchar(20) NOT NULL CONSTRAINT CK_GanPFM_Fuente CHECK (Fuente IN ('Cañuelas','ESyC','ESyC-Toros','Manual')),
        Subcategoria nvarchar(80) NULL,
        Medida nvarchar(20) NOT NULL CONSTRAINT CK_GanPFM_Medida CHECK (Medida IN ('MedianaKg','PromedioBulto','PromedioCabeza')),
        KgFijo decimal(7,1) NULL,
        FuenteAlternativa nvarchar(20) NULL CONSTRAINT CK_GanPFM_FuenteAlt CHECK (FuenteAlternativa IN ('Cañuelas','ESyC')),
        SubcategoriaAlternativa nvarchar(80) NULL,
        Nota nvarchar(200) NULL,
        {_aud('GanPFM')})""",
    "GanPrecioCierreFuente": f"""CREATE TABLE dbo.GanPrecioCierreFuente (
        IdFuente int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanPrecioCierreFuente PRIMARY KEY,
        Fuente nvarchar(20) NOT NULL CONSTRAINT CK_GanPCF_Fuente CHECK (Fuente IN ('Cañuelas','ESyC','ESyC-Toros','Manual')),
        Url nvarchar(400) NULL,
        FechaDesde date NOT NULL,
        FechaHasta date NOT NULL,
        FechaLectura datetime2 NOT NULL,
        Huella char(64) NOT NULL,
        Contenido varbinary(max) NOT NULL,
        Nota nvarchar(300) NULL,
        {_aud('GanPCF')},
        CONSTRAINT UQ_GanPCF_Huella UNIQUE (Fuente, Huella))""",
    "GanPrecioCierre": f"""CREATE TABLE dbo.GanPrecioCierre (
        IdPrecio int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanPrecioCierre PRIMARY KEY,
        Ejercicio int NOT NULL,
        IdCategoria int NOT NULL CONSTRAINT FK_GanPC_Cat REFERENCES dbo.GanCategoria(IdCategoria),
        RangoPeso nvarchar(40) NULL,
        PrecioKg decimal(14,4) NOT NULL,
        PrecioCabeza decimal(14,2) NULL,
        FechaDato date NOT NULL,
        IdFuente int NULL CONSTRAINT FK_GanPC_Fuente REFERENCES dbo.GanPrecioCierreFuente(IdFuente),
        CorregidoAMano bit NOT NULL CONSTRAINT DF_GanPC_Corr DEFAULT 0,
        MotivoCorreccion nvarchar(300) NULL,
        Vigente bit NOT NULL CONSTRAINT DF_GanPC_Vig DEFAULT 1,
        {_aud('GanPC')})""",
    "GanValuacionCierre": f"""CREATE TABLE dbo.GanValuacionCierre (
        IdValuacion int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanValuacionCierre PRIMARY KEY,
        Ejercicio int NOT NULL,
        FechaCierre date NOT NULL,
        Estado nvarchar(20) NOT NULL CONSTRAINT CK_GanVC_Estado CHECK (Estado IN ('Borrador','Confirmada','AReconfirmar')),
        Origen nvarchar(20) NOT NULL CONSTRAINT CK_GanVC_Origen CHECK (Origen IN ('Calculada','InformadoEstudio')),
        TcBna decimal(14,4) NULL,
        PctGastosVenta decimal(9,6) NULL,
        HuellaStock char(64) NULL,
        Respaldo nvarchar(400) NULL,
        ConfirmadoPor nvarchar(60) NULL,
        FechaConfirmacion datetime2 NULL,
        Vigente bit NOT NULL CONSTRAINT DF_GanVC_Vig DEFAULT 1,
        {_aud('GanVC')})""",
    "GanValuacionCierreDetalle": """CREATE TABLE dbo.GanValuacionCierreDetalle (
        IdDetalle int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanValuacionCierreDetalle PRIMARY KEY,
        IdValuacion int NOT NULL CONSTRAINT FK_GanVCD_Val REFERENCES dbo.GanValuacionCierre(IdValuacion),
        IdCategoria int NOT NULL CONSTRAINT FK_GanVCD_Cat REFERENCES dbo.GanCategoria(IdCategoria),
        Cabezas int NOT NULL,
        KgCab decimal(7,1) NULL,
        KgEstimado bit NOT NULL CONSTRAINT DF_GanVCD_KgEst DEFAULT 0,
        IdPrecio int NULL CONSTRAINT FK_GanVCD_Precio REFERENCES dbo.GanPrecioCierre(IdPrecio),
        PrecioKg decimal(14,4) NULL,
        ValorBruto decimal(16,2) NOT NULL,
        ValorNeto decimal(16,2) NOT NULL,
        ValorUSD decimal(16,2) NULL)""",
    "GanProductoSanitario": f"""CREATE TABLE dbo.GanProductoSanitario (
        IdProducto int NOT NULL CONSTRAINT PK_GanProductoSanitario PRIMARY KEY,
        Tipo nvarchar(20) NOT NULL CONSTRAINT CK_GanPS_Tipo CHECK (Tipo IN ('vacuna','antiparasitario','antibiótico','otro')),
        DosisPorCabeza decimal(9,3) NOT NULL,
        UnidadDosis nvarchar(10) NOT NULL,
        CarenciaDias int NULL,
        FuenteCarencia nvarchar(200) NULL,
        {_aud('GanPS')})""",
    "GanFrasco": f"""CREATE TABLE dbo.GanFrasco (
        IdFrasco int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanFrasco PRIMARY KEY,
        IdProducto int NOT NULL CONSTRAINT FK_GanFrasco_Prod REFERENCES dbo.GanProductoSanitario(IdProducto),
        Serie nvarchar(40) NOT NULL,
        NroSenasa nvarchar(40) NULL,
        Vencimiento date NOT NULL,
        DosisIniciales decimal(12,3) NOT NULL,
        IdRemitoDetalle int NULL,
        {_aud('GanFrasco')},
        {_anula('GanFrasco')})""",
    "GanCampaniaOficial": """CREATE TABLE dbo.GanCampaniaOficial (
        IdCampaniaOficial int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanCampaniaOficial PRIMARY KEY,
        Ejercicio int NOT NULL,
        Periodo nvarchar(10) NOT NULL CONSTRAINT CK_GanCO_Periodo CHECK (Periodo IN ('otoño','primavera')),
        Desde date NOT NULL,
        Hasta date NOT NULL,
        CONSTRAINT UQ_GanCO UNIQUE (Ejercicio, Periodo))""",
    "GanPlanSanitario": f"""CREATE TABLE dbo.GanPlanSanitario (
        IdPlan int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanPlanSanitario PRIMARY KEY,
        Ejercicio int NOT NULL,
        IdCategoria int NOT NULL CONSTRAINT FK_GanPlan_Cat REFERENCES dbo.GanCategoria(IdCategoria),
        Mes tinyint NOT NULL CONSTRAINT CK_GanPlan_Mes CHECK (Mes BETWEEN 1 AND 12),
        IdProducto int NOT NULL CONSTRAINT FK_GanPlan_Prod REFERENCES dbo.GanProductoSanitario(IdProducto),
        DosisPorCabeza decimal(9,3) NOT NULL,
        Obligatoria bit NOT NULL CONSTRAINT DF_GanPlan_Oblig DEFAULT 0,
        {_aud('GanPlan')},
        CONSTRAINT UQ_GanPlan UNIQUE (Ejercicio, IdCategoria, Mes, IdProducto))""",
    "GanAplicacionSanitaria": f"""CREATE TABLE dbo.GanAplicacionSanitaria (
        IdAplicacion int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanAplicacionSanitaria PRIMARY KEY,
        Fecha date NOT NULL,
        IdEstablecimiento int NOT NULL,
        IdFrasco int NOT NULL CONSTRAINT FK_GanApl_Frasco REFERENCES dbo.GanFrasco(IdFrasco),
        IdBaja int NULL,
        CarenciaDias int NULL,
        FuenteCarencia nvarchar(200) NULL,
        MotivoVencido nvarchar(300) NULL,
        Nota nvarchar(300) NULL,
        {_aud('GanApl')},
        {_anula('GanApl')})""",
    "GanAplicacionDetalle": """CREATE TABLE dbo.GanAplicacionDetalle (
        IdDetalle int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanAplicacionDetalle PRIMARY KEY,
        IdAplicacion int NOT NULL CONSTRAINT FK_GanAplD_Apl REFERENCES dbo.GanAplicacionSanitaria(IdAplicacion),
        IdCategoria int NOT NULL CONSTRAINT FK_GanAplD_Cat REFERENCES dbo.GanCategoria(IdCategoria),
        Dueno nvarchar(10) NOT NULL CONSTRAINT CK_GanAplD_Dueno CHECK (Dueno IN ('propio','tercero')),
        Cabezas int NOT NULL CONSTRAINT CK_GanAplD_Cab CHECK (Cabezas > 0),
        Dosis decimal(12,3) NOT NULL,
        DosisPropia bit NOT NULL CONSTRAINT DF_GanAplD_Propia DEFAULT 1)""",
    # TEC-030 (Sergio, 30/11/2026): historial trazable de correcciones administrativas del plazo de retiro
    # de una aplicación existente (valor anterior, valor nuevo, fuente, motivo, actor y fecha).
    "GanAplicacionCarenciaHistorial": """CREATE TABLE dbo.GanAplicacionCarenciaHistorial (
        IdHistorial int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanAplicacionCarenciaHistorial PRIMARY KEY,
        IdAplicacion int NOT NULL CONSTRAINT FK_GanACH_Apl REFERENCES dbo.GanAplicacionSanitaria(IdAplicacion),
        CarenciaDiasAnterior int NULL,
        FuenteCarenciaAnterior nvarchar(200) NULL,
        CarenciaDiasNueva int NULL,
        FuenteCarenciaNueva nvarchar(200) NULL,
        Motivo nvarchar(300) NOT NULL,
        Usuario nvarchar(60) NULL,
        FechaCorreccion datetime2 NOT NULL CONSTRAINT DF_GanACH_Fecha DEFAULT SYSDATETIME())""",
    "GanTrabajoVeterinario": f"""CREATE TABLE dbo.GanTrabajoVeterinario (
        IdTrabajo int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanTrabajoVeterinario PRIMARY KEY,
        Fecha date NOT NULL,
        Tipo nvarchar(20) NOT NULL CONSTRAINT CK_GanTV_Tipo CHECK (Tipo IN ('IATF','Tacto','Ecografía','Sangrado','RevisiónToros')),
        IdCategoria int NULL CONSTRAINT FK_GanTV_Cat REFERENCES dbo.GanCategoria(IdCategoria),
        Cabezas int NOT NULL,
        ResultadoPositivo int NULL,
        ResultadoNegativo int NULL,
        Detalle nvarchar(500) NULL,
        IdCompra int NULL,
        {_aud('GanTV')},
        {_anula('GanTV')})""",
    "GanObservado": f"""CREATE TABLE dbo.GanObservado (
        IdObservado int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanObservado PRIMARY KEY,
        Caravana nvarchar(30) NOT NULL,
        Cuig nvarchar(30) NULL,
        Motivo nvarchar(40) NOT NULL,
        Fecha date NOT NULL,
        Resultado nvarchar(200) NULL,
        Destino nvarchar(200) NULL,
        IdTrabajo int NULL CONSTRAINT FK_GanObs_Trab REFERENCES dbo.GanTrabajoVeterinario(IdTrabajo),
        {_aud('GanObs')},
        {_anula('GanObs')})""",
    "GanImportacion": f"""CREATE TABLE dbo.GanImportacion (
        IdImportacion int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanImportacion PRIMARY KEY,
        Tipo nvarchar(20) NOT NULL CONSTRAINT CK_GanImp_Tipo CHECK (Tipo IN ('Precios','Acta','Sangrado','Tacto','Plan')),
        Huella char(64) NOT NULL,
        NombreArchivo nvarchar(260) NULL,
        Nuevos int NOT NULL,
        Existentes int NOT NULL,
        Incompletos int NOT NULL,
        Fundamentos nvarchar(max) NOT NULL,
        Respuesta nvarchar(max) NOT NULL,
        {_aud('GanImp')},
        CONSTRAINT UQ_GanImp UNIQUE (Tipo, Huella))""",
    # TEC-024: el acta real suele ser un PDF/JPEG escaneado sin texto extraíble; se conserva el archivo original
    # (Contenido) con su tipo (TipoArchivo: xlsx/pdf/jpeg) y las cabezas se cargan a mano desde renglones verificados.
    "GanActaVacunacion": f"""CREATE TABLE dbo.GanActaVacunacion (
        IdActa int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanActaVacunacion PRIMARY KEY,
        Fecha date NOT NULL,
        IdEstablecimiento int NOT NULL,
        IdImportacion int NULL CONSTRAINT FK_GanActa_Imp REFERENCES dbo.GanImportacion(IdImportacion),
        Respaldo nvarchar(400) NULL,
        TipoArchivo nvarchar(10) NULL,
        Contenido varbinary(max) NULL,
        {_aud('GanActa')},
        {_anula('GanActa')})""",
    "GanActaDetalle": """CREATE TABLE dbo.GanActaDetalle (
        IdDetalle int IDENTITY(1,1) NOT NULL CONSTRAINT PK_GanActaDetalle PRIMARY KEY,
        IdActa int NOT NULL CONSTRAINT FK_GanActaD_Acta REFERENCES dbo.GanActaVacunacion(IdActa),
        IdCategoria int NOT NULL CONSTRAINT FK_GanActaD_Cat REFERENCES dbo.GanCategoria(IdCategoria),
        Cabezas int NOT NULL)""",
    # T070 (FR-024): motivo con el que se autorizó vender una categoría todavía en carencia (período de retiro).
    # Una fila por venta de hacienda (la edición reemplaza líneas; el motivo se reescribe con la venta). No se
    # pone FK a [Venta Hacienda] porque el borrado de una venta ya limpia sus dependencias en `delete_venta`.
    "GanVentaCarenciaMotivo": f"""CREATE TABLE dbo.GanVentaCarenciaMotivo (
        IdVenta int NOT NULL CONSTRAINT PK_GanVentaCarenciaMotivo PRIMARY KEY,
        Motivo nvarchar(500) NOT NULL,
        {_aud('GanVCM')})""",
}

# Únicos "vigentes" con índice filtrado (una fila vigente por clave; las reemplazadas quedan como historia).
INDICES = [
    "CREATE UNIQUE INDEX UX_GanPC_Vigente ON dbo.GanPrecioCierre (Ejercicio, IdCategoria, RangoPeso) WHERE Vigente = 1",
    "CREATE UNIQUE INDEX UX_GanVC_Vigente ON dbo.GanValuacionCierre (Ejercicio) WHERE Vigente = 1",
    "CREATE INDEX IX_GanApl_Fecha ON dbo.GanAplicacionSanitaria (Fecha)",
    "CREATE INDEX IX_GanACH_Apl ON dbo.GanAplicacionCarenciaHistorial (IdAplicacion)",
]

# Mapeo inicial (research R10/R11): reproduce el método del mail al Estudio del 10/08/2023. Editable en Configuración.
MAPA = [
    ("Vacas", "Cañuelas", "VACAS Buenas", "MedianaKg", None, "Mail 10/08/2023: vacas a la mediana de VACAS Buenas"),
    ("Vacas 2° servicio", "Cañuelas", "VACAS Buenas", "MedianaKg", None, "Como vacas"),
    ("Vacas preñadas", "Cañuelas", "VACAS Buenas", "MedianaKg", None, "Como vacas"),
    ("Vacas conserva", "Cañuelas", "VACAS Conserva Buena", "MedianaKg", None, None),
    ("Vaquillonas 1-2", "Cañuelas", "VAQUILLONAS EyB M.270/390", "MedianaKg", None, "Mail 10/08/2023"),
    ("Vaquillonas 2 dientes", "Cañuelas", "VAQUILLONAS EyB M.270/390", "MedianaKg", None, "Como vaquillonas 1-2"),
    ("Vaquillonas preñadas", "Cañuelas", "VAQUILLONAS EyB M.270/390", "MedianaKg", None, "Como vaquillonas 1-2"),
    ("Terneras 15 meses", "Cañuelas", "VAQUILLONAS EyB M.270/390", "MedianaKg", None, "Como vaquillonas 1-2"),
    ("Novillitos", "Cañuelas", "NOVILLITOS EyB M. 300/390", "MedianaKg", None, None),
    ("Novillos", "Cañuelas", "NOVILLOS Mest.EyB 431/460", "MedianaKg", None, None),
    # Sergio 27/11/2026: toritos reproductores a su precio (ESyC, por raza, ventana del ejercicio); si no hay,
    # por peso de la categoría con el $/kg de MEJ EyB de Cañuelas. Raza: Aberdeen Angus general, negro o colorado
    # (Sergio 27/11/2026: el campo solo cría Aberdeen Angus); "*" toma todas las filas "A.ANGUS GRAL.".
    ("Toritos", "ESyC-Toros", "A.ANGUS GRAL.*", "PromedioCabeza", None,
     "Toritos reproductores; si no hay precio, por peso con MEJ EyB", "Cañuelas", "MEJ EyB"),
    ("Toros", "Cañuelas", "NOVILLOS Mest.EyB 491/520", "MedianaKg", 500, "Toro usado = 500 kg de novillo (mail 10/08/2023)"),
    ("Terneras", "ESyC", "Terneras", "PromedioBulto", None, "ESyC: rango de peso que contiene el kg/cab"),
    ("Terneros", "ESyC", "Terneros", "PromedioBulto", None, "ESyC: rango de peso que contiene el kg/cab"),
]


def _existe(cur, tabla: str) -> bool:
    return cur.execute("SELECT OBJECT_ID(?)", (f"dbo.{tabla}",)).fetchone()[0] is not None


def _mapa_completo():
    for fila in MAPA:
        yield (*fila, None, None) if len(fila) == 6 else fila


# Columnas agregadas después de la primera creación de una tabla (idempotente: solo si falta la columna).
COLUMNAS = [
    ("GanActaVacunacion", "TipoArchivo", "nvarchar(10) NULL"),
    ("GanActaVacunacion", "Contenido", "varbinary(max) NULL"),
    # TEC-030: plazo de retiro y fuente registrados con cada aplicación (NULL en históricos sin evidencia).
    ("GanAplicacionSanitaria", "CarenciaDias", "int NULL"),
    ("GanAplicacionSanitaria", "FuenteCarencia", "nvarchar(200) NULL"),
]


def _existe_columna(cur, tabla: str, columna: str) -> bool:
    return cur.execute("SELECT COL_LENGTH(?, ?)", (f"dbo.{tabla}", columna)).fetchone()[0] is not None


def aplicar(cur) -> None:
    for nombre, ddl in TABLAS.items():
        if not _existe(cur, nombre):
            cur.execute(ddl)
    for tabla, columna, tipo in COLUMNAS:
        if _existe(cur, tabla) and not _existe_columna(cur, tabla, columna):
            cur.execute(f"ALTER TABLE dbo.{tabla} ADD {columna} {tipo}")
    for ix in INDICES:
        nombre = ix.split(" INDEX ")[1].split(" ON ")[0]
        if not cur.execute("SELECT 1 FROM sys.indexes WHERE name = ?", (nombre,)).fetchone():
            cur.execute(ix)
    for cat, fuente, sub, medida, kg, nota, f_alt, s_alt in _mapa_completo():
        cur.execute("IF NOT EXISTS (SELECT 1 FROM dbo.GanPrecioFuenteMapa m JOIN dbo.GanCategoria c ON c.IdCategoria = "
                    "m.IdCategoria WHERE c.Nombre = ?) INSERT INTO dbo.GanPrecioFuenteMapa (IdCategoria, Fuente, "
                    "Subcategoria, Medida, KgFijo, FuenteAlternativa, SubcategoriaAlternativa, Nota, Usuario) "
                    "SELECT IdCategoria, ?, ?, ?, ?, ?, ?, ?, 'script 052 E2' FROM dbo.GanCategoria WHERE Nombre = ?",
                    (cat, fuente, sub, medida, kg, f_alt, s_alt, nota, cat))


def main():
    existentes = [t for t in TABLAS if fetch_all("SELECT OBJECT_ID(?) i", (f"dbo.{t}",))[0]["i"]]
    print(f"Tablas a crear: {len(TABLAS) - len(existentes)} (ya existen: {existentes or 'ninguna'})")
    print(f"Mapeo de precios inicial: {len(MAPA)} categorías")
    if "--aplicar" not in sys.argv:
        print("Simulación (usar --aplicar)")
        return
    ruta = _backup()
    print(f"BACKUP_VERIFICADO={ruta}")
    with get_connection(readonly=False) as cn:
        cn.autocommit = False
        cur = cn.cursor()
        try:
            aplicar(cur)
            cn.commit()
        except Exception:
            cn.rollback()
            raise
    print("GanPrecioFuenteMapa", fetch_all("SELECT COUNT(*) n FROM dbo.GanPrecioFuenteMapa")[0]["n"])


if __name__ == "__main__":
    main()
