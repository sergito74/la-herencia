"""Parameterized SQL queries for the Tarjetas_Resumenes module.

Cabecera `dbo.Tarjetas_Resumenes` + líneas `dbo.Tarjetas_Resumenes_Lineas`.
Escribe exclusivamente contra `WC` vía `execute_write_transaction` (ver
src/db/connection.py). Fórmulas confirmadas contra datos reales — ver
specs/008-tarjetas/research.md §5 y data-model.md.
"""

from __future__ import annotations

from datetime import date

from src.db.connection import (
    atomic_reconciliation,
    execute_insert_returning_id,
    execute_write,
    execute_write_transaction,
    fetch_all,
    fetch_one,
)
from src.features.conciliacion_tesoreria import documentos as documentos_compartidos
from src.features.conciliacion_tesoreria import documentos_adapter
from src.db.pagination import offset_for
from src.db.params import as_sql_datetime
from src.features.compras.particular import APLICA_PARTICULAR_JOIN
from src.features.tarjetas.compensaciones import get_compensaciones
from src.formatting import formatear_moneda
from src.features.tarjetas_resumenes.conciliacion_documentos import (
    MAX_DOCS_SUGERENCIA,
    TOLERANCIA_PESOS_USD,
    calcular_imputacion,
    importe_pesos,
    repartir,
    sugerir,
    tolerancia,
)

_CARGOS = [
    "impuestoSellos",
    "gastosAdmin",
    "mantCuenta",
    "renovAnual",
    "promocionBNA",
    "creditoContingente",
    "intFinanc",
    "intCompens",
    "iva105",
    "percepIVA105",
    "iva21",
    "percepIVA21",
    "percepIIBB",
    "ajusteResAnterior",
]

_CABECERA_COLUMNAS = [
    "IdTarjeta",
    "ResumenCodigo",
    "FechaCierre",
    "FechaVencimiento",
    "ArchivoOrigen",
    "ImpuestoSellos",
    "GastosAdmin",
    "MantCuenta",
    "RenovAnual",
    "PromocionBNA",
    "CreditoContingente",
    "IntFinanc",
    "IntCompens",
    "IVA105",
    "PercepIVA105",
    "IVA21",
    "PercepIVA21",
    "PercepIIBB",
    "AjusteResAnterior",
]


TOLERANCIA_CONCILIACION = 0.10
"""Tolerancia de redondeo para marcar un resumen como conciliado
(feedback del usuario 2026-09-21, análisis del especialista financiero).
`totalCalculado` suma 14 cargos de cabecera + N líneas, cada uno ya
redondeado a 2 decimales en su origen (resumen bancario) — esa
acumulación de redondeos independientes genera una diferencia real y
no evitable contra el pago real del banco. Medido contra los 293
resúmenes reales: 170/188 pagados coinciden exacto, el resto difiere
hasta $0.03 como máximo (no hay ningún caso real entre $0.05 y $0.50).
$0.10 fijo (no proporcional al total — el ruido depende de CUÁNTOS
términos se suman, no de CUÁNTO suman) cubre esos casos reales con
margen y sigue detectando cualquier discrepancia real mayor."""


def _f(value) -> float:
    """pyodbc devuelve `decimal.Decimal` para columnas decimal/money —
    sin este cast, sumarlas con floats literales rompe con TypeError."""
    return float(value) if value is not None else 0.0


def calcular_total(cabecera: dict, lineas: list[dict]) -> float:
    """`Σ(lineas.Importe) + los 14 cargos de cabecera`, cada término con
    su propio signo (data-model.md, research.md §5) — nunca `ABS()`."""
    total = sum(_f(linea.get("importe")) for linea in lineas)
    for campo in _CARGOS:
        total += _f(cabecera.get(campo))
    return total


def existe_tarjeta(id_tarjeta: int) -> bool:
    return fetch_one("SELECT 1 FROM dbo.Tarjetas WHERE IdTarjeta = ?", (id_tarjeta,)) is not None


def validar_resumen(id_tarjeta: int, cabecera: dict | None = None, lineas: list[dict] | None = None) -> list[str]:
    errores: list[str] = []
    if not existe_tarjeta(id_tarjeta):
        errores.append(f"La tarjeta {id_tarjeta} no existe.")

    hoy = date.today()
    if cabecera is not None:
        # Solo el cierre: el vencimiento cae después del cierre y suele ser futuro al cargar el resumen (04/11/2026).
        for campo, etiqueta in (("fechaCierre", "de cierre"),):
            valor = cabecera.get(campo)
            if valor and valor > hoy:
                errores.append(f"La fecha {etiqueta} del resumen ({valor}) es una fecha futura.")
    for linea in lineas or []:
        fecha_compra = linea.get("fechaCompra")
        if fecha_compra and fecha_compra > hoy:
            errores.append(f"La línea \"{linea.get('detalle') or ''}\" tiene una fecha de compra futura ({fecha_compra}).")

    return errores


def search_resumenes(
    id_tarjeta: int | None,
    fecha_cierre_desde: date | None,
    fecha_cierre_hasta: date | None,
    fecha_vencimiento_desde: date | None,
    fecha_vencimiento_hasta: date | None,
    page: int,
    page_size: int,
) -> tuple[list[dict], int]:
    """FR-010: sin ningún filtro, no ejecuta la query principal (devuelve vacío)."""
    if not (
        id_tarjeta
        or fecha_cierre_desde
        or fecha_cierre_hasta
        or fecha_vencimiento_desde
        or fecha_vencimiento_hasta
    ):
        return [], 0

    where_clauses: list[str] = []
    params: list = []
    if id_tarjeta:
        where_clauses.append("r.IdTarjeta = ?")
        params.append(id_tarjeta)
    if fecha_cierre_desde:
        where_clauses.append("r.FechaCierre >= ?")
        params.append(as_sql_datetime(fecha_cierre_desde))
    if fecha_cierre_hasta:
        where_clauses.append("r.FechaCierre <= ?")
        params.append(as_sql_datetime(fecha_cierre_hasta))
    if fecha_vencimiento_desde:
        where_clauses.append("r.FechaVencimiento >= ?")
        params.append(as_sql_datetime(fecha_vencimiento_desde))
    if fecha_vencimiento_hasta:
        where_clauses.append("r.FechaVencimiento <= ?")
        params.append(as_sql_datetime(fecha_vencimiento_hasta))

    where_sql = f"WHERE {' AND '.join(where_clauses)}"

    total_row = fetch_one(
        f"SELECT COUNT(*) AS total FROM dbo.Tarjetas_Resumenes r {where_sql}", tuple(params)
    )
    total = total_row["total"] if total_row else 0

    offset = offset_for(page, page_size)
    list_sql = f"""
        SELECT
            r.IdResumen AS idResumen, r.IdTarjeta AS idTarjeta, t.TarjetaNombre AS tarjeta,
            r.ResumenCodigo AS codigo, r.FechaCierre AS fechaCierre, r.FechaVencimiento AS fechaVencimiento
        FROM dbo.Tarjetas_Resumenes r
        LEFT JOIN dbo.Tarjetas t ON t.IdTarjeta = r.IdTarjeta
        {where_sql}
        ORDER BY r.FechaCierre DESC, r.IdResumen DESC
        OFFSET ? ROWS FETCH NEXT ? ROWS ONLY
    """
    rows = fetch_all(list_sql, tuple(params) + (offset, page_size))
    items = []
    compensaciones = {t: get_compensaciones(t) for t in {r["idTarjeta"] for r in rows}}
    for row in rows:
        id_resumen = row["idResumen"]
        # Intenta el auto-vínculo de facturas antes de reportar el estado
        # de conciliación en el listado (feedback 2026-09-20) — el de
        # pagos se corre por separado (GET detalle / alta / edición) para
        # no crear un import circular entre `tarjetas`/`tarjetas_resumenes`.
        auto_vincular_compras(id_resumen)
        cabecera = get_resumen_detalle(id_resumen)
        lineas = get_lineas(id_resumen)
        total_calculado = calcular_total(cabecera, lineas) if cabecera else 0.0
        lineas_vinculadas = sum(1 for l in lineas if linea_resuelta(l))
        pagado = sum(_f(p.get("importe")) for p in get_pagos(id_resumen))
        diferencia_redondeo = round(total_calculado - pagado, 2)
        items.append(
            {
                "idResumen": id_resumen,
                "idTarjeta": row["idTarjeta"],
                "tarjeta": row["tarjeta"],
                "codigo": row["codigo"],
                "fechaCierre": row["fechaCierre"],
                "fechaVencimiento": row["fechaVencimiento"],
                "urlResumenOriginal": cabecera.get("urlResumenOriginal") if cabecera else None,
                "totalCalculado": total_calculado,
                "soloCabecera": len(lineas) == 0,
                **compensaciones[row["idTarjeta"]][id_resumen],
                "pagoConciliado": compensaciones[row["idTarjeta"]][id_resumen]["saldoPendiente"] <= TOLERANCIA_CONCILIACION,
                "diferenciaRedondeo": diferencia_redondeo,
                "lineasTotal": len(lineas),
                "lineasVinculadas": lineas_vinculadas,
            }
        )
    return items, total


