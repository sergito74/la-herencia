"""Acceso a datos del motor de auto-clasificación (017-imputacion-automatica-costos)."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timezone


class CorridaNoVigente(Exception):
    """La corrida que se intenta aprobar ya no es la vigente para su renglón (409)."""

from src.db.connection import execute_write, execute_write_transaction, fetch_all, fetch_one

_COLUMNAS = (
    "p.IdPropuesta AS idPropuesta, p.IdCorrida AS idCorrida, p.Origen AS origen, "
    "p.IdDetalleCompra AS idDetalleCompra, p.IdOrdenTrabajo AS idOrdenTrabajo, "
    "p.IdLote AS idLote, p.IdCultivo AS idCultivo, p.IdCampania AS idCampania, "
    "p.IdCentroCosto AS idCentroCosto, p.EsGanaderia AS esGanaderia, p.Importe AS importe, "
    "p.Estado AS estado, p.FechaCalculo AS fechaCalculo, p.FechaAprobacion AS fechaAprobacion, "
    "p.UsuarioAprobacion AS usuarioAprobacion"
    ", p.Cantidad AS cantidad, p.Unidad AS unidad"
)


# 050 (17/11/2026, re-auditoría): una sola regla de imputación vigente para todas las consultas — la última corrida del
# mismo renglón y del mismo origen (no reemplazada, con desempate), y para insumos/directos solo la del origen que
# corresponde a la clasificación del renglón (Insumo ↔ Va a stock; Directo ↔ cultivo, ganadería o gasto general).
_VIGENTE_SQL = (
    "p.Estado <> 'Reemplazada' AND p.IdCorrida = (SELECT TOP 1 p2.IdCorrida FROM dbo.ImputacionPropuestas p2 "
    "WHERE p2.IdDetalleCompra = p.IdDetalleCompra AND p2.Origen = p.Origen AND p2.Estado <> 'Reemplazada' "
    "ORDER BY p2.FechaCalculo DESC, p2.IdPropuesta DESC) "
    "AND (p.Origen = 'Contratista' OR NOT EXISTS (SELECT 1 FROM dbo.TamizRenglones tzv WHERE tzv.IdDetalleCompra = p.IdDetalleCompra "
    "AND tzv.Vigente = 1 AND NOT ((p.Origen = 'Insumo' AND tzv.Destino = 'CultivoStock') "
    "OR (p.Origen = 'Directo' AND tzv.Destino IN ('Cultivo', 'Ganaderia', 'Estructura')))))"
)


def marcar_reemplazada(id_detalle_compra: int, origen: str) -> int:
    """050: la imputación de un origen que ya no corresponde queda como historia (Estado 'Reemplazada'), sin borrarse:
    se conservan la fecha y el usuario de la aprobación. Devuelve las fracciones marcadas."""
    return execute_write(
        "UPDATE dbo.ImputacionPropuestas SET Estado = 'Reemplazada' WHERE IdDetalleCompra = ? AND Origen = ? AND Estado <> 'Reemplazada'",
        (id_detalle_compra, origen),
    )


def guardar_corrida(origen: str, id_detalle_compra: int, fracciones: list[dict]) -> str:
    """Inserta una corrida nueva (todas sus fracciones) con un `IdCorrida` propio.

    No borra ni toca corridas anteriores de ese renglón — la vigente es
    siempre la de `FechaCalculo` más reciente (`corrida_vigente`). Cada
    fracción es un dict con las claves de `ImputacionPropuestas` (salvo
    `idPropuesta`/`idCorrida`/`fechaCalculo`, que pone esta función); si no
    trae `estado`, se guarda `'Pendiente'`.
    """
    if not fracciones:
        raise ValueError("guardar_corrida requiere al menos una fracción")

    id_corrida = str(uuid.uuid4())
    statements = [
        (
            "INSERT INTO dbo.ImputacionPropuestas "
            "(IdCorrida, Origen, IdDetalleCompra, IdOrdenTrabajo, IdLote, IdCultivo, IdCampania, "
            "IdCentroCosto, EsGanaderia, Importe, Estado, FechaAprobacion, Cantidad, Unidad, IdParte) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                id_corrida,
                origen,
                id_detalle_compra,
                f.get("idOrdenTrabajo"),
                f.get("idLote"),
                f.get("idCultivo"),
                f.get("idCampania"),
                f.get("idCentroCosto"),
                f.get("esGanaderia"),
                f["importe"],
                f.get("estado", "Pendiente"),
                f.get("fechaAprobacion"),
                f.get("cantidad"),
                f.get("unidad"),
                f.get("idParte"),
            ),
        )
        for f in fracciones
    ]
    execute_write_transaction(statements)
    return id_corrida


def detalle_compra_de_corrida(id_corrida: str) -> int | None:
    fila = fetch_one("SELECT TOP 1 IdDetalleCompra FROM dbo.ImputacionPropuestas WHERE IdCorrida = ?", (id_corrida,))
    return fila["IdDetalleCompra"] if fila else None


def origen_de_corrida(id_corrida: str) -> str | None:
    fila = fetch_one("SELECT TOP 1 Origen FROM dbo.ImputacionPropuestas WHERE IdCorrida = ?", (id_corrida,))
    return fila["Origen"] if fila else None


def info_fraccion(id_propuesta: int) -> dict | None:
    fila = fetch_one(
        "SELECT p.IdDetalleCompra AS idDetalleCompra, dc.IdFormulado AS idProducto, p.EsGanaderia AS esGanaderia "
        "FROM dbo.ImputacionPropuestas p JOIN dbo.Det_Compras dc ON dc.IdDetalleCompra = p.IdDetalleCompra "
        "WHERE p.IdPropuesta = ?",
        (id_propuesta,),
    )
    return fila


def actualizar_referencia(id_producto: int, es_ganaderia: bool, id_cultivo: int | None, id_campania: int | None) -> None:
    """UPSERT en `ImputacionReferencias` (lado de escritura del aprendizaje
    simple, FR-008 — el lado de lectura es `obtener_referencia`)."""
    execute_write_transaction(
        [
            (
                "IF EXISTS (SELECT 1 FROM dbo.ImputacionReferencias WHERE IdProducto = ? AND EsGanaderia = ?) "
                "UPDATE dbo.ImputacionReferencias SET IdCultivo = ?, IdCampania = ?, FechaActualizacion = SYSUTCDATETIME() "
                "WHERE IdProducto = ? AND EsGanaderia = ? "
                "ELSE "
                "INSERT INTO dbo.ImputacionReferencias (IdProducto, EsGanaderia, IdCultivo, IdCampania) VALUES (?, ?, ?, ?)",
                (
                    id_producto, 1 if es_ganaderia else 0,
                    id_cultivo, id_campania, id_producto, 1 if es_ganaderia else 0,
                    id_producto, 1 if es_ganaderia else 0, id_cultivo, id_campania,
                ),
            )
        ]
    )


def aprobar_corrida(id_corrida: str, correcciones: list[dict] | None = None, usuario: str | None = None) -> None:
    """Marca toda la corrida como `Aprobada`, aplicando primero las
    correcciones puntuales que traiga (FR-007), y actualiza `ImputacionReferencias`
    para los productos corregidos (FR-008). 409 si la corrida ya no es la
    vigente de su renglón. `usuario` (NombreUsuario de 016-autenticacion)
    queda registrado en `UsuarioAprobacion` — control interno mínimo, sin
    ser un historial de auditoría completo (hallazgo de revisión financiera,
    2026-09-25)."""
    id_detalle_compra = detalle_compra_de_corrida(id_corrida)
    if id_detalle_compra is None:
        raise ValueError(f"Corrida {id_corrida} no existe")
    # 048: comparar sin distinguir mayúsculas (uuid de Python en minúsculas vs uniqueidentifier de SQL en mayúsculas)
    # y dentro del mismo origen (IdDetalleCompra de un insumo puede coincidir con el IdCompra de un contratista).
    vigente = corrida_vigente(id_detalle_compra, origen_de_corrida(id_corrida))
    if str(vigente or "").upper() != str(id_corrida).upper():
        raise CorridaNoVigente(f"Corrida {id_corrida} ya no es la vigente para el renglón {id_detalle_compra}")

    # La verificación de vigencia va dentro del mismo UPDATE, con bloqueo de rango sobre el renglón: un recálculo
    # que llegue en el medio espera a que termine la aprobación (o la aprobación ve 0 filas y se rechaza).
    origen = origen_de_corrida(id_corrida)
    sigue_vigente = (
        "AND IdCorrida = (SELECT TOP 1 q.IdCorrida FROM dbo.ImputacionPropuestas q WITH (UPDLOCK, HOLDLOCK) "
        "WHERE q.IdDetalleCompra = ? AND q.Origen = ? AND q.Estado <> 'Reemplazada' ORDER BY q.FechaCalculo DESC, q.IdPropuesta DESC)"
    )
    statements: list = [(
        f"UPDATE dbo.ImputacionPropuestas SET Estado = 'Aprobada', FechaAprobacion = SYSUTCDATETIME(), UsuarioAprobacion = ? "
        f"WHERE IdCorrida = ? {sigue_vigente}",
        (usuario, id_corrida, id_detalle_compra, origen),
    )]
    for c in correcciones or []:
        sets, params = [], []
        for campo, columna in (("idLote", "IdLote"), ("idCultivo", "IdCultivo"), ("idCampania", "IdCampania"), ("importe", "Importe")):
            if c.get(campo) is not None:
                sets.append(f"{columna} = ?")
                params.append(c[campo])
        if sets:
            params += [c["idPropuesta"], id_corrida]
            statements.append((f"UPDATE dbo.ImputacionPropuestas SET {', '.join(sets)} WHERE IdPropuesta = ? AND IdCorrida = ?", tuple(params)))

    filas = execute_write_transaction(statements)
    if not filas or not filas[0]:
        raise CorridaNoVigente(f"Corrida {id_corrida} ya no es la vigente para el renglón {id_detalle_compra}")

    for c in correcciones or []:
        if c.get("idCultivo") is None and c.get("idCampania") is None:
            continue
        fraccion = info_fraccion(c["idPropuesta"])
        if fraccion is None or fraccion.get("idProducto") is None:
            continue
        actualizar_referencia(fraccion["idProducto"], bool(fraccion.get("esGanaderia")), c.get("idCultivo"), c.get("idCampania"))


def guardar_requiere_intervencion(origen: str, id_detalle_compra: int, motivo: str) -> str:
    """Guarda una corrida de una sola fila `Estado='RequiereIntervencion'`,
    sin fracciones de reparto — el `motivo` (`sinOrdenVinculada`/`repartoNoCierra`)
    queda como `Importe=0` con una convención de columna: se reusa `IdCentroCosto`
    como `NULL` y se documenta el motivo fuera de esta tabla (en la respuesta del
    endpoint, calculado on-demand — no hace falta persistir texto libre)."""
    return guardar_corrida(origen, id_detalle_compra, [{"importe": 0.0, "estado": "RequiereIntervencion"}])


def pendientes_intervencion(page: int = 1, page_size: int = 50) -> list[dict]:
    offset = max(page - 1, 0) * page_size
    return fetch_all(
        f"SELECT {_COLUMNAS} FROM dbo.ImputacionPropuestas p "
        f"WHERE p.Estado = 'RequiereIntervencion' AND {_VIGENTE_SQL} "
        "ORDER BY p.FechaCalculo DESC "
        "OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",
        (offset, page_size),
    )


def marcar_stock_sin_consumir_aprobada(fracciones: list[dict]) -> list[dict]:
    """La fracción "en stock sin consumir" (`esStock=True`, sin Orden/Lote/Cultivo/
    Campaña) no requiere aprobación del usuario — se guarda directo `Aprobada`
    (FR-002)."""
    ahora = datetime.now(timezone.utc)
    resultado = []
    for f in fracciones:
        if f.get("esStock"):
            resultado.append({**f, "estado": "Aprobada", "fechaAprobacion": ahora})
        else:
            resultado.append(f)
    return resultado


def corrida_vigente(id_detalle_compra: int, origen: str | None = None) -> str | None:
    """Última corrida del renglón. 048: con `origen`, solo de ese origen; sin él, solo insumos (`Origen <> 'Contratista'`):
    el IdDetalleCompra de un insumo puede coincidir con el IdCompra de una factura de contratista."""
    filtro, params = ("AND Origen = ?", (id_detalle_compra, origen)) if origen else ("AND Origen <> 'Contratista'", (id_detalle_compra,))
    fila = fetch_one(
        "SELECT TOP 1 IdCorrida FROM dbo.ImputacionPropuestas "
        f"WHERE IdDetalleCompra = ? {filtro} AND Estado <> 'Reemplazada' ORDER BY FechaCalculo DESC, IdPropuesta DESC",
        params,
    )
    return fila["IdCorrida"] if fila else None


def listar_propuestas(
    estado: str | None = None,
    origen: str | None = None,
    id_detalle_compra: int | None = None,
    page: int = 1,
    page_size: int = 50,
) -> list[dict]:
    """Lista las fracciones de la corrida vigente de cada renglón (no las corridas viejas)."""
    where = [_VIGENTE_SQL]
    params: list = []
    if estado:
        where.append("p.Estado = ?")
        params.append(estado)
    if origen:
        where.append("p.Origen = ?")
        params.append(origen)
    if id_detalle_compra is not None:
        where.append("p.IdDetalleCompra = ?")
        params.append(id_detalle_compra)

    offset = max(page - 1, 0) * page_size
    return fetch_all(
        f"SELECT {_COLUMNAS} FROM dbo.ImputacionPropuestas p WHERE {' AND '.join(where)} "
        "ORDER BY p.FechaCalculo DESC, p.IdPropuesta "
        "OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",
        (*params, offset, page_size),
    )


def det_compra_producto(id_detalle_compra: int) -> int | None:
    """`IdFormulado` (producto) del renglón de factura, o `None` si no es un insumo."""
    fila = fetch_one("SELECT IdFormulado FROM dbo.Det_Compras WHERE IdDetalleCompra = ?", (id_detalle_compra,))
    return fila["IdFormulado"] if fila else None


def vinculos_remito_para_compra(id_detalle_compra: int) -> list[dict]:
    """Renglones de remito vinculados a este renglón de factura, con la cantidad
    remitida de cada uno (`tblRemitoCompra`, fuente de verdad del vínculo)."""
    return fetch_all(
        "SELECT v.IdDetalleRemito AS idDetalleRemito, v.CantidadRemitida AS cantidadRemitida, "
        "rd.[Unidad Medida] AS unidad, d.Unidad AS unidadCompra, "
        "(SELECT SUM(x.CantidadRemitida) FROM dbo.tblRemitoCompra x WHERE x.IdDetalleRemito = v.IdDetalleRemito) AS sumaVinculadaRemito "
        "FROM dbo.tblRemitoCompra v "
        "JOIN dbo.Remitos_Detalles rd ON rd.IdDetalleRemito = v.IdDetalleRemito "
        "JOIN dbo.Det_Compras d ON d.IdDetalleCompra = v.IdDetalleCompra "
        "WHERE v.IdDetalleCompra = ?",
        (id_detalle_compra,),
    )


def nombres_cultivos() -> dict[int, str]:
    filas = fetch_all("SELECT IdCultivo AS id, Cultivo AS nombre FROM dbo.Cultivos")
    return {f["id"]: f["nombre"] for f in filas}


def nombres_campanias() -> dict[int, str]:
    filas = fetch_all("SELECT [IdCampaña] AS id, [Campaña] AS nombre FROM dbo.Campañas")
    return {f["id"]: f["nombre"] for f in filas}


def orden_trabajo_info(id_orden_trabajo: int) -> dict | None:
    return fetch_one(
        "SELECT o.IdOrdenTrabajo AS idOrdenTrabajo, o.IdRubro AS idRubro, o.IdCentroCostos AS idCentroCostos, "
        "COALESCE(o.FechaEjecucion, o.FechaPedido) AS fecha, tl.Labor AS labor "
        "FROM dbo.Ordenes_Trabajo o LEFT JOIN dbo.[Tipo Labores] tl ON tl.IdLabor = o.IdTipoLabor WHERE o.IdOrdenTrabajo = ?",
        (id_orden_trabajo,),
    )


def distribucion_de_orden_insumo(id_orden_insumo: int) -> list[dict]:
    return fetch_all(
        "SELECT IdLote AS idLote, IdCultivo AS idCultivo, IdCampania AS idCampania, "
        "CantidadAsignada AS cantidadAsignada "
        "FROM dbo.Ordenes_Trabajo_Distrib WHERE IdOrdenInsumo = ? AND Aplicar = 1",
        (id_orden_insumo,),
    )


def distribucion_de_orden(id_orden_trabajo: int) -> list[dict]:
    """Superficie por Lote/Cultivo/Campaña de una Orden completa (todos sus
    renglones de insumo), para prorratear el costo de un contratista/maquinaria
    (mismo criterio que `ordenes.costeo`, spec 011)."""
    return fetch_all(
        # 048: MAX por lote (no SUM): cada renglón de insumo repite la superficie del lote; sumarla la multiplicaba
        # por la cantidad de productos de la orden.
        "SELECT d.IdLote AS idLote, d.IdCultivo AS idCultivo, d.IdCampania AS idCampania, "
        "MAX(d.Superficie) AS superficie "
        "FROM dbo.Ordenes_Trabajo_Distrib d JOIN dbo.Ordenes_Trabajo_Insumos oi ON oi.IdOrdenInsumo = d.IdOrdenInsumo "
        "WHERE oi.IdOrdenTrabajo = ? AND d.Aplicar = 1 "
        "GROUP BY d.IdLote, d.IdCultivo, d.IdCampania",
        (id_orden_trabajo,),
    )


# 048: rubros de labor del contratista, y rubros que NO se reparten por la orden (insumos y otros negocios).
# Sergio 06/11: Cosecha, Disqueado y Embolsado de grano nunca tienen orden de trabajo (sin insumos propios): no se vinculan, siguen
# con su imputación manual.
RUBROS_LABOR = ("Fumigacion", "Siembra", "Fertilizacion")
RUBROS_FUERA_REPARTO = ("Semillas", "Fertilizantes", "Herbicidas", "Insecticidas", "Fungicidas",
                        "Hacienda", "Trabajos Maq. Propia", "Gastos Comercializacion")


def total_neto_compra(id_compra: int) -> dict | None:
    """048: neto repartible (sin signo) — todos los renglones salvo `RUBROS_FUERA_REPARTO`."""
    marcas = ",".join("?" * len(RUBROS_FUERA_REPARTO))
    return fetch_one(
        "SELECT c.Moneda AS moneda, c.[Tipo de Cambio] AS tipoDeCambio, c.[Tipo documento] AS tipoDocumento, "
        # 13/11/2026: ABS del total, no de cada renglón — un renglón de descuento (ej. Gutiérrez 0565, remediación
        # −$308.280) se resta; antes se sumaba.
        "(SELECT ABS(SUM(ISNULL(d.Cantidad, 0) * ISNULL(d.[Precio Unitario], 0))) FROM dbo.Det_Compras d "
        " LEFT JOIN dbo.Rubros r ON r.IdRubro = d.IdRubro "
        f" WHERE d.IdCompra = c.IdDeuda AND (r.Rubro IS NULL OR r.Rubro NOT IN ({marcas}))) AS neto "
        "FROM dbo.Compras c WHERE c.IdDeuda = ?",
        (*RUBROS_FUERA_REPARTO, id_compra),
    )


def renglones_repartibles(id_compra: int) -> list[dict]:
    """048 (13/11/2026): renglones del neto repartible con su imputación manual (cultivo por nombre de destino,
    campaña) — el reparto por órdenes respeta lo que Sergio imputó a mano por cultivo/campaña."""
    marcas = ",".join("?" * len(RUBROS_FUERA_REPARTO))
    return fetch_all(
        "SELECT ISNULL(d.Cantidad, 0) * ISNULL(d.[Precio Unitario], 0) AS neto, cu.IdCultivo AS idCultivo, "
        "d.IdCampaña AS idCampania, r.Rubro AS rubro, d.[Producto/Servicio] AS descripcion FROM dbo.Det_Compras d "
        "LEFT JOIN dbo.Rubros r ON r.IdRubro = d.IdRubro "
        "LEFT JOIN dbo.DestinoCompras de ON de.IdDestino = d.IdDestino "
        "LEFT JOIN dbo.Cultivos cu ON cu.Cultivo = de.Destino "
        f"WHERE d.IdCompra = ? AND (r.Rubro IS NULL OR r.Rubro NOT IN ({marcas})) ORDER BY d.IdDetalleCompra",
        (id_compra, *RUBROS_FUERA_REPARTO),
    )


def en_reparto_por_ordenes(id_detalle_compra: int) -> bool:
    """17/11/2026: renglón de labor (rubro que no queda fuera del reparto) de una factura de contratista con reparto
    por órdenes vigente: su costo entra por las órdenes, no por una imputación propia."""
    f = fetch_one(
        "SELECT d.IdCompra AS c, r.Rubro AS rubro FROM dbo.Det_Compras d LEFT JOIN dbo.Rubros r ON r.IdRubro = d.IdRubro "
        "WHERE d.IdDetalleCompra = ?", (id_detalle_compra,))
    if not f or (f["rubro"] in RUBROS_FUERA_REPARTO):
        return False
    return reparto_contratista_vigente(f["c"]) is not None


def reparto_contratista_vigente(id_compra: int) -> str | None:
    """048: `IdCorrida` de la ÚLTIMA corrida APROBADA de contratista del documento, si tiene reparto (alguna
    fracción con orden). Una corrida Pendiente posterior (ej. /recalcular) no la reemplaza; una aprobada sin
    orden es un retiro."""
    fila = fetch_one(
        "SELECT TOP 1 IdCorrida, MAX(CASE WHEN IdOrdenTrabajo IS NOT NULL THEN 1 ELSE 0 END) AS conOrden "
        "FROM dbo.ImputacionPropuestas WHERE IdDetalleCompra = ? AND Origen = 'Contratista' AND Estado = 'Aprobada' "
        "GROUP BY IdCorrida ORDER BY MAX(FechaCalculo) DESC, MAX(IdPropuesta) DESC",
        (id_compra,),
    )
    return fila["IdCorrida"] if fila and fila["conOrden"] else None


def fracciones_de_corrida(id_corrida: str) -> list[dict]:
    return fetch_all(
        "SELECT IdOrdenTrabajo AS idOrdenTrabajo, IdLote AS idLote, IdCultivo AS idCultivo, IdCampania AS idCampania, "
        "IdCentroCosto AS idCentroCosto, Importe AS importe, Estado AS estado FROM dbo.ImputacionPropuestas WHERE IdCorrida = ? "
        "ORDER BY IdPropuesta",
        (id_corrida,),
    )


def factura_de_nota(id_nc: int) -> int | None:
    """048: factura relacionada con la NC/ND (en cualquier sentido de `CompraDocumentosRelacionados`)."""
    fila = fetch_one(
        "SELECT TOP 1 x.id FROM (SELECT IdCompraRelacionada AS id FROM dbo.CompraDocumentosRelacionados WHERE IdCompra = ? "
        "UNION SELECT IdCompra FROM dbo.CompraDocumentosRelacionados WHERE IdCompraRelacionada = ?) x "
        "JOIN dbo.Compras c ON c.IdDeuda = x.id WHERE c.[Tipo documento] = 'Factura'",
        (id_nc, id_nc),
    )
    return fila["id"] if fila else None


def renglones_base_de_nota(id_detalle_nota: int) -> list[int]:
    """17/11/2026: renglones de factura que ajusta un renglón de NC/ND — los del mismo producto (o misma descripción)
    en sus facturas relacionadas; si alguno es de la misma campaña, solo esos. Lista vacía si no hay ninguno."""
    n = fetch_one(
        "SELECT IdCompra AS c, ISNULL(IdFormulado, 0) AS f, UPPER(LTRIM(RTRIM([Producto/Servicio]))) AS t, [IdCampaña] AS ca "
        "FROM dbo.Det_Compras WHERE IdDetalleCompra = ?", (id_detalle_nota,))
    if not n or not n["t"]:
        return []
    cands = fetch_all(
        "SELECT d.IdDetalleCompra AS id, d.[IdCampaña] AS ca FROM dbo.Det_Compras d JOIN dbo.Compras c ON c.IdDeuda = d.IdCompra "
        "WHERE c.[Tipo documento] = 'Factura' AND d.IdCompra IN (SELECT IdCompraRelacionada FROM dbo.CompraDocumentosRelacionados WHERE IdCompra = ? "
        "UNION SELECT IdCompra FROM dbo.CompraDocumentosRelacionados WHERE IdCompraRelacionada = ?) "
        "AND ((? <> 0 AND d.IdFormulado = ?) OR UPPER(LTRIM(RTRIM(d.[Producto/Servicio]))) = ?)",
        (n["c"], n["c"], n["f"], n["f"], n["t"]))
    misma = [x for x in cands if x["ca"] == n["ca"]]
    return sorted(x["id"] for x in (misma or cands))


def ordenes_vinculadas_a_compra(id_compra: int) -> list[int]:
    """`IdOrdenTrabajo` de todas las Órdenes vinculadas a esta factura de contratista
    (`OrdenesContratistaFacturas`, N a N)."""
    filas = fetch_all("SELECT IdOrdenTrabajo AS idOrdenTrabajo FROM dbo.OrdenesContratistaFacturas WHERE IdCompra = ?", (id_compra,))
    return [f["idOrdenTrabajo"] for f in filas]


def info_remito_de_capa(id_detalle_remito: int) -> dict | None:
    return fetch_one(
        "SELECT r.IdRemito AS idRemito, r.NroRemito AS nroRemito, r.Fecha AS fecha "
        "FROM dbo.Remitos_Detalles rd JOIN dbo.Remitos r ON r.IdRemito = rd.IdRemito "
        "WHERE rd.IdDetalleRemito = ?",
        (id_detalle_remito,),
    )


def info_orden_trabajo(id_orden_trabajo: int) -> dict | None:
    return fetch_one(
        "SELECT IdOrdenTrabajo AS idOrdenTrabajo, FechaEjecucion AS fechaEjecucion, "
        "FechaPedido AS fechaPedido, Estado AS estado "
        "FROM dbo.Ordenes_Trabajo WHERE IdOrdenTrabajo = ?",
        (id_orden_trabajo,),
    )


def detalles_compra_con_corrida_por_producto(id_producto: int) -> list[int]:
    """`IdDetalleCompra` de todos los renglones de este producto que ya
    tienen alguna corrida calculada — usado para saber a quién avisar cuando
    cambia un dato fuente (remito/distribución/orden) de ese producto."""
    filas = fetch_all(
        "SELECT DISTINCT p.IdDetalleCompra AS idDetalleCompra "
        "FROM dbo.ImputacionPropuestas p JOIN dbo.Det_Compras dc ON dc.IdDetalleCompra = p.IdDetalleCompra "
        "WHERE dc.IdFormulado = ?",
        (id_producto,),
    )
    return [f["idDetalleCompra"] for f in filas]




# Alcance del esquema nuevo (050 R-01): cargada después del corte o renglón marcado en ImputacionAlcance.
SQL_COMPRA_EN_ALCANCE = (
    "(c.IdDeuda > ISNULL((SELECT IdDeudaCorte FROM dbo.ImputacionConfig WHERE Id = 1), 2147483647) "
    "OR EXISTS (SELECT 1 FROM dbo.ImputacionAlcance a JOIN dbo.Det_Compras da ON da.IdDetalleCompra = a.IdDetalleCompra "
    "WHERE da.IdCompra = c.IdDeuda))"
)


def ids_en_alcance(ids_detalle_compra: list[int]) -> set[int]:
    """De una lista de renglones de compra, los que están en el alcance 050."""
    ids = [int(i) for i in ids_detalle_compra]
    if not ids:
        return set()
    marcas = ",".join("?" for _ in ids)
    filas = fetch_all(
        f"SELECT d.IdDetalleCompra AS id FROM dbo.Det_Compras d JOIN dbo.Compras c ON c.IdDeuda = d.IdCompra "
        f"WHERE d.IdDetalleCompra IN ({marcas}) AND {SQL_COMPRA_EN_ALCANCE}",
        tuple(ids),
    )
    return {f["id"] for f in filas}


def _filtros_documentos(id_contacto, fecha_desde, fecha_hasta, estado, solo_alcance: bool = False,
                        automatico: bool = False, aprobado_desde=None) -> tuple[list[str], list]:
    where = ["(c.IdDeuda IN (SELECT DISTINCT dc.IdCompra FROM dbo.Det_Compras dc "
             "JOIN dbo.ImputacionPropuestas p ON p.IdDetalleCompra = dc.IdDetalleCompra AND p.Origen <> 'Contratista') "
             "OR c.IdDeuda IN (SELECT p.IdDetalleCompra FROM dbo.ImputacionPropuestas p WHERE p.Origen = 'Contratista'))"]
    params: list = []
    if id_contacto is not None:
        where.append("c.IdContacto = ?")
        params.append(id_contacto)
    if fecha_desde is not None:
        where.append("c.Fecha >= ?")
        params.append(fecha_desde)
    if fecha_hasta is not None:
        where.append("c.Fecha <= ?")
        params.append(fecha_hasta)
    if estado is not None:
        where.append(
            "(c.IdDeuda IN (SELECT DISTINCT dc.IdCompra FROM dbo.Det_Compras dc "
            f"JOIN dbo.ImputacionPropuestas p ON p.IdDetalleCompra = dc.IdDetalleCompra AND p.Origen <> 'Contratista' AND {_VIGENTE_SQL} "
            "WHERE p.Estado = ?) "
            f"OR c.IdDeuda IN (SELECT p.IdDetalleCompra FROM dbo.ImputacionPropuestas p WHERE p.Origen = 'Contratista' AND {_VIGENTE_SQL} "
            "AND p.Estado = ?))"
        )
        params += [estado, estado]
    if automatico or aprobado_desde is not None:
        # 050 (regla de carga automática): lo que el motor aprobó solo (sin usuario), opcionalmente desde una fecha.
        cond = ["p.Estado = 'Aprobada'"]
        if automatico:
            cond.append("p.UsuarioAprobacion IS NULL")
        if aprobado_desde is not None:
            cond.append("p.FechaAprobacion >= ?")
        cond_sql = " AND ".join(cond)
        where.append(
            "(c.IdDeuda IN (SELECT DISTINCT dc.IdCompra FROM dbo.Det_Compras dc "
            f"JOIN dbo.ImputacionPropuestas p ON p.IdDetalleCompra = dc.IdDetalleCompra AND p.Origen <> 'Contratista' AND {_VIGENTE_SQL} "
            f"WHERE {cond_sql}) "
            f"OR c.IdDeuda IN (SELECT p.IdDetalleCompra FROM dbo.ImputacionPropuestas p WHERE p.Origen = 'Contratista' AND {_VIGENTE_SQL} "
            f"AND {cond_sql}))"
        )
        if aprobado_desde is not None:
            params += [aprobado_desde, aprobado_desde]
    if solo_alcance:
        where.append(SQL_COMPRA_EN_ALCANCE)
    return where, params


def total_general_documentos(id_contacto=None, fecha_desde=None, fecha_hasta=None, estado=None, automatico=False, aprobado_desde=None) -> float:
    """Suma de `Importe` (fracciones vigentes) de TODOS los documentos que
    matchean el filtro, no solo la página actual — para el total general
    del informe (pedido del usuario 2026-09-25)."""
    where, params = _filtros_documentos(id_contacto, fecha_desde, fecha_hasta, estado, automatico=automatico, aprobado_desde=aprobado_desde)
    where_sql = "WHERE " + " AND ".join(where)
    fila = fetch_one(
        f"""
        SELECT SUM(x.Importe) AS total FROM (
          SELECT p.Importe
          FROM dbo.ImputacionPropuestas p
          JOIN dbo.Det_Compras dc ON dc.IdDetalleCompra = p.IdDetalleCompra
          WHERE p.Origen <> 'Contratista' AND {_VIGENTE_SQL} AND dc.IdCompra IN (SELECT c.IdDeuda FROM dbo.Compras c {where_sql})
          UNION ALL
          SELECT p.Importe
          FROM dbo.ImputacionPropuestas p
          WHERE p.Origen = 'Contratista' AND p.IdOrdenTrabajo IS NOT NULL AND {_VIGENTE_SQL}
            AND p.IdDetalleCompra IN (SELECT c.IdDeuda FROM dbo.Compras c {where_sql})
        ) x
        """,
        tuple(params) * 2,
    )
    return float((fila or {}).get("total") or 0)


def listar_documentos_con_imputacion(
    id_contacto: int | None = None,
    fecha_desde=None,
    fecha_hasta=None,
    estado: str | None = None,
    page: int = 1,
    page_size: int = 20,
    automatico: bool = False,
    aprobado_desde=None,
) -> tuple[list[dict], int]:
    """Documentos comerciales (Compras) que ya tienen al menos una propuesta
    del motor — informe/pantalla para la oficina del contador (pedido del
    usuario, 2026-09-25)."""
    where, params = _filtros_documentos(id_contacto, fecha_desde, fecha_hasta, estado, automatico=automatico, aprobado_desde=aprobado_desde)
    where_sql = "WHERE " + " AND ".join(where)

    total = fetch_one(f"SELECT COUNT(*) AS total FROM dbo.Compras c {where_sql}", tuple(params))["total"]

    offset = max(page - 1, 0) * page_size
    filas = fetch_all(
        f"""
        SELECT c.IdDeuda AS idCompra, c.Fecha AS fecha, c.IdContacto AS idContacto,
               ct.[Razon Social] AS proveedor, c.[Tipo documento] AS tipoDocumento,
               c.[Nro Documento] AS numeroDocumento, c.Moneda AS moneda, c.[Tipo de Cambio] AS tipoDeCambio
        FROM dbo.Compras c
        LEFT JOIN dbo.Contactos ct ON ct.IdContacto = c.IdContacto
        {where_sql}
        ORDER BY c.Fecha DESC, c.IdDeuda DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
        """,
        (*params, offset, page_size),
    )
    return filas, total


def lineas_con_imputacion(id_compra: int) -> list[dict]:
    """Renglones de un único documento comercial, con su clasificación
    manual y las fracciones vigentes del motor. Para varios documentos a la
    vez (una página del informe) usar `lineas_con_imputacion_batch`, que
    evita el patrón N+1 de llamar a esta función una vez por documento."""
    return lineas_con_imputacion_batch((id_compra,)).get(id_compra, [])


def lineas_con_imputacion_batch(ids_compra: tuple[int, ...]) -> dict[int, list[dict]]:
    """Igual que `lineas_con_imputacion`, pero para varios documentos en 2
    queries en vez de 2×N — usada por el informe `/api/imputacion/documentos`
    (antes hacía 2 round-trips por documento de la página, hallazgo de
    revisión SQL, 2026-09-25)."""
    if not ids_compra:
        return {}
    if len(ids_compra) > 50:
        # SQL Server admite hasta 2100 parámetros: la exportación completa se arma por tandas.
        out: dict[int, list[dict]] = {}
        for i in range(0, len(ids_compra), 50):
            out.update(lineas_con_imputacion_batch(tuple(ids_compra[i:i + 50])))
        return out

    marcas_compra = ",".join("?" for _ in ids_compra)
    lineas = fetch_all(
        f"""
        SELECT dc.IdCompra AS idCompra, dc.IdDetalleCompra AS idDetalleCompra, dc.[Producto/Servicio] AS producto,
               dc.Cantidad AS cantidad, dc.Unidad AS unidad, dc.[Precio Unitario] AS precioUnitario,
               dc.IdCampaña AS idCampaniaManual, ca.Campaña AS campaniaManual,
               dc.IdCentroCostos AS idCentroCostoManual, cc.[Centro de costos] AS centroCostoManual,
               dc.IdRubro AS idRubroManual, r.Rubro AS rubroManual
        FROM dbo.Det_Compras dc
        LEFT JOIN dbo.Campañas ca ON ca.IdCampaña = dc.IdCampaña
        LEFT JOIN dbo.[Centro de costos] cc ON cc.IdCentro = dc.IdCentroCostos
        LEFT JOIN dbo.Rubros r ON r.IdRubro = dc.IdRubro
        WHERE dc.IdCompra IN ({marcas_compra})
        ORDER BY dc.IdCompra, dc.IdDetalleCompra
        """,
        ids_compra,
    )
    if not lineas:
        return {}

    marcas_linea = ",".join("?" for _ in lineas)
    ids_linea = tuple(l["idDetalleCompra"] for l in lineas)
    fracciones = fetch_all(
        f"""
        SELECT p.IdDetalleCompra AS idDetalleCompra, p.IdPropuesta AS idPropuesta, p.IdCorrida AS idCorrida, p.Origen AS origen,
               p.IdOrdenTrabajo AS idOrdenTrabajo, p.IdLote AS idLote, lo.[Numero Lote] AS lote, p.IdCultivo AS idCultivo, cu.Cultivo AS cultivo,
               p.IdCampania AS idCampania, ca.Campaña AS campania, p.IdCentroCosto AS idCentroCosto,
               cc.[Centro de costos] AS centroCosto, p.EsGanaderia AS esGanaderia, p.Importe AS importe,
               p.Estado AS estado, p.Cantidad AS cantidad, p.Unidad AS unidad
        FROM dbo.ImputacionPropuestas p
        LEFT JOIN dbo.Lotes lo ON lo.IdLote = p.IdLote
        LEFT JOIN dbo.Cultivos cu ON cu.IdCultivo = p.IdCultivo
        LEFT JOIN dbo.Campañas ca ON ca.IdCampaña = p.IdCampania
        LEFT JOIN dbo.[Centro de costos] cc ON cc.IdCentro = p.IdCentroCosto
        WHERE p.IdDetalleCompra IN ({marcas_linea}) AND p.Origen <> 'Contratista'
          AND {_VIGENTE_SQL}
        ORDER BY p.IdDetalleCompra, p.IdPropuesta
        """,
        ids_linea,
    )
    fracciones_por_linea: dict[int, list[dict]] = defaultdict(list)
    for f in fracciones:
        fracciones_por_linea[f["idDetalleCompra"]].append(f)

    # Reparto por órdenes de trabajo (facturas de contratista): se guarda a nivel factura
    # (IdDetalleCompra = IdCompra), no por renglón — se muestra como una línea propia (13/11/2026).
    contratista = fetch_all(
        f"""
        SELECT p.IdDetalleCompra AS idCompra, p.IdPropuesta AS idPropuesta, p.IdCorrida AS idCorrida, p.Origen AS origen,
               p.IdOrdenTrabajo AS idOrdenTrabajo, p.IdLote AS idLote, lo.[Numero Lote] AS lote, p.IdCultivo AS idCultivo, cu.Cultivo AS cultivo,
               p.IdCampania AS idCampania, ca.Campaña AS campania, p.IdCentroCosto AS idCentroCosto,
               cc.[Centro de costos] AS centroCosto, p.EsGanaderia AS esGanaderia, p.Importe AS importe,
               p.Estado AS estado, p.Cantidad AS cantidad, p.Unidad AS unidad
        FROM dbo.ImputacionPropuestas p
        LEFT JOIN dbo.Lotes lo ON lo.IdLote = p.IdLote
        LEFT JOIN dbo.Cultivos cu ON cu.IdCultivo = p.IdCultivo
        LEFT JOIN dbo.Campañas ca ON ca.IdCampaña = p.IdCampania
        LEFT JOIN dbo.[Centro de costos] cc ON cc.IdCentro = p.IdCentroCosto
        WHERE p.IdDetalleCompra IN ({marcas_compra}) AND p.Origen = 'Contratista' AND p.IdOrdenTrabajo IS NOT NULL
          AND {_VIGENTE_SQL}
        ORDER BY p.IdDetalleCompra, lo.[Numero Lote]
        """,
        ids_compra,
    )
    contratista_por_compra: dict[int, list[dict]] = defaultdict(list)
    for f in contratista:
        f["idDetalleCompra"] = f["idCompra"]
        contratista_por_compra[f.pop("idCompra")].append(f)

    lineas_por_compra: dict[int, list[dict]] = defaultdict(list)
    for linea in lineas:
        linea["fracciones"] = fracciones_por_linea.get(linea["idDetalleCompra"], [])
        linea["enRepartoOrdenes"] = bool(contratista_por_compra.get(linea["idCompra"])) and linea.get("rubroManual") in RUBROS_LABOR
        lineas_por_compra[linea["idCompra"]].append(linea)
    for id_compra, fr in contratista_por_compra.items():
        ordenes = sorted({f["idOrdenTrabajo"] for f in fr})
        lineas_por_compra[id_compra].append({
            "idCompra": id_compra, "idDetalleCompra": -id_compra,
            "producto": "Labores según órdenes de trabajo (OT " + ", ".join(str(o) for o in ordenes) + ")",
            "cantidad": None, "unidad": None, "precioUnitario": None,
            "idCampaniaManual": None, "campaniaManual": None, "idCentroCostoManual": None, "centroCostoManual": None,
            "idRubroManual": None, "rubroManual": None, "enRepartoOrdenes": False, "fracciones": fr,
        })
    return lineas_por_compra


def costo_aprobado_por_campania(id_campania: int) -> dict:
    """Suma `Importe` de fracciones `Aprobada` de esta campaña, y cuenta cuánto
    sigue `Pendiente`/`RequiereIntervencion` (US5, FR-015)."""
    aprobado = fetch_one(
        "SELECT SUM(p.Importe) AS total FROM dbo.ImputacionPropuestas p "
        f"WHERE p.IdCampania = ? AND p.Estado = 'Aprobada' AND {_VIGENTE_SQL}",
        (id_campania,),
    )
    pendiente = fetch_one(
        "SELECT SUM(p.Importe) AS total FROM dbo.ImputacionPropuestas p "
        f"WHERE p.IdCampania = ? AND p.Estado IN ('Pendiente', 'RequiereIntervencion') AND {_VIGENTE_SQL}",
        (id_campania,),
    )
    return {
        "totalAprobado": float((aprobado or {}).get("total") or 0),
        "totalPendiente": float((pendiente or {}).get("total") or 0),
    }


def candidatos_insumo_sin_corrida(limite: int = 2000) -> list[int]:
    """`IdDetalleCompra` de renglones de insumo ya vinculados a un remito
    (`tblRemitoCompra`, dentro de alcance) que todavía no tienen ninguna
    corrida del motor — candidatos para el cálculo masivo."""
    filas = fetch_all(
        f"SELECT DISTINCT TOP {int(limite)} t.IdDetalleCompra AS idDetalleCompra "
        "FROM dbo.tblRemitoCompra t "
        "WHERE NOT EXISTS (SELECT 1 FROM dbo.ImputacionPropuestas p WHERE p.IdDetalleCompra = t.IdDetalleCompra)",
    )
    return [f["idDetalleCompra"] for f in filas]


def candidatos_contratista_sin_corrida(limite: int = 2000) -> list[int]:
    """`IdCompra` de facturas de contratista/maquinaria ya vinculadas a
    alguna Orden (`OrdenesContratistaFacturas`) que todavía no tienen
    ninguna corrida del motor."""
    filas = fetch_all(
        f"SELECT DISTINCT TOP {int(limite)} f.IdCompra AS idCompra "
        "FROM dbo.OrdenesContratistaFacturas f "
        "WHERE NOT EXISTS (SELECT 1 FROM dbo.ImputacionPropuestas p WHERE p.IdDetalleCompra = f.IdCompra AND p.Origen = 'Contratista')",
    )
    return [f["idCompra"] for f in filas]


def nombre_usuario(id_usuario: int) -> str | None:
    fila = fetch_one("SELECT NombreUsuario AS n FROM dbo.AuthUsuarios WHERE IdUsuario = ?", (id_usuario,))
    return fila["n"] if fila else None


def obtener_referencia(id_producto: int, es_ganaderia: bool) -> dict | None:
    """Última clasificación aprobada/corregida por el usuario para este producto/destino
    (lado de lectura del aprendizaje simple, FR-008 — el lado de escritura es
    `actualizar_referencia`)."""
    return fetch_one(
        "SELECT IdProducto AS idProducto, EsGanaderia AS esGanaderia, IdCultivo AS idCultivo, "
        "IdCampania AS idCampania, FechaActualizacion AS fechaActualizacion "
        "FROM dbo.ImputacionReferencias WHERE IdProducto = ? AND EsGanaderia = ?",
        (id_producto, 1 if es_ganaderia else 0),
    )
