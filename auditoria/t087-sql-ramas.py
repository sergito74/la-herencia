from pathlib import Path
import pyodbc

source = Path("scripts/vista_base_anterior_usd_20261021.sql").read_text(encoding="utf-8-sig")
start = source.index("SELECT\n    l.FechaCompra AS Fecha,\n    tc.IdContacto")
end = source.index(") AS base", start)
sql = source[start:end]
fields = "ImpuestoSellos GastosAdmin MantCuenta RenovAnual PromocionBNA CreditoContingente IntFinanc IntCompens IVA105 PercepIVA105 IVA21 PercepIVA21 PercepIIBB AjusteResAnterior".split()
ddl = """
CREATE TABLE Contactos (IdContacto int, [Razon Social] nvarchar(50));
CREATE TABLE TarjetasContacto (IdTarjeta int, IdContacto int);
CREATE TABLE Tarjetas_Resumenes_Lineas (IdLineaConsumo int, IdResumen int, FechaCompra date, Importe money);
CREATE TABLE Tarjetas_Resumenes (IdResumen int, IdTarjeta int, ResumenCodigo varchar(10), FechaCierre date, EstadoResumen varchar(20), {charges});
CREATE TABLE TarjetasCruces (IdCruce int, IdTarjeta int, Importe money, MedioOrigen varchar(15), IdMovimientoOrigen int, Tipo varchar(24), Deshecho bit);
CREATE TABLE [Movimientos BNA] (IdMovimientoBNA int, [Fecha / Hora Mov#] date);
CREATE TABLE [Movimientos Galicia] (IdMovimiento int, Fecha date);
CREATE TABLE Tarjetas_Resumenes_Pagos (IdPago int, IdResumen int, Fecha date, Importe money, IdMovimientoOrigen int);
CREATE TABLE [Movimientos Mercado Libre] (IdMovimiento int, IdContacto int, Fecha date, Importe money, IdOperacion int, Descripcion nvarchar(100));
CREATE TABLE ConciliacionesTesoreria (Medio varchar(20), IdMovimiento int);
INSERT Contactos VALUES (373,'Tarjeta'),(315,'UATRE');
INSERT TarjetasContacto VALUES (1,373);
INSERT Tarjetas_Resumenes (IdResumen,IdTarjeta,ResumenCodigo,FechaCierre,EstadoResumen,ImpuestoSellos) VALUES (1,1,'S1','20240131','Abierto',5),(2,1,'S2','20240131','Cerrado',1);
INSERT Tarjetas_Resumenes_Lineas VALUES (11,1,'20240101',100),(12,1,'20240102',-10),(13,2,'20240103',999);
INSERT TarjetasCruces VALUES (1,1,10,'bna',1,'devolucion-debito',0),(2,1,999,'bna',1,'devolucion-debito',1);
INSERT [Movimientos BNA] VALUES (1,'20240104');
INSERT Tarjetas_Resumenes_Pagos VALUES (1,1,'20240201',40,NULL),(2,1,'20240201',100,1);
INSERT [Movimientos Mercado Libre] VALUES (1,315,'20240101',-20,1,'Pago'),(2,315,'20240102',300,2,'Pago');
INSERT ConciliacionesTesoreria VALUES ('mercado-libre',2);
""".format(charges=", ".join(f"{field} money" for field in fields))
with pyodbc.connect(r"Driver={ODBC Driver 17 for SQL Server};Server=(localdb)\LaHerencia052T087Vista;Database=tempdb;Trusted_Connection=Yes", autocommit=False) as conn:
    cur = conn.cursor()
    assert tuple(cur.execute("SELECT CAST(SERVERPROPERTY('IsLocalDB') AS int), DB_NAME()").fetchone()) == (1, "tempdb")
    try:
        cur.execute(ddl)
        cur.execute("CREATE VIEW dbo.vw_T087_Tarjetas AS\n" + sql)
        rows = {tuple(r) for r in cur.execute("SELECT IdContacto, Origen, IdOrigen, Deuda, Credito FROM dbo.vw_T087_Tarjetas")}
        assert rows == {
            (373, "Tarjeta consumo", 11, 100, 0), (373, "Tarjeta consumo", 12, 0, 10),
            (373, "Tarjeta cargo", 101, 5, 0), (373, "Tarjeta devolución", 1, 10, 0),
            (373, "Tarjeta pago", 1, 0, 40), (315, "Mercado Pago", 1, 0, 20),
        }, rows
        assert cur.execute("SELECT SUM(Credito-Deuda) FROM dbo.vw_T087_Tarjetas WHERE IdContacto=373").fetchval() == -65
        print("5 ramas versionadas, 6 filas exactas y saldo -65 verificados en LocalDB privada")
    finally:
        conn.rollback()

