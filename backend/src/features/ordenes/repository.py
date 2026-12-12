"""Órdenes de Trabajo: catálogos, alta, listado, detalle, edición, ejecución y anulación.

Escribe exclusivamente contra `WC`. Las tablas heredadas (`Ordenes`,
`Ordenes_Detalles`, `Ordenes_Detalles_Distrib`, `Ordenes_Lotes`, `Lotes`,
`Cultivos`, `Campañas`, `Tipo Labores`, `Contactos`) se leen pero no se alteran;
lo nuevo vive en `Ordenes_Trabajo` y sus tablas asociadas. El consumo de stock
reutiliza el costeo FIFO de 010-remitos (`stock_fifo`, `stock_datos`), que ya
lee `Ordenes_Trabajo_Insumos` como fuente de salidas (ver stock_datos.py).
"""

from __future__ import annotations

from datetime import date, datetime

from src.db.connection import execute_write_transaction, fetch_all, fetch_one
from src.db.params import as_sql_datetime
from src.features.imputacion import motor as imputacion_motor
from src.features.imputacion import repository as imputacion_repository
from src.features.ordenes import costeo, distribucion, formulario_retiro
from src.features.remitos.stock_datos import calcular_stock


def _recalcular_imputacion_por_productos(ids_producto: set[int]) -> None:
    """Cambió el consumo de estos productos: se reimputan sus renglones (050: flujo nuevo, aprueba solo lo que cierra)."""
    from src.features.imputacion import progresivo

    progresivo.recalcular_productos(ids_producto)

TOLERANCIA = 0.005
ESTADOS = ("Planificada", "Ejecutada", "Anulada")


class RequiereConfirmacion(Exception):
    """La operación necesita que el usuario la confirme explícitamente (409)."""

    def __init__(self, mensajes: list[str]):
        super().__init__(mensajes)
        self.mensajes = mensajes


def _f(v) -> float:
    return float(v) if v is not None else 0.0


def _d(v):
    if isinstance(v, str):
        return date.fromisoformat(v[:10])
    return v.date() if isinstance(v, datetime) else v


def _existencia(id_producto: int) -> float:
    return calcular_stock(id_producto).get(id_producto, {}).get("existencia", 0.0)


def _unidad_base(id_producto: int) -> str:
    return calcular_stock(id_producto).get(id_producto, {}).get("unidadBase") or ""


def _validar_unidades(renglones: list[dict]) -> None:
    """17/11/2026: el consumo de la orden se descuenta del stock en la unidad base del producto, sin convertir (la
    distribución por lote está en la misma unidad). Una orden en otra unidad (kilos de un producto que se lleva en
    bolsas) daba un costo equivocado sin aviso: se rechaza."""
    from src.features.remitos.stock_datos import unidades_base

    bases = unidades_base()
    errores = []
    for i, r in enumerate(renglones, start=1):
        base = (bases.get(r["idProducto"]) or "").strip().upper()
        unidad = (r.get("unidad") or "").strip().upper()
        if base and unidad and unidad != base:
            errores.append(f"Renglón {i}: {_nombre_producto(r['idProducto'])} se lleva en {base} en el stock; "
                           f"cargá la cantidad en {base} (no en {unidad}).")
    if errores:
        raise ValueError(errores)


def _nombre_producto(id_producto: int) -> str:
    fila = fetch_one("SELECT Producto AS nombre FROM dbo.vw_ProductosBase WHERE IdProducto = ?", (id_producto,))
    return fila["nombre"] if fila else f"Producto {id_producto}"


# ------------------------------------------------------------------ catálogos

def listar_lotes() -> list[dict]:
    return fetch_all("SELECT IdLote AS idLote, [Numero Lote] AS numeroLote, Superficie AS superficie FROM dbo.Lotes WHERE [Numero Lote] <> 'PRUE' ORDER BY [Numero Lote]")


def listar_cultivos() -> list[dict]:
    return fetch_all("SELECT IdCultivo AS idCultivo, Cultivo AS nombre FROM dbo.Cultivos ORDER BY Cultivo")


def listar_campanias() -> list[dict]:
    return fetch_all("SELECT IdCampaña AS idCampania, Campaña AS nombre FROM dbo.Campañas ORDER BY Campaña DESC")


def listar_tipos_labor() -> list[dict]:
    return fetch_all("SELECT IdLabor AS idTipoLabor, Labor AS nombre FROM dbo.[Tipo Labores] ORDER BY Labor")


def listar_contratistas() -> list[dict]:
    return fetch_all(
        "SELECT IdContacto AS idContratistaContacto, [Razon Social] AS nombre FROM dbo.Contactos WHERE EsContratistaLabores = 1 ORDER BY [Razon Social]"
    )


# ------------------------------------------------------------------ validación de renglones

def _sin_lotes_que_no_requieren_el_insumo(renglones: list[dict]) -> list[dict]:
    """Dosis/ha = 0 en un lote significa que ese Cultivo/Campaña/Lote no
    necesita este insumo — no es un error de carga (pedido del usuario,
    orden 153: un contratista mal cargado no debería obligar a inventar una
    dosis en lotes donde no se aplicó nada). Se descarta antes de validar y
    de guardar, así no quedan renglones ni distribuciones vacías en las
    tablas. Un renglón de insumo que termina sin ningún lote (no se usó en
    ningún lote de la orden) se descarta entero."""
    filtrados = []
    for r in renglones:
        distribuciones = [d for d in r["distribuciones"] if float(d["dosisHa"]) > 0]
        if distribuciones:
            filtrados.append({**r, "distribuciones": distribuciones})
    return filtrados


