"""Contratos HTTP de 058 (specs/058-entregas-granos-portales/contracts/api.md)."""
from __future__ import annotations

from datetime import date

from pydantic import BaseModel


class PedidoLectura(BaseModel):
    acopiadores: list[str] | None = None


class EntregaRevision(BaseModel):
    id: int
    acopiador: str
    fecha: date
    ctg: str
    nroCartaPorte: str | None = None
    grano: str
    kgBruto: float | None = None
    kgDescarga: float | None = None
    kgNeto: float
    planta: str | None = None
    idCampania: int | None = None
    campania: str | None = None
    idCultivo: int | None = None
    cultivo: str | None = None
    sinImputar: bool
    vinculada: bool
    sinNetoConMermas: bool = False
    estado: str


class CambioImputacion(BaseModel):
    idCampania: int | None = None
    idCultivo: int | None = None


class SaldoAcopio(BaseModel):
    acopiador: str
    grano: str
    kgEntregados: float
    kgLiquidados: float
    saldo: float
    excedido: bool