def get_resumen_detalle(id_resumen: int) -> dict | None:
    sql = """
        SELECT
            r.IdResumen AS idResumen, r.IdTarjeta AS idTarjeta, t.TarjetaNombre AS tarjeta,
            r.ResumenCodigo AS codigo, r.FechaCierre AS fechaCierre, r.FechaVencimiento AS fechaVencimiento,
            r.ArchivoOrigen AS urlResumenOriginal,
            COALESCE(r.ImpuestoSellos, 0) AS impuestoSellos,
            COALESCE(r.GastosAdmin, 0) AS gastosAdmin,
            COALESCE(r.MantCuenta, 0) AS mantCuenta,
            COALESCE(r.RenovAnual, 0) AS renovAnual,
            COALESCE(r.PromocionBNA, 0) AS promocionBNA,
            COALESCE(r.CreditoContingente, 0) AS creditoContingente,
            COALESCE(r.IntFinanc, 0) AS intFinanc,
            COALESCE(r.IntCompens, 0) AS intCompens,
            COALESCE(r.IVA105, 0) AS iva105,
            COALESCE(r.PercepIVA105, 0) AS percepIVA105,
            COALESCE(r.IVA21, 0) AS iva21,
            COALESCE(r.PercepIVA21, 0) AS percepIVA21,
            COALESCE(r.PercepIIBB, 0) AS percepIIBB,
            COALESCE(r.AjusteResAnterior, 0) AS ajusteResAnterior
        FROM dbo.Tarjetas_Resumenes r
        LEFT JOIN dbo.Tarjetas t ON t.IdTarjeta = r.IdTarjeta
        WHERE r.IdResumen = ?
    """
    return fetch_one(sql, (id_resumen,))


def get_lineas(id_resumen: int) -> list[dict]:
    sql = """
        SELECT
            l.IdLineaConsumo AS idLineaConsumo, l.FechaCompra AS fechaCompra, l.Detalle AS detalle,
            l.Importe AS importe, l.FechaVencimientoCompra AS fechaVencimientoCompra,
            l.IdContacto AS idContacto, l.NroDocumento AS nroDocumento,
            e.Estado AS estadoLinea, e.Motivo AS motivoEstado, e.Detalle AS detalleEstado,
            e.ImporteDiferencia AS importeDiferencia
        FROM dbo.Tarjetas_Resumenes_Lineas l
        LEFT JOIN dbo.Tarjetas_Resumenes_Lineas_Estado e ON e.IdLineaConsumo = l.IdLineaConsumo
        WHERE l.IdResumen = ?
        ORDER BY l.IdLineaConsumo ASC
    """
    lineas = fetch_all(sql, (id_resumen,))
    for linea in lineas:
        linea["comprasVinculadas"] = get_compras_vinculadas(linea["idLineaConsumo"])
    return lineas


def linea_resuelta(linea: dict) -> bool:
    """Una línea de `get_lineas` está conciliada si tiene una resolución
    manual ("sin documento" / "diferencia aceptada") o si sus documentos
    cubren su importe (±$1). Antes el contador del listado solo miraba si
    tenía algún documento: las líneas resueltas "sin documento" (ej.
    reintegros de Mercado Libre de productos nunca facturados, 2026-10-02)
    quedaban como pendientes, y una línea vinculada en parte contaba como
    lista."""
    if linea.get("estadoLinea"):
        return True
    vinculos = linea.get("comprasVinculadas") or []
    if not vinculos:
        return False
    imputado = sum(_f(v.get("importeImputado")) for v in vinculos)
    return abs(_f(linea.get("importe")) - imputado) <= 1.0


def get_compras_vinculadas(id_linea_consumo: int) -> list[dict]:
    """Documentos reales (`Compras` o, desde 025-conciliacion-tarjetas-
    impuestos, pagos de `Impuestos`) que documentan esta línea de consumo
    (punto 4 del feedback del usuario, 2026-09-19) — una línea puede tener
    varios (más de un proveedor/organismo, o el pago parcial de un
    documento grande en cuotas). `origen` distingue siempre cuál es
    (FR-004) — nunca se pierde ni se muestra ambiguo."""
    sql = """
        SELECT
            v.IdVinculo AS idVinculo, v.IdCompra AS idCompra, NULL AS idImpuesto,
            'Compras' AS origen, v.ImporteImputado AS importeImputado,
            c.[Razon Social] AS proveedor, cmp.[Tipo documento] AS tipoDocumento,
            cmp.[Nro Documento] AS numeroDocumento, cmp.Fecha AS fechaCompra
        FROM dbo.Tarjetas_Resumenes_Lineas_Compras v
        JOIN dbo.Compras cmp ON cmp.IdDeuda = v.IdCompra
        LEFT JOIN dbo.Contactos c ON c.IdContacto = cmp.IdContacto
        WHERE v.IdLineaConsumo = ? AND v.IdCompra IS NOT NULL

        UNION ALL

        SELECT
            v.IdVinculo AS idVinculo, NULL AS idCompra, v.IdImpuesto AS idImpuesto,
            'Impuestos' AS origen, v.ImporteImputado AS importeImputado,
            c.[Razon Social] AS proveedor, ti.[Nombre Impuesto] AS tipoDocumento,
            i.[Numero de documento] AS numeroDocumento, i.Fecha AS fechaCompra
        FROM dbo.Tarjetas_Resumenes_Lineas_Compras v
        JOIN dbo.Impuestos i ON i.IdImpuesto = v.IdImpuesto
        LEFT JOIN dbo.Contactos c ON c.IdContacto = i.IdOrganismo
        LEFT JOIN dbo.[Tipo Impuesto] ti ON ti.IdTipoImpuesto = i.IdTipoImpuesto
        WHERE v.IdLineaConsumo = ? AND v.IdImpuesto IS NOT NULL

        ORDER BY idVinculo ASC
    """
    return fetch_all(sql, (id_linea_consumo, id_linea_consumo))


def existe_compra(id_compra: int) -> bool:
    return fetch_one("SELECT 1 FROM dbo.Compras WHERE IdDeuda = ?", (id_compra,)) is not None


def auto_vincular_compras(id_resumen: int) -> int:
    """Vincula automáticamente cada línea de consumo sin vínculo todavía
    con la Compra real que coincide exacto en contacto + número de
    documento — sin pedirle nada al usuario (feedback 2026-09-19, punto 4:
    "esto es engorroso, hay que simplificarlo"). El 96% de las líneas
    reales ya traen `IdContacto`/`NroDocumento` cargados desde el resumen
    del banco, y el 86% de esas matchean exacto contra `Compras` — solo
    el resto (proveedor con formato de documento distinto, o la compra
    nunca se cargó en el sistema) necesita intervención manual. Nunca
    vincula si hay más de una Compra candidata (ambigüedad → manual)."""
    creados = 0
    for linea in get_lineas(id_resumen):
        if linea.get("comprasVinculadas"):
            continue
        id_contacto = linea.get("idContacto")
        nro_documento = linea.get("nroDocumento")
        if not id_contacto or not nro_documento:
            continue
        candidatas = fetch_all(
            "SELECT IdDeuda FROM dbo.Compras WHERE IdContacto = ? AND [Nro Documento] = ?",
            (id_contacto, nro_documento),
        )
        if len(candidatas) != 1:
            continue
        try:
            vincular_compra(linea["idLineaConsumo"], candidatas[0]["IdDeuda"], linea["importe"])
        except ValueError:
            # Un documento consumido por otra vía requiere revisión manual;
            # consultar un resumen histórico no debe producir una sobreimputación.
            continue
        creados += 1
    return creados


# Compra particular: se compra a nombre de la empresa (con la tarjeta) algo personal y
# la factura lleva una línea negativa ("Compra Particular", "Compra particular Sergio",
# "Carne consumo particular"…) que la deja en $0 neto. Lo que cobró la tarjeta es el
# importe BRUTO de la factura, así que para conciliar se suma de vuelta esa línea
# (el neto de estas facturas es ~0 y quedaban fuera de todos los candidatos).
#
# La detección de la línea negativa vive en `compras.particular` — reusada
# también por `cuentas_socios` (021) para no duplicar esta lógica en un
# segundo lugar (021-cuentas-socios, tasks.md T006/T007).
_APLICA_PARTICULAR = APLICA_PARTICULAR_JOIN
_IMPORTE_BRUTO = "(w.ImporteDocumento - pa.cp)"
_CON_IMPORTE = f"ABS({_IMPORTE_BRUTO}) >= 0.005"

