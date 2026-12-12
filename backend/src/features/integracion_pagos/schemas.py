from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel


class EfectoVista(BaseModel):
    efectoTexto: str
    proveedor: str | None = None
    documento: str | None = None
    importe: Decimal
    moneda: str = "Pesos"
    tc: Decimal | None = None
    importePesos: Decimal | None = None


class PropagacionVista(BaseModel):
    idPropagacion: int
    fecha: str
    eventoTexto: str
    estado: str
    motivo: str | None = None
    revisado: bool = False
    efectos: list[EfectoVista] = []
