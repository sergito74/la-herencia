"""Resúmenes de tarjeta endpoints (Historia 1, 008-tarjetas). Todo
`POST`/`PUT`/`DELETE` escribe exclusivamente contra `WC`."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Header, HTTPException, Query, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from src.db.pagination import normalize_pagination
from src.features.tarjetas import repository as tarjetas_repository
from src.features.tarjetas_resumenes import reporte_conciliacion
from src.features.tarjetas_resumenes import importacion, repository, repository_locks
from src.features.tarjetas_resumenes.schemas import (
    AceptarExactasRequest,
    AceptarExactasResponse,
    CandidatosLineaResponse,
    CompraVinculada,
    ConciliacionPreviewResponse,
    ConciliarRepartoRequest,
    ConciliarRepartoResponse,
    DocumentoCandidato,
    LockRequest,
    LockResponse,
    PagoResumen,
    PendientesResponse,
    RepartoPropuestaRequest,
    RepartoPropuestaResponse,
    ResumenAltaRequest,
    ResumenDetalleResponse,
    ResumenEditRequest,
    ResumenesListResponse,
    ResumenListItem,
    SinDocumentoRequest,
    VincularCompraRequest,
    VincularLoteRequest,
    VincularPagoRequest,
)

router = APIRouter(prefix="/api/tarjetas-resumenes", tags=["tarjetas-resumenes"])


@router.get("", response_model=ResumenesListResponse)
async def list_resumenes(
    idTarjeta: int | None = Query(default=None),
    fechaCierreDesde: date | None = Query(default=None),
    fechaCierreHasta: date | None = Query(default=None),
    fechaVencimientoDesde: date | None = Query(default=None),
    fechaVencimientoHasta: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=50, ge=1, le=200),
) -> ResumenesListResponse:
    norm_page, norm_page_size = normalize_pagination(page, pageSize)
    rows, total = await run_in_threadpool(
        repository.search_resumenes,
        idTarjeta,
        fechaCierreDesde,
        fechaCierreHasta,
        fechaVencimientoDesde,
        fechaVencimientoHasta,
        norm_page,
        norm_page_size,
    )
    return ResumenesListResponse(
        items=[ResumenListItem(**row) for row in rows], page=norm_page, pageSize=norm_page_size, total=total
    )


def _cabecera_dict(body: ResumenAltaRequest) -> dict:
    return body.model_dump(exclude={"lineas"})


def _to_detalle_response(
    id_resumen: int, cabecera: dict, lineas_out: list[dict], warnings: list[str], pagos_out: list[dict] | None = None
) -> ResumenDetalleResponse:
    total = repository.calcular_total(cabecera, lineas_out)
    cabecera_sin_id = {k: v for k, v in cabecera.items() if k != "idResumen"}
    return ResumenDetalleResponse(
        idResumen=id_resumen,
        **repository.get_compensaciones(cabecera["idTarjeta"])[id_resumen],
        **cabecera_sin_id,
        totalCalculado=total,
        lineas=lineas_out,
        pagos=pagos_out or [],
        warnings=warnings,
    )


async def _warnings_duplicado(id_tarjeta: int, codigo: str, excluir_id_resumen: int | None = None) -> list[str]:
    """FR-012: advertencia no bloqueante — nunca rechaza el guardado."""
    duplicado = await run_in_threadpool(repository.hay_resumen_duplicado, id_tarjeta, codigo, excluir_id_resumen)
    if duplicado:
        return ["Ya existe un resumen con este código para esta tarjeta."]
    return []


@router.post("", response_model=ResumenDetalleResponse, status_code=201)
async def crear_resumen(body: ResumenAltaRequest) -> ResumenDetalleResponse:
    cabecera = _cabecera_dict(body)
    lineas = [linea.model_dump() for linea in body.lineas]

    # FR-012: chequear duplicado ANTES de insertar — después de crear, la
    # fila recién insertada calzaría con su propia búsqueda y el aviso se
    # dispararía siempre, incluso en la primera carga de un código nuevo.
    warnings = await _warnings_duplicado(body.idTarjeta, body.codigo)

    try:
        id_resumen = await run_in_threadpool(repository.create_resumen, cabecera, lineas)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=exc.args[0]) from exc

    await run_in_threadpool(repository.auto_vincular_compras, id_resumen)
    await run_in_threadpool(tarjetas_repository.auto_vincular_pago, id_resumen)
    lineas_out = await run_in_threadpool(repository.get_lineas, id_resumen)
    pagos_out = await run_in_threadpool(repository.get_pagos, id_resumen)
    return await run_in_threadpool(_to_detalle_response, id_resumen, cabecera, lineas_out, warnings, pagos_out)


@router.post("/previsualizar-pdf", response_model=ResumenAltaRequest)
async def previsualizar_pdf(archivo: UploadFile) -> ResumenAltaRequest:
    limite = 10 * 1024 * 1024
    contenido = await archivo.read(limite + 1)
    if len(contenido) > limite:
        raise HTTPException(status_code=413, detail="El PDF supera los 10 MB.")
    if not contenido.startswith(b"%PDF-"):
        raise HTTPException(status_code=422, detail="Elegí el PDF original del resumen.")
    try:
        return await run_in_threadpool(importacion.previsualizar_pdf, contenido)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/{id_resumen}/lock", response_model=LockResponse)
async def adquirir_lock_resumen(id_resumen: int, body: LockRequest) -> LockResponse:
    try:
        lock = await run_in_threadpool(repository_locks.adquirir_lock, id_resumen, body.lockToken, body.force)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if lock is None:
        raise HTTPException(status_code=409, detail="El resumen está siendo editado.")
    return LockResponse(idResumen=lock.id_resumen, lockToken=lock.lock_token, expiresAt=lock.expires_at)


@router.delete("/{id_resumen}/lock", status_code=204)
async def liberar_lock_resumen(id_resumen: int, x_lock_token: str = Header(...)) -> None:
    liberado = await run_in_threadpool(repository_locks.liberar_lock, id_resumen, x_lock_token)
    if not liberado:
        raise HTTPException(status_code=409, detail="El bloqueo pertenece a otra sesión de edición.")


@router.put("/{id_resumen}", response_model=ResumenDetalleResponse)
async def editar_resumen(id_resumen: int, body: ResumenEditRequest, x_lock_token: str = Header(...)) -> ResumenDetalleResponse:
    if await run_in_threadpool(repository.get_resumen_detalle, id_resumen) is None:
        raise HTTPException(status_code=404, detail="Resumen no encontrado")

    vigente = await run_in_threadpool(repository_locks.verificar_lock, id_resumen, x_lock_token)
    if not vigente:
        raise HTTPException(status_code=409, detail="El resumen está siendo editado por otra sesión.")

    cabecera = _cabecera_dict(body)
    lineas = [linea.model_dump() for linea in body.lineas]

    try:
        await run_in_threadpool(repository.update_resumen, id_resumen, cabecera, lineas)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=exc.args[0]) from exc

    # Las líneas se recrean de punta a punta en cada edición (mismo
    # criterio "PUT reemplaza todo" que el resto de la app) — se
    # reintenta el auto-vínculo por si alguna línea nueva matchea.
    await run_in_threadpool(repository.auto_vincular_compras, id_resumen)
    await run_in_threadpool(tarjetas_repository.auto_vincular_pago, id_resumen)
    lineas_out = await run_in_threadpool(repository.get_lineas, id_resumen)
    pagos_out = await run_in_threadpool(repository.get_pagos, id_resumen)
    warnings = await _warnings_duplicado(body.idTarjeta, body.codigo, id_resumen)
    return await run_in_threadpool(_to_detalle_response, id_resumen, cabecera, lineas_out, warnings, pagos_out)


@router.delete("/{id_resumen}", status_code=204)
async def eliminar_resumen(id_resumen: int, x_lock_token: str = Header(...)) -> None:
    if await run_in_threadpool(repository.get_resumen_detalle, id_resumen) is None:
        raise HTTPException(status_code=404, detail="Resumen no encontrado")

    vigente = await run_in_threadpool(repository_locks.verificar_lock, id_resumen, x_lock_token)
    if not vigente:
        raise HTTPException(status_code=409, detail="El resumen está siendo editado por otra sesión.")

    await run_in_threadpool(repository.delete_resumen, id_resumen)


@router.get("/reporte-conciliacion")
async def reporte_conciliacion_xlsx(
    idTarjeta: int | None = None,
    fechaCierreDesde: date | None = None,
    fechaCierreHasta: date | None = None,
) -> Response:
    """Planilla (.xlsx) con las conciliaciones de los resúmenes, para el Estudio
    Contable. Filtra por tarjeta y por fecha de cierre del resumen."""
    contenido = await run_in_threadpool(
        reporte_conciliacion.generar_xlsx, idTarjeta, fechaCierreDesde, fechaCierreHasta
    )
    nombre = f"conciliacion-tarjetas-{date.today().isoformat()}.xlsx"
    return Response(
        content=contenido,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nombre}"'},
    )


@router.get("/pendientes", response_model=PendientesResponse)
async def listar_pendientes(
    idTarjeta: int | None = None,
    proveedor: str | None = None,
    fechaCierreDesde: date | None = None,
    fechaCierreHasta: date | None = None,
    soloConSugerencia: bool = False,
    page: int = 1,
    pageSize: int = 25,
) -> PendientesResponse:
    """Bandeja de conciliación: líneas de consumo sin documentos vinculados ni
    resolución manual, las que tienen sugerencia exacta primero."""
    page, pageSize = normalize_pagination(page, pageSize)
    items = await run_in_threadpool(
        repository.get_pendientes, idTarjeta, proveedor, fechaCierreDesde, fechaCierreHasta
    )
    con_sugerencia = sum(1 for i in items if i["sugerencia"])
    if soloConSugerencia:
        items = [i for i in items if i["sugerencia"]]
    inicio = (page - 1) * pageSize
    return PendientesResponse(
        items=items[inicio : inicio + pageSize],
        page=page,
        pageSize=pageSize,
        total=len(items),
        totalConSugerencia=con_sugerencia,
    )


@router.get("/pendientes/exactas")
async def previsualizar_exactas() -> list[dict]:
    """Vista previa de lo que haría "Aceptar sugerencias exactas": solo
    combinaciones únicas, en pesos, sin documentos compartidos con otra línea."""
    propuestas = await run_in_threadpool(repository.get_exactas_propuestas)
    return [
        {
            "idLineaConsumo": p["idLineaConsumo"],
            "resumenCodigo": p["resumenCodigo"],
            "tarjeta": p["tarjeta"],
            "fechaCompra": p["fechaCompra"],
            "detalle": p["detalle"],
            "proveedor": p["proveedor"],
            "importe": p["importe"],
            "documentos": p["sugerencia"]["documentos"],
        }
        for p in propuestas
    ]


@router.post("/pendientes/aceptar-exactas", response_model=AceptarExactasResponse)
async def aceptar_exactas(body: AceptarExactasRequest) -> AceptarExactasResponse:
    data = await run_in_threadpool(repository.aceptar_exactas, body.idsLineas)
    return AceptarExactasResponse(**data)


@router.get("/documentos-buscar", response_model=list[DocumentoCandidato])
async def buscar_documentos(q: str = Query(min_length=2)) -> list[DocumentoCandidato]:
    """Documentos por proveedor o número, para sumar a una conciliación
    documentos de otros proveedores."""
    rows = await run_in_threadpool(repository.buscar_documentos, q)
    return [DocumentoCandidato(**r) for r in rows]


@router.post("/lineas/reparto-propuesta", response_model=RepartoPropuestaResponse)
async def proponer_reparto(body: RepartoPropuestaRequest) -> RepartoPropuestaResponse:
    try:
        data = await run_in_threadpool(repository.proponer_reparto, body.idsLineas, body.idsCompra)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=exc.args[0]) from exc
    return RepartoPropuestaResponse(**data)


@router.post("/lineas/conciliar-reparto", response_model=ConciliarRepartoResponse, status_code=201)
async def conciliar_reparto(body: ConciliarRepartoRequest) -> ConciliarRepartoResponse:
    try:
        data = await run_in_threadpool(
            repository.conciliar_reparto,
            [i.model_dump() for i in body.reparto],
            body.aceptarDiferencia.model_dump() if body.aceptarDiferencia else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=exc.args[0]) from exc
    return ConciliarRepartoResponse(**data)


@router.post("/lineas/{id_linea_consumo}/sin-documento", status_code=204)
async def marcar_sin_documento(id_linea_consumo: int, body: SinDocumentoRequest) -> None:
    try:
        await run_in_threadpool(repository.marcar_sin_documento, id_linea_consumo, body.motivo, body.detalle)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=exc.args[0]) from exc


@router.delete("/lineas/{id_linea_consumo}/estado", status_code=204)
async def quitar_estado_linea(id_linea_consumo: int) -> None:
    await run_in_threadpool(repository.quitar_estado, id_linea_consumo)


@router.get("/{id_resumen}", response_model=ResumenDetalleResponse)
async def get_resumen_detalle(id_resumen: int) -> ResumenDetalleResponse:
    cabecera = await run_in_threadpool(repository.get_resumen_detalle, id_resumen)
    if cabecera is None:
        raise HTTPException(status_code=404, detail="Resumen no encontrado")
    # Resuelve automáticamente los resúmenes históricos (migrados antes de
    # que existiera este mecanismo) la primera vez que se consultan — sin
    # esto, los ~1600 resúmenes ya cargados quedarían sin vincular hasta
    # que alguien los edite (feedback 2026-09-19, puntos 4 y 6).
    await run_in_threadpool(repository.auto_vincular_compras, id_resumen)
    await run_in_threadpool(tarjetas_repository.auto_vincular_pago, id_resumen)
    lineas_out = await run_in_threadpool(repository.get_lineas, id_resumen)
    pagos_out = await run_in_threadpool(repository.get_pagos, id_resumen)
    return await run_in_threadpool(_to_detalle_response, id_resumen, cabecera, lineas_out, [], pagos_out)


# --- Punto 4 del feedback (2026-09-19): vínculo línea de consumo -> Compras reales ---


def _status_code_vinculo(detail) -> int:
    # 025-conciliacion-tarjetas-impuestos, FR-005/FR-009: un saldo pendiente
    # excedido es un conflicto de estado (409), no un pedido mal formado.
    texto = " ".join(detail) if isinstance(detail, list) else str(detail)
    return 409 if "saldo pendiente" in texto else 400


@router.post("/lineas/{id_linea_consumo}/compras", response_model=CompraVinculada, status_code=201)
async def vincular_compra_a_linea(id_linea_consumo: int, body: VincularCompraRequest) -> CompraVinculada:
    try:
        id_vinculo = await run_in_threadpool(
            repository.vincular_compra, id_linea_consumo, body.idCompra, body.importeImputado, body.idImpuesto
        )
    except ValueError as exc:
        raise HTTPException(status_code=_status_code_vinculo(exc.args[0]), detail=exc.args[0]) from exc
    vinculos = await run_in_threadpool(repository.get_compras_vinculadas, id_linea_consumo)
    for v in vinculos:
        if v["idVinculo"] == id_vinculo:
            return CompraVinculada(**v)
    raise HTTPException(status_code=500, detail="No se pudo leer el vínculo recién creado")


@router.get("/lineas/{id_linea_consumo}/candidatos", response_model=CandidatosLineaResponse)
async def get_candidatos_linea(id_linea_consumo: int) -> CandidatosLineaResponse:
    """Documentos del proveedor de la línea (pesificados) y combinaciones de
    ellos que la concilian — ver `conciliacion_documentos`."""
    data = await run_in_threadpool(repository.get_candidatos_linea, id_linea_consumo)
    if data is None:
        raise HTTPException(status_code=404, detail="Línea de consumo no encontrada")
    return CandidatosLineaResponse(**data)


@router.get("/lineas/{id_linea_consumo}/conciliacion", response_model=ConciliacionPreviewResponse)
async def previsualizar_conciliacion(
    id_linea_consumo: int,
    idsCompra: list[int] = Query(default=[]),
    idsImpuesto: list[int] = Query(default=[]),
) -> ConciliacionPreviewResponse:
    if not idsCompra and not idsImpuesto:
        raise HTTPException(status_code=400, detail=["Elegí al menos un documento."])
    try:
        data = await run_in_threadpool(repository.calcular_conciliacion, id_linea_consumo, idsCompra, idsImpuesto)
    except ValueError as exc:
        raise HTTPException(status_code=_status_code_vinculo(exc.args[0]), detail=exc.args[0]) from exc
    return ConciliacionPreviewResponse(**data)


@router.post("/lineas/{id_linea_consumo}/compras/lote", response_model=list[CompraVinculada], status_code=201)
async def vincular_compras_lote(id_linea_consumo: int, body: VincularLoteRequest) -> list[CompraVinculada]:
    """Vincula varios documentos (Factura/NC/ND de Compras, y/o desde
    025-conciliacion-tarjetas-impuestos pagos de Impuestos) a la línea de
    una sola vez, repartiendo su importe entre ellos (pesificando los que
    están en dólares)."""
    try:
        vinculos = await run_in_threadpool(
            repository.vincular_compras_lote,
            id_linea_consumo,
            body.idsCompra,
            body.aceptarDiferencia.model_dump() if body.aceptarDiferencia else None,
            body.idsImpuesto,
        )
    except ValueError as exc:
        raise HTTPException(status_code=_status_code_vinculo(exc.args[0]), detail=exc.args[0]) from exc
    return [CompraVinculada(**v) for v in vinculos]


@router.delete("/lineas/{id_linea_consumo}/compras/{id_vinculo}", status_code=204)
async def quitar_vinculo_compra(id_linea_consumo: int, id_vinculo: int) -> None:
    await run_in_threadpool(repository.quitar_vinculo_compra, id_vinculo)


# --- Punto 6 del feedback (2026-09-19): pagos de un resumen ---


@router.get("/{id_resumen}/pagos", response_model=list[PagoResumen])
async def get_pagos_resumen(id_resumen: int) -> list[PagoResumen]:
    rows = await run_in_threadpool(repository.get_pagos, id_resumen)
    return [PagoResumen(**row) for row in rows]


@router.post("/{id_resumen}/pagos", response_model=PagoResumen, status_code=201)
async def registrar_pago_resumen(id_resumen: int, body: VincularPagoRequest) -> PagoResumen:
    id_pago = await run_in_threadpool(
        repository.registrar_pago, id_resumen, body.fecha, body.importe, body.origen, body.idMovimientoOrigen
    )
    rows = await run_in_threadpool(repository.get_pagos, id_resumen)
    for row in rows:
        if row["idPago"] == id_pago:
            return PagoResumen(**row)
    raise HTTPException(status_code=500, detail="No se pudo leer el pago recién creado")


@router.delete("/{id_resumen}/pagos/{id_pago}", status_code=204)
async def eliminar_pago_resumen(id_resumen: int, id_pago: int) -> None:
    await run_in_threadpool(repository.eliminar_pago, id_pago)