def _repartir_y_validar(renglones: list[dict]) -> tuple[list[dict], dict[int, float]]:
    """Reparte la cantidad total de cada renglón (cargada por el usuario, no
    calculada) entre sus lotes en proporción a dosis×superficie
    (`distribucion.repartir_total`) y valida. Devuelve los renglones con
    `distribuciones` ya repartidas (con `cantidadAsignada`) y el consumo total
    por producto. Asume que `renglones` ya pasó por
    `_sin_lotes_que_no_requieren_el_insumo`."""
    if not renglones:
        raise ValueError(["La orden necesita al menos un renglón de insumo con al menos un lote que lo requiera."])
    consumo_por_producto: dict[int, float] = {}
    repartidos: list[dict] = []
    for i, r in enumerate(renglones, start=1):
        if not r.get("distribuciones"):
            raise ValueError([f"Renglón {i}: agregá al menos un lote."])
        if not any(d.get("aplicar", True) for d in r["distribuciones"]):
            raise ValueError([f"Renglón {i}: al menos un lote debe estar marcado para aplicar."])
        for j, d in enumerate(r["distribuciones"], start=1):
            if d["superficie"] <= 0:
                raise ValueError([f"Renglón {i}, lote {j}: la superficie debe ser mayor a cero."])
        total = float(r["cantidadTotal"])
        if total <= 0:
            raise ValueError([f"Renglón {i}: la cantidad total a aplicar debe ser mayor a cero."])
        distribuciones_repartidas = distribucion.repartir_total(total, r["distribuciones"])
        nombre = fetch_one("SELECT Producto AS p FROM dbo.vw_ProductosBase WHERE IdProducto = ?", (r["idProducto"],))
        distribucion.validar_cierre(total, distribuciones_repartidas, producto=(nombre or {}).get("p"), unidad=r.get("unidad"))
        repartidos.append({**r, "distribuciones": distribuciones_repartidas})
        consumo_por_producto[r["idProducto"]] = consumo_por_producto.get(r["idProducto"], 0.0) + total
    return repartidos, consumo_por_producto


# ------------------------------------------------------------------ alta

def crear_orden(datos: dict, confirmar: bool = False) -> dict:
    sin_cultivo = datos.get("idRubro") is not None or datos.get("idCentroCostos") is not None
    renglones, consumo = _repartir_y_validar(_sin_lotes_que_no_requieren_el_insumo(datos["renglones"]))
    _validar_unidades(renglones)
    datos = {**datos, "renglones": renglones}

    negativos = []
    for pid, total in consumo.items():
        existencia = _existencia(pid)
        if existencia - total < -TOLERANCIA:
            negativos.append(f"{_nombre_producto(pid)}: hay {existencia:g} {_unidad_base(pid)} y la orden retira {total:g}: el stock quedaría negativo.")
    if negativos and not confirmar:
        raise RequiereConfirmacion(negativos)

    def cab(_r: list) -> tuple:
        return (
            "INSERT INTO dbo.Ordenes_Trabajo (FechaPedido, IdTipoLabor, IdContratistaContacto, Estado, IdRubro, IdCentroCostos, Observaciones) "
            "OUTPUT INSERTED.IdOrdenTrabajo VALUES (?, ?, ?, 'Planificada', ?, ?, ?)",
            (
                as_sql_datetime(datos["fecha"]),
                datos["idTipoLabor"],
                datos.get("idContratistaContacto"),
                datos.get("idRubro") if sin_cultivo else None,
                datos.get("idCentroCostos") if sin_cultivo else None,
                datos.get("observaciones") or None,
            ),
        )

    statements: list = [cab]
    for r in datos["renglones"]:
        total = r["cantidadTotal"]

        def linea(res: list, r=r, total=total) -> tuple:
            return (
                "INSERT INTO dbo.Ordenes_Trabajo_Insumos (IdOrdenTrabajo, IdProducto, CantidadTotal, Unidad) "
                "OUTPUT INSERTED.IdOrdenInsumo VALUES (?, ?, ?, ?)",
                (res[0], r["idProducto"], total, r["unidad"]),
            )

        idx_insumo = len(statements)
        statements.append(linea)
        for d in r["distribuciones"]:

            def dist(res: list, d=d, idx_insumo=idx_insumo) -> tuple:
                return (
                    "INSERT INTO dbo.Ordenes_Trabajo_Distrib (IdOrdenInsumo, IdLote, IdCultivo, IdCampania, DosisHa, Superficie, CantidadAsignada, Aplicar) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (res[idx_insumo], d["idLote"], d["idCultivo"], d["idCampania"], d["dosisHa"], d["superficie"], d["cantidadAsignada"], 1 if d.get("aplicar", True) else 0),
                )

            statements.append(dist)

    statements.append(formulario_retiro.stmt_generar(0))
    resultados = execute_write_transaction(statements)
    return {"idOrden": resultados[0], "idFormularioRetiro": resultados[-1]}


