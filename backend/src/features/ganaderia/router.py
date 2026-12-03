"""Endpoints del Módulo Ganadero (052). Contrato: specs/052-modulo-ganadero/contracts/api-ganaderia.md."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Query, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from src.features.boveda.router import exigir_admin, usuario_actual
from src.features.ganaderia import (agenda, conciliacion, configuracion, controles, costos, jornadas, muestras,
                                    notificaciones, periodos, plantilla, precios_cierre, presupuesto, reservas,
                                    resultado, sanidad, stock, superficie, tablero, valuacion, veterinaria)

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


@router.get("/conciliacion-flujo")
async def get_conciliacion_flujo(ejercicio: str | None = None, moneda: str = "ARS") -> dict:
    """052 E2 FR-023 (T079): conciliación resultado ganadero ↔ flujo neto del centro Ganadería (reparto aproximado)."""
    try:
        anio = conciliacion.parsear_ejercicio(ejercicio)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if moneda not in ("ARS", "USD"):
        raise HTTPException(status_code=422, detail="Moneda inválida")
    return await run_in_threadpool(conciliacion.conciliacion_flujo, anio, moneda)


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


@router.get("/establecimientos")
async def get_establecimientos() -> dict:
    from src.db.connection import fetch_all

    return {"items": await run_in_threadpool(fetch_all, "SELECT Id id, Establecimiento nombre "
                                             "FROM dbo.Establecimientos ORDER BY Id")}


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


def exigir_admin_o_campo(request: Request) -> None:
    """052 FR-017 / T083: habilita el recuento de hacienda para Administrador y Campo (Sierra)."""
    payload = getattr(request.state, "usuario", None) or {}
    if payload.get("rol") not in ("Administrador", "Campo"):
        raise HTTPException(status_code=403, detail="Esta acción está habilitada para administración o carga de campo.")


def exigir_admin_o_veterinario(request: Request) -> None:
    """053: la validación clínica de la agenda (prevista → validada) es del veterinario (Miguel) o del admin.
    La carga de campo prepara/reprograma/cierra, pero no valida el contenido sanitario (FR-002)."""
    payload = getattr(request.state, "usuario", None) or {}
    if payload.get("rol") not in ("Administrador", "Veterinario"):
        raise HTTPException(status_code=403,
                            detail="La validación clínica está habilitada para el veterinario o administración.")


def exigir_admin_campo_o_veterinario(request: Request) -> None:
    """053: volver una tarea a «pendiente» (edge «cambio clínico») lo puede hacer cualquiera de los tres roles
    operativos de la agenda; la decisión vuelve luego al veterinario."""
    payload = getattr(request.state, "usuario", None) or {}
    if payload.get("rol") not in ("Administrador", "Campo", "Veterinario"):
        raise HTTPException(status_code=403, detail="Esta acción está habilitada para los roles de la agenda.")


@router.post("/recuentos", status_code=201, dependencies=[Depends(exigir_admin_o_campo)])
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


# ---------- Sanidad (052 E2, US4, T064/T065/T067) ----------

@router.get("/sanidad/productos")
async def get_productos_sanitarios() -> dict:
    return {"items": await run_in_threadpool(sanidad.productos),
            "tipos": list(sanidad.TIPOS)}


class ProductoSanitarioIn(BaseModel):
    tipo: str
    dosisPorCabeza: float
    unidadDosis: str
    carenciaDias: int | None = None
    fuenteCarencia: str | None = None


@router.put("/sanidad/productos/{id_producto}", dependencies=[Depends(exigir_admin)])
async def put_producto_sanitario(id_producto: int, body: ProductoSanitarioIn, request: Request) -> dict:
    try:
        await run_in_threadpool(sanidad.guardar_producto, id_producto, body.model_dump(), usuario_actual(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    controles.invalidar()
    return {"ok": True}


@router.get("/sanidad/frascos")
async def get_frascos(incluirAnulados: bool = False) -> dict:
    return {"items": await run_in_threadpool(sanidad.frascos, incluirAnulados)}


class FrascoIn(BaseModel):
    idProducto: int
    serie: str
    nroSenasa: str | None = None
    vencimiento: date
    dosisIniciales: float
    idRemitoDetalle: int | None = None


@router.post("/sanidad/frascos", status_code=201)
async def post_frasco(body: FrascoIn, request: Request) -> dict:
    try:
        i = await run_in_threadpool(sanidad.crear_frasco, body.model_dump(), usuario_actual(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"idFrasco": i}


# ---------- Plan sanitario y campañas oficiales (052 E2, US4, T066) ----------

@router.get("/sanidad/plan/{ejercicio}", dependencies=[Depends(exigir_admin)])
async def get_plan_sanitario(ejercicio: int) -> dict:
    anio = _ejercicio(ejercicio)
    return {"ejercicio": periodos.etiqueta(anio),
            "renglones": await run_in_threadpool(sanidad.plan, anio),
            "campanias": await run_in_threadpool(sanidad.campanias, anio),
            "periodos": list(sanidad.PERIODOS_CAMPANIA)}


class PlanRenglonIn(BaseModel):
    idCategoria: int
    mes: int
    idProducto: int
    dosisPorCabeza: float
    obligatoria: bool = False


class CampaniaOficialIn(BaseModel):
    periodo: str
    desde: date
    hasta: date


class PlanSanitarioIn(BaseModel):
    renglones: list[PlanRenglonIn] = []
    campanias: list[CampaniaOficialIn] = []


@router.put("/sanidad/plan/{ejercicio}", dependencies=[Depends(exigir_admin)])
async def put_plan_sanitario(ejercicio: int, body: PlanSanitarioIn, request: Request) -> dict:
    anio = _ejercicio(ejercicio)
    try:
        r = await run_in_threadpool(sanidad.guardar_plan, anio, body.model_dump(), usuario_actual(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    controles.invalidar()
    return r


@router.post("/sanidad/plan/{ejercicio}/importar", dependencies=[Depends(exigir_admin)])
async def post_importar_plan(ejercicio: int, request: Request, archivo: UploadFile = File(...),
                             confirmar: bool = Form(False)) -> dict:
    """Importa el Plan Sanitario Valorizado (T066). Sin `confirmar`, es la vista previa y no escribe."""
    anio = _ejercicio(ejercicio)
    contenido = await archivo.read()
    try:
        r = await run_in_threadpool(sanidad.importar_plan, anio, contenido, archivo.filename,
                                    usuario_actual(request), confirmar)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if confirmar:
        controles.invalidar()
    return r


@router.get("/sanidad/requerimiento")
async def get_requerimiento_sanitario(ejercicio: int | None = None, campania: str | None = None) -> dict:
    """T069 (FR-025): dosis necesarias = stock × plan − dosis vigentes. `campania` (otoño/primavera) es opcional;
    sin `ejercicio` se toma el del día."""
    anio = _ejercicio(ejercicio) if ejercicio is not None else periodos.anio_inicio(date.today())
    try:
        return await run_in_threadpool(sanidad.requerimiento, anio, campania)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/sanidad/avisos")
async def get_avisos_sanitarios(ejercicio: int | None = None) -> dict:
    """T069 (FR-025): frascos vencidos/por vencer, campaña oficial próxima/atrasada, productos sin carencia y
    recuperos a facturar. Sin `ejercicio` se toma el del día."""
    anio = _ejercicio(ejercicio) if ejercicio is not None else None
    return await run_in_threadpool(sanidad.avisos, anio)


class AplicacionDetalleIn(BaseModel):
    categoria: int
    dueno: str
    cabezas: int
    dosisPropia: bool = False


class AplicacionIn(BaseModel):
    fecha: date
    establecimiento: int
    idFrasco: int
    detalle: list[AplicacionDetalleIn]
    motivoVencido: str | None = None
    nota: str | None = None
    confirmar: bool = False


@router.get("/sanidad/aplicaciones")
async def get_aplicaciones_sanitarias(incluirAnuladas: bool = False, soloSinCarencia: bool = False) -> dict:
    """TEC-030: lista aplicaciones con su plazo de retiro y fuente registrados; permite filtrar las sin carencia."""
    return {"items": await run_in_threadpool(sanidad.aplicaciones, incluirAnuladas, soloSinCarencia)}


@router.post("/sanidad/aplicaciones", status_code=201)
async def post_aplicacion(body: AplicacionIn, request: Request) -> dict:
    datos = body.model_dump()
    try:
        r = await run_in_threadpool(sanidad.registrar_aplicacion, datos, usuario_actual(request), body.confirmar)
    except sanidad.FrascoVencido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except sanidad.SinStockOConfirmar as exc:
        raise HTTPException(status_code=409, detail={"mensaje": str(exc), "faltantes": exc.faltantes}) from exc
    except sanidad.ConfiguracionSanitariaInvalida as exc:
        raise HTTPException(status_code=409, detail={"mensaje": str(exc)}) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    controles.invalidar()
    return r


class CorregirCarenciaIn(BaseModel):
    carenciaDias: int
    fuenteCarencia: str
    motivo: str


@router.put("/sanidad/aplicaciones/{id_aplicacion}/carencia", dependencies=[Depends(exigir_admin)])
async def put_corregir_carencia_aplicacion(id_aplicacion: int, body: CorregirCarenciaIn, request: Request) -> dict:
    """TEC-030: corrección administrativa explícita del plazo de retiro de una aplicación con trazabilidad."""
    try:
        r = await run_in_threadpool(
            sanidad.corregir_carencia_aplicacion,
            id_aplicacion,
            body.carenciaDias,
            body.fuenteCarencia,
            body.motivo,
            usuario_actual(request),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    controles.invalidar()
    return r


@router.get("/sanidad/aplicaciones/{id_aplicacion}/carencia/historial")
async def get_historial_carencia_aplicacion(id_aplicacion: int) -> dict:
    """TEC-030: historial de correcciones del plazo de retiro de una aplicación."""
    return {"items": await run_in_threadpool(sanidad.historial_carencia_aplicacion, id_aplicacion)}


@router.post("/sanidad/aplicaciones/{id_aplicacion}/anular", dependencies=[Depends(exigir_admin)])
async def post_anular_aplicacion(id_aplicacion: int, body: AnularIn) -> dict:
    """T068: anula la aplicación y su baja de stock en la misma transacción, con motivo obligatorio."""
    try:
        r = await run_in_threadpool(sanidad.anular_aplicacion, id_aplicacion, body.motivo)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    controles.invalidar()
    return r


# ---------- Trabajos veterinarios, observados y actas (052 E2, US4, T071/T072/T073) ----------

@router.get("/sanidad/facturas-veterinario")
async def get_facturas_veterinario() -> dict:
    """Lista tildable de facturas de Basterrechea todavía no vinculadas a un trabajo (T071)."""
    return {"items": await run_in_threadpool(veterinaria.facturas_veterinario)}


@router.get("/sanidad/trabajos")
async def get_trabajos(incluirAnulados: bool = False) -> dict:
    return {"items": await run_in_threadpool(veterinaria.trabajos, incluirAnulados),
            "tipos": list(veterinaria.TIPOS_TRABAJO)}


class TrabajoIn(BaseModel):
    fecha: date
    tipo: str
    categoria: int | None = None
    cabezas: int
    resultadoPositivo: int | None = None
    resultadoNegativo: int | None = None
    detalle: str | None = None
    idCompra: int | None = None


@router.post("/sanidad/trabajos", status_code=201)
async def post_trabajo(body: TrabajoIn, request: Request) -> dict:
    try:
        i = await run_in_threadpool(veterinaria.crear_trabajo, body.model_dump(), usuario_actual(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    controles.invalidar()
    return {"idTrabajo": i}


@router.post("/sanidad/trabajos/{id_trabajo}/anular", dependencies=[Depends(exigir_admin)])
async def post_anular_trabajo(id_trabajo: int, body: AnularIn) -> dict:
    try:
        r = await run_in_threadpool(veterinaria.anular_trabajo, id_trabajo, body.motivo)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return r


@router.get("/sanidad/observados")
async def get_observados(incluirAnulados: bool = False) -> dict:
    return {"items": await run_in_threadpool(veterinaria.observados, incluirAnulados)}


class ObservadoIn(BaseModel):
    caravana: str
    cuig: str | None = None
    motivo: str
    fecha: date
    resultado: str | None = None
    destino: str | None = None
    idTrabajo: int | None = None


@router.post("/sanidad/observados", status_code=201)
async def post_observado(body: ObservadoIn, request: Request) -> dict:
    try:
        i = await run_in_threadpool(veterinaria.crear_observado, body.model_dump(), usuario_actual(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"idObservado": i}


@router.post("/sanidad/observados/{id_observado}/anular", dependencies=[Depends(exigir_admin)])
async def post_anular_observado(id_observado: int, body: AnularIn) -> dict:
    try:
        r = await run_in_threadpool(veterinaria.anular_observado, id_observado, body.motivo)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return r


async def _importar_acta(request: Request, archivo: UploadFile, fecha: date, establecimiento: int,
                         confirmar: bool) -> dict:
    contenido = await archivo.read()
    try:
        return await run_in_threadpool(veterinaria.importar_acta, contenido, fecha, establecimiento,
                                       archivo.filename, usuario_actual(request), confirmar)
    except ValueError as exc:  # incluye ActaIncompatible
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/actas/previsualizar", dependencies=[Depends(exigir_admin)])
async def post_previsualizar_acta(request: Request, archivo: UploadFile = File(...), fecha: date = Form(...),
                                  establecimiento: int = Form(...)) -> dict:
    """Vista previa del acta (T072): no escribe nada."""
    return await _importar_acta(request, archivo, fecha, establecimiento, confirmar=False)


@router.post("/sanidad/actas/confirmar", dependencies=[Depends(exigir_admin)])
async def post_confirmar_acta(request: Request, archivo: UploadFile = File(...), fecha: date = Form(...),
                              establecimiento: int = Form(...)) -> dict:
    """Confirma el acta (T072). Reintentar el mismo archivo devuelve la carga original con `reprocesado: true`."""
    r = await _importar_acta(request, archivo, fecha, establecimiento, confirmar=True)
    controles.invalidar()
    return r


# TEC-024: el acta real suele ser un PDF/JPEG escaneado sin texto extraíble. Esta vía conserva el archivo original y
# toma las cabezas por categoría de renglones tipeados y verificados por la persona. La huella del archivo mantiene la
# idempotencia (reintentar el mismo archivo devuelve la carga original con `reprocesado: true`, incluido `idActa`).
_TIPO_ARCHIVO_MANUAL = {"application/pdf": "pdf", "image/jpeg": "jpeg", "image/jpg": "jpeg"}


async def _importar_acta_manual(request: Request, archivo: UploadFile, fecha: date, establecimiento: int,
                                renglones: str, confirmar: bool) -> dict:
    import json as _json

    tipo = _TIPO_ARCHIVO_MANUAL.get((archivo.content_type or "").lower())
    if tipo is None:
        raise HTTPException(status_code=422, detail="Adjuntá el acta original en PDF o imagen JPEG.")
    try:
        filas = _json.loads(renglones)
        assert isinstance(filas, list)
    except (ValueError, AssertionError) as exc:
        raise HTTPException(status_code=422, detail="Cargá los renglones de categoría y cabezas del acta.") from exc
    contenido = await archivo.read()
    try:
        return await run_in_threadpool(veterinaria.importar_acta, contenido, fecha, establecimiento,
                                       archivo.filename, usuario_actual(request), confirmar,
                                       renglones=filas, tipo_archivo=tipo)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/actas/manual/previsualizar", dependencies=[Depends(exigir_admin)])
async def post_previsualizar_acta_manual(request: Request, archivo: UploadFile = File(...), fecha: date = Form(...),
                                         establecimiento: int = Form(...), renglones: str = Form(...)) -> dict:
    """Vista previa del acta escaneada con renglones a mano (T072/TEC-024): no escribe nada."""
    return await _importar_acta_manual(request, archivo, fecha, establecimiento, renglones, confirmar=False)


@router.post("/sanidad/actas/manual/confirmar", dependencies=[Depends(exigir_admin)])
async def post_confirmar_acta_manual(request: Request, archivo: UploadFile = File(...), fecha: date = Form(...),
                                     establecimiento: int = Form(...), renglones: str = Form(...)) -> dict:
    """Registra el acta escaneada (PDF/JPEG) con los renglones verificados (T072/TEC-024), conservando el archivo."""
    r = await _importar_acta_manual(request, archivo, fecha, establecimiento, renglones, confirmar=True)
    controles.invalidar()
    return r


@router.get("/sanidad/actas", dependencies=[Depends(exigir_admin)])
async def get_actas(incluirAnuladas: bool = False) -> dict:
    """Actas registradas y el contraste contra la existencia teórica (T072)."""
    return {"items": await run_in_threadpool(veterinaria.actas, incluirAnuladas),
            "contraste": await run_in_threadpool(veterinaria.actas_vs_teorica)}


_MIME_ACTA = {"pdf": "application/pdf", "jpeg": "image/jpeg", "xlsx":
              "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


@router.get("/sanidad/actas/{id_acta}/archivo", dependencies=[Depends(exigir_admin)])
async def get_archivo_acta(id_acta: int) -> Response:
    """Descarga el archivo original del acta (PDF/JPEG/XLSX), conservado como respaldo (TEC-024, acceso admin)."""
    a = await run_in_threadpool(veterinaria.archivo_acta, id_acta)
    if a is None:
        raise HTTPException(status_code=404, detail="Esa acta no tiene un archivo original guardado.")
    return Response(content=a["contenido"], media_type=_MIME_ACTA.get(a["tipoArchivo"], "application/octet-stream"),
                    headers={"Content-Disposition": f'inline; filename="{a["nombre"] or f"acta-{id_acta}"}"'})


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


# ---------------------------------------------------------------- Agenda Sanitaria 2027 (053)
# Capa de planificación sobre Sanidad. Contrato: specs/053-agenda-sanitaria/contracts/api-agenda.md.
# Permisos reutilizados del 052 (no se crean nuevos): lectura y carga de campo para crear/validar/cerrar;
# la aprobación de Sergio y la anulación son admin.


class TareaIn(BaseModel):
    tipoRecorrido: str
    subtipoTrabajo: str | None = None
    titulo: str
    alcance: str
    idContactoDueno: int | None = None
    establecimiento: int | None = None
    categoria: int | None = None
    cabezas: int | None = None
    instalaciones: str | None = None
    ejercicio: int
    fechaProgramada: date | None = None
    fechaPrimerMovimiento: date | None = None
    ventanaOficialDesde: date | None = None
    ventanaOficialHasta: date | None = None
    responsable: str
    recordatorioDias: int | None = None
    identificacionElectronica: bool | None = None
    constanciaSigsa: str | None = None
    nota: str | None = None


class EstadoIn(BaseModel):
    estado: str
    motivo: str | None = None


class ReprogramarIn(BaseModel):
    fechaNueva: date
    motivo: str


class CerrarTrabajoIn(BaseModel):
    fechaEfectiva: date | None = None
    aplicacion: AplicacionIn | None = None
    idActa: int | None = None
    ventanaOficialDesde: date | None = None
    ventanaOficialHasta: date | None = None
    fechaProgramada: date | None = None
    fechaIdentificacion: date | None = None
    categoria: int | None = None
    cabezas: int | None = None
    resultadoPositivo: int | None = None
    resultadoNegativo: int | None = None
    detalle: str | None = None
    idCompra: int | None = None
    idTrabajo: int | None = None
    observados: list[dict] | None = None
    identificacionElectronica: bool | None = None
    constanciaSigsa: str | None = None


class NecesidadIn(BaseModel):
    concepto: str
    cantidadEstimada: float | None = None
    unidad: str | None = None
    nota: str | None = None


@router.get("/agenda")
async def get_agenda(ejercicio: int | None = None, estado: str | None = None, tipo: str | None = None,
                     alcance: str | None = None, incluirAnuladas: bool = False) -> dict:
    return await run_in_threadpool(agenda.tareas, ejercicio, estado, tipo, alcance, incluirAnuladas)


@router.get("/sanidad/tablero")
async def get_tablero_sanidad(ejercicio: int | None = None, modo: str = "calendario",
                              alcance: str | None = None, idEstablecimiento: int | None = None) -> dict:
    """Tablero anual de Sanidad, Corte 1 (solo lectura). Reorganiza la agenda del 053 en panorama + banda
    anual por actividad. El año/ejercicio se deriva de la fecha (§5); el tablero no escribe por consultar."""
    anio = ejercicio if ejercicio is not None else date.today().year
    try:
        return await run_in_threadpool(tablero.tablero, anio, modo, alcance,
                                       id_establecimiento=idEstablecimiento)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/agenda/{id_tarea}")
async def get_tarea(id_tarea: int) -> dict:
    t = await run_in_threadpool(agenda.tarea, id_tarea)
    if t is None:
        raise HTTPException(status_code=404, detail="Esa tarea no existe.")
    return t


@router.post("/agenda", status_code=201, dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_tarea(body: TareaIn, request: Request) -> dict:
    try:
        i = await run_in_threadpool(agenda.crear_tarea, body.model_dump(), usuario_actual(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"idTarea": i}


@router.put("/agenda/{id_tarea}", dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def put_tarea(id_tarea: int, body: TareaIn, request: Request) -> dict:
    try:
        return await run_in_threadpool(agenda.editar_tarea, id_tarea, body.model_dump(), usuario_actual(request))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/agenda/{id_tarea}/estado")
async def post_estado(id_tarea: int, body: EstadoIn, request: Request) -> dict:
    # Cada transición tiene su gate (contrato 053): la aprobación (→ aprobada) es prioridad/recursos de Sergio
    # y exige admin; la validación clínica (→ validada) es del veterinario (o admin); volver a «pendiente» lo
    # puede hacer cualquiera de los tres roles de la agenda.
    if body.estado == "aprobada":
        exigir_admin(request)
    elif body.estado == "validada":
        exigir_admin_o_veterinario(request)
    else:
        exigir_admin_campo_o_veterinario(request)
    try:
        return await run_in_threadpool(agenda.cambiar_estado, id_tarea, body.estado, body.motivo,
                                       usuario_actual(request))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/agenda/{id_tarea}/reprogramar", dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_reprogramar(id_tarea: int, body: ReprogramarIn, request: Request) -> dict:
    try:
        return await run_in_threadpool(agenda.reprogramar, id_tarea, body.fechaNueva, body.motivo,
                                       usuario_actual(request))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/agenda/{id_tarea}/cerrar", dependencies=[Depends(exigir_admin_o_campo)])
async def post_cerrar(id_tarea: int, body: CerrarTrabajoIn, request: Request) -> dict:
    try:
        r = await run_in_threadpool(agenda.cerrar_trabajo, id_tarea, body.model_dump(), usuario_actual(request))
    except sanidad.FrascoVencido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except sanidad.SinStockOConfirmar as exc:
        raise HTTPException(status_code=409, detail={"mensaje": str(exc), "faltantes": exc.faltantes}) from exc
    except sanidad.ConfiguracionSanitariaInvalida as exc:
        raise HTTPException(status_code=409, detail={"mensaje": str(exc)}) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    controles.invalidar()
    return r


@router.post("/agenda/{id_tarea}/anular", dependencies=[Depends(exigir_admin)])
async def post_anular_tarea(id_tarea: int, body: AnularIn, request: Request) -> dict:
    try:
        return await run_in_threadpool(agenda.anular_tarea, id_tarea, body.motivo, usuario_actual(request))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/agenda/{id_tarea}/necesidades", status_code=201, dependencies=[Depends(exigir_admin_o_campo)])
async def post_necesidad(id_tarea: int, body: NecesidadIn, request: Request) -> dict:
    try:
        i = await run_in_threadpool(agenda.agregar_necesidad, id_tarea, body.model_dump(), usuario_actual(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"idNecesidad": i}


@router.delete("/agenda/{id_tarea}/necesidades/{id_necesidad}", dependencies=[Depends(exigir_admin_o_campo)])
async def delete_necesidad(id_tarea: int, id_necesidad: int) -> dict:
    return await run_in_threadpool(agenda.quitar_necesidad, id_tarea, id_necesidad)


@router.post("/agenda/{id_tarea}/seguimientos/{id_seguimiento}/cerrar",
             dependencies=[Depends(exigir_admin_o_campo)])
async def post_cerrar_seguimiento(id_tarea: int, id_seguimiento: int, body: AnularIn | None = None,
                                  request: Request = None) -> dict:
    nota = body.motivo if body is not None else None
    return await run_in_threadpool(agenda.cerrar_seguimiento, id_seguimiento, nota, usuario_actual(request))


# ---------------------------------------------------------------- Tablero de Sanidad · TB05 (Jornadas)
# Contrato: specs/053-agenda-sanitaria/tablero/plan-tablero.md §3.
# Mismos roles vigentes del 053 (sin tocar permisos.py); escrituras bajo ganaderia_transaction.


class JornadaTareaIn(BaseModel):
    idTarea: int
    orden: int | None = None
    cabezasPrevistas: int | None = None
    cabezasPreparadas: int | None = None
    nota: str | None = None


class JornadaIn(BaseModel):
    actividad: str
    titulo: str
    alcance: str = "propia"
    idContactoDueno: int | None = None
    idEstablecimiento: int | None = None
    idCampaniaOficial: int | None = None
    idTareaCampania: int | None = None
    ejercicio: int
    ejercicioGanadero: str | None = None
    fechaTentativa: date | None = None
    certeza: str = "tentativo"
    responsable: str
    instalaciones: str | None = None
    cabezasPrevistas: int | None = None
    cabezasPreparadas: int | None = None
    nota: str | None = None
    idTareas: list[int] | None = None
    tareas: list[JornadaTareaIn] | None = None


class JornadaUpdateIn(BaseModel):
    actividad: str | None = None
    titulo: str | None = None
    fechaTentativa: date | None = None
    certeza: str | None = None
    responsable: str | None = None
    instalaciones: str | None = None
    cabezasPrevistas: int | None = None
    cabezasPreparadas: int | None = None
    nota: str | None = None
    idTareas: list[int] | None = None
    tareas: list[JornadaTareaIn] | None = None


class TrabajoEjecucionIn(BaseModel):
    tipo: str | None = None
    fecha: date | None = None
    categoria: int | None = None
    cabezas: int | None = None
    resultadoPositivo: int | None = None
    resultadoNegativo: int | None = None
    detalle: str | None = None
    idCompra: int | None = None


class EjecucionJornadaIn(BaseModel):
    idTarea: int | None = None
    fechaEjecucion: date | None = None
    cabezasEjecutadas: int
    esParcial: bool = False
    actaPendiente: bool = False
    claveIdempotencia: str | None = None
    idTrabajo: int | None = None
    trabajo: TrabajoEjecucionIn | None = None
    observados: list[dict] | None = None
    idAplicacion: int | None = None
    aplicacion: AplicacionIn | None = None
    nota: str | None = None


class CierreActaJornadaIn(BaseModel):
    idActa: int
    idTareaCampania: int | None = None
    consolidarCampania: bool = False
    actaComplementaria: bool = False
    claveIdempotencia: str | None = None
    nota: str | None = None


@router.get("/sanidad/jornadas/{id_jornada}")
async def get_jornada(id_jornada: int) -> dict:
    j = await run_in_threadpool(jornadas.detalle_jornada, id_jornada)
    if j is None:
        raise HTTPException(status_code=404, detail="Esa jornada no existe.")
    return j


@router.post("/sanidad/jornadas", status_code=201, dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_jornada(body: JornadaIn, request: Request) -> dict:
    try:
        return await run_in_threadpool(jornadas.crear_jornada, body.model_dump(), usuario_actual(request))
    except jornadas.ConflictoJornada as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.put("/sanidad/jornadas/{id_jornada}", dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def put_jornada(id_jornada: int, body: JornadaUpdateIn, request: Request) -> dict:
    try:
        return await run_in_threadpool(
            jornadas.editar_jornada,
            id_jornada,
            body.model_dump(exclude_unset=True),
            usuario_actual(request),
        )
    except jornadas.ConflictoJornada as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/jornadas/{id_jornada}/reprogramar", dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_reprogramar_jornada(id_jornada: int, body: ReprogramarIn, request: Request) -> dict:
    try:
        return await run_in_threadpool(
            jornadas.reprogramar_jornada, id_jornada, body.fechaNueva, body.motivo, usuario_actual(request)
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/jornadas/{id_jornada}/ejecuciones", dependencies=[Depends(exigir_admin_o_campo)])
async def post_ejecucion_jornada(
    id_jornada: int,
    body: EjecucionJornadaIn,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    try:
        r = await run_in_threadpool(
            jornadas.registrar_ejecucion,
            id_jornada,
            body.model_dump(),
            usuario_actual(request),
            clave_header=idempotency_key,
        )
    except jornadas.ConflictoJornada as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except sanidad.FrascoVencido as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except sanidad.SinStockOConfirmar as exc:
        raise HTTPException(status_code=409, detail={"mensaje": str(exc), "faltantes": exc.faltantes}) from exc
    except sanidad.ConfiguracionSanitariaInvalida as exc:
        raise HTTPException(status_code=409, detail={"mensaje": str(exc)}) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    controles.invalidar()
    return r


@router.post("/sanidad/jornadas/{id_jornada}/cierre-acta", dependencies=[Depends(exigir_admin_o_campo)])
async def post_cierre_acta_jornada(
    id_jornada: int,
    body: CierreActaJornadaIn,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> dict:
    try:
        r = await run_in_threadpool(
            jornadas.cerrar_con_acta,
            id_jornada,
            body.model_dump(),
            usuario_actual(request),
            clave_header=idempotency_key,
        )
    except jornadas.ConflictoJornada as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    controles.invalidar()
    return r


@router.get("/sanidad/campanias/{id_tarea_campania}/saldo")
async def get_saldo_campania(id_tarea_campania: int) -> dict:
    try:
        return await run_in_threadpool(jornadas.saldo_campania, id_tarea_campania)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


# ---------------------------------------------------------------- Tablero de Sanidad · TB06 (Plantilla y arrastre)
# Mismos permisos vigentes del 053 (sin tocar permisos.py). Los borradores generados nacen en «prevista»
# y siguen sujetos a validación clínica (Veterinario) y aprobación (Administrador/Sergio).


class PlantillaItemIn(BaseModel):
    claveActividad: str
    actividad: str
    titulo: str
    tipoRecorrido: str
    subtipoTrabajo: str | None = None
    alcance: str = "propia"
    idCategoria: int | None = None
    mesDesde: int
    mesHasta: int | None = None
    diaTentativo: int | None = None
    certezaInicial: str = "tentativo"
    responsable: str
    recordatorioDias: int | None = None
    generarJornada: bool = True
    dosisClinica: str | None = None
    fechaClinicaEstado: str | None = None
    fuentePlan: str
    estadoConsenso: str = "pendiente_miguel"
    nota: str | None = None


class PlantillaIn(BaseModel):
    idEstablecimiento: int
    nombre: str
    nota: str | None = None
    items: list[PlantillaItemIn]


class GenerarMesIn(BaseModel):
    idEstablecimiento: int
    anio: int
    mes: int
    idPlantilla: int | None = None


class ArrastrarIn(BaseModel):
    fechaNueva: date
    motivo: str


@router.get("/sanidad/plantillas")
async def get_plantillas(idEstablecimiento: int | None = None) -> dict:
    return {"items": await run_in_threadpool(plantilla.listar_plantillas, idEstablecimiento)}


@router.get("/sanidad/plantillas/{id_plantilla}")
async def get_plantilla(id_plantilla: int) -> dict:
    p = await run_in_threadpool(plantilla.detalle_plantilla, id_plantilla)
    if p is None:
        raise HTTPException(status_code=404, detail="Esa versión de plantilla no existe.")
    return p


@router.post("/sanidad/plantillas", status_code=201, dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_plantilla(body: PlantillaIn, request: Request) -> dict:
    try:
        return await run_in_threadpool(plantilla.crear_version, body.model_dump(), usuario_actual(request))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/plantillas/{id_plantilla}/publicar", dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_publicar_plantilla(id_plantilla: int, request: Request) -> dict:
    try:
        return await run_in_threadpool(plantilla.publicar_version, id_plantilla, usuario_actual(request))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/plantillas/generar-mes", dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_generar_mes(body: GenerarMesIn, request: Request) -> dict:
    try:
        return await run_in_threadpool(
            plantilla.generar_mes,
            body.idEstablecimiento,
            body.anio,
            body.mes,
            usuario_actual(request),
            id_plantilla=body.idPlantilla,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/agenda/{id_tarea}/arrastrar", dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_arrastrar_tarea(id_tarea: int, body: ArrastrarIn, request: Request) -> dict:
    try:
        return await run_in_threadpool(
            plantilla.arrastrar_tarea, id_tarea, body.fechaNueva, body.motivo, usuario_actual(request)
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/jornadas/{id_jornada}/arrastrar", dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_arrastrar_jornada(id_jornada: int, body: ArrastrarIn, request: Request) -> dict:
    try:
        return await run_in_threadpool(
            plantilla.arrastrar_jornada, id_jornada, body.fechaNueva, body.motivo, usuario_actual(request)
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ---------------------------------------------------------------- Tablero de Sanidad · TB07 (Muestras diagnósticas)
# Trazabilidad tubo ↔ caravana ↔ resultado ↔ seguimiento (FR-T15 / R4 / PA-13). Permisos 053 vigentes.


class MuestraItemIn(BaseModel):
    numeroTubo: str
    caravana: str
    cuig: str | None = None
    nota: str | None = None


class RegistrarMuestrasIn(BaseModel):
    tipoMuestreo: str = "sangrado"
    idTarea: int | None = None
    idTrabajo: int | None = None
    fechaToma: date | None = None
    fechaLimiteResultado: date | None = None
    destinatarioAviso: str | None = None
    muestras: list[MuestraItemIn]


class ResultadoMuestraIn(BaseModel):
    estadoResultado: str
    fechaResultado: date | None = None
    resultadoDetalle: str | None = None
    crearSeguimiento: bool = False
    motivoObservado: str | None = None
    destino: str | None = None
    responsableSeguimiento: str | None = None
    fechaObjetivoSeguimiento: date | None = None


class RevisarMuestraIn(BaseModel):
    nota: str | None = None


@router.get("/sanidad/muestras")
async def get_muestras(idJornada: int | None = None, soloPendientes: bool = False) -> dict:
    return {"items": await run_in_threadpool(muestras.listar_muestras, id_jornada=idJornada, solo_pendientes=soloPendientes)}


@router.post("/sanidad/jornadas/{id_jornada}/muestras", status_code=201,
             dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_muestras_jornada(id_jornada: int, body: RegistrarMuestrasIn, request: Request) -> dict:
    try:
        return await run_in_threadpool(
            muestras.registrar_muestras, id_jornada, body.model_dump(), usuario_actual(request)
        )
    except muestras.ConflictoMuestra as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/muestras/{id_muestra}/resultado",
             dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_resultado_muestra(id_muestra: int, body: ResultadoMuestraIn, request: Request) -> dict:
    try:
        return await run_in_threadpool(
            muestras.registrar_resultado, id_muestra, body.model_dump(), usuario_actual(request)
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/muestras/{id_muestra}/revisar",
             dependencies=[Depends(exigir_admin_o_veterinario)])
async def post_revisar_muestra(id_muestra: int, body: RevisarMuestraIn | None = None,
                               request: Request = None) -> dict:
    nota = body.nota if body is not None else None
    try:
        return await run_in_threadpool(muestras.marcar_revisada, id_muestra, nota, usuario_actual(request))
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ---------------------------------------------------------------- Tablero de Sanidad · TB08 (Presupuesto, faltantes y pedido manual)
# Lectura sobre stock 052 + necesidades 053 + jornadas TB05 (sin crear compras ni enviar comunicaciones).
# El pedido manual está reservado exclusivamente a Administrador (Sergio), sin tocar permisos.py.


class PedidoItemIn(BaseModel):
    concepto: str
    cantidad: float
    unidad: str | None = None
    idProducto: int | None = None


class PedidoManualIn(BaseModel):
    idJornada: int | None = None
    idTarea: int | None = None
    ejercicio: int | None = None
    hoy: date | None = None
    items: list[PedidoItemIn] | None = None
    nota: str | None = None
    registrarConstancia: bool = True


@router.get("/sanidad/presupuesto")
async def get_presupuesto_sanidad(
    ejercicio: int | None = None,
    modo: str = "calendario",
    alcance: str | None = None,
    idEstablecimiento: int | None = None,
) -> dict:
    """Resumen de solo lectura: cantidades previstas, presupuesto estimado vs. real por jornada y faltantes a 10 días."""
    anio = ejercicio if ejercicio is not None else date.today().year
    try:
        return await run_in_threadpool(
            presupuesto.resumen_presupuesto,
            anio,
            modo,
            alcance,
            id_establecimiento=idEstablecimiento,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/pedidos", status_code=201, dependencies=[Depends(exigir_admin)])
async def post_pedido_manual_sanidad(body: PedidoManualIn, request: Request) -> dict:
    """Genera un borrador de pedido manual de insumos sanitarios (solo Sergio / Administrador).

    No crea compras ni envía comunicaciones externas; deja constancia opcional en GanTareaEvento.
    """
    try:
        return await run_in_threadpool(
            presupuesto.generar_pedido_manual, body.model_dump(), usuario_actual(request)
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ---------------------------------------------------------------- Tablero de Sanidad · TB09 (Notificaciones y consentimiento)
# Puerto de notificación al celular con degradación segura (FR-T11 / §6 / R6 / PA-09).
# Mismos permisos vigentes del 053 (sin tocar permisos.py); el adaptador por defecto nunca realiza envíos reales.


class ConsentimientoNotifIn(BaseModel):
    destinatarioClave: str | None = None
    destinatarioNombre: str
    canal: str
    destinoRef: str | None = None
    estado: str
    fuenteVerificacion: str
    nota: str | None = None


class DespacharNotifIn(BaseModel):
    ejercicio: int | None = None
    modo: str = "calendario"
    alcance: str | None = None
    idEstablecimiento: int | None = None
    hoy: date | None = None
    canal: str | None = None
    tipos: list[str] | None = None


class ConfirmarEntregaIn(BaseModel):
    referenciaProveedor: str
    claveConfirmacion: str
    estadoFinal: str = "entregado"
    detalle: str | None = None


class SuscripcionPushIn(BaseModel):
    endpoint: str
    p256dh: str
    auth: str
    dispositivoLabel: str | None = None
    destinatarioClave: str | None = None
    destinatarioNombre: str | None = None


class DesuscribirPushIn(BaseModel):
    endpoint: str | None = None
    destinatarioClave: str | None = None


@router.get("/sanidad/notificaciones/push/config")
async def get_push_config_sanidad(request: Request) -> dict:
    """Indica si las notificaciones push web están disponibles y si el usuario ya las activó."""
    return await run_in_threadpool(notificaciones.config_push_para_usuario, usuario_actual(request))


@router.post("/sanidad/notificaciones/push/suscripcion", status_code=201,
             dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_suscripcion_push_sanidad(body: SuscripcionPushIn, request: Request) -> dict:
    """Registra la suscripción push del celular del usuario autenticado y otorga consentimiento verificable."""
    u = usuario_actual(request)
    rol = (getattr(request.state, "usuario", None) or {}).get("rol")
    datos = body.model_dump()
    if rol != "Administrador":
        datos["destinatarioClave"] = notificaciones.normalizar_destinatario_clave(u)
        datos["destinatarioNombre"] = u or "Usuario"
    try:
        return await run_in_threadpool(notificaciones.registrar_suscripcion_push, datos, u)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/notificaciones/push/desuscribir",
             dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_desuscribir_push_sanidad(
    request: Request, body: DesuscribirPushIn | None = None
) -> dict:
    """Desactiva la suscripción push del dispositivo y revoca consentimiento si no quedan dispositivos activos."""
    u = usuario_actual(request)
    rol = (getattr(request.state, "usuario", None) or {}).get("rol")
    clave = (
        body.destinatarioClave
        if (body and body.destinatarioClave and rol == "Administrador")
        else notificaciones.normalizar_destinatario_clave(u)
    )
    endpoint = body.endpoint if body else None
    return await run_in_threadpool(notificaciones.revocar_suscripcion_push, clave, endpoint, u)


@router.get("/sanidad/notificaciones")
async def get_notificaciones_sanidad(
    destinatarioClave: str | None = None,
    estadoEntrega: str | None = None,
    tipoAviso: str | None = None,
    limite: int = 100,
) -> dict:
    """Lista el estado de entrega de avisos al celular (solo lectura)."""
    items = await run_in_threadpool(
        notificaciones.listar_notificaciones,
        destinatario_clave=destinatarioClave,
        estado_entrega=estadoEntrega,
        tipo_aviso=tipoAviso,
        limite=limite,
    )
    return {"items": items}


@router.get("/sanidad/notificaciones/consentimientos")
async def get_consentimientos_sanidad(destinatarioClave: str | None = None) -> dict:
    """Lista los consentimientos verificables registrados (solo lectura)."""
    items = await run_in_threadpool(notificaciones.listar_consentimientos, destinatarioClave)
    return {"items": items}


@router.post("/sanidad/notificaciones/consentimientos", status_code=201,
             dependencies=[Depends(exigir_admin_campo_o_veterinario)])
async def post_consentimiento_sanidad(body: ConsentimientoNotifIn, request: Request) -> dict:
    """Registra o revoca consentimiento verificable.

    Administrador puede registrar para cualquier destinatario; Campo y Veterinario solo para sí mismos.
    """
    u = usuario_actual(request)
    rol = (getattr(request.state, "usuario", None) or {}).get("rol")
    clave_obj = notificaciones.normalizar_destinatario_clave(body.destinatarioClave or body.destinatarioNombre)
    if rol != "Administrador" and notificaciones.normalizar_destinatario_clave(u) != clave_obj:
        raise HTTPException(status_code=403, detail="Solo podés gestionar tu propio consentimiento de avisos.")
    try:
        return await run_in_threadpool(notificaciones.registrar_consentimiento, body.model_dump(), u)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/notificaciones/despachar", dependencies=[Depends(exigir_admin)])
async def post_despachar_notificaciones_sanidad(body: DespacharNotifIn, request: Request) -> dict:
    """Despacha los avisos vigentes del Tablero por el puerto configurado (push web o solo pantalla)."""
    anio = body.ejercicio if body.ejercicio is not None else date.today().year
    adaptador = notificaciones.AdaptadorWebPush() if body.canal == "push" else None
    try:
        return await run_in_threadpool(
            notificaciones.despachar_avisos_tablero,
            anio,
            body.modo,
            body.alcance,
            hoy=body.hoy,
            id_establecimiento=body.idEstablecimiento,
            canal=body.canal,
            adaptador=adaptador,
            tipos=body.tipos,
            usuario=usuario_actual(request),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/notificaciones/{id_notificacion}/reintentar", dependencies=[Depends(exigir_admin)])
async def post_reintentar_notificacion_sanidad(
    id_notificacion: int, request: Request, forzar: bool = False, canal: str | None = None
) -> dict:
    """Reintenta un aviso pendiente/fallido respetando consentimiento y deduplicación."""
    adaptador = notificaciones.AdaptadorWebPush() if canal == "push" else None
    try:
        return await run_in_threadpool(
            notificaciones.reintentar_notificacion,
            id_notificacion,
            adaptador=adaptador,
            usuario=usuario_actual(request),
            forzar=forzar,
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/sanidad/notificaciones/confirmar", dependencies=[Depends(exigir_admin)])
async def post_confirmar_entrega_sanidad(body: ConfirmarEntregaIn, request: Request) -> dict:
    """Registra una confirmación de entrega del proveedor de forma idempotente."""
    try:
        return await run_in_threadpool(
            notificaciones.confirmar_entrega,
            body.referenciaProveedor,
            body.claveConfirmacion,
            estado_final=body.estadoFinal,
            detalle=body.detalle,
            usuario=usuario_actual(request),
        )
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
