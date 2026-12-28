"""Endpoints de stock de insumos (010-remitos): catálogo, existencias FIFO, bajas y ajustes."""

from __future__ import annotations

import json
from datetime import date

from fastapi import APIRouter, Depends, Form, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from src.features.boveda.router import exigir_admin, usuario_actual
from src.features.remitos import catalogo, control_cierre, exportacion, recuento, recuento_pdf, stock_repo
from src.features.remitos.repository import RequiereConfirmacion
from src.features.remitos.router import _ejecutar
from src.features.remitos.schemas import (
    AjusteIn,
    AnularIn,
    BajaIn,
    ConfirmarUnidadesIn,
    EquivalenciaIn,
    UnidadBaseIn,
)

router = APIRouter(prefix="/api/stock", tags=["stock"])


# ------------------------------------------------------------------ catálogo
@router.get("/unidades")
async def unidades() -> list[dict]:
    return await _ejecutar(catalogo.listar_unidades)


@router.get("/productos/tipos")
async def tipos() -> list[str]:
    return await _ejecutar(catalogo.tipos_de_producto)


@router.get("/productos/por-confirmar")
async def por_confirmar() -> list[dict]:
    """Productos con unidad base propuesta según su uso histórico, a revisar."""
    return await _ejecutar(catalogo.productos_por_confirmar)


@router.post("/productos/confirmar-unidades")
async def confirmar_unidades(body: ConfirmarUnidadesIn) -> dict:
    return {"confirmadas": await _ejecutar(catalogo.confirmar_unidades, body.ids)}


@router.get("/productos")
async def productos(q: str | None = None, tipo: str | None = None, limite: int = 30) -> list[dict]:
    return await _ejecutar(catalogo.buscar_productos, q, tipo, min(max(limite, 1), 100))


@router.get("/productos/{id_producto}")
async def producto(id_producto: int) -> dict:
    p = await _ejecutar(catalogo.get_producto, id_producto)
    if p is None:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return {**p, "unidadBaseSugerida": catalogo.unidad_base_sugerida(p["tipo"])}


@router.put("/productos/{id_producto}/unidad-base", status_code=204)
async def set_unidad_base(id_producto: int, body: UnidadBaseIn) -> None:
    await _ejecutar(catalogo.set_unidad_base, id_producto, body.unidad.strip().upper())


@router.put("/productos/{id_producto}/equivalencias", status_code=204)
async def set_equivalencia(id_producto: int, body: EquivalenciaIn) -> None:
    await _ejecutar(catalogo.set_equivalencia, id_producto, body.unidad.strip().upper(), body.factor)


# ------------------------------------------------------------------ existencias
@router.get("/pendientes-carga")
async def pendientes_carga() -> dict:
    """050: remitos sin factura e insumos usados sin remito de entrada, para cargar lo que falta."""
    return await _ejecutar(control_cierre.pendientes)


class Aceptacion(BaseModel):
    tipo: str
    motivo: str
    idRemito: int | None = None
    idDetalleRemito: int | None = None
    idCompra: int | None = None
    idProducto: int | None = None


@router.get("/pendientes-carga/aceptados")
async def aceptados() -> list[dict]:
    """24/11/2026: marcas «revisado y aceptado» vigentes del control de remitos."""
    return await run_in_threadpool(control_cierre.aceptados)


@router.post("/pendientes-carga/aceptar", status_code=201, dependencies=[Depends(exigir_admin)])
async def aceptar(body: Aceptacion, request: Request) -> dict:
    id_ = await _ejecutar(control_cierre.aceptar, body.tipo, body.idRemito, body.motivo, usuario_actual(request),
                          body.idDetalleRemito, body.idCompra, body.idProducto)
    return {"idAceptado": id_}


@router.post("/pendientes-carga/aceptados/{id_aceptado}/quitar", status_code=204, dependencies=[Depends(exigir_admin)])
async def quitar_aceptado(id_aceptado: int) -> None:
    if not await run_in_threadpool(control_cierre.quitar_aceptado, id_aceptado):
        raise HTTPException(status_code=404, detail="La marca no existe o ya estaba quitada")


