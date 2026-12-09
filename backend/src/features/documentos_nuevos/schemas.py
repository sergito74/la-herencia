"""Esquemas de `/api/documentos-nuevos` (043, contracts/api.md)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

Modulo = Literal["compras", "impuestos", "ventas", "granos", "tesoreria", "cuentas_corrientes", "sin_clasificar", "pagos", "remitos"]


class Resumen(BaseModel):
    pagos: int = 0
    compras: int = 0
    impuestos: int = 0
    ventas: int = 0
    granos: int = 0
    tesoreria: int = 0
    cuentasCorrientes: int = 0
    sinClasificar: int = 0
    remitos: int = 0
    total: int
    ganaderia: int = 0


class Renglon(BaseModel):
    detalle: str | None = None
    rubro: str | None = None
    centroCosto: str | None = None
    importe: float | None = None
    iva: float | None = None


class Item(BaseModel):
    idDocumentoNuevo: int
    origen: str
    origenDetalle: str | None = None
    tipo: str
    modulo: Modulo
    estado: Literal["cargado_solo", "para_cargar"]
    motivo: str | None = None
    contacto: str | None = None
    idContacto: int | None = None
    fecha: str | None = None
    numero: str | None = None
    total: float | None = None
    archivo: str
    ruta: str | None = None
    idRegistro: int | None = None
    enlace: str | None = None
    renglones: list[Renglon] | None = None


class Lista(BaseModel):
    items: list[Item]
    total: int


class LineaPrecargaCompra(BaseModel):
    productoServicio: str
    cantidad: float
    precioUnitario: float
    iva: float
    unidad: Literal["UNIDAD", "HECTAREAS"] = "UNIDAD"
    rubro: str | None = None
    centroCosto: str | None = None
    destino: str | None = None
    campania: str | None = None


class PrecargaCompra(BaseModel):
    idContacto: int
    proveedorNombre: str
    tipoDocumento: Literal["Factura"] = "Factura"
    tipo: Literal["A"] = "A"
    numeroDocumento: str
    fecha: date
    moneda: Literal["Pesos"] = "Pesos"
    tipoDeCambio: float = 1
    condicionVenta: Literal["Contado", "Cuenta Corriente"]
    vencimientoPago: date
    lineas: list[LineaPrecargaCompra]
    total: float
    origenReparto: str | None = None


class Descarte(BaseModel):
    motivo: str = Field(min_length=3, max_length=200)


class CambioModulo(BaseModel):
    modulo: Modulo


class CorridaRutina(BaseModel):
    inicio: str | None = None
    fin: str | None = None
    estado: str
    alcance: str = "todo"
    cuentasCorridas: int = 0
    cuentasConProblemas: int = 0
    mailsLeidos: int = 0
    documentosNuevos: int = 0
    cargadosSolos: int = 0
    paraCargarAMano: int = 0
    mensaje: str | None = None


class EstadoRutina(BaseModel):
    proxima: str | None = None
    activa: bool = True
    ultima: CorridaRutina | None = None
    ultimaDocumentos: CorridaRutina | None = None
    ultimaPortales: CorridaRutina | None = None
    pedidos: list[str] = []