_SELECT_DOCUMENTO = f"""
    SELECT
        w.IdDeuda AS idCompra, w.Fecha AS fecha, w.[Tipo documento] AS tipoDocumento,
        w.[Nro Documento] AS numeroDocumento, w.Moneda AS moneda, w.[Tipo de Cambio] AS tipoDeCambio,
        {_IMPORTE_BRUTO} AS importeOriginal, pa.cp AS compraParticular, c.[Razon Social] AS proveedor,
        cm.[Ajusta Tipo Cambio] AS ajustaTipoCambio, w.IdContacto AS idContacto
    FROM dbo.vw_Compras_ImporteDocumento w
    JOIN dbo.Compras cm ON cm.IdDeuda = w.IdDeuda
    {_APLICA_PARTICULAR}
    LEFT JOIN dbo.Contactos c ON c.IdContacto = w.IdContacto
"""


def _documento_dict(row: dict, total_compartido: float | None = None) -> dict:
    doc = {
        **row,
        "tipoDeCambio": _f(row["tipoDeCambio"]) if row.get("tipoDeCambio") is not None else None,
        "importeOriginal": _f(row["importeOriginal"]),
        "ajustaTipoCambio": bool(row.get("ajustaTipoCambio")),
        "compraParticular": _f(row.get("compraParticular") or 0),
        "origen": row.get("origen") or "Compras",
        # 026 completa el saldo compartido de ambos orígenes más abajo.
        "saldoPendiente": _f(row["saldoPendiente"]) if row.get("saldoPendiente") is not None else None,
    }
    doc["importePesos"] = importe_pesos(doc)
    origen = doc['origen']
    id_doc = doc.get('idImpuesto') if origen == 'Impuestos' else doc.get('idCompra')
    if id_doc is not None:
        if total_compartido is None:
            row = fetch_one(
                "SELECT ISNULL((SELECT SUM(Importe) FROM dbo.ConciliacionesTesoreria "
                "WHERE TipoOrigenDocumento=? AND IdOrigenDocumento=?),0) + "
                "ISNULL((SELECT SUM(ImporteImputado) FROM dbo.Tarjetas_Resumenes_Lineas_Compras "
                "WHERE (?='Compras' AND IdCompra=?) OR (?='Impuestos' AND IdImpuesto=?)),0) AS total",
                (origen,id_doc,origen,id_doc,origen,id_doc))
            total = float(row['total'])
        else:
            total = total_compartido
        restante = round(doc['importePesos'] - total,2)
        doc['saldoPendiente'] = max(0,restante) if doc['importePesos']>=0 else min(0,restante)
    return doc



def _documentos_dict(rows: list[dict]) -> list[dict]:
    refs = [(r.get('origen') or 'Compras', r.get('idImpuesto') if r.get('origen')=='Impuestos' else r['idCompra']) for r in rows]
    totales = documentos_compartidos.totales_imputados(refs)
    return [_documento_dict(row,totales.get(ref,0)) for row,ref in zip(rows,refs, strict=True)]


def get_linea(id_linea_consumo: int) -> dict | None:
    return fetch_one(
        """
        SELECT IdLineaConsumo AS idLineaConsumo, IdResumen AS idResumen, FechaCompra AS fechaCompra,
               Importe AS importe, IdContacto AS idContacto, NroDocumento AS nroDocumento
        FROM dbo.Tarjetas_Resumenes_Lineas WHERE IdLineaConsumo = ?
        """,
        (id_linea_consumo,),
    )


def get_documentos_por_ids(ids_compra: list[int]) -> list[dict]:
    """Documentos pedidos, en el mismo orden que `ids_compra`."""
    if not ids_compra:
        return []
    marcas = ",".join("?" for _ in ids_compra)
    rows = fetch_all(f"{_SELECT_DOCUMENTO} WHERE w.IdDeuda IN ({marcas})", tuple(ids_compra))
    por_id = {d["idCompra"]: d for d in _documentos_dict(rows)}
    return [por_id[i] for i in ids_compra if i in por_id]


def get_documentos_impuestos_por_ids(ids_impuesto: list[int]) -> list[dict]:
    """Pagos de Impuestos pedidos, en el mismo orden que `ids_impuesto`
    (025-conciliacion-tarjetas-impuestos) — misma forma que
    `get_documentos_por_ids`, `saldoPendiente` incluido."""
    if not ids_impuesto:
        return []
    marcas = ",".join("?" for _ in ids_impuesto)
    sql = f"""
        SELECT NULL AS idCompra, i.IdImpuesto AS idImpuesto, 'Impuestos' AS origen,
            i.Fecha AS fecha, ti.[Nombre Impuesto] AS tipoDocumento,
            i.[Numero de documento] AS numeroDocumento, NULL AS moneda, NULL AS tipoDeCambio,
            i.Importe AS importeOriginal, 0 AS compraParticular, c.[Razon Social] AS proveedor,
            CAST(0 AS bit) AS ajustaTipoCambio,
            i.Importe - ({_VINCULADO_IMPUESTO_SQL.format(id_impuesto_ref="i.IdImpuesto")}) AS saldoPendiente
        FROM dbo.Impuestos i
        LEFT JOIN dbo.Contactos c ON c.IdContacto = i.IdOrganismo
        LEFT JOIN dbo.[Tipo Impuesto] ti ON ti.IdTipoImpuesto = i.IdTipoImpuesto
        WHERE i.IdImpuesto IN ({marcas}) AND i.IdOrganismo IS NOT NULL
    """
    rows = fetch_all(sql, tuple(ids_impuesto))
    por_id = {d["idImpuesto"]: d for d in _documentos_dict(rows)}
    return [por_id[i] for i in ids_impuesto if i in por_id]


def get_documentos_candidatos(id_linea_consumo: int, id_contacto: int, fecha_linea, limite: int = 60) -> list[dict]:
    """Documentos (Factura/NC/ND) del proveedor de la línea, los más cercanos en
    fecha primero, sin los ya vinculados a esta misma línea. Incluye en
    `vinculosPrevios` a cuántas otras líneas están vinculados (un documento en
    cuotas se paga con varias líneas)."""
    sql = f"""
        SELECT TOP (?) w.IdDeuda AS idCompra, w.Fecha AS fecha, w.[Tipo documento] AS tipoDocumento,
            w.[Nro Documento] AS numeroDocumento, w.Moneda AS moneda, w.[Tipo de Cambio] AS tipoDeCambio,
            {_IMPORTE_BRUTO} AS importeOriginal, pa.cp AS compraParticular, c.[Razon Social] AS proveedor,
            cm.[Ajusta Tipo Cambio] AS ajustaTipoCambio,
            (SELECT COUNT(*) FROM dbo.Tarjetas_Resumenes_Lineas_Compras v
              WHERE v.IdCompra = w.IdDeuda AND v.IdLineaConsumo <> ?) AS vinculosPrevios
        FROM dbo.vw_Compras_ImporteDocumento w
        JOIN dbo.Compras cm ON cm.IdDeuda = w.IdDeuda
        {_APLICA_PARTICULAR}
        LEFT JOIN dbo.Contactos c ON c.IdContacto = w.IdContacto
        WHERE w.IdContacto = ? AND {_CON_IMPORTE}
          AND NOT EXISTS (
              SELECT 1 FROM dbo.Tarjetas_Resumenes_Lineas_Compras v2
              WHERE v2.IdCompra = w.IdDeuda AND v2.IdLineaConsumo = ?)
        ORDER BY ABS(DATEDIFF(day, w.Fecha, ?)) ASC, w.IdDeuda DESC
    """
    rows = fetch_all(
        sql, (limite, id_linea_consumo, id_contacto, id_linea_consumo, as_sql_datetime(fecha_linea))
    )
    return [d for d in _documentos_dict(rows) if abs(d['saldoPendiente']) >= .005]


def get_documentos_por_fecha_importe(id_linea_consumo: int, importe: float, fecha_linea,
                                     dias: int = 10, dias_despues: int = 30, margen: float = 0.10, limite: int = 15) -> list[dict]:
    """Sugerencia automática (04/11/2026): comprobantes de CUALQUIER proveedor con fecha cercana a la del consumo
    (10 días antes a 30 después: la factura suele salir después del pago) e importe parecido (±10%), el más parecido primero. Son candidatos para que el usuario elija; no se
    vincula nada solo. Sirve cuando la línea no tiene contacto o el contacto no es el correcto (ej. MERPAGO*...)."""
    if not importe or not fecha_linea:
        return []
    imp = abs(float(importe))
    sql = f"""
        SELECT TOP (?) w.IdDeuda AS idCompra, w.Fecha AS fecha, w.[Tipo documento] AS tipoDocumento,
            w.[Nro Documento] AS numeroDocumento, w.Moneda AS moneda, w.[Tipo de Cambio] AS tipoDeCambio,
            {_IMPORTE_BRUTO} AS importeOriginal, pa.cp AS compraParticular, c.[Razon Social] AS proveedor,
            cm.[Ajusta Tipo Cambio] AS ajustaTipoCambio,
            (SELECT COUNT(*) FROM dbo.Tarjetas_Resumenes_Lineas_Compras v
              WHERE v.IdCompra = w.IdDeuda AND v.IdLineaConsumo <> ?) AS vinculosPrevios
        FROM dbo.vw_Compras_ImporteDocumento w
        JOIN dbo.Compras cm ON cm.IdDeuda = w.IdDeuda
        {_APLICA_PARTICULAR}
        LEFT JOIN dbo.Contactos c ON c.IdContacto = w.IdContacto
        WHERE {_CON_IMPORTE}
          AND w.Fecha BETWEEN DATEADD(day, -?, ?) AND DATEADD(day, ?, ?)
          AND ABS({_IMPORTE_BRUTO}) BETWEEN ? AND ?
          AND NOT EXISTS (SELECT 1 FROM dbo.Tarjetas_Resumenes_Lineas_Compras v2
                          WHERE v2.IdCompra = w.IdDeuda AND v2.IdLineaConsumo = ?)
        ORDER BY ABS(ABS({_IMPORTE_BRUTO}) - ?) ASC, ABS(DATEDIFF(day, w.Fecha, ?)) ASC
    """
    f = as_sql_datetime(fecha_linea)
    rows = fetch_all(sql, (limite, id_linea_consumo, dias, f, dias_despues, f, imp * (1 - margen), imp * (1 + margen),
                           id_linea_consumo, imp, f))
    return [d for d in _documentos_dict(rows) if abs(d['saldoPendiente']) >= .005]


