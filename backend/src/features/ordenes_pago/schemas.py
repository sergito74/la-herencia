from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Dinero = Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=2)]
Estado = Literal['Borrador', 'Emitida', 'Pagada', 'Anulada']


class Estricto(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)


class FacturaInput(Estricto):
    idCompra: int = Field(gt=0)
    importe: Dinero


class MedioInput(Estricto):
    medio: Literal['Transferencia', 'Efectivo', 'Cheque']
    cuenta: str = Field(min_length=1, max_length=150)
    importe: Dinero
    fecha: date | None = None  # vencimiento de ese medio (ej. eCheq de la cuota 2); None = la fecha de pago


class RetencionInput(Estricto):
    codRegimen: int
    concepto: str = Field(max_length=200)
    basePago: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    pagosAnteriores: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    retencionesAnteriores: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    alicuota: Decimal
    noSujeto: Decimal = Field(ge=0)
    retencion: Decimal = Field(ge=0, max_digits=18, decimal_places=2)
    simulador: str = '{}'  # al reabrir un borrador guardado no siempre viene


class OrdenInput(Estricto):
    idContacto: int = Field(gt=0)
    fecha: date
    fechaPago: date
    moneda: Literal['ARS'] = 'ARS'
    observaciones: str = Field(default='', max_length=1000)
    facturas: list[FacturaInput] = Field(min_length=1, max_length=100)
    medios: list[MedioInput] = Field(min_length=1, max_length=30)
    retenciones: list[RetencionInput] = Field(default_factory=list, max_length=10)
    version: int | None = Field(default=None, gt=0)

    @model_validator(mode='after')
    def totales(self):
        if len({f.idCompra for f in self.facturas}) != len(self.facturas):
            raise ValueError('Una factura no puede repetirse')
        retencion = sum((r.retencion for r in self.retenciones), Decimal(0))
        if sum(f.importe for f in self.facturas) - retencion != sum(m.importe for m in self.medios):
            raise ValueError('Los medios previstos deben sumar el importe de las facturas menos la retención')
        return self


class FacturaPropuestaInput(FacturaInput):
    # Pago del adelanto de una factura en cuotas: la retención no se descuenta acá sino en la cuota 2 (Sergio 12/11/2026).
    adelanto: bool = False
    # Concepto de ARCA elegido en la orden para toda la factura (16/11/2026): el del rubro no siempre alcanza
    # (p. ej. Inseminación depende del bien o servicio). None = según el rubro de cada renglón.
    codRegimen: int | None = Field(default=None, gt=0)


class PropuestaInput(Estricto):
    idContacto: int = Field(gt=0)
    fechaPago: date
    facturas: list[FacturaPropuestaInput] = Field(min_length=1, max_length=100)
    excluirOrden: int | None = Field(default=None, gt=0)


class RubroInput(Estricto):
    codRegimen: int | None = None
    estado: Literal['Borrador', 'Validado contador', 'Ratificado estudio']
    observaciones: str | None = Field(default=None, max_length=300)


class ExclusionInput(Estricto):
    idContacto: int = Field(gt=0)
    desde: date
    hasta: date
    observaciones: str | None = Field(default=None, max_length=300)


class AplicacionInput(FacturaInput):
    origenMovimiento: Literal['galicia', 'bna', 'efectivo']
    idMovimiento: int = Field(gt=0)


class VincularInput(Estricto):
    idContacto: int = Field(gt=0)
    numero: str = Field(min_length=1, max_length=50)
    fecha: date
    total: Dinero
    moneda: Literal['ARS'] = 'ARS'
    idOrdenPago: int | None = Field(default=None, gt=0)
    aplicaciones: list[AplicacionInput] = Field(default_factory=list, max_length=100)
    retencion: Decimal = Field(default=Decimal(0), ge=0, max_digits=18, decimal_places=2)
    certificadoRetencion: str | None = Field(default=None, max_length=30)
    anticipo: Decimal = Field(default=Decimal(0), ge=0, max_digits=18, decimal_places=2)

    @model_validator(mode='after')
    def totales(self):
        claves = [(a.origenMovimiento, a.idMovimiento, a.idCompra) for a in self.aplicaciones]
        if len(set(claves)) != len(claves):
            raise ValueError('No repitas el mismo pago y factura')
        if not self.aplicaciones and not self.anticipo and not self.retencion:
            raise ValueError('Indicá qué pagos y facturas respalda el recibo, la retención o el anticipo')
        if sum((a.importe for a in self.aplicaciones), Decimal(0)) + self.retencion + self.anticipo != self.total:
            raise ValueError('Pagos aplicados, retención y anticipo deben sumar el total del recibo')
        return self


class OrdenResumen(BaseModel):
    idOrdenPago: int
    idContacto: int
    proveedor: str
    fecha: date
    fechaPago: date
    importeTotal: float
    moneda: str
    estado: Estado
    observaciones: str | None
    version: int
    retencionGanancias: float = 0


class FacturaDetalle(BaseModel):
    idCompra: int
    numero: str | None
    importe: float


class MedioDetalle(BaseModel):
    medio: str
    cuenta: str
    importe: float
    fecha: date | None = None


class RetencionDetalle(BaseModel):
    codRegimen: int
    concepto: str
    basePago: float
    pagosAnteriores: float
    retencionesAnteriores: float
    alicuota: float
    noSujeto: float
    retencion: float


class Orden(OrdenResumen):
    facturas: list[FacturaDetalle]
    medios: list[MedioDetalle]
    retenciones: list[RetencionDetalle] = []
    repartoNeto: list[FacturaDetalle] = []


class ListaOrdenes(BaseModel):
    items: list[OrdenResumen]
    total: int


class CuotaCompra(BaseModel):
    numero: int
    de: int
    fecha: date
    importe: float
    saldo: float


class FacturaPendiente(BaseModel):
    idCompra: int
    numero: str | None
    fecha: date | None
    fechaVto: date | None = None
    condicion: str | None = None
    moneda: str | None = None
    tc: float | None = None
    total: float
    pagado: float
    saldo: float
    reservado: float
    disponible: float
    cuotas: list[CuotaCompra] | None = None  # compras A Plazo: cada vencimiento con su importe y saldo (12/11/2026)
    cuotaActual: int | None = None


class FacturaAPagar(FacturaPendiente):
    idContacto: int
    proveedor: str | None
    vencimiento: date | None
    diasVencida: int
    ajustado: bool
    estado: str = 'a pagar'  # 'a pagar' | 'tarjeta'
    saldoUsd: float | None = None
    origen: str = 'Compras'  # o Impuestos / Remuneraciones / Ajuste Interno
    medioHabitual: str | None = None
    suspendida: bool = False
    difCuenta: float = 0  # cuenta corriente − suma de facturas del proveedor (<0: pagos sin imputar)
    saldoCuenta: float = 0
    enCamino: float = 0
    canjeGrano: str | None = None
    contratoCanje: str | None = None
    campaniaCanje: str | None = None  # pagos hechos al proveedor que esperan el extracto del banco


class PagoEnCamino(BaseModel):
    tipo: str
    operacion: str | None = None
    cheque: str | None = None
    fecha: date | None = None
    fechaPago: date | None = None
    importe: float
    idContacto: int
    proveedor: str | None = None
    concepto: str | None = None


class Movimiento(BaseModel):
    origenMovimiento: str
    idMovimiento: int
    fecha: date | None
    importe: float
    disponible: float
