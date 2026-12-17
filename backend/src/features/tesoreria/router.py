"""Tesoreria endpoints. GET only for consultas (FR-010).

`POST /api/tesoreria/excel/validar` never persists anything in SQL Server —
it only validates and previews an uploaded file in memory (FR-008).
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, HTTPException, Query, Response, UploadFile
from starlette.concurrency import run_in_threadpool

from src.db.pagination import normalize_pagination
from src.features.conciliacion_tesoreria import repository as conciliacion_repository
from src.features.tesoreria import confirmacion_carga, estado_resolucion, extractos_pdf, excel_import, exportacion, matching, repository
from src.features.tesoreria.schemas import (
    MEDIOS,
    CargasResponse,
    ExcelConfirmacionResponse,
    ExcelPrevisualizacionConfirmacionResponse,
    ExcelValidacionResponse,
    LineaResumenTarjeta,
    MediosResponse,
    MovimientoBNA,
    MovimientoGalicia,
    MovimientoMercadoLibre,
    MovimientosResponse,
    PagoEfectivo,
    ReferenciaOrigen,
    ValorPropio,
    ValorRecibido,
)

router = APIRouter(prefix="/api/tesoreria", tags=["tesoreria"])

_MODEL_BY_MEDIO = {
    "bna": MovimientoBNA,
    "galicia": MovimientoGalicia,
    "mercado-libre": MovimientoMercadoLibre,
    "efectivo": PagoEfectivo,
    "valores-propios": ValorPropio,
    "valores-recibidos": ValorRecibido,
    "tarjetas": LineaResumenTarjeta,
}


def _validate_medio(medio: str) -> None:
    if medio not in MEDIOS:
        raise HTTPException(status_code=404, detail="Medio de tesoreria desconocido")


@router.get("/medios", response_model=MediosResponse)
async def list_medios() -> MediosResponse:
    return MediosResponse(medios=list(MEDIOS))


@router.get("/inversiones")
async def inversiones() -> dict:
    """Plazos fijos y FCI Fima: cartera, rendimiento por ejercicio (01/04–31/03) y excepciones (19/11/2026, solo lectura)."""
    from src.features.tesoreria import inversiones as iv

    return await run_in_threadpool(iv.resumen)


@router.get("/{medio}/resumen")
async def resumen_medio(medio: str) -> dict:
    """Saldo, pendientes de conciliar y último extracto del medio (19/11/2026)."""
    _validate_medio(medio)
    return await run_in_threadpool(repository.resumen, medio)


@router.get("/{medio}/movimientos", response_model=MovimientosResponse)
async def list_movimientos(
    medio: str,
    fechaDesde: date | None = Query(default=None),
    fechaHasta: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    pageSize: int = Query(default=50, ge=1, le=200),
    estado: str | None = Query(default=None, pattern="^pendientes$"),
    q: str | None = Query(default=None, max_length=80),
    orden: str = Query(default="desc", pattern="^(asc|desc)$"),
) -> MovimientosResponse:
    _validate_medio(medio)
    norm_page, norm_page_size = normalize_pagination(page, pageSize)
    if estado == "pendientes" and medio in conciliacion_repository.MEDIOS_SOPORTADOS:
        # 19/11/2026: solo lo que falta conciliar.
        ids = await run_in_threadpool(repository.ids_pendientes, medio, fechaDesde, fechaHasta, q)
        if orden == "asc":
            ids = ids[::-1]
        total = len(ids)
        inicio = (norm_page - 1) * norm_page_size
        rows = await run_in_threadpool(repository.get_movimientos_por_ids, medio, ids[inicio:inicio + norm_page_size])
    else:
        rows, total = await run_in_threadpool(
            repository.get_movimientos, medio, fechaDesde, fechaHasta, norm_page, norm_page_size, q, orden
        )
    if medio in conciliacion_repository.MEDIOS_SOPORTADOS:
        id_field = repository.MEDIOS_CONFIG[medio].id_field
        for row in rows:
            try:
                row["estadoConciliacion"] = await run_in_threadpool(estado_resolucion.esta_resuelto, medio, row[id_field])
            except ValueError:
                # No debe tumbar el listado completo por un movimiento
                # puntual que calcular_estado no pueda resolver (FR-009 es
                # una mejora visual, nunca condición para poder listar).
                row["estadoConciliacion"] = None
    model = _MODEL_BY_MEDIO[medio]
    return MovimientosResponse(
        items=[model(**row) for row in rows],
        page=norm_page,
        pageSize=norm_page_size,
        total=total,
    )


@router.get("/{medio}/movimientos/{id_movimiento}/referencia", response_model=ReferenciaOrigen)
async def get_referencia_origen(medio: str, id_movimiento: int) -> ReferenciaOrigen:
    _validate_medio(medio)
    resultado = await run_in_threadpool(matching.buscar_referencia, medio, id_movimiento)
    return ReferenciaOrigen(**resultado)


@router.post("/excel/validar", response_model=ExcelValidacionResponse)
async def validar_excel(archivo: UploadFile) -> ExcelValidacionResponse:
    contenido = await archivo.read()
    resultado = await run_in_threadpool(
        excel_import.validar_y_previsualizar, archivo.filename or "", contenido
    )
    return ExcelValidacionResponse(**resultado)


def _banco_de_medio_detectado(medio_detectado: str | None) -> str | None:
    if medio_detectado in confirmacion_carga.BANCOS:
        return medio_detectado
    return None


@router.post(
    "/excel/previsualizar-confirmacion",
    response_model=ExcelPrevisualizacionConfirmacionResponse,
)
async def previsualizar_confirmacion_excel(
    archivo: UploadFile,
) -> ExcelPrevisualizacionConfirmacionResponse:
    contenido = await archivo.read()
    preview = await run_in_threadpool(
        excel_import.validar_y_previsualizar, archivo.filename or "", contenido
    )
    banco = _banco_de_medio_detectado(preview.get("medioDetectado"))
    if not preview["valido"] or banco is None:
        return ExcelPrevisualizacionConfirmacionResponse(
            medioDetectado=preview.get("medioDetectado"),
            valido=False,
            errores=preview["errores"] or ["Formato no soportado para confirmación de carga"],
        )
    resultado = await run_in_threadpool(
        confirmacion_carga.previsualizar_confirmacion, banco, archivo.filename or "", contenido
    )
    return ExcelPrevisualizacionConfirmacionResponse(**resultado)


@router.post("/excel/confirmar", response_model=ExcelConfirmacionResponse)
async def confirmar_excel(archivo: UploadFile) -> ExcelConfirmacionResponse:
    contenido = await archivo.read()
    preview = await run_in_threadpool(
        excel_import.validar_y_previsualizar, archivo.filename or "", contenido
    )
    banco = _banco_de_medio_detectado(preview.get("medioDetectado"))
    if not preview["valido"] or banco is None:
        raise HTTPException(
            status_code=422,
            detail=preview["errores"] or ["Formato no soportado para confirmación de carga"],
        )
    resultado = await run_in_threadpool(
        confirmacion_carga.confirmar_carga, banco, archivo.filename or "", contenido
    )
    if not resultado["valido"]:
        raise HTTPException(status_code=422, detail=resultado["errores"])
    _actualizar_listados_en_segundo_plano()
    return ExcelConfirmacionResponse(**resultado)


async def _extracto_pdf(fn, archivo: UploadFile) -> dict:
    contenido = await archivo.read()
    if not contenido.startswith(b"%PDF"):
        raise HTTPException(status_code=422, detail=["El archivo no es un PDF."])
    try:
        return await run_in_threadpool(fn, archivo.filename or "extracto.pdf", contenido)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=exc.args[0]) from exc


@router.post("/extractos-pdf/previsualizar")
async def previsualizar_extracto_pdf(archivo: UploadFile) -> dict:
    """Resumen PDF de Galicia o del BNA: movimientos nuevos con su contacto propuesto (no escribe)."""
    return await _extracto_pdf(extractos_pdf.previsualizar, archivo)


@router.post("/extractos-pdf/confirmar")
async def confirmar_extracto_pdf(archivo: UploadFile) -> dict:
    resultado = await _extracto_pdf(extractos_pdf.confirmar, archivo)
    _actualizar_listados_en_segundo_plano()
    return resultado


# 18/11/2026: listados de conciliación para el Estudio (Dropbox/Giamigli de Bolivar SA/Bancos). Se regeneran solos
# después de cargar un extracto y se pueden actualizar a mano.
def _actualizar_listados_en_segundo_plano() -> None:
    import logging
    import threading

    from src.features.tesoreria import informes_tarjetas

    def correr():
        try:
            informes_tarjetas.actualizar_si_cambio()
        except Exception:  # noqa: BLE001
            logging.getLogger(__name__).exception("Listados de conciliación para el Estudio")

    threading.Thread(target=correr, name="listados-estudio", daemon=True).start()


@router.get("/listados-estudio")
async def listados_estudio_estado() -> list[dict]:
    from src.features.tesoreria import informes_tarjetas

    return await run_in_threadpool(informes_tarjetas.estado)


@router.post("/listados-estudio/actualizar")
async def listados_estudio_actualizar() -> list[dict]:
    from src.features.tesoreria import informes_tarjetas

    return await run_in_threadpool(informes_tarjetas.actualizar_todo)


@router.get("/cheques-entregados")
async def cheques_entregados(
    fechaDesde: date | None = Query(default=None),
    fechaHasta: date | None = Query(default=None),
    pendientes: bool = Query(default=False),
) -> dict:
    """056: Valores propios desde 2021 (eCheqs emitidos, endosos y cheques en papel), leídos de la carpeta."""
    from src.features.tesoreria import cheques_entregados as ce

    return await run_in_threadpool(ce.listar, fechaDesde, fechaHasta, pendientes)


@router.get("/valores-propios/exportar")
async def exportar_valores_propios(
    fechaDesde: date | None = Query(default=None),
    fechaHasta: date | None = Query(default=None),
) -> Response:
    contenido = await run_in_threadpool(exportacion.valores_propios_xlsx, fechaDesde, fechaHasta)
    return Response(
        content=contenido,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="valores-propios-{date.today().isoformat()}.xlsx"'
        },
    )


@router.get("/{medio}/cargas", response_model=CargasResponse)
async def list_cargas(medio: str) -> CargasResponse:
    if medio not in confirmacion_carga.BANCOS:
        raise HTTPException(status_code=404, detail="Este medio no tiene historial de cargas")
    rows = await run_in_threadpool(repository.listar_cargas, medio)
    return CargasResponse(items=rows)