# --- 025-conciliacion-tarjetas-impuestos: pagos de Impuestos como documento ---

# Reusada tal cual en `buscar_documentos` (filtro de saldo pendiente > 0) y
# en `saldo_pendiente_impuesto` (mismo cálculo) — remediación D1 de
# /speckit-analyze: evita reimplementar el mismo SUM() en dos lugares.
_VINCULADO_IMPUESTO_SQL = """
    SELECT ISNULL(SUM(v.ImporteImputado), 0)
    FROM dbo.Tarjetas_Resumenes_Lineas_Compras v
    WHERE v.IdImpuesto = {id_impuesto_ref}
"""


def saldo_pendiente_impuesto(id_impuesto: int, excluir_id_linea: int | None = None) -> float:
    """Importe real del pago de Impuestos menos lo ya imputado en otras
    líneas — nunca se guarda, se recalcula siempre (data-model.md,
    research.md §2). `excluir_id_linea` deja afuera del cálculo los
    vínculos de la línea que se está editando ahora mismo (mismo criterio
    que `vinculosPrevios` para Compras)."""
    where_excluir = " AND v.IdLineaConsumo <> ?" if excluir_id_linea is not None else ""
    sql = f"""
        SELECT i.Importe AS importe, (
            {_VINCULADO_IMPUESTO_SQL.format(id_impuesto_ref="i.IdImpuesto")}{where_excluir}
        ) + ISNULL((SELECT SUM(ct.Importe) FROM dbo.ConciliacionesTesoreria ct
            WHERE ct.TipoOrigenDocumento='Impuestos' AND ct.IdOrigenDocumento=i.IdImpuesto),0) AS vinculado
        FROM dbo.Impuestos i
        WHERE i.IdImpuesto = ?
    """
    params = (excluir_id_linea, id_impuesto) if excluir_id_linea is not None else (id_impuesto,)
    fila = fetch_one(sql, params)
    if fila is None:
        raise ValueError(f"No existe ningún pago de Impuestos con id {id_impuesto}.")
    return round(_f(fila["importe"]) - _f(fila["vinculado"]), 2)


MOTIVOS_DIFERENCIA = {"AjusteTipoCambioSinNota", "Redondeo", "Impuesto", "Otro"}
MOTIVOS_SIN_DOCUMENTO = {"Impuesto", "Interes", "CompraNoCargada", "Otro"}

# Una línea "sin resolver" es la que todavía tiene saldo por cubrir (no
# simplemente "sin ningún vínculo") — bug real corregido 2026-09-26 (caso
# "Agüero Shamaim SRL"): antes, apenas se cargaba UN vínculo la línea
# desaparecía del listado de pendientes para siempre, aunque ese vínculo
# fuera solo una parte de una línea "agrupada" (varios proveedores en un
# mismo resumen, ej. MercadoLibre) y quedara saldo real sin vincular.
# Las líneas negativas (reintegros, bonificaciones) se concilian con notas de
# crédito: también quedan pendientes mientras les falte cubrir (bug real
# 2026-10-02, Luvik S.A.: un reintegro de -$11.998 no aparecía como pendiente
# y al vincularlo decía "ya está completamente vinculada").
_SIN_RESOLVER = """
    (
        (l.Importe > 0 AND ISNULL((SELECT SUM(v.ImporteImputado) FROM dbo.Tarjetas_Resumenes_Lineas_Compras v
            WHERE v.IdLineaConsumo = l.IdLineaConsumo), 0) < l.Importe - 1.00)
        OR
        (l.Importe < 0 AND ISNULL((SELECT SUM(v.ImporteImputado) FROM dbo.Tarjetas_Resumenes_Lineas_Compras v
            WHERE v.IdLineaConsumo = l.IdLineaConsumo), 0) > l.Importe + 1.00)
    )
    AND NOT EXISTS (SELECT 1 FROM dbo.Tarjetas_Resumenes_Lineas_Estado e WHERE e.IdLineaConsumo = l.IdLineaConsumo)
"""


def get_estado(id_linea_consumo: int) -> dict | None:
    return fetch_one(
        "SELECT IdLineaConsumo AS idLineaConsumo, Estado AS estado, Motivo AS motivo, Detalle AS detalle, "
        "ImporteDiferencia AS importeDiferencia FROM dbo.Tarjetas_Resumenes_Lineas_Estado WHERE IdLineaConsumo = ?",
        (id_linea_consumo,),
    )


def _validar_motivo(estado: str, motivo: str | None, detalle: str | None) -> None:
    validos = MOTIVOS_DIFERENCIA if estado == "DiferenciaAceptada" else MOTIVOS_SIN_DOCUMENTO
    if motivo not in validos:
        raise ValueError([f"Motivo inválido: {motivo!r}. Opciones: {sorted(validos)}."])
    if motivo == "Otro" and not (detalle or "").strip():
        raise ValueError(["Indicá el detalle cuando el motivo es «Otro»."])


def _stmt_estado(id_linea: int, estado: str, motivo: str, detalle: str | None, importe_dif: float | None) -> tuple:
    return (
        "INSERT INTO dbo.Tarjetas_Resumenes_Lineas_Estado (IdLineaConsumo, Estado, Motivo, Detalle, ImporteDiferencia) "
        "VALUES (?, ?, ?, ?, ?)",
        (id_linea, estado, motivo, (detalle or "").strip() or None, importe_dif),
    )


def _stmts_relaciones(docs: list[dict]) -> list[tuple]:
    """Asocia cada nota de ajuste de tipo de cambio con las facturas en dólares
    de la misma conciliación (tabla `CompraDocumentosRelacionados`, ya usada para
    relacionar NC/ND con su factura)."""
    ajustes = [d for d in docs if d.get("ajustaTipoCambio")]
    facturas = [d for d in docs if d.get("moneda") == "Dolares" and not d.get("ajustaTipoCambio")]
    stmts = []
    for a in ajustes:
        for f in facturas:
            stmts.append(
                (
                    "INSERT INTO dbo.CompraDocumentosRelacionados (IdCompra, IdCompraRelacionada, CreatedAt) "
                    "SELECT ?, ?, GETDATE() WHERE NOT EXISTS (SELECT 1 FROM dbo.CompraDocumentosRelacionados "
                    "WHERE (IdCompra = ? AND IdCompraRelacionada = ?) OR (IdCompra = ? AND IdCompraRelacionada = ?))",
                    (f["idCompra"], a["idCompra"], f["idCompra"], a["idCompra"], a["idCompra"], f["idCompra"]),
                )
            )
    return stmts


def _total_imputado(id_linea: int) -> float:
    """Suma de lo ya vinculado a esta línea — puede ser menor a `Importe`
    cuando quedó un "agrupado" (research: conciliacion_documentos.py,
    `permiteParcial`) pendiente de completar con más documentos."""
    fila = fetch_one(
        "SELECT SUM(ImporteImputado) AS total FROM dbo.Tarjetas_Resumenes_Lineas_Compras WHERE IdLineaConsumo = ?",
        (id_linea,),
    )
    return _f(fila["total"]) if fila and fila["total"] is not None else 0.0


def _asegurar_pendiente(id_linea: int) -> dict:
    """Devuelve la línea con su `importeRestante` (importe menos lo ya
    vinculado). Antes bloqueaba cualquier segunda vinculación con "ya tiene
    documentos vinculados" — bug real (caso "Agüero Shamaim SRL",
    2026-09-26): una línea "agrupada" (varios proveedores en un mismo
    resumen) queda para siempre sin poder agregarle el resto de los
    documentos. Ahora solo bloquea cuando ya está completamente cubierta."""
    linea = get_linea(id_linea)
    if linea is None:
        raise ValueError([f"La línea {id_linea} no existe."])
    if get_estado(id_linea):
        raise ValueError([f"La línea {id_linea} ya está resuelta."])
    importe = _f(linea["importe"])
    restante = round(importe - _total_imputado(id_linea), 2)
    if restante * (1 if importe >= 0 else -1) <= TOLERANCIA_PESOS_USD:
        raise ValueError([f"La línea {id_linea} ya está completamente vinculada."])
    return {**linea, "importeRestante": restante}