# ------------------------------------------------------------------ listado y detalle

def listar_ordenes(
    idContratista: int | None = None,
    idLote: int | None = None,
    idCultivo: int | None = None,
    idCampania: int | None = None,
    fechaDesde=None,
    fechaHasta=None,
    estado: str | None = None,
    page: int = 1,
    page_size: int = 25,
    insumo: str | None = None,
    idTipoLabor: int | None = None,
) -> dict:
    where, params = ["1 = 1"], []
    if idTipoLabor is not None:
        where.append("o.IdTipoLabor = ?")
        params.append(idTipoLabor)
    if idContratista is not None:
        where.append("o.IdContratistaContacto = ?")
        params.append(idContratista)
    if fechaDesde is not None:
        where.append("o.FechaPedido >= ?")
        params.append(as_sql_datetime(fechaDesde))
    if fechaHasta is not None:
        where.append("o.FechaPedido <= ?")
        params.append(as_sql_datetime(fechaHasta))
    if estado:
        where.append("o.Estado = ?")
        params.append(estado)
    if idLote is not None or idCultivo is not None or idCampania is not None:
        sub = ["1 = 1"]
        if idLote is not None:
            sub.append("d.IdLote = ?")
            params.append(idLote)
        if idCultivo is not None:
            sub.append("d.IdCultivo = ?")
            params.append(idCultivo)
        if idCampania is not None:
            sub.append("d.IdCampania = ?")
            params.append(idCampania)
        where.append(
            f"EXISTS (SELECT 1 FROM dbo.Ordenes_Trabajo_Distrib d JOIN dbo.Ordenes_Trabajo_Insumos i ON i.IdOrdenInsumo = d.IdOrdenInsumo "
            f"WHERE i.IdOrdenTrabajo = o.IdOrdenTrabajo AND {' AND '.join(sub)})"
        )
    # Insumo: por nombre comercial o principio activo (ej. "DIFLUFENICAN" trae todas las marcas).
    filtro_insumo = ""
    if insumo and insumo.strip():
        filtro_insumo = "(p.Producto LIKE ? OR p.IngredienteActivo LIKE ?)"
        where.append(
            "EXISTS (SELECT 1 FROM dbo.Ordenes_Trabajo_Insumos i JOIN dbo.vw_ProductosBase p ON p.IdProducto = i.IdProducto "
            f"WHERE i.IdOrdenTrabajo = o.IdOrdenTrabajo AND {filtro_insumo})"
        )
        params += [f"%{insumo.strip()}%"] * 2
    filas = fetch_all(
        f"""
        SELECT o.IdOrdenTrabajo AS idOrden, o.FechaPedido AS fechaPedido, o.FechaEjecucion AS fechaEjecucion,
               o.IdTipoLabor AS idTipoLabor, tl.Labor AS tipoLabor, o.IdContratistaContacto AS idContratistaContacto,
               c.[Razon Social] AS contratista, o.Estado AS estado, o.IdRubro AS idRubro, o.IdCentroCostos AS idCentroCostos,
               CASE WHEN o.Estado = 'Planificada' AND EXISTS (SELECT 1 FROM dbo.OrdenesTrabajoEjecucionCultivo e
                    WHERE e.IdOrdenTrabajo = o.IdOrdenTrabajo AND e.FechaEjecucion IS NOT NULL) THEN 1 ELSE 0 END AS ejecucionParcial,
               -- superficie de la orden: cada lote una vez (máximo entre sus renglones de insumo), sumada
               (SELECT SUM(s) FROM (SELECT MAX(d.Superficie) s FROM dbo.Ordenes_Trabajo_Distrib d
                  JOIN dbo.Ordenes_Trabajo_Insumos i ON i.IdOrdenInsumo = d.IdOrdenInsumo
                  WHERE i.IdOrdenTrabajo = o.IdOrdenTrabajo AND d.Aplicar = 1 GROUP BY d.IdLote) x) AS hectareas
        FROM dbo.Ordenes_Trabajo o
        LEFT JOIN dbo.[Tipo Labores] tl ON tl.IdLabor = o.IdTipoLabor
        LEFT JOIN dbo.Contactos c ON c.IdContacto = o.IdContratistaContacto
        WHERE {' AND '.join(where)}
        ORDER BY o.FechaPedido DESC, o.IdOrdenTrabajo DESC
        """,
        tuple(params),
    )
    items = [{**f, "fechaPedido": _d(f["fechaPedido"]), "fechaEjecucion": _d(f["fechaEjecucion"]), "hectareas": _f(f["hectareas"]),
              "ejecucionParcial": bool(f["ejecucionParcial"])}
             for f in filas]
    inicio = (page - 1) * page_size
    pagina = items[inicio : inicio + page_size]
    if filtro_insumo and pagina:
        # Qué insumos de cada orden coincidieron con la búsqueda, con lo usado.
        ids = [o["idOrden"] for o in pagina]
        usados: dict[int, list] = {}
        for r in fetch_all(
            f"SELECT i.IdOrdenTrabajo AS idOrden, p.Producto AS producto, i.CantidadTotal AS cantidad, i.Unidad AS unidad "
            f"FROM dbo.Ordenes_Trabajo_Insumos i JOIN dbo.vw_ProductosBase p ON p.IdProducto = i.IdProducto "
            f"WHERE i.IdOrdenTrabajo IN ({','.join('?' for _ in ids)}) AND {filtro_insumo} ORDER BY i.IdOrdenInsumo",
            (*ids, f"%{insumo.strip()}%", f"%{insumo.strip()}%"),
        ):
            usados.setdefault(r["idOrden"], []).append({"producto": r["producto"], "cantidad": _f(r["cantidad"]), "unidad": r["unidad"]})
        for o in pagina:
            o["insumosCoincidentes"] = usados.get(o["idOrden"], [])
    if pagina:
        # Cultivo/campaña y lotes de cada orden de la página (para mostrarlos en la fila del listado).
        ids = [o["idOrden"] for o in pagina]
        cc: dict[int, list] = {}
        lotes: dict[int, list] = {}
        for r in fetch_all(
            "SELECT DISTINCT i.IdOrdenTrabajo AS idOrden, cu.Cultivo AS cultivo, ca.Campaña AS campania, l.[Numero Lote] AS lote "
            "FROM dbo.Ordenes_Trabajo_Distrib d JOIN dbo.Ordenes_Trabajo_Insumos i ON i.IdOrdenInsumo = d.IdOrdenInsumo "
            "LEFT JOIN dbo.Cultivos cu ON cu.IdCultivo = d.IdCultivo LEFT JOIN dbo.Campañas ca ON ca.IdCampaña = d.IdCampania "
            "LEFT JOIN dbo.Lotes l ON l.IdLote = d.IdLote "
            f"WHERE i.IdOrdenTrabajo IN ({','.join('?' for _ in ids)}) AND d.Aplicar = 1",
            tuple(ids),
        ):
            par = {"cultivo": r["cultivo"], "campania": r["campania"]}
            if r["cultivo"] and par not in cc.setdefault(r["idOrden"], []):
                cc[r["idOrden"]].append(par)
            if r["lote"] and r["lote"] not in lotes.setdefault(r["idOrden"], []):
                lotes[r["idOrden"]].append(r["lote"])
        for o in pagina:
            o["cultivos"] = cc.get(o["idOrden"], [])
            o["lotes"] = sorted(lotes.get(o["idOrden"], []))
    return {"items": pagina, "total": len(items), "page": page, "pageSize": page_size}


