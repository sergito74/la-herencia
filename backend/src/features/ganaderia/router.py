"""Endpoints del Módulo Ganadero (052). Contrato: specs/052-modulo-ganadero/contracts/api-ganaderia.md."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from src.features.boveda.router import exigir_admin, usuario_actual
from src.features.ganaderia import (configuracion, controles, costos, periodos, precios_cierre, reservas, resultado,
                                    stock, superficie, valuacion)

router = APIRouter(prefix="/api/ganaderia", tags=["ganaderia"])


def _anio(clave: str | None, defecto: int) -> int:
    if not clave:
        return defecto
    try:
        return periodos.anio_de_etiqueta(clave)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Período inválido") from exc


def _vista(v: str) -> str:
    if v not in ("ejercicio", "campania"):
        raise HTTPException(status_code=422, detail="Vista inválida")
    return v


@router.get("/resultado")
async def get_resultado(vista: str = "ejercicio", moneda: str = "USD", desde: str | None = None,
                        hasta: str | None = None, establecimiento: int | None = None) -> dict:
    vista = _vista(vista)
    actual = periodos.anio_inicio(date.today(), vista)
    a1 = _anio(hasta, actual)
    a0 = _anio(desde, a1 - 4)
    if a0 > a1 or a1 - a0 > 15:
        raise HTTPException(status_code=422, detail="Rango de períodos inválido (máximo 16)")
    if moneda not in ("USD", "ARS"):
        raise HTTPException(status_code=422, detail="Moneda inválida")
    return await run_in_threadpool(resultado.resultado, a0, a1, vista, moneda, establecimiento)


@router.get("/resultado/detalle")
async def get_detalle(grupo: str, rubro: str, periodo: str, vista: str = "ejercicio",
                      establecimiento: int | None = None) -> dict:
    return {"items": await run_in_threadpool(resultado.detalle, grupo, rubro, _anio(periodo, 0), _vista(vista),
                                             establecimiento)}


@router.get("/superficie")
async def get_superficie(periodo: str | None = Query(None), vista: str = "ejercicio") -> dict:
    vista = _vista(vista)
    return await run_in_threadpool(superficie.superficie, _anio(periodo, periodos.anio_inicio(date.today(), vista)), vista)


@router.post("/resultado/recalcular", dependencies=[Depends(exigir_admin)])
async def recalcular() -> dict:
    """Vacía el cálculo guardado de forrajes (cuando se cargaron órdenes o compras de cultivos ganaderos)."""
    costos.invalidar()
    return {"ok": True}


# ---------------------------------------------------------------- stock (US2)

def _dueno(v: str) -> str:
    if v not in ("propia", "terceros", "todos"):
        raise HTTPException(status_code=422, detail="Dueño inválido")
    return v


@router.get("/stock")
async def get_stock(fecha: date | None = None, establecimiento: int | None = None, dueno: str = "todos") -> dict:
    return await run_in_threadpool(stock.stock, fecha or date.today(), establecimiento, _dueno(dueno))


@router.get("/movimientos")
async def get_movimientos(desde: date | None = None, hasta: date | None = None, tipo: str | None = None,
                          categoria: int | None = None, establecimiento: int | None = None) -> dict:
    return {"items": await run_in_threadpool(stock.movimientos, desde, hasta, tipo, categoria, establecimiento)}


@router.get("/categorias")
async def get_categorias() -> dict:
    from src.db.connection import fetch_all

    return {"items": await run_in_threadpool(fetch_all, "SELECT IdCategoria id, Nombre nombre FROM dbo.GanCategoria "
                                             "WHERE Activo = 1 ORDER BY Orden")}


class MovimientoIn(BaseModel):
    fecha: date
    tipo: str
    categoria: int
    categoriaDestino: int | None = None
    cabezas: int
    kg: float | None = None
    dueno: int | None = None
    establecimiento: int
    establecimientoDestino: int | None = None
    causa: str | None = None
    motivo: str | None = None
    confirmar: bool = False


@router.post("/movimientos", status_code=201, dependencies=[Depends(exigir_admin)])
async def post_movimiento(body: MovimientoIn, request: Request) -> dict:
    d = body.model_dump()
    try:
        i = await run_in_threadpool(stock.registrar_movimiento, d, usuario_actual(request), body.confirmar)
        controles.invalidar()
    except stock.MotivoFaltante as exc:
        raise HTTPException(status_code=422, detail="El ajuste de recuento necesita un motivo") from exc
    except stock.StockNegativo as exc:
        raise HTTPException(status_code=409, detail={"mensaje": "La existencia quedaría negativa", "faltantes": exc.faltantes}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"id": i}


class AnularIn(BaseModel):
    motivo: str


@router.post("/movimientos/{id_movimiento}/anular", dependencies=[Depends(exigir_admin)])
async def anular(id_movimiento: int, body: AnularIn) -> dict:
    try:
        await run_in_threadpool(stock.anular_movimiento, id_movimiento, body.motivo)
        controles.invalidar()
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except stock.MotivoFaltante as exc:
        raise HTTPException(status_code=422, detail="Indicá el motivo") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True}


@router.get("/recuentos")
async def get_recuentos() -> dict:
    return {"items": await run_in_threadpool(stock.recuentos)}


class RecuentoDetalleIn(BaseModel):
    categoria: int
    dueno: int | None = None
    cabezas: int
    kgPromedio: float | None = None


class RecuentoIn(BaseModel):
    fecha: date
    establecimiento: int
    origen: str = "Recuento"
    observaciones: str | None = None
    detalle: list[RecuentoDetalleIn]


@router.post("/recuentos", status_code=201, dependencies=[Depends(exigir_admin)])
async def post_recuento(body: RecuentoIn, request: Request) -> dict:
    if body.origen not in ("Recuento", "Acta", "Cierre", "Planilla"):
        raise HTTPException(status_code=422, detail="Origen inválido")
    try:
        r = await run_in_threadpool(stock.registrar_recuento, body.model_dump(), usuario_actual(request))
        controles.invalidar()
        return r
    except stock.MotivoFaltante as exc:
        raise HTTPException(status_code=422, detail="El recuento no coincide con la existencia: indicá el motivo") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/reservas")
async def get_reservas(fecha: date | None = None) -> dict:
    return await run_in_threadpool(reservas.reservas, fecha)


class ConsumoReservaIn(BaseModel):
    fecha: date
    porcentaje: float
    motivo: str | None = None


@router.post("/reservas/{id_reserva}/consumos", status_code=201, dependencies=[Depends(exigir_admin)])
async def post_consumo_reserva(id_reserva: int, body: ConsumoReservaIn, request: Request) -> dict:
    try:
        await run_in_threadpool(reservas.registrar_consumo, id_reserva, body.fecha, body.porcentaje, body.motivo,
                                usuario_actual(request))
        controles.invalidar()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True}


@router.get("/controles")
async def get_controles() -> dict:
    return await run_in_threadpool(controles.resultado)


@router.post("/controles/correr")
async def correr_controles() -> dict:
    return await run_in_threadpool(controles.correr)


class AceptarControlIn(BaseModel):
    tipo: str
    clave: str
    motivo: str


@router.post("/controles/aceptar", dependencies=[Depends(exigir_admin)])
async def aceptar_control(body: AceptarControlIn, request: Request) -> dict:
    try:
        await run_in_threadpool(controles.aceptar, body.tipo, body.clave, body.motivo, usuario_actual(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True}


@router.post("/controles/aceptados/{id_aceptado}/quitar", dependencies=[Depends(exigir_admin)])
async def quitar_aceptado(id_aceptado: int) -> dict:
    await run_in_threadpool(controles.quitar, id_aceptado)
    return {"ok": True}


@router.get("/configuracion")
async def get_configuracion() -> dict:
    return {"secciones": configuracion.todas()}


def _seccion(nombre: str) -> str:
    if nombre not in configuracion.SECCIONES:
        raise HTTPException(status_code=404, detail="Sección inexistente")
    return nombre


@router.get("/configuracion/{seccion}")
async def get_configuracion_seccion(seccion: str) -> dict:
    return await run_in_threadpool(configuracion.seccion, _seccion(seccion))


class ConfiguracionIn(BaseModel):
    id: int | None = None
    valores: dict


@router.put("/configuracion/{seccion}", dependencies=[Depends(exigir_admin)])
async def put_configuracion(seccion: str, body: ConfiguracionIn, request: Request) -> dict:
    try:
        await run_in_threadpool(configuracion.guardar, _seccion(seccion), body.id, body.valores, usuario_actual(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True}


@router.delete("/configuracion/{seccion}/{id_fila}", dependencies=[Depends(exigir_admin)])
async def delete_configuracion(seccion: str, id_fila: int) -> dict:
    try:
        await run_in_threadpool(configuracion.borrar, _seccion(seccion), id_fila)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True}


# ---------- Valuación al cierre (052 E2, US3, T059) ----------

def _ejercicio(anio: int) -> int:
    """El ejercicio va como su año de inicio (2025 = 2025/26): una barra en la ruta no viaja bien."""
    if not 2000 <= anio <= 2100:
        raise HTTPException(status_code=422, detail="Ejercicio inválido")
    return anio


@router.get("/cierre/{ejercicio}")
async def get_cierre(ejercicio: int) -> dict:
    """Borrador calculado, con la valuación vigente (si hay) para comparar."""
    anio = _ejercicio(ejercicio)
    b = await run_in_threadpool(valuacion.borrador_cierre, anio)
    vigente = await run_in_threadpool(valuacion.valuacion_confirmada, valuacion.fecha_cierre(anio))
    return {**b, "ejercicio": periodos.etiqueta(anio), "vigente": vigente}


@router.post("/cierre/{ejercicio}/precios/leer", dependencies=[Depends(exigir_admin)])
async def post_leer_precios(ejercicio: int, request: Request) -> dict:
    anio = _ejercicio(ejercicio)

    def insumos(fecha):
        """Insumos decisorios de la lectura: mapeo de fuentes y kg/cabeza por categoría (FR-024)."""
        from src.db.connection import fetch_all

        kg = {f["idCategoria"]: (f["kg"] / f["cabezas"]) for f in
              valuacion.agrupar_stock(stock.stock(fecha, None, "propia")["categorias"])}
        cats = {c["i"]: float(c["p"] or 0) for c in fetch_all("SELECT IdCategoria i, PesoTipicoKg p FROM dbo.GanCategoria")}
        mapas = precios_cierre.mapas_vigentes()
        return mapas, {m["idCategoria"]: kg.get(m["idCategoria"]) or cats.get(m["idCategoria"]) for m in mapas}

    def leer():
        from src.db.connection import ganaderia_transaction

        fecha = valuacion.fecha_cierre(anio)
        mapas, kg_mapa = insumos(fecha)
        firma = precios_cierre.firma_insumos(mapas, kg_mapa)
        lectura = precios_cierre.leer(fecha, mapas, kg_mapa)  # red: fuera del bloqueo
        with ganaderia_transaction("valuacion", anio):
            # FR-024: revalidar bajo el bloqueo los insumos usados antes de descargar, sin tocar la red.
            if precios_cierre.firma_insumos(*insumos(fecha)) != firma:
                raise ValueError("Cambió el stock o el mapeo de fuentes mientras se leían los precios. Volvé a leer.")
            return precios_cierre.guardar_lectura(anio, lectura, usuario_actual(request))

    try:
        return await run_in_threadpool(leer)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.put("/cierre/{ejercicio}/precios/{id_categoria}", dependencies=[Depends(exigir_admin)])
async def put_precio(ejercicio: int, id_categoria: int, request: Request, precioKg: float = Form(...),
                     fechaDato: date = Form(...), motivo: str | None = Form(None),
                     respaldo: UploadFile | None = File(None)) -> dict:
    """Corrección o alta manual de un precio de cierre (T054, TEC-014).

    Con un precio leído de la página alcanza el motivo; sin lectura previa el respaldo adjunto es obligatorio.
    """
    anio = _ejercicio(ejercicio)
    limite = 10 * 1024 * 1024
    contenido = await respaldo.read(limite + 1) if respaldo is not None else None
    nombre = respaldo.filename if respaldo is not None else None
    if respaldo is not None:
        await respaldo.close()
    if contenido is not None and len(contenido) > limite:
        # Se leyó límite+1: si sobrepasa, el contenido quedaría truncado. No se persiste a medias.
        raise HTTPException(status_code=422, detail="El respaldo supera el máximo de 10 MB.")

    def corregir():
        from src.db.connection import ganaderia_transaction

        with ganaderia_transaction("valuacion", anio):
            precios_cierre.corregir_precio(anio, id_categoria, precioKg, fechaDato, motivo, contenido, nombre,
                                           usuario_actual(request))

    try:
        await run_in_threadpool(corregir)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True}


class ConfirmarCierreIn(BaseModel):
    huellaStock: str


@router.post("/cierre/{ejercicio}/confirmar", dependencies=[Depends(exigir_admin)])
async def post_confirmar_cierre(ejercicio: int, body: ConfirmarCierreIn, request: Request) -> dict:
    anio = _ejercicio(ejercicio)
    try:
        r = await run_in_threadpool(valuacion.confirmar_cierre, anio, body.huellaStock, usuario_actual(request))
    except valuacion.CierreDesactualizado as exc:
        raise HTTPException(status_code=409, detail={"mensaje": str(exc), "diferencias": exc.diferencias}) from exc
    except valuacion.YaConfirmada as exc:
        raise HTTPException(status_code=409, detail={"mensaje": str(exc), "diferencias": []}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    controles.invalidar()
    costos.invalidar()
    return r