def get_linea_contexto(id_linea_consumo: int) -> dict | None:
    return fetch_one(
        """
        SELECT l.IdLineaConsumo AS idLineaConsumo, l.IdResumen AS idResumen, l.FechaCompra AS fechaCompra,
               l.Detalle AS detalle, l.Importe AS importe, l.IdContacto AS idContacto, l.NroDocumento AS nroDocumento,
               r.ResumenCodigo AS resumenCodigo, r.ArchivoOrigen AS urlResumenOriginal, t.TarjetaNombre AS tarjeta,
               c.[Razon Social] AS proveedor
        FROM dbo.Tarjetas_Resumenes_Lineas l
        JOIN dbo.Tarjetas_Resumenes r ON r.IdResumen = l.IdResumen
        LEFT JOIN dbo.Tarjetas t ON t.IdTarjeta = r.IdTarjeta
        LEFT JOIN dbo.Contactos c ON c.IdContacto = l.IdContacto
        WHERE l.IdLineaConsumo = ?
        """,
        (id_linea_consumo,),
    )


def get_lineas_hermanas(id_linea_consumo: int, id_contacto: int, limite: int = 20) -> list[dict]:
    """Otras líneas pendientes del mismo proveedor (para conciliarlas juntas)."""
    sql = f"""
        SELECT TOP (?) l.IdLineaConsumo AS idLineaConsumo, l.IdResumen AS idResumen, r.ResumenCodigo AS resumenCodigo,
               l.FechaCompra AS fechaCompra, l.Detalle AS detalle, l.Importe AS importe
        FROM dbo.Tarjetas_Resumenes_Lineas l
        JOIN dbo.Tarjetas_Resumenes r ON r.IdResumen = l.IdResumen
        WHERE l.IdContacto = ? AND l.IdLineaConsumo <> ? AND {_SIN_RESOLVER}
        ORDER BY r.FechaCierre DESC, l.IdLineaConsumo
    """
    rows = fetch_all(sql, (limite, id_contacto, id_linea_consumo))
    return [{**r, "importe": _f(r["importe"])} for r in rows]


def get_candidatos_linea(id_linea_consumo: int) -> dict | None:
    contexto = get_linea_contexto(id_linea_consumo)
    if contexto is None:
        return None
    importe = _f(contexto["importe"])
    total_imputado = _total_imputado(id_linea_consumo)
    restante = round(importe - total_imputado, 2)
    id_contacto = contexto.get("idContacto")
    del_contacto = (
        get_documentos_candidatos(id_linea_consumo, id_contacto, contexto["fechaCompra"]) if id_contacto else []
    )
    # Primero los parecidos por fecha e importe (de cualquier proveedor), después el resto del contacto.
    sugeridos = get_documentos_por_fecha_importe(id_linea_consumo, restante or importe, contexto["fechaCompra"])
    vistos = {d["idCompra"] for d in sugeridos}
    documentos = sugeridos + [d for d in del_contacto if d["idCompra"] not in vistos]
    return {
        "idLineaConsumo": id_linea_consumo,
        "importeLinea": importe,
        "totalImputado": total_imputado,
        "importeRestante": restante,
        "fechaLinea": contexto["fechaCompra"],
        "idContacto": id_contacto,
        "linea": {**contexto, "importe": importe},
        "estado": get_estado(id_linea_consumo),
        "vinculos": get_compras_vinculadas(id_linea_consumo),
        "hermanas": get_lineas_hermanas(id_linea_consumo, id_contacto) if id_contacto else [],
        "documentos": documentos,
        "sugerencias": sugerir(restante, [dict(d, importeOriginal=d["saldoPendiente"], tipoDeCambio=1) for d in documentos[:MAX_DOCS_SUGERENCIA]]),
    }


def buscar_documentos(texto: str, limite: int = 40) -> list[dict]:
    """Documentos de Compras, o pagos de Impuestos con organismo asignado
    (025-conciliacion-tarjetas-impuestos), por proveedor/organismo (razón
    social) o número de documento — para sumar a una conciliación
    documentos de otro origen. Un pago de Impuestos ya cubierto por
    completo en otras líneas (saldo pendiente 0) no aparece (FR-005,
    edge case de spec.md)."""
    patron = f"%{texto.strip()}%"
    sql = f"""
        SELECT TOP (?) * FROM (
            SELECT w.IdDeuda AS idCompra, NULL AS idImpuesto, 'Compras' AS origen,
                w.Fecha AS fecha, w.[Tipo documento] AS tipoDocumento,
                w.[Nro Documento] AS numeroDocumento, w.Moneda AS moneda, w.[Tipo de Cambio] AS tipoDeCambio,
                {_IMPORTE_BRUTO} AS importeOriginal, pa.cp AS compraParticular, c.[Razon Social] AS proveedor,
                cm.[Ajusta Tipo Cambio] AS ajustaTipoCambio, NULL AS saldoPendiente,
                (SELECT COUNT(*) FROM dbo.Tarjetas_Resumenes_Lineas_Compras v WHERE v.IdCompra = w.IdDeuda) AS vinculosPrevios
            FROM dbo.vw_Compras_ImporteDocumento w
            JOIN dbo.Compras cm ON cm.IdDeuda = w.IdDeuda
            {_APLICA_PARTICULAR}
            LEFT JOIN dbo.Contactos c ON c.IdContacto = w.IdContacto
            WHERE {_CON_IMPORTE}
              AND (c.[Razon Social] LIKE ? OR w.[Nro Documento] LIKE ?)

            UNION ALL

            SELECT NULL AS idCompra, i.IdImpuesto AS idImpuesto, 'Impuestos' AS origen,
                i.Fecha AS fecha, ti.[Nombre Impuesto] AS tipoDocumento,
                i.[Numero de documento] AS numeroDocumento, NULL AS moneda, NULL AS tipoDeCambio,
                i.Importe AS importeOriginal, 0 AS compraParticular, c.[Razon Social] AS proveedor,
                CAST(0 AS bit) AS ajustaTipoCambio,
                i.Importe - ({_VINCULADO_IMPUESTO_SQL.format(id_impuesto_ref="i.IdImpuesto")}) AS saldoPendiente,
                (SELECT COUNT(*) FROM dbo.Tarjetas_Resumenes_Lineas_Compras v WHERE v.IdImpuesto = i.IdImpuesto) AS vinculosPrevios
            FROM dbo.Impuestos i
            LEFT JOIN dbo.Contactos c ON c.IdContacto = i.IdOrganismo
            LEFT JOIN dbo.[Tipo Impuesto] ti ON ti.IdTipoImpuesto = i.IdTipoImpuesto
            WHERE i.IdOrganismo IS NOT NULL
              AND (c.[Razon Social] LIKE ? OR i.[Numero de documento] LIKE ?)
              AND i.Importe - ({_VINCULADO_IMPUESTO_SQL.format(id_impuesto_ref="i.IdImpuesto")}) > 0.005
        ) candidatos
        ORDER BY fecha DESC, idCompra DESC, idImpuesto DESC
    """
    return [d for d in _documentos_dict(fetch_all(sql, (limite, patron, patron, patron, patron))) if abs(d['saldoPendiente']) >= .005]


def get_documentos_de_contactos(ids_contacto: list[int]) -> dict[int, list[dict]]:
    if not ids_contacto:
        return {}
    marcas = ",".join("?" for _ in ids_contacto)
    rows = fetch_all(
        f"{_SELECT_DOCUMENTO} WHERE w.IdContacto IN ({marcas}) AND {_CON_IMPORTE}",
        tuple(ids_contacto),
    )
    por_contacto: dict[int, list[dict]] = {}
    for r in _documentos_dict(rows):
        por_contacto.setdefault(r["idContacto"], []).append(r)
    return por_contacto


def _cercania(doc: dict, fecha_linea) -> int:
    f, l = doc.get("fecha"), fecha_linea
    try:
        return abs((f - l).days)
    except TypeError:
        return 10**6


def _resumen_doc(d: dict) -> dict:
    return {k: d.get(k) for k in ("idCompra", "tipoDocumento", "numeroDocumento", "moneda", "importeOriginal", "importePesos", "proveedor")}


