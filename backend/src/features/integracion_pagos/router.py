from datetime import date

from fastapi import APIRouter, Body, HTTPException, Request

from src.features.boveda.router import usuario_actual
from src.features.integracion_pagos import propagacion, repository

router = APIRouter(prefix="/api/integracion-pagos", tags=["integracion-pagos"])


@router.get("/propagaciones")
def propagaciones(tipo: str | None = None, documento: int | None = None, desde: date | None = None,
                  hasta: date | None = None, estado: str | None = None, sinRevisar: bool = False) -> dict:
    if tipo and documento:
        try:
            items = repository.listar(tipo, documento)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"items": items, "total": len(items)}
    return repository.listar_revision(desde=desde, hasta=hasta, estado=estado, sin_revisar=sinRevisar)


@router.get("/para-decidir")
def para_decidir(medio: str) -> dict:
    items = repository.para_decidir(medio)
    return {"items": items, "total": len(items)}


@router.get("/propagaciones/{id_}/deshacer/vista-previa")
def vista_previa(id_: int) -> dict:
    try:
        v = propagacion.vista_previa(id_)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"estado": v["estado"], "cambiadosDespues": len(v["cambiadosDespues"]), "cuentaCerrada": bool(v["cuentasCerradas"])}


@router.post("/propagaciones/{id_}/deshacer")
def deshacer(id_: int, request: Request, confirmarCuentaCerrada: bool = Body(False, embed=True)) -> dict:
    try:
        return propagacion.deshacer(id_, usuario_actual(request) or "sistema", confirmar_cuenta_cerrada=confirmarCuentaCerrada)
    except propagacion.Conflicto as exc:
        raise HTTPException(409, str(exc)) from exc
    except propagacion.CuentaCerrada as exc:
        raise HTTPException(423, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/propagaciones/{id_}/revisado", status_code=204)
def revisado(id_: int, request: Request) -> None:
    try:
        repository.marcar_revisado(id_, usuario_actual(request) or "sistema")
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


def _accion(fn, id_: int, request: Request) -> dict:
    try:
        return fn(id_, usuario_actual(request) or "sistema")
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.post("/propagaciones/{id_}/confirmar")
def confirmar(id_: int, request: Request) -> dict:
    return _accion(repository.confirmar, id_, request)


@router.post("/propagaciones/{id_}/reintentar")
def reintentar(id_: int, request: Request) -> dict:
    return _accion(repository.reintentar, id_, request)