def obtener_orden(id_orden: int) -> dict | None:
    cab = fetch_one(
        """
        SELECT o.IdOrdenTrabajo AS idOrden, o.FechaPedido AS fechaPedido, o.FechaEjecucion AS fechaEjecucion,
               o.IdTipoLabor AS idTipoLabor, tl.Labor AS tipoLabor, o.IdContratistaContacto AS idContratistaContacto,
               c.[Razon Social] AS contratista, o.Estado AS estado, o.MotivoAnulacion AS motivoAnulacion,
               o.IdRubro AS idRubro, o.IdCentroCostos AS idCentroCostos, o.Observaciones AS observaciones
        FROM dbo.Ordenes_Trabajo o
        LEFT JOIN dbo.[Tipo Labores] tl ON tl.IdLabor = o.IdTipoLabor
        LEFT JOIN dbo.Contactos c ON c.IdContacto = o.IdContratistaContacto
        WHERE o.IdOrdenTrabajo = ?
        """,
        (id_orden,),
    )
    if cab is None:
        return None
    insumos = fetch_all(
        "SELECT oi.IdOrdenInsumo AS idOrdenInsumo, oi.IdProducto AS idProducto, p.Producto AS producto, p.IngredienteActivo AS ingredienteActivo, "
        "oi.CantidadTotal AS cantidadTotal, oi.Unidad AS unidad "
        "FROM dbo.Ordenes_Trabajo_Insumos oi LEFT JOIN dbo.vw_ProductosBase p ON p.IdProducto = oi.IdProducto WHERE oi.IdOrdenTrabajo = ? ORDER BY oi.IdOrdenInsumo",
        (id_orden,),
    )
    for r in insumos:
        r["cantidadTotal"] = _f(r["cantidadTotal"])
        # Ajustes por recuento físico repartidos a este renglón (recuento.py): el consumo
        # efectivo es cantidadTotal + ajusteRecuento.
        r["ajusteRecuento"] = _f(fetch_one(
            "SELECT SUM(ar.Cantidad) AS c FROM dbo.Ordenes_Trabajo_AjustesRecuento ar "
            "JOIN dbo.Stock_Recuentos_Detalle rd ON rd.IdRecuentoDetalle = ar.IdRecuentoDetalle "
            "JOIN dbo.Stock_Recuentos re ON re.IdRecuento = rd.IdRecuento WHERE re.Anulado = 0 AND ar.IdOrdenInsumo = ?",
            (r["idOrdenInsumo"],),
        )["c"])
        r["distribuciones"] = fetch_all(
            "SELECT d.IdDistrib AS idDistrib, d.IdLote AS idLote, l.[Numero Lote] AS lote, d.IdCultivo AS idCultivo, cu.Cultivo AS cultivo, "
            "d.IdCampania AS idCampania, ca.Campaña AS campania, d.DosisHa AS dosisHa, d.Superficie AS superficie, d.CantidadAsignada AS cantidadAsignada, d.Aplicar AS aplicar "
            "FROM dbo.Ordenes_Trabajo_Distrib d "
            "LEFT JOIN dbo.Lotes l ON l.IdLote = d.IdLote LEFT JOIN dbo.Cultivos cu ON cu.IdCultivo = d.IdCultivo LEFT JOIN dbo.Campañas ca ON ca.IdCampaña = d.IdCampania "
            "WHERE d.IdOrdenInsumo = ? ORDER BY d.IdDistrib",
            (r["idOrdenInsumo"],),
        )
        for d in r["distribuciones"]:
            d["dosisHa"] = _f(d["dosisHa"])
            d["superficie"] = _f(d["superficie"])
            d["cantidadAsignada"] = _f(d["cantidadAsignada"])
            d["aplicar"] = bool(d["aplicar"])
        r["devoluciones"] = fetch_all(
            "SELECT IdDevolucion AS idDevolucion, Fecha AS fecha, Cantidad AS cantidad, Observaciones AS observaciones "
            "FROM dbo.Ordenes_Trabajo_Devoluciones WHERE IdOrdenInsumo = ? ORDER BY IdDevolucion",
            (r["idOrdenInsumo"],),
        )
        for dv in r["devoluciones"]:
            dv["fecha"] = _d(dv["fecha"])
            dv["cantidad"] = _f(dv["cantidad"])
    maquinaria = fetch_all(
        "SELECT IdOrdenMaquinaria AS idOrdenMaquinaria, Descripcion AS descripcion, CostoPorHectarea AS costoPorHectarea, TipoCambioBna AS tipoCambioBna "
        "FROM dbo.Ordenes_Trabajo_Maquinaria WHERE IdOrdenTrabajo = ?",
        (id_orden,),
    )
    # N a N desde 017-imputacion-automatica-costos: una Orden puede tener varias
    # facturas de contratista vinculadas (generaliza el vínculo 1 a 1 anterior).
    # 048: solo lectura — se vinculan desde Compras. Cada factura trae sus NC/ND relacionadas y lo imputado a esta orden.
    from src.features.ordenes import documentos_contratista as dc
    _doc_sql = ("SELECT c.IdDeuda AS idCompra, c.[Tipo documento] AS tipoDocumento, c.[Nro Documento] AS numeroDocumento, "
                "CONVERT(date, c.Fecha) AS fecha, c.Moneda AS moneda, c.[Tipo de Cambio] AS tipoDeCambio, "
                "(SELECT SUM(d.Cantidad * d.[Precio Unitario]) FROM dbo.Det_Compras d WHERE d.IdCompra = c.IdDeuda) AS neto "
                "FROM dbo.Compras c ")
    facturas = fetch_all(_doc_sql + "JOIN dbo.OrdenesContratistaFacturas f ON f.IdCompra = c.IdDeuda WHERE f.IdOrdenTrabajo = ? "
                         "ORDER BY c.Fecha", (id_orden,))
    for fac in facturas:
        fac["neto"] = _f(fac["neto"])
        fac["notasRelacionadas"] = [
            {**n, "neto": _f(n["neto"]), "reparto": dc.reparto(n["idCompra"], id_orden)}
            for n in (fetch_one(_doc_sql + "WHERE c.IdDeuda = ?", (i,)) for i in dc.notas_relacionadas(fac["idCompra"])) if n]
        fac["reparto"] = dc.reparto(fac["idCompra"], id_orden)
    from src.features.ordenes import ejecucion_cultivo as ejec  # 055: ejecución por cultivo y superficie según factura
    parcial = ejec.ejecucion_parcial(id_orden)
    return {
        **cab,
        "fechaPedido": _d(cab["fechaPedido"]),
        "fechaEjecucion": _d(cab["fechaEjecucion"]),
        "insumos": insumos,
        "maquinaria": maquinaria,
        "facturasContratista": facturas,
        "formularioRetiro": formulario_retiro.obtener(id_orden),
        "tieneDevoluciones": any(r["devoluciones"] for r in insumos),
        "editable": cab["estado"] == "Planificada" and not parcial and not any(r["devoluciones"] for r in insumos) and not facturas,
        "ejecucionParcial": parcial,
        "ejecucionPorCultivo": ejec.ejecucion_por_cultivo(id_orden),
    }


