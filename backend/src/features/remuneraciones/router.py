"""Remuneraciones endpoints. Lectura + alta (028) — ver contracts/api.md.

Las escrituras (`POST`) quedan bloqueadas automáticamente para sesiones
con rol `Lectura` por `AuthMiddleware` (src/main.py) — no requieren un
chequeo de rol propio acá.
"""

from __future__ import annotations

import mimetypes
from datetime import date
from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, Field

from fastapi import APIRouter, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from src.db.pagination import normalize_pagination
from src.features.remuneraciones import pagos as pagos_liq
from src.features.remuneraciones import repository
from src.features.remuneraciones.schemas import (
    AdjuntarReciboResponse,
    NuevaLiquidacionRequest,
    NuevaLiquidacionResponse,
    PagosRemuneracionListResponse,
    Remuneracion,
    RemuneracionesListResponse,
)

_TAMANIO_MAXIMO_RECIBO = 10 * 1024 * 1024  # 10 MB (SC-004)

router = APIRouter(prefix="/api/remuneraciones", tags=["remuneraciones"])


@router.get("", response_model=RemuneracionesListResponse)
async def list_remuneraciones(
    empleado: str | None = Query(default=None),
    periodoLiquidado: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=50, ge=1, le=200),
) -> RemuneracionesListResponse:
    norm_page, norm_page_size = normalize_pagination(page, pageSize)
    rows, total = await run_in_threadpool(
        repository.search_remuneraciones,
        empleado,
        periodoLiquidado,
        norm_page,
        norm_page_size,
    )
    vinculados = await run_in_threadpool(pagos_liq.pagos_de, [r["idSalario"] for r in rows]) if rows else {}
    for r in rows:
        r["pagos"] = vinculados.get(r["idSalario"], [])
        r["pagado"] = float(sum(float(p["importe"]) for p in r["pagos"]))
    return RemuneracionesListResponse(
        items=[Remuneracion(**row) for row in rows],
        page=norm_page,
        pageSize=norm_page_size,
        total=total,
    )


@router.post("", response_model=NuevaLiquidacionResponse, status_code=201)
async def crear_liquidacion(body: NuevaLiquidacionRequest) -> NuevaLiquidacionResponse:
    """Alta de una liquidación nueva (contracts/api.md). `409` si ya existe
    una liquidación para el mismo empleado+período y no se confirmó el
    duplicado — FR-004, nunca bloquea, solo advierte."""
    if not await run_in_threadpool(repository.existe_contacto_empleado, body.idContacto):
        raise HTTPException(status_code=400, detail="El contacto elegido no es un Empleado válido.")

    if not body.confirmarDuplicado:
        id_existente = await run_in_threadpool(
            repository.existe_liquidacion_periodo, body.idContacto, body.periodoLiquidado
        )
        if id_existente is not None:
            raise HTTPException(
                status_code=409,
                detail=f"Ya existe una liquidación (IdSalario {id_existente}) para este empleado "
                f"en el período '{body.periodoLiquidado}'.",
            )

    resultado = await run_in_threadpool(repository.crear_liquidacion, body)
    return NuevaLiquidacionResponse(**resultado)


@router.get("/pagos", response_model=PagosRemuneracionListResponse)
async def list_pagos_remuneracion(
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=50, ge=1, le=200),
) -> PagosRemuneracionListResponse:
    norm_page, norm_page_size = normalize_pagination(page, pageSize)
    rows, total = await run_in_threadpool(
        repository.search_pagos_remuneracion, norm_page, norm_page_size
    )
    return PagosRemuneracionListResponse(
        items=rows,
        page=norm_page,
        pageSize=norm_page_size,
        total=total,
    )


@router.get("/{id_salario}/recibo")
async def abrir_recibo(id_salario: int) -> FileResponse:
    """Sirve el PDF del recibo de sueldo de una liquidación, si se puede
    ubicar sin ambigüedad en `repository.CARPETA_RECIBOS` (ver
    `buscar_archivo_recibo`). Lectura pura del filesystem local, no de una
    tabla nueva — mismo patrón que `/api/compras/documento-local`."""
    referencia = await run_in_threadpool(repository.get_recibo_referencia, id_salario)
    if referencia is None or referencia.get("fechaPago") is None or not referencia.get("empleado"):
        raise HTTPException(status_code=404, detail="Liquidación no encontrada o sin empleado/fecha.")
    path = await run_in_threadpool(
        repository.buscar_archivo_recibo, referencia["fechaPago"], referencia["empleado"]
    )
    if path is None:
        raise HTTPException(status_code=404, detail="No se encontró el recibo para esta liquidación.")
    media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    return FileResponse(
        path=path,
        media_type=media_type,
        headers={"Content-Disposition": f'inline; filename="{path.name}"'},
    )