def get_pendientes(
    id_tarjeta: int | None = None,
    proveedor: str | None = None,
    fecha_cierre_desde=None,
    fecha_cierre_hasta=None,
) -> list[dict]:
    """Líneas de consumo sin conciliar (sin documentos vinculados ni estado),
    cada una con la mejor sugerencia exacta si existe. Las que tienen sugerencia
    van primero; dentro de cada grupo, los resúmenes más recientes primero."""
    where = [_SIN_RESOLVER]
    params: list = []
    if id_tarjeta is not None:
        where.append("r.IdTarjeta = ?")
        params.append(id_tarjeta)
    if proveedor:
        where.append("c.[Razon Social] LIKE ?")
        params.append(f"%{proveedor.strip()}%")
    if fecha_cierre_desde is not None:
        where.append("r.FechaCierre >= ?")
        params.append(as_sql_datetime(fecha_cierre_desde))
    if fecha_cierre_hasta is not None:
        where.append("r.FechaCierre <= ?")
        params.append(as_sql_datetime(fecha_cierre_hasta))
    rows = fetch_all(
        f"""
        SELECT l.IdLineaConsumo AS idLineaConsumo, l.IdResumen AS idResumen, r.ResumenCodigo AS resumenCodigo,
               r.IdTarjeta AS idTarjeta, t.TarjetaNombre AS tarjeta, r.FechaCierre AS fechaCierre,
               l.FechaCompra AS fechaCompra, l.Detalle AS detalle, l.Importe AS importe, l.IdContacto AS idContacto,
               c.[Razon Social] AS proveedor, l.NroDocumento AS nroDocumento, r.ArchivoOrigen AS urlResumenOriginal
        FROM dbo.Tarjetas_Resumenes_Lineas l
        JOIN dbo.Tarjetas_Resumenes r ON r.IdResumen = l.IdResumen
        LEFT JOIN dbo.Tarjetas t ON t.IdTarjeta = r.IdTarjeta
        LEFT JOIN dbo.Contactos c ON c.IdContacto = l.IdContacto
        WHERE {' AND '.join(where)}
        ORDER BY r.FechaCierre DESC, l.IdLineaConsumo ASC
        """,
        tuple(params),
    )
    docs_por_contacto = get_documentos_de_contactos(sorted({r["idContacto"] for r in rows if r.get("idContacto")}))
    items = []
    for r in rows:
        importe = _f(r["importe"])
        docs = sorted(docs_por_contacto.get(r.get("idContacto"), []), key=lambda d: _cercania(d, r["fechaCompra"]))
        docs = [d for d in docs if abs(d['saldoPendiente']) >= .005]
        sugerencias = sugerir(importe, [dict(d,importeOriginal=d['saldoPendiente'],tipoDeCambio=1) for d in docs[:MAX_DOCS_SUGERENCIA]])
        por_id = {d["idCompra"]: d for d in docs}
        mejor = None
        if sugerencias:
            s = sugerencias[0]
            mejor = {
                "idsCompra": s["idsCompra"],
                "estado": s["estado"],
                "unica": len(sugerencias) == 1,
                "documentos": [_resumen_doc(por_id[i]) for i in s["idsCompra"]],
            }
        items.append({**r, "importe": importe, "cantidadDocumentos": len(docs), "sugerencia": mejor})
    items.sort(key=lambda x: 0 if x["sugerencia"] else 1)
    return items


def get_exactas_propuestas() -> list[dict]:
    """Líneas cuya sugerencia exacta es segura de aplicar en bloque: única, sin
    documentos en dólares y sin que ningún documento se repita en otra propuesta."""
    candidatas = [
        p
        for p in get_pendientes()
        if p["sugerencia"]
        and p["sugerencia"]["unica"]
        and all(d["moneda"] != "Dolares" for d in p["sugerencia"]["documentos"])
    ]
    uso: dict[int, int] = {}
    for p in candidatas:
        for i in p["sugerencia"]["idsCompra"]:
            uso[i] = uso.get(i, 0) + 1
    return [p for p in candidatas if all(uso[i] == 1 for i in p["sugerencia"]["idsCompra"])]


@atomic_reconciliation
def aceptar_exactas(ids_lineas: list[int]) -> dict:
    propuestas = {p["idLineaConsumo"]: p for p in get_exactas_propuestas()}
    aplicadas, omitidas = 0, []
    for id_linea in ids_lineas:
        p = propuestas.get(id_linea)
        if p is None:
            omitidas.append(id_linea)
            continue
        try:
            vincular_compras_lote(id_linea, p["sugerencia"]["idsCompra"])
            aplicadas += 1
        except ValueError:
            omitidas.append(id_linea)
    return {"aplicadas": aplicadas, "omitidas": omitidas}


def calcular_conciliacion(
    id_linea_consumo: int, ids_compra: list[int], ids_impuesto: list[int] | None = None
) -> dict:
    """Cómo se repartiría lo que resta de la línea (importe menos lo ya
    vinculado — ver `_asegurar_pendiente`) entre los documentos elegidos
    (ver `conciliacion_documentos`), de Compras y/o Impuestos (025-
    conciliacion-tarjetas-impuestos). `ValueError` si algo no existe, se
    repite, o un pago de Impuestos ya no tiene saldo pendiente suficiente."""
    ids_impuesto = ids_impuesto or []
    if len(set(ids_compra)) != len(ids_compra) or len(set(ids_impuesto)) != len(ids_impuesto):
        raise ValueError(["Hay documentos repetidos en la selección."])
    linea = get_linea(id_linea_consumo)
    if linea is None:
        raise ValueError([f"La línea {id_linea_consumo} no existe."])
    restante = round(_f(linea["importe"]) - _total_imputado(id_linea_consumo), 2)
    docs_compra = get_documentos_por_ids(ids_compra)
    faltantes = set(ids_compra) - {d["idCompra"] for d in docs_compra}
    if faltantes:
        raise ValueError([f"No existen las compras: {sorted(faltantes)}."])
    docs_impuesto = get_documentos_impuestos_por_ids(ids_impuesto)
    faltantes_impuesto = set(ids_impuesto) - {d["idImpuesto"] for d in docs_impuesto}
    if faltantes_impuesto:
        raise ValueError(
            [f"No existen (o no tienen organismo asignado) los pagos de Impuestos: {sorted(faltantes_impuesto)}."]
        )
    docs = docs_compra + docs_impuesto
    refs = [dict(d, idOrigen=d.get('idCompra') if d['origen']=='Compras' else d['idImpuesto']) for d in docs]
    if any(abs(d['saldoPendiente']) < .005 for d in refs):
        raise ValueError(['Un documento ya no tiene saldo documental compartido disponible.'])
    calculo = documentos_adapter.calcular(restante, refs)
    calculo['imputados'] = [dict(idCompra=i['idOrigen'] if i['origen']=='Compras' else None,
                                idImpuesto=i['idOrigen'] if i['origen']=='Impuestos' else None,
                                importeImputado=i['importeImputado']) for i in calculo['imputados']]
    # FR-005/FR-009: cada pago de Impuestos solo puede imputarse hasta su
    # saldo pendiente real, recalculado ahora mismo (no el que el cliente
    # vio al abrir la pantalla) — concurrencia entre dos sesiones.
    for imputado in calculo["imputados"]:
        doc = next((d for d in docs_impuesto if d["idImpuesto"] == imputado.get("idImpuesto")), None)
        if doc is not None and imputado["importeImputado"] > doc["saldoPendiente"] + tolerancia([doc]):
            raise ValueError(
                [
                    f"El pago de Impuestos {doc['idImpuesto']} solo tiene "
                    f"{formatear_moneda(doc['saldoPendiente'])} de saldo pendiente."
                ]
            )
    return {"documentos": docs, **calculo}


@atomic_reconciliation
def vincular_compras_lote(
    id_linea_consumo: int,
    ids_compra: list[int],
    aceptar_diferencia: dict | None = None,
    ids_impuesto: list[int] | None = None,
) -> list[dict]:
    """Vincula varios documentos (Compras y/o, desde 025-conciliacion-
    tarjetas-impuestos, pagos de Impuestos) al saldo restante de una línea
    (importe menos lo ya vinculado) en una sola transacción (todo o nada).
    Si lo elegido no cierra y vale MENOS que el restante (`permiteParcial`
    — línea "agrupada", varios proveedores/organismos en un mismo
    resumen), se guarda igual sin pedir motivo: la línea queda con saldo
    pendiente para seguir agregando documentos después. Si lo elegido vale
    MÁS que el restante (o no es el caso "cuota"), hace falta
    `aceptar_diferencia` (`motivo`, `detalle`), que además queda
    registrada como estado de la línea."""
    ids_impuesto = ids_impuesto or []
    if not ids_compra and not ids_impuesto:
        raise ValueError(["Elegí al menos un documento."])
    _asegurar_pendiente(id_linea_consumo)
    calculo = calcular_conciliacion(id_linea_consumo, ids_compra, ids_impuesto)
    statements: list = [
        (
            "INSERT INTO dbo.Tarjetas_Resumenes_Lineas_Compras (IdLineaConsumo, IdCompra, IdImpuesto, ImporteImputado) VALUES (?, ?, ?, ?)",
            (id_linea_consumo, i["idCompra"], i["idImpuesto"], i["importeImputado"]),
        )
        for i in calculo["imputados"]
    ]
    if calculo["estado"] == "parcial" and not calculo["pagoParcial"] and not calculo["permiteParcial"]:
        if not aceptar_diferencia:
            raise ValueError(
                [f"La suma de los documentos no cierra con la línea (diferencia {formatear_moneda(calculo['diferencia'])}). "
                 "Aceptá la diferencia con un motivo o cambiá la selección."]
            )
        _validar_motivo("DiferenciaAceptada", aceptar_diferencia.get("motivo"), aceptar_diferencia.get("detalle"))
        statements.append(
            _stmt_estado(id_linea_consumo, "DiferenciaAceptada", aceptar_diferencia["motivo"], aceptar_diferencia.get("detalle"), calculo["diferencia"])
        )
    statements.extend(_stmts_relaciones(calculo["documentos"]))
    execute_write_transaction(statements)
    return get_compras_vinculadas(id_linea_consumo)