# ------------------------------------------------------------------ edición

def editar_orden(id_orden: int, datos: dict, confirmar: bool = False) -> None:
    actual = obtener_orden(id_orden)
    if actual is None:
        raise ValueError([f"La orden {id_orden} no existe."])
    if not actual["editable"]:
        raise ValueError(["La orden no se puede editar: ya tiene devoluciones, factura de contratista vinculada, o no está Planificada. Anulala con un motivo para corregirla."])

    sin_cultivo = datos.get("idRubro") is not None or datos.get("idCentroCostos") is not None
    renglones, consumo = _repartir_y_validar(_sin_lotes_que_no_requieren_el_insumo(datos["renglones"]))
    _validar_unidades(renglones)
    datos = {**datos, "renglones": renglones}
    negativos = []
    for pid, total in consumo.items():
        existencia_actual_orden = sum(
            r["cantidadTotal"] for r in actual["insumos"] if r["idProducto"] == pid
        )
        existencia = _existencia(pid) + existencia_actual_orden
        if existencia - total < -TOLERANCIA:
            negativos.append(f"{_nombre_producto(pid)}: hay {existencia:g} {_unidad_base(pid)} (liberando lo que ya usaba esta orden) y la orden retira {total:g}.")
    if negativos and not confirmar:
        raise RequiereConfirmacion(negativos)

    ids_insumos = [r["idOrdenInsumo"] for r in actual["insumos"]]
    stmts: list = []
    for idi in ids_insumos:
        stmts.append(("DELETE FROM dbo.Ordenes_Trabajo_Distrib WHERE IdOrdenInsumo = ?", (idi,)))
    if ids_insumos:
        marcas = ",".join("?" for _ in ids_insumos)
        stmts.append((f"DELETE FROM dbo.Ordenes_Trabajo_Insumos WHERE IdOrdenInsumo IN ({marcas})", tuple(ids_insumos)))
    stmts.append((
        "UPDATE dbo.Ordenes_Trabajo SET FechaPedido = ?, IdTipoLabor = ?, IdContratistaContacto = ?, IdRubro = ?, IdCentroCostos = ?, Observaciones = ? WHERE IdOrdenTrabajo = ?",
        (
            as_sql_datetime(datos["fecha"]), datos["idTipoLabor"], datos.get("idContratistaContacto"),
            datos.get("idRubro") if sin_cultivo else None, datos.get("idCentroCostos") if sin_cultivo else None,
            datos.get("observaciones") or None, id_orden,
        ),
    ))
    for r in datos["renglones"]:
        total = r["cantidadTotal"]

        def linea(res: list, r=r, total=total) -> tuple:
            return (
                "INSERT INTO dbo.Ordenes_Trabajo_Insumos (IdOrdenTrabajo, IdProducto, CantidadTotal, Unidad) OUTPUT INSERTED.IdOrdenInsumo VALUES (?, ?, ?, ?)",
                (id_orden, r["idProducto"], total, r["unidad"]),
            )

        idx_insumo = len(stmts)
        stmts.append(linea)
        for d in r["distribuciones"]:

            def dist(res: list, d=d, idx_insumo=idx_insumo) -> tuple:
                return (
                    "INSERT INTO dbo.Ordenes_Trabajo_Distrib (IdOrdenInsumo, IdLote, IdCultivo, IdCampania, DosisHa, Superficie, CantidadAsignada, Aplicar) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (res[idx_insumo], d["idLote"], d["idCultivo"], d["idCampania"], d["dosisHa"], d["superficie"], d["cantidadAsignada"], 1 if d.get("aplicar", True) else 0),
                )

            stmts.append(dist)
    execute_write_transaction(stmts)
    # La distribución por Lote/Cultivo/Campaña de esta orden pudo haber
    # cambiado: recalcula cualquier propuesta del motor de imputación que
    # dependía del consumo anterior (017-imputacion-automatica-costos).
    ids_producto = {r["idProducto"] for r in actual["insumos"]} | {r["idProducto"] for r in datos["renglones"]}
    _recalcular_imputacion_por_productos(ids_producto)


