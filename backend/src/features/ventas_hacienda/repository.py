"""Parameterized SQL queries for the Ventas de Hacienda module.

`Retenciones Ventas Hacienda` has no reliable key back to a `Venta
Hacienda` (confirmed against real data — see research.md), so it is
queried independently, never joined to a venta.

Desde 007-ventas-hacienda-granos se agregan alta/edición/eliminación,
que escriben exclusivamente contra `WC` vía `execute_write_transaction`
(ver src/db/connection.py) — nunca contra `LaHerencia`.
"""

from __future__ import annotations

import logging
from datetime import date

from src.db.connection import (
    execute_write,
    execute_write_transaction,
    fetch_all,
    fetch_one,
    ganaderia_transaction,
)
from src.db.pagination import offset_for
from src.db.params import as_sql_datetime

_log = logging.getLogger(__name__)


class CarenciaRequiereMotivo(Exception):
    """T070 (FR-024): se vende una categoría todavía en carencia (período de retiro) y falta el motivo.

    Lleva los avisos ya armados para que el endpoint los devuelva; con `motivoCarencia` la venta sí se guarda."""

    def __init__(self, avisos: list[dict]):
        super().__init__("Hay una aplicación sanitaria en carencia: indicá el motivo para vender igual.")
        self.avisos = avisos


def _sincronizar_stock(id_venta: int) -> None:
    """052 T030: cada renglón de hacienda de la venta es un movimiento Venta del stock (se rehace en alta/edición/baja)."""
    try:
        from src.features.ganaderia.stock import sincronizar_venta

        sincronizar_venta(id_venta)
        from src.features.ganaderia import controles

        controles.invalidar()  # los controles ganaderos se recalculan con la venta guardada
    except Exception:  # el stock no debe impedir guardar la venta; el control de Stock lo detecta
        _log.exception("No se pudo actualizar el stock de hacienda de la venta %s", id_venta)