@atomic_reconciliation
def marcar_sin_documento(id_linea_consumo: int, motivo: str, detalle: str | None) -> None:
    _validar_motivo("SinDocumento", motivo, detalle)
    _asegurar_pendiente(id_linea_consumo)
    execute_write_transaction([_stmt_estado(id_linea_consumo, "SinDocumento", motivo, detalle, None)])


@atomic_reconciliation
def quitar_estado(id_linea_consumo: int) -> None:
    execute_write("DELETE FROM dbo.Tarjetas_Resumenes_Lineas_Estado WHERE IdLineaConsumo = ?", (id_linea_consumo,))


def proponer_reparto(ids_lineas: list[int], ids_compra: list[int]) -> dict:
    """Propuesta de reparto de varias líneas entre varios documentos (editable
    por el usuario antes de guardar)."""
    if len(set(ids_lineas)) != len(ids_lineas) or len(set(ids_compra)) != len(ids_compra):
        raise ValueError(["Hay líneas o documentos repetidos en la selección."])
    lineas = []
    for i in ids_lineas:
        l = _asegurar_pendiente(i)
        lineas.append({"idLinea": i, "importe": _f(l["importe"]), "fechaCompra": l["fechaCompra"]})
    docs = get_documentos_por_ids(ids_compra)
    faltantes = set(ids_compra) - {d["idCompra"] for d in docs}
    if faltantes:
        raise ValueError([f"No existen las compras: {sorted(faltantes)}."])
    lineas.sort(key=lambda l: (l["fechaCompra"], l["idLinea"]))
    propuesta = repartir(lineas, [dict(d, importeOriginal=d["saldoPendiente"], tipoDeCambio=1) for d in docs])
    return {"lineas": lineas, "documentos": docs, **propuesta}


@atomic_reconciliation
def conciliar_reparto(reparto: list[dict], aceptar_diferencia: dict | None = None) -> dict:
    """Guarda, en una transacción, el reparto de varias líneas entre varios
    documentos. Cada línea debe cerrar con lo asignado (±tolerancia); las que no,
    requieren `aceptar_diferencia` (mismo motivo para todas)."""
    por_linea: dict[int, list[dict]] = {}
    for r in reparto:
        por_linea.setdefault(r["idLinea"], []).append(r)
    docs = {d["idCompra"]: d for d in get_documentos_por_ids(sorted({r["idCompra"] for r in reparto}))}
    faltantes = {r["idCompra"] for r in reparto} - set(docs)
    if faltantes:
        raise ValueError([f"No existen las compras: {sorted(faltantes)}."])

    for id_compra, doc in docs.items():
        items_doc = [r['importe'] for r in reparto if r['idCompra']==id_compra]
        for importe_item in items_doc:
            documentos_compartidos.validar_imputacion(doc['saldoPendiente'], importe_item)
        documentos_compartidos.validar_imputacion(doc['saldoPendiente'], round(sum(items_doc),2))
    statements: list = []
    no_cierran: list[tuple[int, float]] = []
    for id_linea, items in por_linea.items():
        linea = _asegurar_pendiente(id_linea)
        docs_linea = [docs[i["idCompra"]] for i in items]
        asignado = round(sum(i["importe"] for i in items), 2)
        diferencia = round(_f(linea["importe"]) - asignado, 2)
        for i in items:
            statements.append(
                (
                    "INSERT INTO dbo.Tarjetas_Resumenes_Lineas_Compras (IdLineaConsumo, IdCompra, ImporteImputado) VALUES (?, ?, ?)",
                    (id_linea, i["idCompra"], i["importe"]),
                )
            )
        statements.extend(_stmts_relaciones(docs_linea))
        if abs(diferencia) > tolerancia(docs_linea):
            no_cierran.append((id_linea, diferencia))

    if no_cierran:
        if not aceptar_diferencia:
            detalle = "; ".join(f"línea {i}: {formatear_moneda(d)}" for i, d in no_cierran)
            raise ValueError([f"Hay líneas que no cierran ({detalle}). Aceptá la diferencia con un motivo o ajustá el reparto."])
        _validar_motivo("DiferenciaAceptada", aceptar_diferencia.get("motivo"), aceptar_diferencia.get("detalle"))
        for id_linea, diferencia in no_cierran:
            statements.append(
                _stmt_estado(id_linea, "DiferenciaAceptada", aceptar_diferencia["motivo"], aceptar_diferencia.get("detalle"), diferencia)
            )
    execute_write_transaction(statements)
    return {"lineas": len(por_linea), "vinculos": len(reparto)}


@atomic_reconciliation
def vincular_compra(
    id_linea_consumo: int,
    id_compra: int | None,
    importe_imputado: float,
    id_impuesto: int | None = None,
) -> int:
    """Vincula un único documento — de Compras (`id_compra`) o, desde
    025-conciliacion-tarjetas-impuestos, de Impuestos (`id_impuesto`).
    Exactamente uno de los dos debe venir cargado."""
    if (id_compra is None) == (id_impuesto is None):
        raise ValueError(["Hay que indicar una compra o un pago de Impuestos, no los dos ni ninguno."])
    if id_compra is not None:
        if not existe_compra(id_compra):
            raise ValueError([f"La compra {id_compra} no existe."])
    else:
        saldo = saldo_pendiente_impuesto(id_impuesto)
        if importe_imputado > saldo + TOLERANCIA_PESOS_USD:
            raise ValueError(
                [f"El pago de Impuestos {id_impuesto} solo tiene {formatear_moneda(saldo)} de saldo pendiente."]
            )
    saldo_global = documentos_compartidos.saldo_documento(
        'Compras' if id_compra is not None else 'Impuestos',
        id_compra if id_compra is not None else id_impuesto)
    documentos_compartidos.validar_imputacion(saldo_global, importe_imputado)
    return execute_insert_returning_id(
        "INSERT INTO dbo.Tarjetas_Resumenes_Lineas_Compras (IdLineaConsumo, IdCompra, IdImpuesto, ImporteImputado) "
        "OUTPUT INSERTED.IdVinculo VALUES (?, ?, ?, ?)",
        (id_linea_consumo, id_compra, id_impuesto, importe_imputado),
    )


@atomic_reconciliation
def quitar_vinculo_compra(id_vinculo: int) -> None:
    execute_write("DELETE FROM dbo.Tarjetas_Resumenes_Lineas_Compras WHERE IdVinculo = ?", (id_vinculo,))


def get_pagos(id_resumen: int) -> list[dict]:
    sql = """
        SELECT IdPago AS idPago, Fecha AS fecha, Importe AS importe, Origen AS origen,
               IdMovimientoOrigen AS idMovimientoOrigen
        FROM dbo.Tarjetas_Resumenes_Pagos
        WHERE IdResumen = ?
        ORDER BY Fecha ASC, IdPago ASC
    """
    return fetch_all(sql, (id_resumen,))


_TABLA_BANCO = {"BNA": ("dbo.[Movimientos BNA]", "IdMovimientoBNA"), "Galicia": ("dbo.[Movimientos Galicia]", "IdMovimiento")}


def registrar_pago(id_resumen: int, fecha, importe: float, origen: str | None, id_movimiento_origen: int | None) -> int:
    # 19/11/2026 (Sergio): vinculado desde el resumen, el movimiento del banco queda resuelto con el contacto de la tarjeta
    # (sin tener que conciliarlo otra vez desde Tesorería).
    tabla = {"BNA": ("dbo.[Movimientos BNA]", "IdMovimientoBNA"), "Galicia": ("dbo.[Movimientos Galicia]", "IdMovimiento")}.get(origen or "")
    if tabla and id_movimiento_origen:
        execute_write(f"UPDATE {tabla[0]} SET IdContacto = (SELECT tc.IdContacto FROM dbo.Tarjetas_Resumenes r "
                      f"JOIN dbo.TarjetasContacto tc ON tc.IdTarjeta = r.IdTarjeta WHERE r.IdResumen = ?) "
                      f"WHERE {tabla[1]} = ? AND ISNULL(IdContacto, 0) = 0", (id_resumen, id_movimiento_origen))
    return execute_insert_returning_id(
        "INSERT INTO dbo.Tarjetas_Resumenes_Pagos (IdResumen, Fecha, Importe, Origen, IdMovimientoOrigen) "
        "OUTPUT INSERTED.IdPago VALUES (?, ?, ?, ?, ?)",
        (id_resumen, as_sql_datetime(fecha), importe, origen, id_movimiento_origen),
    )