# ------------------------------------------------------------------ transiciones de estado

def ejecutar_orden(id_orden: int, fecha_ejecucion) -> None:
    actual = obtener_orden(id_orden)
    if actual is None:
        raise ValueError([f"La orden {id_orden} no existe."])
    if actual["estado"] != "Planificada":
        raise ValueError([f"Solo se puede ejecutar una orden Planificada (está {actual['estado']})."])
    from src.features.ordenes import ejecucion_cultivo as ejec  # 055: los cultivos pendientes toman esta fecha
    fecha_cultivos = str(fecha_ejecucion)[:10]
    execute_write_transaction([
        *ejec.al_ejecutar_orden_entera(id_orden, fecha_cultivos),
        ("UPDATE dbo.Ordenes_Trabajo SET Estado = 'Ejecutada', FechaEjecucion = ? WHERE IdOrdenTrabajo = ?", (as_sql_datetime(fecha_ejecucion), id_orden)),
    ])


def corregir_fecha_ejecucion(id_orden: int, fecha_ejecucion) -> None:
    """Corrige la fecha de ejecución de una orden ya Ejecutada (ej. se marcó
    con la fecha del día por error, en vez de la fecha real de la labor).
    No cambia el estado ni ningún otro dato de la orden."""
    actual = obtener_orden(id_orden)
    if actual is None:
        raise ValueError([f"La orden {id_orden} no existe."])
    if actual["estado"] != "Ejecutada":
        raise ValueError([f"Solo se puede corregir la fecha de ejecución de una orden Ejecutada (está {actual['estado']})."])
    execute_write_transaction([
        ("UPDATE dbo.Ordenes_Trabajo SET FechaEjecucion = ? WHERE IdOrdenTrabajo = ?", (as_sql_datetime(fecha_ejecucion), id_orden)),
    ])


