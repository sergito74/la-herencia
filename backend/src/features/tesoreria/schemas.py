"""Pydantic contract models for the Tesoreria module (read-only).

Each medio (BNA, Galicia, efectivo, valores propios/recibidos, tarjetas)
keeps its own shape (FR-002) — no generic/unified movimiento model. Columns
of centro de costos/rubro/destino from `Movimientos Galicia` MUST NOT be
exposed here (FR-006).
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, field_validator

MEDIOS = (
    "bna",
    "galicia",
    "mercado-libre",
    "efectivo",
    "valores-propios",
    "valores-recibidos",
    "tarjetas",
)


class MediosResponse(BaseModel):
    medios: list[str]


class MovimientoBNA(BaseModel):
    idMovimientoBNA: int
    fechaHora: datetime | None = None
    concepto: str | None = None
    importe: float | None = None
    idContacto: int | None = None
    contacto: str | None = None
    idCarga: int | None = None
    fundamento: str | None = None
    numeroCuentaBancaria: str | None = None
    certezaCuenta: str | None = None
    saldo: float | None = None
    estadoConciliacion: str | None = None


class MovimientoGalicia(BaseModel):
    idMovimiento: int
    fecha: date | None = None

    @field_validator("fecha", mode="before")
    @classmethod
    def _fecha_sin_hora(cls, valor):
        """TEC-005: filas históricas guardadas con hora conservan su día (no HTTP 500)."""
        return valor.date() if isinstance(valor, datetime) else valor
    descripcion: str | None = None
    debitos: float | None = None
    creditos: float | None = None
    saldo: float | None = None
    idContacto: int | None = None
    contacto: str | None = None
    idCarga: int | None = None
    fundamento: str | None = None
    estadoConciliacion: str | None = None


class MovimientoMercadoLibre(BaseModel):
    idMovimiento: int
    fecha: date | None = None
    descripcion: str | None = None
    idOperacion: str | None = None
    importe: float | None = None
    saldo: float | None = None
    idContacto: int | None = None
    contacto: str | None = None
    estadoConciliacion: str | None = None
    # 034: la billetera solo hace de puente entre un banco propio y el pago (no es un pago propio)
    esConducto: bool = False
    idOperacionPar: str | None = None


class PagoEfectivo(BaseModel):
    idPagoEfectivo: int
    idContacto: int | None = None
    fecha: date | None = None
    cuenta: str | None = None
    caja: str | None = None
    numeroDocumento: float | None = None
    importeImputado: float | None = None
    idOperacion: int | None = None
    estadoConciliacion: str | None = None


class ValorPropio(BaseModel):
    idValor: int
    # Legacy columns: "Numero cheque" and "Cobrado" are stored as
    # float/"S"|"N" in SQL Server, not as a clean string/bool — kept as-is
    # rather than silently coerced (principle IV, explicit financial data).
    numeroCheque: float | str | None = None
    fechaEmision: date | None = None
    fechaVencimiento: date | None = None
    importe: float | None = None
    cobrado: str | None = None
    fechaCobro: date | None = None
    numeroCuenta: str | None = None
    comentarios: str | None = None
    estadoConciliacion: str | None = None


class ValorRecibido(BaseModel):
    idValor: int
    numeroValor: int | str | None = None
    banco: str | None = None
    fechaEmision: date | None = None
    fechaVencimiento: date | None = None
    fechaCobro: date | None = None
    idEmisor: int | None = None
    idReceptor: int | None = None
    importe: float | None = None
    destino: str | None = None
    estadoConciliacion: str | None = None


class LineaResumenTarjeta(BaseModel):
    idLineaConsumo: int
    idResumen: int
    fechaCompra: date | None = None
    detalle: str | None = None
    importe: float | None = None
    idContacto: int | None = None
    numeroDocumento: str | None = None


class MovimientosResponse(BaseModel):
    items: list
    page: int
    pageSize: int
    total: int


class CompraCandidata(BaseModel):
    idCompra: int
    idContacto: int | None = None
    numeroDocumento: str | None = None
    proveedor: str | None = None
    fecha: date | None = None
    importe: float | None = None


class ReferenciaOrigen(BaseModel):
    estado: str
    candidatas: list[CompraCandidata]


class MovimientoExcelBNA(BaseModel):
    fecha: date | None = None
    comprobante: str | None = None
    concepto: str | None = None
    importe: float | None = None
    saldo: float | None = None


class MovimientoExcelGalicia(BaseModel):
    fecha: date | None = None
    descripcion: str | None = None
    debitos: float | None = None
    creditos: float | None = None
    numeroComprobante: str | None = None
    leyendas: list[str | None]
    saldo: float | None = None


class ExcelValidacionResponse(BaseModel):
    medioDetectado: str | None = None
    valido: bool
    errores: list[str]
    movimientosPrevisualizados: list


class ResumenConfirmacion(BaseModel):
    nuevos: int
    omitidosDuplicado: int
    omitidosIncompletos: int
    total: int


class ExcelPrevisualizacionConfirmacionResponse(BaseModel):
    medioDetectado: str | None = None
    valido: bool
    errores: list[str]
    movimientosPrevisualizados: list = []
    resumen: ResumenConfirmacion | None = None


class ExcelConfirmacionResponse(BaseModel):
    valido: bool
    errores: list[str] = []
    banco: str | None = None
    idCarga: int | None = None
    insertados: int | None = None
    omitidosDuplicado: int | None = None
    omitidosIncompletos: int | None = None
    total: int | None = None
    reprocesado: bool | None = None  # TEC-007/FR-020: el mismo archivo ya se había confirmado


class CargaResumen(BaseModel):
    idCarga: int
    nombreArchivo: str
    fechaHoraCarga: datetime
    insertados: int
    omitidosDuplicado: int
    omitidosIncompletos: int
    origen: str | None = None  # TEC-007: 'excel' | 'pdf'


class CargasResponse(BaseModel):
    items: list[CargaResumen]
