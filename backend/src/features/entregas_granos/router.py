"""Endpoints de 058 (contracts/api.md). La historia 3 suma el grano en acopio (T024)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from src.db.connection import fetch_all
from src.features.boveda import servicio
from src.features.boveda.router import exigir_admin
from src.features.entregas_granos import repository
from src.features.entregas_granos.schemas import CambioImputacion, EntregaRevision, PedidoLectura

router = APIRouter(prefix="/api/entregas-granos", tags=["entregas-granos"])

ACOPIADORES = ("cargill", "guazzaroni", "lartirigoyen")


@router.post("/lecturas", status_code=202, dependencies=[Depends(exigir_admin)])
def leer_portales(request: Request, body: PedidoLectura | None = None) -> dict:
    """Sincroniza ahora los portales de los acopiadores (la corrida de la bóveda también trae las entregas)."""
    pedidos = [a for a in (body.acopiadores if body and body.acopiadores else ACOPIADORES) if a in ACOPIADORES]
    if not pedidos:
        return {"encolados": []}
    marcas = ",".join("?" for _ in pedidos)
    ids = [f["id"] for f in fetch_all(
        f"SELECT IdPortal AS id FROM dbo.Portales WHERE Activo = 1 AND CodigoConector IN ({marcas})", tuple(pedidos))]
    usuario = (getattr(request.state, "usuario", None) or {}).get("usuario")
    return {"encolados": servicio.correr_varios_en_segundo_plano(ids, usuario)}


@router.get("/revision", response_model=list[EntregaRevision])
def revision(estado: str | None = "nueva") -> list[dict]:
    """Entregas leídas de los portales. `estado=todas` muestra también las revisadas, quitadas y anuladas."""
    return repository.listar_revision(None if estado == "todas" else estado)


@router.get("/opciones")
def opciones() -> dict:
    return repository.opciones_imputacion()


def _accion(f, *args) -> dict:
    try:
        f(*args)
    except repository.EntregaNoEncontrada as e:
        raise HTTPException(status_code=404, detail=str(e))
    except repository.EntregaNoEditable as e:
        raise HTTPException(status_code=409, detail=str(e))
    return {"ok": True}


@router.patch("/entregas/{id_entrega}")
def cambiar(id_entrega: int, body: CambioImputacion) -> dict:
    return _accion(repository.cambiar_imputacion, id_entrega, body.idCampania, body.idCultivo)


@router.post("/entregas/{id_entrega}/confirmar")
def confirmar(id_entrega: int) -> dict:
    return _accion(repository.confirmar, id_entrega)


@router.post("/entregas/{id_entrega}/quitar")
def quitar(id_entrega: int) -> dict:
    return _accion(repository.quitar, id_entrega)


@router.get("/acopio")
def grano_en_acopio(idCampania: int) -> list[dict]:
    """Por acopiador y grano: entregado, liquidado y saldo en el acopio de la campaña."""
    from src.features.entregas_granos import acopio
    return acopio.saldos(idCampania)


@router.get("/acopio/detalle")
def detalle_acopio(acopiador: str, idGrano: int, idCampania: int) -> dict:
    from src.features.entregas_granos import acopio
    if acopiador not in acopio.ACOPIADORES:
        raise HTTPException(status_code=404, detail="Acopiador desconocido")
    return acopio.detalle(acopiador, idGrano, idCampania)