def corregir_hectareas(id_orden: int, superficies: dict[int, float], usuario: str = "sistema") -> dict:
    """Hectáreas realmente aplicadas por lote (04/11/2026, orden 162: agua en los lotes). Solo cambia la superficie
    de cada lote y vuelve a repartir la cantidad de cada insumo entre los lotes (dosis × superficie, FR-003). No toca
    cantidades retiradas, stock, devoluciones ni ajustes de recuento: cambia a qué cultivo va el costo."""
    orden = obtener_orden(id_orden)
    if orden is None:
        raise ValueError([f"La orden {id_orden} no existe."])
    if orden["estado"] == "Anulada":
        raise ValueError(["La orden está anulada."])
    lotes = {d["idLote"] for r in orden["insumos"] for d in r["distribuciones"]}
    ajenos = set(superficies) - lotes
    if ajenos:
        raise ValueError([f"Hay lotes que no son de esta orden ({', '.join(map(str, sorted(ajenos)))})."])
    if any(v < 0 for v in superficies.values()):
        raise ValueError(["Las hectáreas no pueden ser negativas."])

    sentencias = []
    for r in orden["insumos"]:
        distrib = [{**d, "superficie": superficies.get(d["idLote"], d["superficie"])} for d in r["distribuciones"]]
        if r["cantidadTotal"] and not any(d["aplicar"] and d["dosisHa"] * d["superficie"] > 0 for d in distrib):
            raise ValueError([f"«{r['producto']}» quedaría sin ningún lote donde repartirse."])
        for d in distribucion.repartir_total(r["cantidadTotal"], distrib):
            sentencias.append((
                "UPDATE dbo.Ordenes_Trabajo_Distrib SET Superficie = ?, CantidadAsignada = ? WHERE IdDistrib = ?",
                (d["superficie"], d["cantidadAsignada"], d["idDistrib"]),
            ))
    execute_write_transaction([lambda _r, s=s: s for s in sentencias])
    _recalcular_imputacion_por_productos({r["idProducto"] for r in orden["insumos"]})
    from src.features.ordenes import documentos_contratista as dc  # 048: el reparto del contratista sigue a la superficie
    for id_compra in dc.facturas_de_orden(id_orden):
        dc.recalcular(id_compra, usuario)
    return reparto_por_cultivo(id_orden)


def reparto_por_cultivo(id_orden: int) -> list[dict]:
    """Hectáreas y cantidad efectiva (retirado + ajuste de recuento) de cada insumo por cultivo."""
    orden = obtener_orden(id_orden) or {"insumos": []}
    filas: dict[tuple, dict] = {}
    for r in orden["insumos"]:
        efectivo = r["cantidadTotal"] + r["ajusteRecuento"]
        for d in r["distribuciones"]:
            if not d["aplicar"]:
                continue
            k = (d["cultivo"], r["producto"])
            f = filas.setdefault(k, {"cultivo": d["cultivo"], "producto": r["producto"], "unidad": r["unidad"], "cantidad": 0.0})
            parte = d["cantidadAsignada"] / r["cantidadTotal"] if r["cantidadTotal"] else 0.0
            f["cantidad"] = round(f["cantidad"] + efectivo * parte, 4)
    return sorted(filas.values(), key=lambda f: (f["cultivo"] or "", f["producto"] or ""))


def anular_orden(id_orden: int, motivo: str, usuario: str = "sistema") -> None:
    if not (motivo or "").strip():
        raise ValueError(["Indicá el motivo de la anulación."])
    actual = obtener_orden(id_orden)
    if actual is None:
        raise ValueError([f"La orden {id_orden} no existe."])
    if actual["estado"] == "Anulada":
        raise ValueError(["La orden ya está anulada."])
    # Anular pone Estado='Anulada': calcular_stock excluye las órdenes anuladas de
    # sus salidas (WHERE ot.Estado <> 'Anulada' en stock_datos.py), así que las
    # capas FIFO que había consumido quedan libres de inmediato — se recalcula
    # desde los datos, no hace falta revertir nada campo por campo. Pero una
    # devolución ya registrada reingresó stock como un `Stock_Ajustes` aparte
    # (registrar_devolucion), que NO está atado al estado de la orden: si no se
    # anula también ese ajuste, anular la orden devolvería el total consumido
    # Y dejaría vigente lo ya devuelto, duplicando el reingreso (hallazgo de
    # `/speckit-implement` T066, verificado con un caso real).
    execute_write_transaction([
        ("UPDATE dbo.Ordenes_Trabajo SET Estado = 'Anulada', MotivoAnulacion = ? WHERE IdOrdenTrabajo = ?", (motivo.strip(), id_orden)),
        (
            "UPDATE dbo.Stock_Ajustes SET Anulado = 1, MotivoAnulacion = ? WHERE Motivo = ? AND ISNULL(Anulado, 0) = 0",
            (f"Orden de trabajo {id_orden} anulada: {motivo.strip()}", f"Devolución de orden de trabajo {id_orden}"),
        ),
    ])
    # El consumo de esta orden ya no cuenta (Estado='Anulada'): cualquier
    # propuesta del motor de imputación que dependía de él queda desactualizada.
    _recalcular_imputacion_por_productos({r["idProducto"] for r in actual["insumos"]})
    from src.features.ordenes import documentos_contratista as dc  # 048: sin la orden anulada, se reimputan sus facturas
    dc.quitar_orden(id_orden, usuario)


# ------------------------------------------------------------------ devoluciones (Historia 2)

