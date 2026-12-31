"""API del lector de WhatsApp: solo el administrador, solo lectura."""
from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from src.features.boveda.router import exigir_admin
from pydantic import BaseModel

from src.features.whatsapp import descifrado, lectura, telefonos

router = APIRouter(prefix="/api/whatsapp", tags=["whatsapp"], dependencies=[Depends(exigir_admin)])


def _sin_base(exc: Exception) -> HTTPException:
    return HTTPException(status_code=409, detail=str(exc))


@router.get("/estado")
def estado() -> dict:
    return descifrado.estado()


@router.post("/actualizar")
async def actualizar() -> dict:
    """Descifra la copia más nueva de la carpeta de Drive (reemplaza la base local)."""
    try:
        return await asyncio.to_thread(descifrado.descifrar)
    except (descifrado.SinClave, descifrado.SinCopia, ValueError) as exc:
        raise _sin_base(exc) from None


@router.get("/chats")
def chats(texto: str | None = None) -> list[dict]:
    try:
        return lectura.chats(texto)
    except lectura.SinBase as exc:
        raise _sin_base(exc) from None


@router.get("/chats/{id_chat}/mensajes")
def mensajes(id_chat: int, antes: int | None = None, soloArchivos: bool = False,
             limite: int = Query(150, ge=1, le=500)) -> list[dict]:
    try:
        return lectura.mensajes(id_chat, antes, limite, soloArchivos)
    except lectura.SinBase as exc:
        raise _sin_base(exc) from None


@router.get("/buscar")
def buscar(texto: str = Query(..., min_length=2), idChat: int | None = None) -> list[dict]:
    try:
        return lectura.buscar(texto, id_chat=idChat)
    except lectura.SinBase as exc:
        raise _sin_base(exc) from None


@router.get("/archivo/{id_mensaje}")
def archivo(id_mensaje: int) -> FileResponse:
    try:
        r = lectura.archivo(id_mensaje)
    except lectura.SinBase as exc:
        raise _sin_base(exc) from None
    if r is None:
        raise HTTPException(status_code=404, detail="El archivo no está en la carpeta de WhatsApp de Drive.")
    ruta, mime = r
    return FileResponse(ruta, media_type=mime or None, filename=ruta.name, content_disposition_type="inline")


class _Vinculo(BaseModel):
    idContacto: int
    nombreAgenda: str | None = None
    telefonos: list[str]


class _Vinculos(BaseModel):
    vinculos: list[_Vinculo]


@router.get("/telefonos")
def telefonos_listado() -> dict:
    return telefonos.listado()


@router.post("/telefonos")
def telefonos_vincular(cuerpo: _Vinculos) -> dict:
    return {"vinculados": telefonos.vincular([v.model_dump() for v in cuerpo.vinculos])}


@router.delete("/telefonos/{id_contacto_telefono}")
def telefonos_desvincular(id_contacto_telefono: int) -> dict:
    telefonos.desvincular(id_contacto_telefono)
    return {"ok": True}


class _Telefonos(BaseModel):
    telefonos: list[str]


@router.post("/telefonos/no-vincular")
def telefonos_no_vincular(cuerpo: _Telefonos) -> dict:
    return {"descartados": telefonos.no_vincular(cuerpo.telefonos)}