def search_ventas_hacienda(
    consignatario: str | None,
    fecha_desde: date | None,
    fecha_hasta: date | None,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    where_clauses: list[str] = []
    params: list = []

    if consignatario:
        where_clauses.append("c.[Razon Social] LIKE ?")
        params.append(f"%{consignatario}%")
    if fecha_desde:
        where_clauses.append("v.Fecha >= ?")
        params.append(as_sql_datetime(fecha_desde))
    if fecha_hasta:
        where_clauses.append("v.Fecha <= ?")
        params.append(as_sql_datetime(fecha_hasta))

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    count_sql = f"""
        SELECT COUNT(*) AS total
        FROM dbo.[Venta Hacienda] v
        LEFT JOIN dbo.Contactos c ON c.IdContacto = v.IdConsignatario
        {where_sql}
    """
    total_row = fetch_one(count_sql, tuple(params))
    total = total_row["total"] if total_row else 0

    offset = offset_for(page, page_size)
    list_sql = f"""
        SELECT
            v.IdVenta AS idVenta,
            v.Fecha AS fecha,
            c.IdContacto AS idConsignatario,
            c.[Razon Social] AS consignatario,
            v.[Nro documento] AS numeroDocumento
        FROM dbo.[Venta Hacienda] v
        LEFT JOIN dbo.Contactos c ON c.IdContacto = v.IdConsignatario
        {where_sql}
        ORDER BY v.Fecha DESC, v.IdVenta DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """
    rows = fetch_all(list_sql, tuple(params) + (offset, page_size))
    ventas = []
    for row in rows:
        venta = dict(row)
        venta["lineas"] = get_lineas_venta(row["idVenta"])
        ventas.append(venta)
    return ventas, total


def get_lineas_venta(id_venta: int) -> list[dict]:
    sql = """
        SELECT
            d.IdDetalleVenta AS idDetalleVenta,
            c.IdContacto AS idComprador,
            c.[Razon Social] AS comprador,
            d.IdTipoProducto AS idTipoProducto,
            th.[Tipo de Hacienda] AS tipoHacienda,
            d.Cantidad AS cantidad,
            d.[Unidad de medida] AS unidadMedida,
            d.[Peso Total] AS pesoTotal,
            d.[Precio unitario (A)] AS precioUnitarioA,
            COALESCE(d.[Precio unitario (B)], 0) AS precioUnitarioB,
            d.Cantidad * (ISNULL(d.[Precio unitario (A)], 0) + ISNULL(d.[Precio unitario (B)], 0)) AS importe
        FROM dbo.[Det_Ventas Hacienda] d
        LEFT JOIN dbo.Contactos c ON c.IdContacto = d.IdComprador
        LEFT JOIN dbo.[Tipo Hacienda] th ON th.IdTipoHacienda = d.IdTipoProducto
        WHERE d.IdVenta = ?
        ORDER BY d.IdDetalleVenta ASC
    """
    # Datos históricos reales incluyen filas de detalle completamente vacías
    # (todas las columnas NULL salvo el ID) — artefactos de carga en Access,
    # no líneas de producto reales. Se descartan al leer en vez de forzarlas
    # a encajar en el contrato (que exige comprador/categoría/cantidad).
    filas = [row for row in fetch_all(sql, (id_venta,)) if row.get("cantidad") is not None]
    for row in filas:
        # Cantidad es `real` (7 dígitos significativos): 14879.80 vuelve como 14879.7998046875 y el total
        # de la factura quedaba centavos abajo. Se decodifica con la precisión que el campo realmente guarda.
        row["cantidad"] = float(f"{float(row['cantidad']):.7g}")
    return filas


def get_venta_hacienda_referencia(id_venta: int) -> dict | None:
    sql = """
        SELECT
            v.IdVenta AS idVenta,
            c.[Razon Social] AS consignatario,
            v.[Nro documento] AS numeroDocumento
        FROM dbo.[Venta Hacienda] v
        LEFT JOIN dbo.Contactos c ON c.IdContacto = v.IdConsignatario
        WHERE v.IdVenta = ?
    """
    return fetch_one(sql, (id_venta,))


def search_retenciones_venta_hacienda(
    contacto: str | None,
    fecha_desde: date | None,
    fecha_hasta: date | None,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    """Listado independiente — MUST NOT join a `Venta Hacienda` (sin clave confiable)."""
    where_clauses: list[str] = []
    params: list = []

    if contacto:
        where_clauses.append("c.[Razon Social] LIKE ?")
        params.append(f"%{contacto}%")
    if fecha_desde:
        where_clauses.append("r.Fecha >= ?")
        params.append(as_sql_datetime(fecha_desde))
    if fecha_hasta:
        where_clauses.append("r.Fecha <= ?")
        params.append(as_sql_datetime(fecha_hasta))

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    count_sql = f"""
        SELECT COUNT(*) AS total
        FROM dbo.[Retenciones Ventas Hacienda] r
        LEFT JOIN dbo.Contactos c ON c.IdContacto = r.IdContacto
        {where_sql}
    """
    total_row = fetch_one(count_sql, tuple(params))
    total = total_row["total"] if total_row else 0

    offset = offset_for(page, page_size)
    list_sql = f"""
        SELECT
            r.Id AS idRetencion,
            r.Fecha AS fecha,
            c.IdContacto AS idContacto,
            c.[Razon Social] AS contacto,
            r.Documento AS documento,
            r.[Nro Documento] AS numeroDocumento,
            r.Importe AS importe
        FROM dbo.[Retenciones Ventas Hacienda] r
        LEFT JOIN dbo.Contactos c ON c.IdContacto = r.IdContacto
        {where_sql}
        ORDER BY r.Fecha DESC, r.Id DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """
    rows = fetch_all(list_sql, tuple(params) + (offset, page_size))
    return rows, total


def get_retencion_venta_hacienda_referencia(id_retencion: int) -> dict | None:
    sql = """
        SELECT Id AS idRetencion, Documento AS documento, [Nro Documento] AS numeroDocumento, Importe AS importe
        FROM dbo.[Retenciones Ventas Hacienda]
        WHERE Id = ?
    """
    return fetch_one(sql, (id_retencion,))


# --- Alta/edición/eliminación (007-ventas-hacienda-granos) ---


def get_venta_cabecera(id_venta: int) -> dict | None:
    sql = """
        SELECT
            v.IdVenta AS idVenta,
            v.IdConsignatario AS idConsignatario,
            v.IdEstableciemiento AS idEstablecimiento,
            v.IdTipoDocumento AS idTipoDocumento,
            v.[Nro documento] AS numeroDocumento,
            v.Fecha AS fecha,
            COALESCE(v.[Porc Comision], 0) AS porcComision,
            COALESCE(v.[Vis Municipal], 0) AS visMunicipal,
            COALESCE(v.Balanza, 0) AS balanza,
            COALESCE(v.[Gs Vs No Gravados], 0) AS gsVsNoGravados,
            COALESCE(v.AlicuotaIVA, 0) AS alicuotaIVA,
            COALESCE(v.[Retencion Ganancias], 0) AS retencionGanancias,
            COALESCE(v.[Retencion IVA], 0) AS retencionIVA,
            COALESCE(v.[Ingresos Brutos], 0) AS ingresosBrutos,
            COALESCE(v.[Ley de Sellos], 0) AS leyDeSellos,
            COALESCE(v.Flete, 0) AS flete,
            COALESCE(v.[Gastos Varios], 0) AS gastosVarios,
            COALESCE(v.Complemento, 0) AS complemento,
            v.[Documento Original] AS documentoOriginal,
            c.[Razon Social] AS consignatario
        FROM dbo.[Venta Hacienda] v
        LEFT JOIN dbo.Contactos c ON c.IdContacto = v.IdConsignatario
        WHERE v.IdVenta = ?
    """
    fila = fetch_one(sql, (id_venta,))
    if fila and fila.get("porcComision") is not None:
        # [Porc Comision] es `real`: 2,597 vuelve como 2,5969998836517334 (ver get_lineas_venta).
        fila["porcComision"] = float(f"{float(fila['porcComision']):.7g}")
    return fila


def existe_contacto_valido_consignatario(id_contacto: int) -> bool:
    """research.md §2: histórico real usa Comprador/Consignatario/Multiple."""
    row = fetch_one(
        "SELECT 1 FROM dbo.Contactos WHERE IdContacto = ? AND [Tipo Contacto] IN "
        "('Comprador', 'Consignatario', 'Multiple')",
        (id_contacto,),
    )
    return row is not None


def existe_contacto_valido_comprador(id_contacto: int) -> bool:
    """research.md §2: histórico real usa Comprador/Multiple."""
    row = fetch_one(
        "SELECT 1 FROM dbo.Contactos WHERE IdContacto = ? AND [Tipo Contacto] IN "
        "('Comprador', 'Multiple')",
        (id_contacto,),
    )
    return row is not None


def existe_establecimiento(id_establecimiento: int) -> bool:
    return fetch_one("SELECT 1 FROM dbo.Establecimientos WHERE Id = ?", (id_establecimiento,)) is not None


def existe_tipo_documento(id_tipo_documento: int) -> bool:
    return (
        fetch_one("SELECT 1 FROM dbo.[Tipo Documento] WHERE IdTipoDocumento = ?", (id_tipo_documento,))
        is not None
    )


def existe_tipo_hacienda(id_tipo_producto: int) -> bool:
    return (
        fetch_one("SELECT 1 FROM dbo.[Tipo Hacienda] WHERE IdTipoHacienda = ?", (id_tipo_producto,))
        is not None
    )


def validar_venta(id_consignatario: int, id_establecimiento: int, id_tipo_documento: int, lineas: list[dict]) -> list[str]:
    """FR-001/FR-002/FR-009: errores de validación de aplicación (sin FKs reales en el motor,
    salvo Det_Ventas Hacienda.IdVenta -> Venta Hacienda.IdVenta, research.md §1)."""
    errores: list[str] = []

    if not existe_contacto_valido_consignatario(id_consignatario):
        errores.append(
            "El consignatario seleccionado no existe o no es de un tipo válido "
            "(Comprador, Consignatario o Multiple)."
        )
    if not existe_establecimiento(id_establecimiento):
        errores.append(f"El establecimiento {id_establecimiento} no existe.")
    if not existe_tipo_documento(id_tipo_documento):
        errores.append(f"El tipo de documento {id_tipo_documento} no existe.")

    for linea in lineas:
        id_comprador = linea.get("idComprador")
        if id_comprador is not None and not existe_contacto_valido_comprador(id_comprador):
            errores.append(
                f"El comprador {id_comprador} no existe o no es de un tipo válido "
                "(Comprador o Multiple)."
            )
        id_tipo_producto = linea.get("idTipoProducto")
        if id_tipo_producto is not None and not existe_tipo_hacienda(id_tipo_producto):
            errores.append(f"La categoría de hacienda {id_tipo_producto} no existe.")

    return errores


def calcular_totales(lineas: list[dict], cabecera: dict) -> dict:
    """Fórmulas confirmadas contra el formulario Access real (`Frm Venta
    Hacienda`, ver data-model.md). Función pura, sin acceso a base."""
    # pyodbc devuelve `decimal.Decimal` para columnas money/decimal de SQL
    # Server pero `float` para columnas real/float (ej. `cantidad`) —
    # mezclar ambos tipos rompe con TypeError en tiempo de ejecución (no
    # lo cubren los tests porque ahí los mocks ya usan floats).
    def _f(value) -> float:
        return float(value) if value is not None else 0.0

    lineas_calculadas = []
    sub_total = 0.0
    subtotal_b = 0.0
    for linea in lineas:
        precio_a = _f(linea.get("precioUnitarioA"))
        precio_b = _f(linea.get("precioUnitarioB"))
        cantidad = _f(linea["cantidad"])
        importe_linea = cantidad * (precio_a + precio_b)
        sub_total += cantidad * precio_a
        subtotal_b += cantidad * precio_b
        lineas_calculadas.append({**linea, "importe": importe_linea})

    porc_comision = _f(cabecera.get("porcComision"))
    comision = (sub_total + subtotal_b) * porc_comision / 100

    vis_municipal = _f(cabecera.get("visMunicipal"))
    balanza = _f(cabecera.get("balanza"))
    gs_vs_no_gravados = _f(cabecera.get("gsVsNoGravados"))
    alicuota_iva = _f(cabecera.get("alicuotaIVA"))
    iva = (sub_total - vis_municipal - balanza - comision - gs_vs_no_gravados) * alicuota_iva / 100

    importe = (
        sub_total
        - vis_municipal
        - balanza
        - comision
        - gs_vs_no_gravados
        + iva
        - _f(cabecera.get("leyDeSellos"))
        - _f(cabecera.get("retencionGanancias"))
        - _f(cabecera.get("ingresosBrutos"))
        - _f(cabecera.get("gastosVarios"))
    )
    importe_total = importe + subtotal_b

    return {
        "lineas": lineas_calculadas,
        "subTotal": sub_total,
        "subtotalB": subtotal_b,
        "comision": comision,
        "iva": iva,
        "importe": importe,
        "importeTotal": importe_total,
    }


def hay_documento_duplicado(id_consignatario: int, numero_documento: str, excluir_id_venta: int | None = None) -> bool:
    """FR-009a: advertencia no bloqueante (decisión Q3) — nunca bloquea el guardado."""
    sql = "SELECT 1 FROM dbo.[Venta Hacienda] WHERE IdConsignatario = ? AND [Nro documento] = ?"
    params: list = [id_consignatario, numero_documento]
    if excluir_id_venta is not None:
        sql += " AND IdVenta <> ?"
        params.append(excluir_id_venta)
    return fetch_one(sql, tuple(params)) is not None


def _cabecera_insert_statement(cabecera: dict):
    def build(_results: list) -> tuple[str, tuple]:
        sql = """
            INSERT INTO dbo.[Venta Hacienda] (
                IdConsignatario, IdEstableciemiento, IdTipoDocumento, [Nro documento], Fecha,
                [Porc Comision], [Vis Municipal], Balanza, [Gs Vs No Gravados], AlicuotaIVA,
                [Retencion Ganancias], [Retencion IVA], [Ingresos Brutos], [Ley de Sellos],
                Flete, [Gastos Varios], Complemento, [Documento Original]
            )
            OUTPUT INSERTED.IdVenta
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            cabecera["idConsignatario"],
            cabecera["idEstablecimiento"],
            cabecera["idTipoDocumento"],
            cabecera["numeroDocumento"],
            cabecera["fecha"],
            cabecera.get("porcComision") or 0,
            cabecera.get("visMunicipal") or 0,
            cabecera.get("balanza") or 0,
            cabecera.get("gsVsNoGravados") or 0,
            cabecera.get("alicuotaIVA") or 0,
            cabecera.get("retencionGanancias") or 0,
            cabecera.get("retencionIVA") or 0,
            cabecera.get("ingresosBrutos") or 0,
            cabecera.get("leyDeSellos") or 0,
            cabecera.get("flete") or 0,
            cabecera.get("gastosVarios") or 0,
            cabecera.get("complemento") or 0,
            cabecera.get("documentoOriginal"),
        )
        return sql, params

    return build


def _cabecera_update_statement(id_venta: int, cabecera: dict) -> tuple[str, tuple]:
    sql = """
        UPDATE dbo.[Venta Hacienda] SET
            IdConsignatario = ?, IdEstableciemiento = ?, IdTipoDocumento = ?, [Nro documento] = ?,
            Fecha = ?, [Porc Comision] = ?, [Vis Municipal] = ?, Balanza = ?, [Gs Vs No Gravados] = ?,
            AlicuotaIVA = ?, [Retencion Ganancias] = ?, [Retencion IVA] = ?, [Ingresos Brutos] = ?,
            [Ley de Sellos] = ?, Flete = ?, [Gastos Varios] = ?, Complemento = ?, [Documento Original] = ?
        WHERE IdVenta = ?
    """
    params = (
        cabecera["idConsignatario"],
        cabecera["idEstablecimiento"],
        cabecera["idTipoDocumento"],
        cabecera["numeroDocumento"],
        cabecera["fecha"],
        cabecera.get("porcComision") or 0,
        cabecera.get("visMunicipal") or 0,
        cabecera.get("balanza") or 0,
        cabecera.get("gsVsNoGravados") or 0,
        cabecera.get("alicuotaIVA") or 0,
        cabecera.get("retencionGanancias") or 0,
        cabecera.get("retencionIVA") or 0,
        cabecera.get("ingresosBrutos") or 0,
        cabecera.get("leyDeSellos") or 0,
        cabecera.get("flete") or 0,
        cabecera.get("gastosVarios") or 0,
        cabecera.get("complemento") or 0,
        cabecera.get("documentoOriginal"),
        id_venta,
    )
    return sql, params


def _linea_insert_statement(linea: dict):
    def build(results: list) -> tuple[str, tuple]:
        id_venta = results[0]
        sql = """
            INSERT INTO dbo.[Det_Ventas Hacienda] (
                IdVenta, IdComprador, IdTipoProducto, Cantidad, [Unidad de medida], [Peso Total],
                [Precio unitario (A)], [Precio unitario (B)]
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            id_venta,
            linea["idComprador"],
            linea["idTipoProducto"],
            linea["cantidad"],
            linea.get("unidadMedida"),
            linea.get("pesoTotal"),
            linea["precioUnitarioA"],
            linea.get("precioUnitarioB") or 0,
        )
        return sql, params

    return build


def _vencimiento_insert_statement(vencimiento: dict):
    def build(results: list) -> tuple[str, tuple]:
        id_venta = results[0]
        sql = "INSERT INTO dbo.[Vencimientos Ventas] (IdVenta, Fecha, Importe) VALUES (?, ?, ?)"
        return sql, (id_venta, vencimiento["fecha"], vencimiento["importe"])

    return build


def avisos_carencia(fecha_venta: date, lineas: list[dict]) -> list[dict]:
    """T070 (FR-024): avisos por vender una categoría todavía en carencia (período de retiro).

    Una categoría está en carencia si tiene una aplicación sanitaria propia, no anulada, cuyo producto tiene
    carencia cargada y cuya fecha + carencia cae DESPUÉS de la fecha de venta (la aplicación es anterior o del
    mismo día que la venta). Se respetan fecha y categoría exactas y se descartan las aplicaciones anuladas.

    Supuestos explícitos (no acordados puntualmente con Sergio, para no esconderlos):
    - La categoría vendida se deriva del tipo de hacienda del renglón con el mismo mapeo que usa el stock
      (`stock.categoria_de_tipo_hacienda`); un renglón cuyo tipo no mapea a una categoría no genera aviso.
    - Solo dispara el retiro un renglón que es una salida real de animales de esa categoría. Con la semántica
      de `categorias.cabezas_y_kg` eso excluye los renglones en Pesos (gasto/ajuste, no hacienda) y los que no
      mueven cabezas, y también las devoluciones/ajustes de dinero con cabezas <= 0 (TEC-021): un ajuste en
      pesos no debe disparar el control por compartir tipo con una categoría en carencia.
    - Solo cuentan las aplicaciones a hacienda propia (`Dueno = 'propio'`): lo aplicado a terceros no es nuestro
      para vender. Un producto sin carencia cargada no bloquea acá (lo avisa el control de sanidad, T064).
    - El cruce es por categoría y fecha, no por establecimiento ni por caravana individual: el modelo registra
      cabezas por categoría, no animales con identificación, así que no se puede afinar más sin inventar datos.
    """
    from src.features.ganaderia import categorias as cat_hacienda
    from src.features.ganaderia.stock import categoria_de_tipo_hacienda

    cat_de_tipo = categoria_de_tipo_hacienda()
    # Peso típico por categoría: permite estimar cabezas cuando la liquidación trae kg sin cabezas.
    pesos_tipicos = {
        r["i"]: float(r["p"] or 0) or None
        for r in fetch_all("SELECT IdCategoria i, PesoTipicoKg p FROM dbo.GanCategoria")
    }
    categorias = set()
    for linea in lineas:
        cat = cat_de_tipo.get(linea.get("idTipoProducto"))
        if cat is None:
            continue
        # Un renglón con importe negativo (cantidad × precio < 0) es una devolución o ajuste de precio, no una
        # salida de animales — misma semántica que el stock en `movimientos_de_venta` (un importe negativo
        # devuelve/ajusta, no vende). No debe disparar el retiro aunque la cantidad sea positiva (precio negativo).
        precio = float(linea.get("precioUnitarioA") or 0) + float(linea.get("precioUnitarioB") or 0)
        if float(linea.get("cantidad") or 0) * precio < 0:
            continue
        mov = cat_hacienda.cabezas_y_kg(
            linea.get("cantidad"), linea.get("unidadMedida"), linea.get("pesoTotal"), pesos_tipicos.get(cat)
        )
        if mov["esHacienda"] and mov["cabezas"] > 0:
            categorias.add(cat)
    if not categorias:
        return []

    placeholders = ", ".join("?" for _ in categorias)
    # TEC-030 (Sergio, 30/11/2026): usar SIEMPRE el plazo de retiro guardado en la aplicación (`a.CarenciaDias`),
    # nunca el valor actual del catálogo (`p.CarenciaDias`). Un registro histórico con `a.CarenciaDias IS NULL`
    # queda visible como dato incompleto (`carencia_desconocida`) para revisión; jamás se imputa el catálogo.
    sql = f"""
        SELECT a.IdAplicacion AS idAplicacion, a.Fecha AS fecha, d.IdCategoria AS idCategoria,
               cat.Nombre AS categoria, p.IdProducto AS idProducto, b.Producto AS producto,
               a.CarenciaDias AS carenciaDias, a.FuenteCarencia AS fuenteCarencia
        FROM dbo.GanAplicacionSanitaria a
        JOIN dbo.GanAplicacionDetalle d ON d.IdAplicacion = a.IdAplicacion
        JOIN dbo.GanFrasco f ON f.IdFrasco = a.IdFrasco
        JOIN dbo.GanProductoSanitario p ON p.IdProducto = f.IdProducto
        JOIN dbo.GanCategoria cat ON cat.IdCategoria = d.IdCategoria
        LEFT JOIN dbo.vw_ProductosBase b ON b.IdProducto = p.IdProducto
        WHERE a.Anulado = 0 AND d.Dueno = 'propio'
          AND d.IdCategoria IN ({placeholders})
          AND a.Fecha <= ?
          AND (a.CarenciaDias IS NULL OR DATEADD(DAY, a.CarenciaDias, a.Fecha) > ?)
        ORDER BY a.Fecha DESC, cat.Nombre
    """
    from datetime import timedelta

    corte = as_sql_datetime(fecha_venta)
    filas = fetch_all(sql, tuple(categorias) + (corte, corte))
    avisos = []
    for fila in filas:
        f_aplic = fila["fecha"]
        f_aplic = f_aplic.date() if hasattr(f_aplic, "hour") else f_aplic
        producto = fila.get("producto") or "producto sanitario"
        if fila.get("carenciaDias") is None:
            avisos.append({
                "tipo": "carencia_desconocida",
                "idAplicacion": fila["idAplicacion"],
                "idCategoria": fila["idCategoria"],
                "categoria": fila["categoria"],
                "idProducto": fila["idProducto"],
                "producto": fila.get("producto"),
                "fechaAplicacion": f_aplic.isoformat(),
                "carenciaDias": None,
                "fuenteCarencia": fila.get("fuenteCarencia"),
                "finCarencia": None,
                "datoIncompleto": True,
                "texto": (f"La categoría {fila['categoria']} tiene una aplicación de {producto} del "
                          f"{f_aplic.isoformat()} sin plazo de retiro registrado (dato incompleto): "
                          f"revisá el registro sanitario o indicá el motivo para vender igual."),
            })
            continue
        dias = int(fila["carenciaDias"])
        fin = f_aplic + timedelta(days=dias)
        avisos.append({
            "tipo": "carencia",
            "idAplicacion": fila["idAplicacion"],
            "idCategoria": fila["idCategoria"],
            "categoria": fila["categoria"],
            "idProducto": fila["idProducto"],
            "producto": fila.get("producto"),
            "fechaAplicacion": f_aplic.isoformat(),
            "carenciaDias": dias,
            "fuenteCarencia": fila.get("fuenteCarencia"),
            "finCarencia": fin.isoformat(),
            "texto": (f"La categoría {fila['categoria']} tiene una aplicación de {producto} del "
                      f"{f_aplic.isoformat()} con carencia de {dias} días (hasta el {fin.isoformat()}): "
                      f"todavía está en período de retiro a la fecha de la venta ({fecha_venta.isoformat()})."),
        })
    return avisos


def _motivo_carencia_insert_statement(motivo: str):
    """Guarda el motivo del alta usando el IdVenta que devuelve el INSERT de la cabecera (results[0])."""
    def build(results: list) -> tuple[str, tuple]:
        return (
            "INSERT INTO dbo.GanVentaCarenciaMotivo (IdVenta, Motivo) VALUES (?, ?)",
            (results[0], motivo),
        )

    return build


def _resolver_motivo_carencia(fecha_venta, lineas: list[dict], motivo_carencia: str | None) -> str | None:
    """Comparte el control de carencia entre alta y edición: si hay avisos y no hay motivo, corta; si hay
    avisos y motivo, devuelve el motivo normalizado para guardarlo; sin avisos, no se guarda nada."""
    fecha = fecha_venta if isinstance(fecha_venta, date) else date.fromisoformat(str(fecha_venta)[:10])
    avisos = avisos_carencia(fecha, lineas)
    if not avisos:
        return None
    motivo = (motivo_carencia or "").strip()
    if not motivo:
        raise CarenciaRequiereMotivo(avisos)
    return motivo[:500]


def create_venta(cabecera: dict, lineas: list[dict], vencimientos: list[dict], motivo_carencia: str | None = None) -> int:
    """Alta transaccional (cabecera+líneas+vencimientos), todo o nada, contra `WC` (FR-001).

    T070: si alguna categoría está en carencia y no hay `motivo_carencia`, se corta antes de escribir; con motivo,
    el motivo se guarda en la MISMA transacción que la venta (nunca una venta en carencia sin su motivo)."""
    errores = validar_venta(cabecera["idConsignatario"], cabecera["idEstablecimiento"], cabecera["idTipoDocumento"], lineas)
    if errores:
        raise ValueError(errores)

    statements = [_cabecera_insert_statement(cabecera)]
    for linea in lineas:
        statements.append(_linea_insert_statement(linea))
    for vencimiento in vencimientos:
        statements.append(_vencimiento_insert_statement(vencimiento))

    # FR-024: el chequeo de carencia (lectura de las aplicaciones sanitarias) y la escritura de la venta van
    # bajo el MISMO bloqueo sanitario y en la misma transacción, para que entre el control y el alta no se cuele
    # una aplicación concurrente que cambie el período de retiro. La sincronización de stock queda post-commit.
    with ganaderia_transaction("sanidad"):
        motivo = _resolver_motivo_carencia(cabecera["fecha"], lineas, motivo_carencia)
        if motivo is not None:
            statements.append(_motivo_carencia_insert_statement(motivo))
        results = execute_write_transaction(statements)
    _sincronizar_stock(results[0])
    return results[0]


def update_venta(id_venta: int, cabecera: dict, lineas: list[dict], vencimientos: list[dict],
                 motivo_carencia: str | None = None) -> None:
    """Edición transaccional: reemplazo total de líneas/vencimientos + UPDATE de cabecera (FR-005).

    T070: mismo control de carencia que el alta. El motivo anterior se borra y se reescribe (o se deja sin motivo
    si tras la edición ya no hay categoría en carencia), todo en la misma transacción que la venta."""
    errores = validar_venta(cabecera["idConsignatario"], cabecera["idEstablecimiento"], cabecera["idTipoDocumento"], lineas)
    if errores:
        raise ValueError(errores)

    statements: list = [
        ("DELETE FROM dbo.[Det_Ventas Hacienda] WHERE IdVenta = ?", (id_venta,)),
        ("DELETE FROM dbo.[Vencimientos Ventas] WHERE IdVenta = ?", (id_venta,)),
        ("DELETE FROM dbo.GanVentaCarenciaMotivo WHERE IdVenta = ?", (id_venta,)),
        _cabecera_update_statement(id_venta, cabecera),
    ]
    for linea in lineas:
        statements.append(
            (
                """
                INSERT INTO dbo.[Det_Ventas Hacienda] (
                    IdVenta, IdComprador, IdTipoProducto, Cantidad, [Unidad de medida], [Peso Total],
                    [Precio unitario (A)], [Precio unitario (B)]
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    id_venta,
                    linea["idComprador"],
                    linea["idTipoProducto"],
                    linea["cantidad"],
                    linea.get("unidadMedida"),
                    linea.get("pesoTotal"),
                    linea["precioUnitarioA"],
                    linea.get("precioUnitarioB") or 0,
                ),
            )
        )
    for vencimiento in vencimientos:
        statements.append(
            (
                "INSERT INTO dbo.[Vencimientos Ventas] (IdVenta, Fecha, Importe) VALUES (?, ?, ?)",
                (id_venta, vencimiento["fecha"], vencimiento["importe"]),
            )
        )

    # TEC-023: igual que el alta, el chequeo de carencia (lectura de las aplicaciones sanitarias) y la
    # escritura de la venta van bajo el MISMO bloqueo sanitario y en la misma transacción, para que entre el
    # control y la edición no se cuele una aplicación concurrente que cambie el período de retiro. El motivo
    # anterior ya se borró arriba; con carencia y motivo se reinserta (o se deja sin motivo si tras la edición
    # ya no hay categoría en carencia). La sincronización de stock queda fuera del lock (post-commit).
    with ganaderia_transaction("sanidad"):
        motivo = _resolver_motivo_carencia(cabecera["fecha"], lineas, motivo_carencia)
        if motivo is not None:
            statements.append(
                ("INSERT INTO dbo.GanVentaCarenciaMotivo (IdVenta, Motivo) VALUES (?, ?)", (id_venta, motivo))
            )
        execute_write_transaction(statements)
    _sincronizar_stock(id_venta)


def delete_venta(id_venta: int) -> None:
    """Elimina una venta de hacienda cargada por error: cabecera + todo lo
    que depende de ella, todo o nada en una sola transacción contra `WC` (FR-006a)."""
    statements = [
        ("DELETE FROM dbo.[Det_Ventas Hacienda] WHERE IdVenta = ?", (id_venta,)),
        ("DELETE FROM dbo.[Vencimientos Ventas] WHERE IdVenta = ?", (id_venta,)),
        (
            "DELETE FROM dbo.VentaDocumentosRelacionados "
            "WHERE TipoVenta = 'Hacienda' AND (IdVenta = ? OR IdVentaRelacionada = ?)",
            (id_venta, id_venta),
        ),
        ("DELETE FROM dbo.VentaHaciendaEditLocks WHERE IdVenta = ?", (id_venta,)),
        ("DELETE FROM dbo.GanVentaCarenciaMotivo WHERE IdVenta = ?", (id_venta,)),
        ("DELETE FROM dbo.[Venta Hacienda] WHERE IdVenta = ?", (id_venta,)),
    ]
    execute_write_transaction(statements)
    _sincronizar_stock(id_venta)


def get_vencimientos_venta(id_venta: int) -> list[dict]:
    return fetch_all(
        "SELECT IdVencimientoVenta AS idVencimientoVenta, Fecha AS fecha, COALESCE(Importe, 0) AS importe "
        "FROM dbo.[Vencimientos Ventas] WHERE IdVenta = ? ORDER BY Fecha ASC",
        (id_venta,),
    )


def get_motivo_carencia(id_venta: int) -> str | None:
    """T070: motivo guardado con el que se autorizó vender esta venta estando una categoría en carencia."""
    row = fetch_one("SELECT Motivo AS motivo FROM dbo.GanVentaCarenciaMotivo WHERE IdVenta = ?", (id_venta,))
    return row["motivo"] if row else None


def get_filtros() -> dict:
    establecimientos = fetch_all("SELECT Id AS idEstablecimiento, Establecimiento AS establecimiento FROM dbo.Establecimientos ORDER BY Establecimiento")
    tipos_documento = fetch_all("SELECT IdTipoDocumento AS idTipoDocumento, [Tipo Documento] AS tipoDocumento FROM dbo.[Tipo Documento] ORDER BY [Tipo Documento]")
    tipos_hacienda = fetch_all("SELECT IdTipoHacienda AS idTipoHacienda, [Tipo de Hacienda] AS tipoHacienda FROM dbo.[Tipo Hacienda] ORDER BY [Tipo de Hacienda]")
    return {
        "establecimientos": establecimientos,
        "tiposDocumento": tipos_documento,
        "tiposHacienda": tipos_hacienda,
    }


# --- Documentos relacionados (FR-007) ---


def get_documentos_relacionados(id_venta: int) -> list[dict]:
    sql = """
        SELECT
            v.IdVenta AS idVenta,
            v.Fecha AS fecha,
            td.[Tipo Documento] AS tipoDocumento,
            v.[Nro documento] AS numeroDocumento
        FROM dbo.VentaDocumentosRelacionados rel
        JOIN dbo.[Venta Hacienda] v
            ON v.IdVenta = CASE WHEN rel.IdVenta = ? THEN rel.IdVentaRelacionada ELSE rel.IdVenta END
        LEFT JOIN dbo.[Tipo Documento] td ON td.IdTipoDocumento = v.IdTipoDocumento
        WHERE rel.TipoVenta = 'Hacienda' AND (rel.IdVenta = ? OR rel.IdVentaRelacionada = ?)
        ORDER BY v.Fecha DESC
    """
    return fetch_all(sql, (id_venta, id_venta, id_venta))


def agregar_documento_relacionado(id_venta: int, id_venta_relacionada: int) -> None:
    if id_venta == id_venta_relacionada:
        raise ValueError("Una venta no puede relacionarse consigo misma.")
    if fetch_one("SELECT 1 FROM dbo.[Venta Hacienda] WHERE IdVenta = ?", (id_venta_relacionada,)) is None:
        raise ValueError(f"La venta {id_venta_relacionada} no existe.")
    ya_existe = fetch_one(
        "SELECT 1 FROM dbo.VentaDocumentosRelacionados WHERE TipoVenta = 'Hacienda' AND "
        "((IdVenta = ? AND IdVentaRelacionada = ?) OR (IdVenta = ? AND IdVentaRelacionada = ?))",
        (id_venta, id_venta_relacionada, id_venta_relacionada, id_venta),
    )
    if ya_existe:
        return
    execute_write(
        "INSERT INTO dbo.VentaDocumentosRelacionados (IdVenta, IdVentaRelacionada, TipoVenta, CreatedAt) "
        "VALUES (?, ?, 'Hacienda', GETDATE())",
        (id_venta, id_venta_relacionada),
    )


def quitar_documento_relacionado(id_venta: int, id_venta_relacionada: int) -> None:
    execute_write(
        "DELETE FROM dbo.VentaDocumentosRelacionados WHERE TipoVenta = 'Hacienda' AND "
        "((IdVenta = ? AND IdVentaRelacionada = ?) OR (IdVenta = ? AND IdVentaRelacionada = ?))",
        (id_venta, id_venta_relacionada, id_venta_relacionada, id_venta),
    )