def _renglon_insumo(id_orden_insumo: int) -> dict | None:
    fila = fetch_one(
        "SELECT IdOrdenInsumo AS idOrdenInsumo, IdOrdenTrabajo AS idOrdenTrabajo, IdProducto AS idProducto, CantidadTotal AS cantidadTotal "
        "FROM dbo.Ordenes_Trabajo_Insumos WHERE IdOrdenInsumo = ?",
        (id_orden_insumo,),
    )
    if fila is None:
        return None
    fila["cantidadTotal"] = _f(fila["cantidadTotal"])
    devuelto = fetch_one("SELECT SUM(Cantidad) AS s FROM dbo.Ordenes_Trabajo_Devoluciones WHERE IdOrdenInsumo = ?", (id_orden_insumo,))
    fila["devuelto"] = _f(devuelto["s"] if devuelto else 0)
    return fila


def registrar_devolucion(id_orden_insumo: int, datos: dict) -> int:
    renglon = _renglon_insumo(id_orden_insumo)
    if renglon is None:
        raise ValueError([f"El renglón {id_orden_insumo} no existe."])
    if datos["cantidad"] <= 0:
        raise ValueError(["La cantidad a devolver debe ser mayor a cero."])
    if datos["cantidad"] > renglon["cantidadTotal"] - renglon["devuelto"] + TOLERANCIA:
        raise ValueError([f"No se puede devolver más de lo retirado y no devuelto ({renglon['cantidadTotal'] - renglon['devuelto']:g})."])

    def linea(_r: list) -> tuple:
        return (
            "INSERT INTO dbo.Ordenes_Trabajo_Devoluciones (IdOrdenInsumo, Fecha, Cantidad, Observaciones) OUTPUT INSERTED.IdDevolucion VALUES (?, ?, ?, ?)",
            (id_orden_insumo, as_sql_datetime(datos["fecha"]), datos["cantidad"], datos.get("observaciones") or None),
        )

    # La devolución reingresa al stock como una entrada nueva (una capa FIFO más,
    # con el mismo costo que la última capa conocida del producto — mismo criterio
    # heredado que un sobrante de ajuste en Remitos, stock_datos.py línea ~181), y
    # reduce el consumo efectivo de la orden: `calcular_stock` ya lee
    # `CantidadTotal` de `Ordenes_Trabajo_Insumos` como la salida bruta, así que la
    # devolución debe entrar como una capa de remito-equivalente para que el saldo
    # neto sea correcto. Se modela como un ajuste de stock con motivo "Devolución
    # orden N", reutilizando `Stock_Ajustes` (ya soportado por stock_datos.py).
    def ajuste(_r: list) -> tuple:
        return (
            "INSERT INTO dbo.Stock_Ajustes (Fecha, IdProducto, Cantidad, CostoUnitario, Motivo) VALUES (?, ?, ?, NULL, ?)",
            (as_sql_datetime(datos["fecha"]), renglon["idProducto"], datos["cantidad"], f"Devolución de orden de trabajo {renglon['idOrdenTrabajo']}"),
        )

    resultados = execute_write_transaction([linea, ajuste])
    return resultados[0]


# ------------------------------------------------------------------ maquinaria propia (Historia 3)

def agregar_maquinaria(id_orden: int, datos: dict) -> dict:
    orden = obtener_orden(id_orden)
    if orden is None:
        raise ValueError([f"La orden {id_orden} no existe."])
    if not datos.get("descripcion", "").strip():
        raise ValueError(["Indicá qué máquina se usó."])
    if datos["costoPorHectarea"] <= 0:
        raise ValueError(["El costo por hectárea debe ser mayor a cero."])
    distribuciones = [d for r in orden["insumos"] for d in r["distribuciones"]]
    resultado_costeo = costeo.costo_maquinaria(datos["costoPorHectarea"], distribuciones)

    def linea(_r: list) -> tuple:
        return (
            "INSERT INTO dbo.Ordenes_Trabajo_Maquinaria (IdOrdenTrabajo, Descripcion, CostoPorHectarea, TipoCambioBna) OUTPUT INSERTED.IdOrdenMaquinaria VALUES (?, ?, ?, ?)",
            (id_orden, datos["descripcion"].strip(), datos["costoPorHectarea"], datos.get("tipoCambioBna")),
        )

    resultados = execute_write_transaction([linea])
    return {"idOrdenMaquinaria": resultados[0], **resultado_costeo}


# 048: la factura del contratista se vincula desde Compras (ordenes.documentos_contratista.fijar_vinculos).


# ------------------------------------------------------------------ catálogo de labores (Historia 7)

def crear_tipo_labor(nombre: str) -> int:
    nombre = (nombre or "").strip()
    if not nombre:
        raise ValueError(["Indicá el nombre de la labor."])
    if fetch_one("SELECT 1 AS x FROM dbo.[Tipo Labores] WHERE Labor = ?", (nombre,)):
        raise ValueError([f"Ya existe el tipo de labor «{nombre}»."])
    resultados = execute_write_transaction([
        ("INSERT INTO dbo.[Tipo Labores] (Labor) OUTPUT INSERTED.IdLabor VALUES (?)", (nombre,)),
    ])
    return resultados[0]