def eliminar_pago(id_pago: int) -> None:
    """056 US2: deshacer el pago del resumen deshace también su lado del banco. Si el movimiento quedó con el contacto
    de la tarjeta solo por este pago (sin conciliaciones propias ni otro pago), vuelve a quedar sin contacto; si no, la
    cuenta de la tarjeta seguiría contando el pago mientras el resumen figura impago."""
    pago = fetch_one("SELECT p.Origen AS origen, p.IdMovimientoOrigen AS mov, tc.IdContacto AS contacto "
                     "FROM dbo.Tarjetas_Resumenes_Pagos p JOIN dbo.Tarjetas_Resumenes r ON r.IdResumen = p.IdResumen "
                     "LEFT JOIN dbo.TarjetasContacto tc ON tc.IdTarjeta = r.IdTarjeta WHERE p.IdPago = ?", (id_pago,))
    statements = [("DELETE FROM dbo.Tarjetas_Resumenes_Pagos WHERE IdPago = ?", (id_pago,))]
    tabla = _TABLA_BANCO.get((pago or {}).get("origen") or "")
    if tabla and pago["mov"] and pago["contacto"]:
        medio = "bna" if pago["origen"] == "BNA" else "galicia"
        statements.append((
            f"UPDATE {tabla[0]} SET IdContacto = NULL WHERE {tabla[1]} = ? AND IdContacto = ? "
            "AND NOT EXISTS (SELECT 1 FROM dbo.Tarjetas_Resumenes_Pagos WHERE Origen = ? AND IdMovimientoOrigen = ?) "
            "AND NOT EXISTS (SELECT 1 FROM dbo.ConciliacionesTesoreria WHERE Medio = ? AND IdMovimiento = ?)",
            (pago["mov"], pago["contacto"], pago["origen"], pago["mov"], medio, pago["mov"])))
    execute_write_transaction(statements)


def hay_resumen_duplicado(id_tarjeta: int, codigo: str, excluir_id_resumen: int | None = None) -> bool:
    """FR-012: advertencia no bloqueante — nunca bloquea el guardado."""
    sql = "SELECT 1 FROM dbo.Tarjetas_Resumenes WHERE IdTarjeta = ? AND ResumenCodigo = ?"
    params: list = [id_tarjeta, codigo]
    if excluir_id_resumen is not None:
        sql += " AND IdResumen <> ?"
        params.append(excluir_id_resumen)
    return fetch_one(sql, tuple(params)) is not None


def _cabecera_params(cabecera: dict) -> tuple:
    return (
        cabecera["idTarjeta"],
        cabecera["codigo"],
        as_sql_datetime(cabecera["fechaCierre"]),
        as_sql_datetime(cabecera["fechaVencimiento"]),
        cabecera.get("urlResumenOriginal"),
        *[cabecera.get(campo) or 0 for campo in _CARGOS],
    )


def _cabecera_insert_statement(cabecera: dict):
    def build(_results: list) -> tuple[str, tuple]:
        columnas_sql = ", ".join(_CABECERA_COLUMNAS)
        placeholders = ", ".join("?" for _ in _CABECERA_COLUMNAS)
        sql = (
            f"INSERT INTO dbo.Tarjetas_Resumenes ({columnas_sql}) "
            f"OUTPUT INSERTED.IdResumen VALUES ({placeholders})"
        )
        return sql, _cabecera_params(cabecera)

    return build


def _cabecera_update_statement(id_resumen: int, cabecera: dict) -> tuple[str, tuple]:
    set_clause = ", ".join(f"{c} = ?" for c in _CABECERA_COLUMNAS)
    sql = f"UPDATE dbo.Tarjetas_Resumenes SET {set_clause} WHERE IdResumen = ?"
    return sql, _cabecera_params(cabecera) + (id_resumen,)


def _linea_insert_statement(linea: dict):
    def build(results: list) -> tuple[str, tuple]:
        id_resumen = results[0]
        sql = (
            "INSERT INTO dbo.Tarjetas_Resumenes_Lineas "
            "(IdResumen, FechaCompra, Detalle, Importe, FechaVencimientoCompra, IdContacto, NroDocumento) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)"
        )
        return sql, (
            id_resumen,
            as_sql_datetime(linea["fechaCompra"]),
            linea["detalle"],
            linea["importe"],
            as_sql_datetime(linea["fechaVencimientoCompra"]) if linea.get("fechaVencimientoCompra") else None,
            linea.get("idContacto"),
            linea.get("nroDocumento"),
        )

    return build


def create_resumen(cabecera: dict, lineas: list[dict]) -> int:
    errores = validar_resumen(cabecera["idTarjeta"], cabecera, lineas)
    if errores:
        raise ValueError(errores)

    statements = [_cabecera_insert_statement(cabecera)]
    for linea in lineas:
        statements.append(_linea_insert_statement(linea))

    results = execute_write_transaction(statements)
    return results[0]


@atomic_reconciliation
def update_resumen(id_resumen: int, cabecera: dict, lineas: list[dict]) -> None:
    """Conserva identificadores, campos bancarios y conciliaciones existentes."""
    errores = validar_resumen(cabecera["idTarjeta"], cabecera, lineas)
    if errores:
        raise ValueError(errores)
    actuales = {l["idLineaConsumo"]: l for l in get_lineas(id_resumen)}
    ids = [l["idLineaConsumo"] for l in lineas if l.get("idLineaConsumo") is not None]
    if len(ids) != len(set(ids)) or any(i not in actuales for i in ids):
        raise ValueError(["Las líneas no pertenecen al resumen o están repetidas."])
    anterior = get_resumen_detalle(id_resumen)
    if anterior["idTarjeta"] != cabecera["idTarjeta"] and (
        get_pagos(id_resumen) or any(l.get("comprasVinculadas") or l.get("estadoLinea") for l in actuales.values())
    ):
        raise ValueError(["Quitá las conciliaciones y pagos antes de cambiar la tarjeta."])
    for ident, actual in actuales.items():
        nueva = next((l for l in lineas if l.get("idLineaConsumo") == ident), None)
        if actual.get("comprasVinculadas") or actual.get("estadoLinea"):
            if nueva is None or nueva["importe"] != actual["importe"]:
                raise ValueError(["Quitá la conciliación de la línea antes de eliminarla o cambiar su importe."])
    statements: list = [_cabecera_update_statement(id_resumen, cabecera)]
    for ident in actuales.keys() - set(ids):
        statements.append(("DELETE FROM dbo.Tarjetas_Resumenes_Lineas WHERE IdResumen=? AND IdLineaConsumo=?",
                           (id_resumen, ident)))
    for linea in lineas:
        params = (as_sql_datetime(linea["fechaCompra"]), linea["detalle"], linea["importe"],
                  as_sql_datetime(linea["fechaVencimientoCompra"]) if linea.get("fechaVencimientoCompra") else None,
                  linea.get("idContacto"), linea.get("nroDocumento"))
        if linea.get("idLineaConsumo") is not None:
            statements.append((
                "UPDATE dbo.Tarjetas_Resumenes_Lineas SET FechaCompra=?, Detalle=?, Importe=?, "
                "FechaVencimientoCompra=?, IdContacto=?, NroDocumento=? WHERE IdResumen=? AND IdLineaConsumo=?",
                params + (id_resumen, linea["idLineaConsumo"])))
        else:
            statements.append((
                "INSERT INTO dbo.Tarjetas_Resumenes_Lineas "
                "(FechaCompra, Detalle, Importe, FechaVencimientoCompra, IdContacto, NroDocumento, IdResumen) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)", params + (id_resumen,)))
    execute_write_transaction(statements)


@atomic_reconciliation
def delete_resumen(id_resumen: int) -> None:
    statements = [
        (
            "DELETE FROM dbo.Tarjetas_Resumenes_Lineas_Compras WHERE IdLineaConsumo IN "
            "(SELECT IdLineaConsumo FROM dbo.Tarjetas_Resumenes_Lineas WHERE IdResumen = ?)",
            (id_resumen,),
        ),
        (
            "DELETE FROM dbo.Tarjetas_Resumenes_Lineas_Estado WHERE IdLineaConsumo IN "
            "(SELECT IdLineaConsumo FROM dbo.Tarjetas_Resumenes_Lineas WHERE IdResumen = ?)",
            (id_resumen,),
        ),
        ("DELETE FROM dbo.Tarjetas_Resumenes_Lineas WHERE IdResumen = ?", (id_resumen,)),
        ("DELETE FROM dbo.Tarjetas_Resumenes_Pagos WHERE IdResumen = ?", (id_resumen,)),
        ("DELETE FROM dbo.TarjetaResumenEditLocks WHERE IdResumen = ?", (id_resumen,)),
        ("DELETE FROM dbo.Tarjetas_Resumenes WHERE IdResumen = ?", (id_resumen,)),
    ]
    execute_write_transaction(statements)