@router.get("/existencias")
async def existencias(q: str | None = None, tipo: str | None = None, estado: str | None = None) -> dict:
    """Existencia y valor FIFO por producto. `estado`: conStock, negativo, costoPendiente, todos."""
    return await _ejecutar(stock_repo.existencias, q, tipo, estado)


@router.get("/existencias/exportar")
async def exportar_existencias(q: str | None = None, tipo: str | None = None, estado: str | None = None) -> Response:
    contenido = await _ejecutar(exportacion.existencias_xlsx, q, tipo, estado)
    return Response(content=contenido, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="existencias-{date.today().isoformat()}.xlsx"'})


@router.get("/existencias/recuento")
async def exportar_recuento(q: str | None = None, tipo: str | None = None, estado: str | None = None) -> Response:
    """Planilla imprimible para el recuento físico de stock en el campo."""
    contenido = await _ejecutar(exportacion.recuento_xlsx, q, tipo, estado)
    return Response(content=contenido, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="recuento-stock-{date.today().isoformat()}.xlsx"'})


@router.post("/existencias/recuento/previsualizar")
async def previsualizar_recuento(archivo: UploadFile, fecha: date | None = Form(None), asignaciones: str | None = Form(None)) -> dict:
    """Compara la planilla de recuento completada contra la existencia a la fecha del recuento."""
    return await _ejecutar(recuento.previsualizar, await archivo.read(), fecha, _asignaciones(asignaciones))


@router.post("/existencias/recuento/aplicar", status_code=201)
async def aplicar_recuento(
    archivo: UploadFile, motivo: str = Form(...), fecha: date | None = Form(None), asignaciones: str | None = Form(None)
) -> dict:
    """Graba el recuento: reparte cada diferencia entre las órdenes del período (recuento.py)."""
    return await _ejecutar(recuento.aplicar, await archivo.read(), fecha, motivo, _asignaciones(asignaciones))


def _exigir_admin_o_campo(request: Request) -> None:
    """052 T091/T092: la carga de recuento desde pantalla está habilitada para Administrador y Campo."""
    payload = getattr(request.state, "usuario", None) or {}
    if payload.get("rol") not in ("Administrador", "Campo"):
        raise HTTPException(status_code=403, detail="Esta acción está habilitada para administración o carga de campo.")


class RecuentoCargaRenglonIn(BaseModel):
    idProducto: int
    cantidad: float
    unidad: str | None = None
    observaciones: str | None = None


class RecuentoCargaPreviaIn(BaseModel):
    fecha: date
    motivo: str | None = None
    renglones: list[RecuentoCargaRenglonIn]


class RecuentoCargaAplicarIn(BaseModel):
    fecha: date
    motivo: str = ""
    renglones: list[RecuentoCargaRenglonIn]


@router.post("/existencias/recuento/carga/previsualizar", dependencies=[Depends(_exigir_admin_o_campo)])
async def previsualizar_recuento_carga(body: RecuentoCargaPreviaIn) -> dict:
    """052 T091: vista previa del recuento cargado desde pantalla (celular), sin escribir."""
    try:
        return await run_in_threadpool(
            recuento.previsualizar_carga, body.fecha, [r.model_dump() for r in body.renglones], body.motivo
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/existencias/recuento/carga/aplicar", status_code=201, dependencies=[Depends(_exigir_admin_o_campo)])
async def aplicar_recuento_carga(body: RecuentoCargaAplicarIn) -> dict:
    """052 T091: confirma el recuento cargado desde pantalla en una sola transacción con bloqueo."""
    try:
        return await run_in_threadpool(
            recuento.aplicar_carga, body.fecha, body.motivo, [r.model_dump() for r in body.renglones]
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _asignaciones(texto: str | None) -> dict[int, int]:
    """JSON {fila: idProducto} con los productos elegidos a mano en la vista previa."""
    if not texto:
        return {}
    try:
        return {int(k): int(v) for k, v in json.loads(texto).items()}
    except (ValueError, AttributeError) as exc:
        raise HTTPException(status_code=400, detail=["Asignaciones de productos inválidas."]) from exc


@router.get("/recuentos")
async def listar_recuentos() -> list[dict]:
    return await _ejecutar(recuento.listar)


@router.get("/recuentos/{id_recuento}/detalle")
async def detalle_recuento(id_recuento: int) -> list[dict]:
    d = await _ejecutar(recuento.detalle, id_recuento)
    if d is None:
        raise HTTPException(status_code=404, detail=["No existe ese recuento."])
    return d


@router.get("/recuentos/{id_recuento}/pdf")
async def pdf_recuento(id_recuento: int) -> Response:
    contenido, nombre = await _ejecutar(recuento_pdf.recuento_pdf, id_recuento)
    return Response(content=contenido, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{nombre}"'})


@router.post("/recuentos/{id_recuento}/guardar-stocks", dependencies=[Depends(exigir_admin)])
async def guardar_recuento_stocks(id_recuento: int, reemplazar: bool = False) -> dict:
    """Guarda el PDF del recuento en Dropbox/La Herencia/Stocks (409 si ya hay uno con ese nombre)."""
    return await _ejecutar(recuento_pdf.guardar_en_stocks, id_recuento, reemplazar)


@router.post("/recuentos/{id_recuento}/anular", status_code=204)
async def anular_recuento(id_recuento: int, body: AnularIn) -> None:
    await _ejecutar(recuento.anular, id_recuento, body.motivo)


@router.get("/existencias/{id_producto}/kardex")
async def kardex(id_producto: int) -> dict:
    k = await _ejecutar(stock_repo.kardex, id_producto)
    if k is None:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return k


# ------------------------------------------------------------------ bajas
@router.get("/bajas/opciones")
async def opciones_bajas() -> dict:
    return await _ejecutar(stock_repo.opciones_bajas)


@router.get("/bajas/remitos/{id_producto}")
async def remitos_de_producto(id_producto: int) -> list[dict]:
    return await _ejecutar(stock_repo.remitos_de_producto, id_producto)


@router.get("/bajas")
async def listar_bajas(
    fechaDesde: date | None = None, fechaHasta: date | None = None, motivo: str | None = None, producto: str | None = None,
    incluirAnuladas: bool = False, page: int = 1, pageSize: int = 25,
) -> dict:
    return await _ejecutar(stock_repo.listar_bajas, fechaDesde, fechaHasta, motivo, producto, incluirAnuladas, max(page, 1), min(max(pageSize, 1), 200))


@router.get("/bajas/exportar")
async def exportar_bajas(fechaDesde: date | None = None, fechaHasta: date | None = None, motivo: str | None = None, producto: str | None = None) -> Response:
    contenido = await _ejecutar(exportacion.bajas_xlsx, desde=fechaDesde, hasta=fechaHasta, motivo=motivo, producto=producto)
    return Response(content=contenido, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="bajas-de-stock-{date.today().isoformat()}.xlsx"'})


@router.post("/bajas", status_code=201)
async def crear_baja(body: BajaIn) -> dict:
    return {"idBaja": await _ejecutar(stock_repo.crear_baja, body.model_dump(exclude={"confirmar"}), body.confirmar)}


@router.post("/bajas/{id_baja}/anular", status_code=204)
async def anular_baja(id_baja: int, body: AnularIn) -> None:
    await _ejecutar(stock_repo.anular_baja, id_baja, body.motivo)


# ------------------------------------------------------------------ ajustes
@router.get("/ajustes")
async def listar_ajustes(fechaDesde: date | None = None, fechaHasta: date | None = None, producto: str | None = None, page: int = 1, pageSize: int = 25) -> dict:
    return await _ejecutar(stock_repo.listar_ajustes, fechaDesde, fechaHasta, producto, max(page, 1), min(max(pageSize, 1), 200))


@router.post("/ajustes", status_code=201)
async def crear_ajuste(body: AjusteIn) -> dict:
    return {"idAjuste": await _ejecutar(stock_repo.crear_ajuste, body.model_dump(exclude={"confirmar"}), body.confirmar)}


@router.post("/ajustes/{id_ajuste}/anular", status_code=204)
async def anular_ajuste(id_ajuste: int, body: AnularIn) -> None:
    await _ejecutar(stock_repo.anular_ajuste, id_ajuste, body.motivo)
