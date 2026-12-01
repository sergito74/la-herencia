-- Esquema mínimo para compilar la vista completa con datos sintéticos.
CREATE TABLE dbo.Contactos (IdContacto int, [Razon Social] nvarchar(50));
CREATE TABLE dbo.Compras (IdDeuda int, IdContacto int, Fecha date, [Tipo documento] varchar(50), [Nro Documento] varchar(50), [Ajusta Tipo Cambio] bit);
CREATE TABLE dbo.vw_Cns_Total_Compra (IdDeuda int, GranTotal money);
CREATE TABLE dbo.Alquileres (IdAlquiler int, Fecha date, IdContacto int, [Importe total del contrato] money, [Retencion Ganancias] money);
CREATE TABLE dbo.Impuestos (IdImpuesto int, IdOrganismo int, IdTipoImpuesto int, Fecha date, [Numero de documento] varchar(50), Importe money);
CREATE TABLE dbo.[Tipo Impuesto] (IdTipoImpuesto int, [Nombre Impuesto] varchar(50));
CREATE TABLE dbo.Remuneraciones (
    IdSalario int, IdContacto int, [Fecha de pago] date, [Periodo liquidado] varchar(50),
    [Sueldo basico] money, Antiguedad money, [Adic futuros aumentos] money,
    [Dia Gremio] money, Aguinaldo money, Vacaciones money, Ajuste money,
    [Ajuste No Remunerativo] money, Redondeo money, [Bonificacion adicional] money,
    Jubilacion money, [Ley 19032] money, [Obra Social] money, [Obra Social Acuerdos] money,
    [Servicio de Sepelio] money, [Aporte Sindical] money
);
CREATE TABLE dbo.[Movimientos Galicia] (IdMovimiento int, Fecha date, IdContacto int, [Número de Comprobante] decimal(38,0), [Créditos] money, [Débitos] money);
CREATE TABLE dbo.[Movimientos BNA] (IdMovimientoBNA int, [Fecha / Hora Mov#] date, IdContacto int, [Nro# Comprobante] decimal(38,0), Importe money);
CREATE TABLE dbo.[Pagos efectivo] (IdPagoEfectivo int, Fecha date, IdContacto int, Caja varchar(50), Cuenta varchar(50), [Numero documento] decimal(38,0), [Importe imputado] money);
CREATE TABLE dbo.[Valores Recibidos] (IdValor int, [Numero Valor] varchar(50), [Fecha Endoso] date, [Fecha Emision] date, IdReceptor int, IdEmisor int, Destino varchar(50));
CREATE TABLE dbo.[Valores propios] (IdValor int, [Fecha emision] date);
CREATE TABLE dbo.vw_CnsPagosValoresRecibidos (Fecha date, IdContacto int, [Razon Social] nvarchar(50), Documento varchar(50), [Nro Documento] varchar(50), Deuda money, Credito money);
CREATE TABLE dbo.vw_CnsCobrosValoresRecibidos (Fecha date, IdContacto int, [Razon Social] nvarchar(50), Documento varchar(50), [Nro Documento] varchar(50), Deuda money, Credito money);
CREATE TABLE dbo.vw_CnsRetencionesIVAGranos (Fecha date, IdContacto int, [Razon Social] nvarchar(50), Documento varchar(50), [Nro Documento] varchar(50), Deuda money, Credito money, IdOrigen bigint);
CREATE TABLE dbo.Retenciones (IdRetencionSQL int, Fecha date, IdContacto int, [Numero Certificado] varchar(50), Importe money);
CREATE TABLE dbo.[Retenciones Ventas Hacienda] (Id int, Fecha date, IdContacto int, Documento varchar(50), [Nro Documento] varchar(50), Importe money);
CREATE TABLE dbo.ConciliacionesTesoreria (IdConciliacion int, Medio varchar(20), IdMovimiento int, IdContacto int, Importe money);
CREATE TABLE dbo.[Movimientos Mercado Libre] (IdMovimiento int, IdContacto int, Fecha date, Importe money, IdOperacion bigint, Descripcion nvarchar(100), Saldo money);
CREATE TABLE dbo.[Venta Granos] (
    IdVenta int, Fecha date, IdConsignatario int, [Nro Documento] varchar(50),
    [Cantidad vendida] decimal(18,4), [Precio unitario] money, Factor decimal(18,4),
    Flete money, AlicuotaIVA decimal(18,4), [Ret IG] money, [Retencion IVA] money,
    Percepciones money, [Otra Retenciones] money
);
CREATE TABLE dbo.[Venta Granos_Ajustes] (IdVenta int, Importe money, AlicuotaIVA decimal(18,4));
CREATE TABLE dbo.[Venta Granos_Deducciones] (IdVenta int, [Base Calculo] money, Porc decimal(18,4), Alicuota decimal(18,4));
CREATE TABLE dbo.[Venta Hacienda] (
    IdVenta int, Fecha date, IdConsignatario int, [Nro documento] varchar(50), [Vis Municipal] money,
    Balanza money, Complemento money, [Porc Comision] decimal(18,4), [Gs Vs No Gravados] money,
    AlicuotaIVA decimal(18,4), [Ley de Sellos] money, Flete money, [Gastos Varios] money,
    [Retencion Ganancias] money, [Retencion IVA] money, [Ingresos Brutos] money
);
CREATE TABLE dbo.[Det_Ventas Hacienda] (IdVenta int, Cantidad decimal(18,4), [Precio unitario (A)] money, [Precio unitario (B)] money);
CREATE TABLE dbo.Cultivos_Seguros_Cobros (IdSeguroCobro int, IdDeuda int, FechaCobro date, NroSiniestro varchar(50), ImportePesos money);
CREATE TABLE dbo.AjustesCuentaCorriente (IdAjuste int, IdContacto int, Fecha date, Lado varchar(10), Importe money);
CREATE TABLE dbo.PagosSocioProveedor (IdMovimientoSocio int, IdContacto int);
CREATE TABLE dbo.MovimientosCuentaSocio (IdMovimiento int, IdSocio int, Fecha date, Importe money, Anulada bit);
CREATE TABLE dbo.Socios (IdSocio int, Nombre varchar(50));
CREATE TABLE dbo.ReasignacionesContacto (IdReasignacion int, Origen varchar(50), IdOrigen bigint, IdContactoNuevo int);

CREATE TABLE dbo.TarjetasContacto (IdTarjeta int, IdContacto int, IdContactoAnterior int);
CREATE TABLE dbo.Tarjetas_Resumenes_Lineas (IdLineaConsumo int, IdResumen int, IdContacto int, FechaCompra date, Importe money);
CREATE TABLE dbo.Tarjetas_Resumenes_Lineas_Compras (IdVinculo int, IdLineaConsumo int, IdCompra int, IdImpuesto int, ImporteImputado money);
CREATE TABLE dbo.Tarjetas_Resumenes (
    IdResumen int, IdTarjeta int, ResumenCodigo varchar(10), FechaCierre date, EstadoResumen varchar(20),
    ImpuestoSellos money, GastosAdmin money, MantCuenta money, RenovAnual money, PromocionBNA money,
    CreditoContingente money, IntFinanc money, IntCompens money, IVA105 money, PercepIVA105 money,
    IVA21 money, PercepIVA21 money, PercepIIBB money, AjusteResAnterior money
);
CREATE TABLE dbo.TarjetasCruces (IdCruce int, IdTarjeta int, Importe money, MedioOrigen varchar(15), IdMovimientoOrigen int, Tipo varchar(24), Deshecho bit);
CREATE TABLE dbo.Tarjetas_Resumenes_Pagos (IdPago int, IdResumen int, Fecha date, Importe money, Origen varchar(12), IdMovimientoOrigen int);

INSERT dbo.Contactos VALUES (315, 'Sindicato'), (373, 'Tarjeta A'), (503, 'Tarjeta B'), (700, 'Proveedor');
INSERT dbo.TarjetasContacto VALUES (1, 373, NULL), (2, 503, NULL);
INSERT dbo.Compras VALUES (100, 700, '20240101', 'Factura', '001', 0),
                          (101, 701, '20240102', 'Factura', '002', 0);
INSERT dbo.Contactos VALUES (701, 'Proveedor sintético'), (702, 'Organismo sintético');
INSERT dbo.Impuestos VALUES
    (10, 702, NULL, '20240102', 'T-1', 500),
    (11, NULL, NULL, '20240102', 'T-2', 600);
CREATE TABLE dbo.vw_Compras_ImporteDocumento (
    IdDeuda int, IdContacto int, Fecha date, [Tipo documento] varchar(50), [Nro Documento] varchar(50),
    Moneda varchar(10), [Tipo de Cambio] float, ImporteDocumento money
);
INSERT dbo.vw_Compras_ImporteDocumento
VALUES (101, 701, '20240102', 'Factura', '002', 'Pesos', 1, 100);
CREATE TABLE dbo.Det_Compras (
    IdDetalleCompra int, IdCompra int, Cantidad decimal(18,4), [Precio Unitario] money,
    IVA decimal(8,4), [Producto/Servicio] varchar(50)
);
INSERT dbo.Det_Compras (IdDetalleCompra, IdCompra) VALUES (1, 100), (2, 101), (3, 100);
CREATE TABLE dbo.ImputacionConfig (Id int, IdDeudaCorte int);
CREATE TABLE dbo.ImputacionAlcance (IdDetalleCompra int);
INSERT dbo.ImputacionConfig VALUES (1, 100);

INSERT dbo.vw_Cns_Total_Compra VALUES (100, 60);
INSERT dbo.Tarjetas_Resumenes (IdResumen, IdTarjeta, ResumenCodigo, FechaCierre, EstadoResumen, ImpuestoSellos)
VALUES (1, 1, 'A1', '20240131', 'Abierto', 5), (2, 2, 'B1', '20240131', 'Abierto', 5),
       (3, 2, 'B0', '20231231', 'Cerrado', 1);
INSERT dbo.Tarjetas_Resumenes_Lineas VALUES
    (11, 1, 700, '20240101', 100), (12, 1, NULL, '20240102', -10),
    (21, 2, NULL, '20240101', 90), (31, 3, NULL, '20231201', 999);
INSERT dbo.Tarjetas_Resumenes_Lineas_Compras VALUES (1, 11, 100, NULL, 60);
INSERT dbo.TarjetasCruces VALUES
    (1, 1, 10, 'bna', 1, 'devolucion-debito', 0),
    (2, 1, 999, 'bna', 1, 'devolucion-debito', 1);
INSERT dbo.[Movimientos BNA] VALUES (1, '20240104', 373, 1, 10), (2, '20240201', 503, 2, -10);
INSERT dbo.Tarjetas_Resumenes_Pagos VALUES
    (1, 1, '20240201', 40, NULL, NULL), (2, 2, '20240201', 40, NULL, NULL),
    (3, 2, '20240201', 10, 'BNA', 2);
INSERT dbo.[Movimientos Mercado Libre] VALUES
    (1, 315, '20240101', -20, 1, 'Pago', 0), (2, 315, '20240102', 300, 2, 'Pago', 300),
    (3, NULL, '20240103', 50, 3, 'Ingreso de dinero', 350),
    (4, 315, '20240103', -50, 3, 'Pago', 300);
INSERT dbo.ConciliacionesTesoreria VALUES (1, 'mercado-libre', 2, 315, 300);
