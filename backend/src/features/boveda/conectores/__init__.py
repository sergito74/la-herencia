"""Conectores de portales (042, research.md R4).

Cada conector sabe entrar a un portal, listar sus documentos y, si el
portal lo ofrece, leer el estado de cuenta. Solo navega, lee y descarga:
nunca hace clic en pagar, presentar, confirmar, aceptar, firmar ni enviar.
Ante captcha o segundo factor se detiene con `RequiereIntervencion`.

Un portal cuyo `CodigoConector` no está en `CONECTORES` es "solo bóveda".
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Callable, Protocol

from src.features.boveda.cifrado import Secreto


class RequiereIntervencion(Exception):
    """El portal pidió captcha, segundo factor u otra verificación humana."""


class CredencialesRechazadas(Exception):
    """El portal rechazó usuario o contraseña."""


class PortalCambio(Exception):
    """La página no tiene lo que el conector espera (el portal cambió)."""


@dataclass
class Credencial:
    usuario: str | None
    clave: Secreto | None
    datos: dict[str, str | Secreto] = field(default_factory=dict)

    def __repr__(self) -> str:
        return f"Credencial(usuario={self.usuario!r}, clave=***, datos={sorted(self.datos)})"


@dataclass
class DocumentoPortal:
    clave: str
    fecha: date | None
    tipo: str  # factura | nota_credito | nota_debito | resumen | certificado | boleta | poliza | liquidacion | otro
    proveedor: str  # parte del nombre AAAAMMDD_Proveedor.pdf
    bajar: Callable[[], bytes]
    numero: str | None = None
    total: Decimal | None = None
    moneda: str | None = None
    detalle: str | None = None
    id_contacto: int | None = None
    # Patrones LIKE de claves con que otro portal ofrece el mismo comprobante (ej. AUBASA en TelePASE).
    equivalentes: list[str] = field(default_factory=list)
    # Datos crudos que el portal informa además del PDF (ej. Cargill: dolarRate, cropSeason de la liquidación).
    extra: dict = field(default_factory=dict)


@dataclass
class MovimientoCuenta:
    fecha: date | None
    comprobante: str | None
    detalle: str | None
    debe: Decimal | None
    haber: Decimal | None
    saldo: Decimal | None


@dataclass
class EstadoCuentaPortal:
    fecha_corte: date
    moneda: str  # ARS | USD
    saldo: Decimal  # positivo = deuda nuestra con el tercero
    completa: bool
    movimientos: list[MovimientoCuenta] = field(default_factory=list)


@dataclass
class DatosCompra:
    """Lo leído de un comprobante, armado como alta de Compras (`cabecera`, `lineas` de compras.repository).
    La carga calcula el total con las reglas de Compras y lo compara al centavo con `total_impreso`."""

    cabecera: dict
    lineas: list[dict]
    numero: str
    total_impreso: Decimal
    # 14/12/2026: plan de pago impreso ({fechaVencimiento, importe}) y PDFs que acompañan al comprobante
    # (sufijo del archivo → contenido; ej. el frente de la póliza de granizo de Allianz, " poliza").
    vencimientos: list[dict] = field(default_factory=list)
    adjuntos: dict[str, bytes] = field(default_factory=dict)


@dataclass
class EntregaPortal:
    """Una descarga de grano informada por el acopiador (058). `kg_neto` es la cantidad a liquidar (con mermas)."""

    acopiador: str  # cargill | guazzaroni | lartirigoyen
    ctg: str
    fecha: date
    grano: str
    kg_neto: Decimal
    campania: str | None = None  # la que informa el portal, '2026/2027'
    nro_carta_porte: str | None = None
    kg_bruto: Decimal | None = None
    kg_descarga: Decimal | None = None
    planta: str | None = None
    a_revisar: bool = False  # el portal no informó el neto con mermas: se usó la descarga
    crudo: dict = field(default_factory=dict)


@dataclass
class MapeoProveedor:
    id_contacto: int
    rubro: str | None = None
    centro_costo: str | None = None


class Conector(Protocol):
    codigo: str
    nombre: str
    tiene_estado_cuenta: bool
    tiene_carga_compras: bool
    mapeo_proveedores: dict[str, MapeoProveedor]

    def ingresar(self, pw, credencial: Credencial): ...

    def listar_documentos(self, sesion) -> list[DocumentoPortal]: ...

    def estado_cuenta(self, sesion) -> list[EstadoCuentaPortal]: ...

    def leer_comprobante(self, documento: DocumentoPortal, pdf: bytes) -> DatosCompra | None: ...

    def cerrar(self, sesion) -> None: ...

    # Opcional (058): solo los acopiadores con entregas en su portal lo definen. Solo lectura.
    # def leer_entregas(self, sesion, desde: date) -> list[EntregaPortal]: ...


CONECTORES: dict[str, Conector] = {}


# Paso visible de la corrida, para que el vigilante sepa que el conector sigue vivo en esperas largas (04/11/2026).
_informar = None


def paso(texto: str) -> None:
    if _informar is not None:
        try:
            _informar(texto)
        except Exception:
            pass


def registrar(conector: Conector) -> Conector:
    CONECTORES[conector.codigo] = conector
    return conector


# Módulos con conectores; cada uno se registra con `registrar` al importarse.
MODULOS: tuple[str, ...] = ("peajes", "cargill", "baya_casal", "arba", "arca", "sancor", "jauregui_morales",
                             "chrome_comun", "decampoacampo", "cebol", "guazzaroni", "lartirigoyen")


def cargar_conectores() -> dict[str, Conector]:
    import importlib

    for modulo in MODULOS:
        importlib.import_module(f"src.features.boveda.conectores.{modulo}")
    return CONECTORES