@router.post("/{id_salario}/recibo", response_model=AdjuntarReciboResponse)
async def adjuntar_recibo(id_salario: int, archivo: UploadFile) -> AdjuntarReciboResponse:
    """Adjunta o reemplaza el PDF del recibo de una liquidación ya
    existente (US2, contracts/api.md) — `guardar_recibo` valida el
    contenido y escribe la columna `Recibo`."""
    referencia = await run_in_threadpool(repository.get_recibo_referencia, id_salario)
    if referencia is None or referencia.get("fechaPago") is None or not referencia.get("empleado"):
        raise HTTPException(status_code=404, detail="Liquidación no encontrada.")

    contenido = await archivo.read()
    if len(contenido) > _TAMANIO_MAXIMO_RECIBO:
        raise HTTPException(status_code=400, detail="El archivo supera el límite de 10 MB.")

    try:
        ruta = await run_in_threadpool(
            repository.guardar_recibo,
            id_salario,
            referencia["fechaPago"],
            referencia["empleado"],
            contenido,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    return AdjuntarReciboResponse(idSalario=id_salario, recibo=ruta)


# Cálculo acordado del adicional de Marcelo, 045.
from fastapi import Request
from src.features.remuneraciones import adicional


@router.get("/{id_salario}/adicional")
async def consultar_adicional(id_salario: int):
    try:
        dato=await run_in_threadpool(adicional.obtener,id_salario)
    except ValueError as exc:
        raise HTTPException(400,str(exc)) from exc
    if dato is None:
        raise HTTPException(404,"Liquidación no encontrada")
    return dato


class GuardarAdicionalRequest(BaseModel):
    redondeo: Decimal | None = Field(default=None, max_digits=18, decimal_places=2)


@router.post("/{id_salario}/adicional")
async def guardar_adicional(id_salario: int, request: Request, body: GuardarAdicionalRequest | None = None):
    try:
        usuario=str(getattr(request.state,"usuario",{}).get("idUsuario","sistema"))
        dato=await run_in_threadpool(adicional.guardar,id_salario,usuario,body.redondeo if body else None)
    except ValueError as exc:
        raise HTTPException(409,str(exc)) from exc
    if dato is None:
        raise HTTPException(404,"Liquidación no encontrada")
    return dato



@router.get("/{id_salario}")
async def get_liquidacion(id_salario: int):
    dato = await run_in_threadpool(repository.get_liquidacion_detalle, id_salario)
    if dato is None:
        raise HTTPException(404, "Liquidación no encontrada")
    return dato


@router.put("/{id_salario}", response_model=NuevaLiquidacionResponse)
async def actualizar_liquidacion(id_salario: int, body: NuevaLiquidacionRequest):
    existente = await run_in_threadpool(repository.get_liquidacion_detalle, id_salario)
    if existente is None:
        raise HTTPException(404, "Liquidación no encontrada")
    if not await run_in_threadpool(repository.existe_contacto_empleado, body.idContacto):
        raise HTTPException(400, "El contacto elegido no es un Empleado válido.")
    resultado = await run_in_threadpool(repository.actualizar_liquidacion, id_salario, body)
    return NuevaLiquidacionResponse(**resultado)


class PagoCajaAdicionalRequest(BaseModel):
    fecha: date
    cuenta: Literal["A", "B"] = "B"


@router.post("/{id_salario}/adicional/pago-caja")
async def pagar_adicional_caja(id_salario: int, body: PagoCajaAdicionalRequest, request: Request):
    try:
        usuario = str(getattr(request.state, "usuario", {}).get("idUsuario", "sistema"))
        dato = await run_in_threadpool(
            adicional.registrar_pago_caja_giamigli,
            id_salario,
            body.fecha,
            body.cuenta,
            usuario,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return dato


@router.put("/{id_salario}/adicional/pago-caja/{id_movimiento}")
async def editar_pago_adicional_caja(
    id_salario: int, id_movimiento: int, body: PagoCajaAdicionalRequest, request: Request,
):
    usuario = str(getattr(request.state, "usuario", {}).get("idUsuario", "sistema"))
    try:
        return await run_in_threadpool(
            adicional.editar_pago_caja_giamigli, id_salario, id_movimiento, body.fecha, body.cuenta, usuario,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


# ---- 18/11/2026: un solo pago para una o varias liquidaciones del mismo empleado ----

from fastapi import Request  # noqa: E402



class _Ids(BaseModel):
    idsSalario: list[int] = Field(min_length=1)


class PagoSocioLiq(_Ids):
    idSocio: int = Field(gt=0)
    fecha: date
    importe: Decimal = Field(gt=0, max_digits=19, decimal_places=2)
    medio: str = Field(min_length=1, max_length=60)


class PagoBancoLiq(_Ids):
    medio: Literal["galicia", "bna"]
    idMovimiento: int


class PagoCajaLiq(_Ids):
    caja: Literal["giamigli-sa", "campo-chica"]
    fecha: date
    importe: Decimal = Field(gt=0, max_digits=19, decimal_places=2)
    cuenta: Literal["A", "B"]
    previewVersion: str | None = None
    advertenciasAceptadas: list[Literal["SALDO_NEGATIVO", "PERIODO_ARQUEADO"]] = Field(default_factory=list)


def _usuario(request: Request) -> str:
    return str(getattr(request.state, "usuario", {}).get("idUsuario", "sistema"))


async def _correr(fn, *args):
    from src.features.cajas_efectivo.service import ConflictoCaja

    try:
        return await run_in_threadpool(fn, *args)
    except ConflictoCaja as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/pagos-varios/recibos")
async def recibos_para_caja(idContacto: int = Query(..., gt=0)):
    return await _correr(pagos_liq.recibos_para_caja, idContacto)


class AnticipoLiq(_Ids):
    idOperacion: int = Field(gt=0)


@router.get("/pagos-varios/anticipos")
async def anticipos_liquidaciones(ids: list[int] = Query(...)):
    return await _correr(pagos_liq.anticipos_candidatos, ids)


@router.get("/pagos-varios/anticipos-contacto")
async def anticipos_contacto(idContacto: int = Query(..., gt=0)):
    return await _correr(pagos_liq.anticipos_de, idContacto)


@router.post("/pagos-varios/anticipo", status_code=201)
async def vincular_anticipo_liquidaciones(body: AnticipoLiq, request: Request):
    return await _correr(pagos_liq.vincular_anticipo, body.idsSalario, body.idOperacion, _usuario(request))


@router.get("/pagos-varios/transferencias")
async def transferencias_liquidaciones(ids: list[int] = Query(...)):
    return await _correr(pagos_liq.transferencias_candidatas, ids)


@router.post("/pagos-varios/socio", status_code=201)
async def pagar_liquidaciones_socio(body: PagoSocioLiq, request: Request):
    return await _correr(pagos_liq.pagar_por_socio, body.idsSalario, body, _usuario(request))


@router.post("/pagos-varios/transferencia", status_code=201)
async def pagar_liquidaciones_transferencia(body: PagoBancoLiq, request: Request):
    return await _correr(pagos_liq.pagar_con_transferencia, body.idsSalario, body.medio, body.idMovimiento, _usuario(request))


@router.post("/pagos-varios/caja/previsualizar")
async def previsualizar_pago_liquidaciones(body: PagoCajaLiq):
    return await _correr(pagos_liq.previsualizar_caja, body.idsSalario, body)


@router.post("/pagos-varios/caja", status_code=201)
async def pagar_liquidaciones_caja(body: PagoCajaLiq, request: Request):
    return await _correr(pagos_liq.pagar_con_caja, body.idsSalario, body, _usuario(request))



@router.post("/cargar-recibo-pdf", status_code=201)
async def cargar_recibo_pdf(archivo: UploadFile):
    """Lee un PDF de recibo(s) de sueldo, lo carga directamente (control al centavo contra el neto) y devuelve lo
    cargado para revisarlo y editarlo. No duplica: si la liquidación ya existe se informa como ya cargada."""
    contenido = await archivo.read()
    if len(contenido) > _TAMANIO_MAXIMO_RECIBO:
        raise HTTPException(status_code=400, detail="El archivo supera el límite de 10 MB.")
    from src.features.documentos_nuevos.lectores import sueldos

    def _cargar():
        recibos = sueldos.leer(contenido)
        antes = {r["existente"] for r in sueldos.empleados_y_existentes(recibos) if r["existente"]}
        res = sueldos.cargar(contenido, "", recibos=recibos)
        return [{"idSalario": r["existente"], "empleado": r["empleado"], "periodo": r["periodo"],
                 "neto": float(r["neto"]), "yaEstaba": r["existente"] in antes} for r in res["recibos"]]

    try:
        items = await run_in_threadpool(_cargar)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=400, detail="No se pudo leer el recibo. Revisá que sea un PDF de recibo de sueldo.") from e
    return {"recibos": items}
