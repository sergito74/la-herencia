"""Motor de auto-clasificación de Rubro/Centro de Costos/Cultivo/Campaña
(017-imputacion-automatica-costos).

Sigue la cadena real factura→remito→consumo FIFO→orden→distribución
reutilizando `remitos.stock_datos.calcular_stock()` (FIFO ya implementado en
010, no se reimplementa — research.md) en vez de recalcularlo. No escribe
nada por sí solo: `repository.guardar_corrida()` persiste el resultado.
"""

from __future__ import annotations
from collections import defaultdict

from src.features.compras.repository import get_id_centro_costo_por_nombre
from src.features.imputacion import calendario_agricola, repository
from src.features.remitos.stock_datos import _familia_unidad, calcular_stock
from src.features.remitos.stock_datos import fecha as _normalizar_fecha

EPS = 1e-6

# Umbrales de inconsistencia (US3, research.md): sin dato real para calibrar,
# se documentan como constantes ajustables en vez de quedar hardcodeadas sin nombre.
UMBRAL_INCONSISTENCIA_PORCENTAJE = 0.05
UMBRAL_INCONSISTENCIA_MONTO_MINIMO = 10_000


def _id_centro_ganaderia() -> int | None:
    return get_id_centro_costo_por_nombre("Ganaderia")


def _id_centro_adm_general() -> int | None:
    return get_id_centro_costo_por_nombre("Adm. General")


def evaluar_inconsistencia(total_factura: float, total_repartido: float) -> bool:
    """`True` si la diferencia entre lo repartido y el total de la factura es
    demasiado grande para tolerarla como redondeo (FR-010)."""
    diferencia = abs(total_factura - total_repartido)
    if diferencia <= UMBRAL_INCONSISTENCIA_MONTO_MINIMO:
        return False
    if total_factura <= EPS:
        return diferencia > UMBRAL_INCONSISTENCIA_MONTO_MINIMO
    return (diferencia / total_factura) > UMBRAL_INCONSISTENCIA_PORCENTAJE


def _destino_de_orden_insumo(id_orden_insumo: int, id_orden_trabajo: int, cantidad: float) -> list[dict]:
    """Reparte `cantidad` entre Lote/Cultivo/Campaña de esa Orden, o la manda
    a Centro de Costos "Adm. General" si la Orden no tiene cultivo (FR-005)."""
    orden = repository.orden_trabajo_info(id_orden_trabajo)
    if orden is None:
        return []

    if orden["idRubro"] is not None:
        # Orden de mantenimiento/infraestructura, sin cultivo (spec 011).
        return [
            {
                "idOrdenTrabajo": id_orden_trabajo,
                "idCentroCosto": _id_centro_adm_general(),
                "cantidad": cantidad,
            }
        ]

    distribuciones = repository.distribucion_de_orden_insumo(id_orden_insumo)
    total_asignado = sum(float(d["cantidadAsignada"] or 0) for d in distribuciones) or 1.0
    return [
        {
            "idOrdenTrabajo": id_orden_trabajo,
            "idLote": d["idLote"],
            "idCultivo": d["idCultivo"],
            "idCampania": d["idCampania"],
            "cantidad": cantidad * (float(d["cantidadAsignada"] or 0) / total_asignado),
        }
        for d in distribuciones
    ]


def _destino_de_baja(salida_meta: dict, cantidad: float, id_producto: int) -> list[dict]:
    id_centro_ganaderia = _id_centro_ganaderia()
    id_centro = salida_meta.get("idCentro")
    es_ganaderia = id_centro is not None and id_centro == id_centro_ganaderia
    if id_centro is None:
        # Baja sin Centro de Costos cargado: prioriza la última clasificación
        # aprobada por el usuario para este producto (aprendizaje simple, FR-008)
        # en vez de dejarlo sin destino.
        referencia = repository.obtener_referencia(id_producto, es_ganaderia=True)
        if referencia is not None:
            es_ganaderia = True
    return [
        {
            "idCentroCosto": id_centro,
            "esGanaderia": es_ganaderia,
            "cantidad": cantidad,
        }
    ]


def evaluar_insumo(id_detalle_compra: int) -> tuple[list[dict], str | None]:
    """`calcular_propuesta_insumo` + validación contra el calendario agrícola
    real (`calendario_agricola.py`, pedido del usuario 2026-09-24): si alguna
    fracción imputa a un Cultivo/Campaña cuya fecha real de la Orden cae
    claramente fuera de la ventana plausible de siembra/cosecha (ni siquiera
    con el margen de labores previas), la corrida entera queda
    `RequiereIntervencion` con motivo `'fueraDeCalendarioAgricola'` en vez de
    aprobarse con un dato agronómicamente inconsistente."""
    fracciones = calcular_propuesta_insumo(id_detalle_compra)
    if not fracciones:
        return fracciones, None

    cultivos = repository.nombres_cultivos()
    campanias = repository.nombres_campanias()
    ordenes_cache: dict[int, dict | None] = {}

    for f in fracciones:
        id_orden = f.get("idOrdenTrabajo")
        id_cultivo = f.get("idCultivo")
        id_campania = f.get("idCampania")
        if id_orden is None or id_cultivo is None or id_campania is None:
            continue
        if id_orden not in ordenes_cache:
            ordenes_cache[id_orden] = repository.orden_trabajo_info(id_orden)
        orden = ordenes_cache[id_orden]
        fecha = _normalizar_fecha(orden.get("fecha")) if orden else None
        plausible = calendario_agricola.es_fecha_plausible(cultivos.get(id_cultivo), campanias.get(id_campania), fecha)
        if plausible is False:
            return [], "fueraDeCalendarioAgricola"

    return fracciones, None


def calcular_propuesta_insumo(id_detalle_compra: int) -> list[dict]:
    """Reparto propuesto para un renglón de factura de insumo, siguiendo la
    cadena capa FIFO → Orden/baja → Lote/Cultivo/Campaña (FR-001/FR-002/FR-005).

    Devuelve `[]` si el renglón está fuera de alcance (sin producto, o sin
    ningún remito vinculado todavía — FR-014).
    """
    id_producto = repository.det_compra_producto(id_detalle_compra)
    if id_producto is None:
        return []

    vinculos = repository.vinculos_remito_para_compra(id_detalle_compra)
    stock = calcular_stock(id_producto).get(id_producto, {})
    capas = {c["id"]: c for c in stock.get("capas", [])}
    consumos = stock.get("consumos", {})
    salida_meta = stock.get("salidaMeta", {})

    # (capa, peso de la factura en la capa, unidad). 050 R-03: sin remito, la capa virtual de la propia
    # factura (`FC{id}`, solo renglones en alcance) es entera de este renglón.
    vinc_por_capa = {f"R{v['idDetalleRemito']}": v for v in vinculos}
    entradas: list[tuple[str, float | None, str | None]] = [
        (f"R{v['idDetalleRemito']}", float(v["cantidadRemitida"] or 0), v.get("unidad")) for v in vinculos
    ]
    if not entradas and f"FC{id_detalle_compra}" in capas:
        entradas = [(f"FC{id_detalle_compra}", None, capas[f"FC{id_detalle_compra}"].get("unidadBase") or stock.get("unidadBase"))]
    if not entradas:
        return []

    fracciones: list[dict] = []

    for capa_key, cantidad_remitida, unidad in entradas:
        capa = capas.get(capa_key)
        if capa is None or capa["cantidad"] <= EPS:
            continue
        # consumo_base / entrada_base es una proporción; al multiplicarla
        # por CantidadRemitida, la cantidad resultante queda en la unidad
        # original del remito, que puede diferir de la base FIFO y la factura.
        peso_factura_en_capa = 1.0 if cantidad_remitida is None else cantidad_remitida / float(capa["cantidad"])
        v = vinc_por_capa.get(capa_key)
        if v and _familia_unidad(v.get("unidadCompra")) != _familia_unidad(v.get("unidad")) and float(v.get("sumaVinculadaRemito") or 0) > EPS:
            # 050: factura en otra unidad que el remito (t contra kg, bolsas contra kg): su parte es la proporción de
            # lo vinculado, no cantidad de factura / cantidad del remito.
            peso_factura_en_capa = cantidad_remitida / float(v["sumaVinculadaRemito"])
        costo_unitario = capa.get("costoUnitario") or 0.0

        # Fracción todavía en stock (no consumida) atribuible a esta factura.
        cantidad_stock = float(capa.get("restante", 0)) * peso_factura_en_capa
        if cantidad_stock > EPS:
            fracciones.append({"importe": cantidad_stock * costo_unitario, "esStock": True,
                               "cantidad": cantidad_stock, "unidad": unidad})

        for sid, consumo in consumos.items():
            tomado_de_esta_capa = sum(
                float(item["cantidad"]) for item in consumo["items"] if item["capa"] == capa_key
            )
            if tomado_de_esta_capa <= EPS:
                continue
            cantidad_atribuida = tomado_de_esta_capa * peso_factura_en_capa
            importe = cantidad_atribuida * costo_unitario
            meta = salida_meta.get(sid, {})

            if meta.get("tipo") == "ordenTrabajo":
                for destino in _destino_de_orden_insumo(int(sid[2:]), meta["idOrdenTrabajo"], cantidad_atribuida):
                    proporcion = destino["cantidad"] / cantidad_atribuida if cantidad_atribuida > EPS else 0
                    fracciones.append({**destino, "importe": importe * proporcion, "unidad": unidad})
            elif meta.get("tipo") == "baja":
                for destino in _destino_de_baja(meta, cantidad_atribuida, id_producto):
                    fracciones.append({**destino, "importe": importe, "unidad": unidad})
            # Otros tipos de salida (ajuste faltante, orden heredada) quedan
            # fuera de alcance de este motor (FR-014): no se les propone reparto.

    return _redondear(fracciones)


def _redondear(fracciones: list[dict]) -> list[dict]:
    """Redondea a centavos una sola vez (16/11/2026: redondear por orden y otra vez por lote perdía 15-20 centavos
    por renglón y la corrida no cerraba al centavo). La diferencia de redondeo va a la fracción más grande."""
    utiles = [f for f in fracciones if abs(f["importe"]) > EPS or f.get("esStock")]
    if not utiles:
        return []
    objetivo = round(sum(f["importe"] for f in utiles), 2)
    for f in utiles:
        f["importe"] = round(f["importe"], 2)
    diferencia = round(objetivo - sum(f["importe"] for f in utiles), 2)
    if diferencia:
        mayor = max(utiles, key=lambda f: abs(f["importe"]))
        mayor["importe"] = round(mayor["importe"] + diferencia, 2)
    return utiles


def recalcular_si_corresponde(id_detalle_compra: int, origen: str = "Insumo") -> str | None:
    """Vuelve a calcular el reparto de un renglón y guarda una corrida nueva
    en `Estado='Pendiente'` — nunca pisa una corrida ya `Aprobada`, solo
    agrega una nueva por encima (FR-011/FR-012, Clarifications: reemplazo
    completo al aprobar, no incremental). Si el renglón todavía no tiene
    ninguna corrida, no hace nada (no hay nada que recalcular todavía)."""
    if repository.corrida_vigente(id_detalle_compra, origen if origen == "Contratista" else None) is None:
        return None

    if origen == "Contratista":
        fracciones, motivo = evaluar_contratista(id_detalle_compra)
    else:
        fracciones, motivo = evaluar_insumo(id_detalle_compra)
    if not fracciones:
        if motivo:
            return repository.guardar_requiere_intervencion(origen, id_detalle_compra, motivo)
        return None

    fracciones = repository.marcar_stock_sin_consumir_aprobada(fracciones)
    return repository.guardar_corrida(origen, id_detalle_compra, fracciones)


def calcular_propuesta_contratista(id_compra: int) -> list[dict]:
    """Reparto propuesto para una factura de contratista/maquinaria — ver
    `evaluar_contratista` si además se necesita el motivo cuando no hay
    propuesta (US3)."""
    fracciones, _motivo = evaluar_contratista(id_compra)
    return fracciones


# 18/11/2026 (Sergio: "es un error grave, no puede ocurrir"): un renglón de labor va SOLO a las órdenes de esa labor.
# Antes, la siembra y la fertilización del maíz de una misma factura se repartían entre la orden de siembra y la de
# fertilización por superficie (mitad y mitad), y el costo por concepto quedaba cruzado.
_LABOR_DE_RUBRO = {"siembra": ("siembra",), "fertilizacion": ("fertiliz",), "fumigacion": ("pulveriz", "fumig")}


def _norm(t: str | None) -> str:
    import unicodedata
    return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()


def misma_labor(rubro: str | None, labor: str | None) -> bool:
    claves = _LABOR_DE_RUBRO.get(_norm(rubro))
    return bool(claves) and any(k in _norm(labor) for k in claves)


def cultivos_nombrados(descripcion: str | None, con_cultivo: list[dict]) -> list[int]:
    """Índices de `con_cultivo` cuyo cultivo nombra el texto del renglón por su primera palabra ("Siembra Maiz" →
    Maiz y Maiz diferido; "Siembra soja" → Soja primera y segunda). Sin mención: []."""
    from src.db.connection import fetch_all

    palabras = set(_norm(descripcion).replace(".", " ").split())
    if not palabras:
        return []
    nombres = {f["IdCultivo"]: _norm(f["Cultivo"]).split()[0] for f in fetch_all("SELECT IdCultivo, Cultivo FROM dbo.Cultivos WHERE Cultivo <> 'Sin Cultivo'")
               if f["Cultivo"]}
    return [i for i, f in enumerate(con_cultivo) if nombres.get(f["idCultivo"]) in palabras]


def evaluar_contratista(id_compra: int) -> tuple[list[dict], str | None]:
    """Reparto propuesto para una factura de contratista/maquinaria, según las
    Órdenes de Trabajo vinculadas en `OrdenesContratistaFacturas` (N a N,
    FR-003/FR-004). Devuelve `([], motivo)` si no se puede proponer un reparto
    confiable — `motivo` es `"sinOrdenVinculada"` o `"repartoNoCierra"` (US3,
    FR-009/FR-010)."""
    ordenes = repository.ordenes_vinculadas_a_compra(id_compra)
    if not ordenes:
        return [], "sinOrdenVinculada"

    compra = repository.total_neto_compra(id_compra)
    if compra is None:
        return [], "sinOrdenVinculada"
    neto = float(compra["neto"] or 0)
    tc = float(compra["tipoDeCambio"] or 0)
    monto_total = neto * tc if (compra["moneda"] or "Pesos") == "Dolares" and tc else neto

    con_cultivo: list[dict] = []
    sin_cultivo: list[dict] = []
    for id_orden in ordenes:
        orden = repository.orden_trabajo_info(id_orden)
        if orden is None:
            continue
        if orden["idRubro"] is not None:
            sin_cultivo.append({"idOrdenTrabajo": id_orden, "idCentroCosto": _id_centro_adm_general()})
        else:
            for fila in repository.distribucion_de_orden(id_orden):
                con_cultivo.append({"idOrdenTrabajo": id_orden, **fila, "superficie": float(fila["superficie"] or 0),
                                    "_labor": orden.get("labor")})

    superficie_total = sum(f["superficie"] for f in con_cultivo)
    peso_total = superficie_total + len(sin_cultivo)  # cada Orden sin cultivo pesa como 1 unidad
    if peso_total <= EPS:
        return [], "sinOrdenVinculada"

    # 13/11/2026 (Sergio): la imputación manual de cada renglón (cultivo/campaña) manda. El importe de cada
    # renglón va a los lotes de las órdenes con ese cultivo y campaña (o solo ese cultivo); lo que no encaja
    # se reparte por superficie entre todas las órdenes, como antes.
    importes: dict[int, float] = defaultdict(float)  # índice en con_cultivo -> importe
    importe_sin_cultivo = 0.0
    sin_lote: dict[tuple, float] = defaultdict(float)
    cambio_campania: dict[tuple, float] = defaultdict(float)
    renglones = repository.renglones_repartibles(id_compra)
    neto_renglones = sum(float(r["neto"] or 0) for r in renglones)
    resto = monto_total
    if abs(neto_renglones) > EPS:
        for r in renglones:
            monto = monto_total * float(r["neto"] or 0) / neto_renglones
            destino = [i for i, f in enumerate(con_cultivo)
                       if r["idCultivo"] and f["idCultivo"] == r["idCultivo"] and f["idCampania"] == r["idCampania"]]
            otra_campania = [i for i, f in enumerate(con_cultivo) if r["idCultivo"] and f["idCultivo"] == r["idCultivo"]]
            # Si alguna de esas órdenes es de la labor del renglón, van solo a esas.
            # Si el renglón es de una labor (siembra, fertilización, pulverización) y ninguna orden de ese cultivo es de esa
            # labor, NO se carga a la orden de otra labor: queda en su cultivo y campaña, sin lote.
            es_labor = _norm(r.get("rubro")) in _LABOR_DE_RUBRO
            destino = [i for i in destino if not es_labor or misma_labor(r.get("rubro"), con_cultivo[i]["_labor"])]
            otra_campania = [i for i in otra_campania if not es_labor or misma_labor(r.get("rubro"), con_cultivo[i]["_labor"])]
            if not r["idCultivo"] and es_labor:
                # 14/12/2026: renglón sin cultivo cuyo texto nombra uno ("Siembra Maiz"): solo a los cultivos de la
                # orden con ese nombre (Maiz y Maiz diferido), no a los demás (la soja tenía su propia factura).
                destino = [i for i in cultivos_nombrados(r.get("descripcion"), con_cultivo)
                           if misma_labor(r.get("rubro"), con_cultivo[i]["_labor"])]
            sup = sum(con_cultivo[i]["superficie"] for i in destino)
            sup_otra = sum(con_cultivo[i]["superficie"] for i in otra_campania)
            if destino and sup > EPS:
                for i in destino:
                    importes[i] += monto * con_cultivo[i]["superficie"] / sup
                resto -= monto
            elif otra_campania and sup_otra > EPS:
                # Mismo cultivo, otra campaña en la orden: lotes de la orden, campaña la imputada a mano.
                for i in otra_campania:
                    cambio_campania[(i, r["idCampania"])] += monto * con_cultivo[i]["superficie"] / sup_otra
                resto -= monto
            elif r["idCultivo"]:
                # Cultivo imputado a mano que ninguna orden tiene: queda en su cultivo/campaña, sin lote.
                sin_lote[(r["idCultivo"], r["idCampania"])] += monto
                resto -= monto
    for i, f in enumerate(con_cultivo):
        importes[i] += resto * f["superficie"] / peso_total
    importe_sin_cultivo = resto / peso_total

    fracciones: list[dict] = []
    total_repartido = 0.0
    for i, f in enumerate(con_cultivo):
        importe = round(importes[i], 2)
        total_repartido += importe
        fracciones.append({**{k: v for k, v in f.items() if k != "_labor"}, "importe": importe})
    for f in sin_cultivo:
        importe = round(importe_sin_cultivo, 2)
        total_repartido += importe
        fracciones.append({**f, "importe": importe})
    for (i, id_campania), monto in cambio_campania.items():
        fracciones.append({**{k: v for k, v in con_cultivo[i].items() if k != "_labor"}, "idCampania": id_campania, "importe": round(monto, 2)})
    for (id_cultivo, id_campania), monto in sin_lote.items():
        fracciones.append({"idOrdenTrabajo": ordenes[0], "idLote": None, "idCultivo": id_cultivo,
                           "idCampania": id_campania, "superficie": 0.0, "importe": round(monto, 2)})
    fracciones = [f for f in fracciones if abs(f["importe"]) > 0.004] or fracciones
    total_repartido = sum(f["importe"] for f in fracciones)

    # 048: la última fracción absorbe el redondeo para cerrar al centavo.
    if fracciones:
        fracciones[-1]["importe"] = round(fracciones[-1]["importe"] + round(monto_total, 2) - round(total_repartido, 2), 2)
        total_repartido = sum(f["importe"] for f in fracciones)
    if evaluar_inconsistencia(monto_total, total_repartido):
        return [], "repartoNoCierra"

    return fracciones, None


def evaluar_nota_relacionada(id_nc: int) -> list[dict]:
    """048: NC/ND de contratista — replica las proporciones del reparto vigente de su factura sobre su propio
    neto repartible, con signo negativo para la NC. Sin factura con reparto: []."""
    id_factura = repository.factura_de_nota(id_nc)
    id_corrida = repository.reparto_contratista_vigente(id_factura) if id_factura else None
    nota = repository.total_neto_compra(id_nc)
    if not id_corrida or not nota or not nota["neto"]:
        return []
    base = [f for f in repository.fracciones_de_corrida(id_corrida) if f["idOrdenTrabajo"] is not None]
    total_base = sum(float(f["importe"]) for f in base)
    if abs(total_base) <= EPS:
        return []
    neto = float(nota["neto"])
    tc = float(nota["tipoDeCambio"] or 0)
    monto = neto * tc if (nota["moneda"] or "Pesos") == "Dolares" and tc else neto
    if (nota["tipoDocumento"] or "").lower().replace("é", "e").startswith("nota de credito"):
        monto = -monto
    fracciones = [{**{k: f[k] for k in ("idOrdenTrabajo", "idLote", "idCultivo", "idCampania", "idCentroCosto")},
                   "importe": round(monto * float(f["importe"]) / total_base, 2)} for f in base]
    fracciones[-1]["importe"] = round(fracciones[-1]["importe"] + round(monto, 2) - sum(f["importe"] for f in fracciones), 2)
    return fracciones


def evaluar_nota_insumo(id_detalle_compra: int, total: float) -> tuple[list[dict], str | None]:
    """050 (16/11/2026): renglón de NC/ND de insumos (ajuste de precio o de tipo de cambio). No mueve stock: copia
    las proporciones del reparto vigente de su factura base (todos sus renglones de insumos, incluida la parte en
    stock) sobre su propio importe. Sin factura base o sin reparto: ([], motivo)."""
    from src.db.connection import fetch_one, fetch_all
    fila = fetch_one("SELECT IdCompra AS c FROM dbo.Det_Compras WHERE IdDetalleCompra = ?", (id_detalle_compra,))
    # 17/11/2026: una nota puede ajustar renglones de varias facturas (ej. ND de diferencia de cambio de Bayá Casal con
    # 63 renglones de 7 facturas). Cada renglón sigue a los renglones del mismo producto en sus facturas (de la misma
    # campaña si los hay); solo si el producto no aparece, sigue el reparto de la factura relacionada.
    ids_base = repository.renglones_base_de_nota(id_detalle_compra)
    id_factura = repository.factura_de_nota(fila["c"]) if fila else None
    if not id_factura and not ids_base:
        return [], "Nota sin factura base en documentos relacionados"
    if ids_base:
        donde, clave = f"d.IdDetalleCompra IN ({','.join('?' * len(ids_base))})", tuple(ids_base)
    else:
        donde, clave = "d.IdCompra = ?", (id_factura,)
    base = fetch_all(
        """
        SELECT p.IdOrdenTrabajo AS idOrdenTrabajo, p.IdLote AS idLote, p.IdCultivo AS idCultivo, p.IdCampania AS idCampania,
               p.IdCentroCosto AS idCentroCosto, p.EsGanaderia AS esGanaderia, p.IdParte AS idParte, SUM(p.Importe) AS importe
        FROM dbo.ImputacionPropuestas p
        JOIN dbo.Det_Compras d ON d.IdDetalleCompra = p.IdDetalleCompra
        WHERE {donde} AND p.Origen = 'Insumo' AND p.Estado = 'Aprobada'  -- 17/11/2026: solo un reparto aprobado
          AND p.IdCorrida = (SELECT TOP 1 q.IdCorrida FROM dbo.ImputacionPropuestas q
                             WHERE q.IdDetalleCompra = p.IdDetalleCompra AND q.Origen = 'Insumo' AND q.Estado <> 'Reemplazada'
                             ORDER BY q.FechaCalculo DESC, q.IdPropuesta DESC)
        GROUP BY p.IdOrdenTrabajo, p.IdLote, p.IdCultivo, p.IdCampania, p.IdCentroCosto, p.EsGanaderia, p.IdParte
        """.format(donde=donde),
        clave,
    )
    total_base = sum(float(f["importe"] or 0) for f in base)
    if abs(total_base) <= EPS:
        # Factura base anterior a la activación (sin corrida del motor): sigue su imputación manual por renglón;
        # lo que no tiene cultivo y campaña queda como stock.
        base = fetch_all(
            """
            SELECT de.IdCultivo AS idCultivo, CASE WHEN de.IdCultivo IS NULL OR d.[IdCampaña] = 20 THEN NULL ELSE d.[IdCampaña] END AS idCampania,
                   SUM(ABS(ISNULL(d.Cantidad, 0) * ISNULL(d.[Precio Unitario], 0))) AS importe
            FROM dbo.Det_Compras d LEFT JOIN dbo.DestinoCompras de ON de.IdDestino = d.IdDestino
            WHERE {donde} AND ISNULL(d.Unidad, '') NOT IN ('ARS', 'USD')
            GROUP BY de.IdCultivo, CASE WHEN de.IdCultivo IS NULL OR d.[IdCampaña] = 20 THEN NULL ELSE d.[IdCampaña] END
            """.format(donde=donde),
            clave,
        )
        for f in base:
            if f["idCampania"] is None:
                f["idCultivo"] = None
            f.update({"idOrdenTrabajo": None, "idLote": None, "idCentroCosto": None, "esGanaderia": None, "idParte": None})
        total_base = sum(float(f["importe"] or 0) for f in base)
    if abs(total_base) <= EPS:
        return [], "La factura base no tiene reparto ni imputación manual"
    fracciones = []
    for f in base:
        fr = {k: f[k] for k in ("idOrdenTrabajo", "idLote", "idCultivo", "idCampania", "idCentroCosto", "esGanaderia", "idParte")}
        fr["importe"] = total * float(f["importe"]) / total_base
        if all(fr[k] is None for k in ("idOrdenTrabajo", "idLote", "idCultivo", "idCampania", "idCentroCosto")) and not fr["esGanaderia"]:
            fr["esStock"] = True
        fracciones.append(fr)
    return _redondear(fracciones), None


def trazabilidad_insumo(id_detalle_compra: int) -> list[dict]:
    """Remonta, on-demand (sin persistir), qué remito/capa/Orden/renglón de
    distribución originó cada fracción de la propuesta vigente de un renglón
    de insumo (FR-013)."""
    id_producto = repository.det_compra_producto(id_detalle_compra)
    if id_producto is None:
        return []

    vinculos = repository.vinculos_remito_para_compra(id_detalle_compra)
    stock = calcular_stock(id_producto).get(id_producto, {})
    capas = {c["id"]: c for c in stock.get("capas", [])}
    consumos = stock.get("consumos", {})
    salida_meta = stock.get("salidaMeta", {})

    trazas: list[dict] = []
    for v in vinculos:
        capa_key = f"R{v['idDetalleRemito']}"
        capa = capas.get(capa_key)
        if capa is None:
            continue
        remito = repository.info_remito_de_capa(v["idDetalleRemito"])
        consumos_de_capa = []
        for sid, consumo in consumos.items():
            tomado = sum(float(i["cantidad"]) for i in consumo["items"] if i["capa"] == capa_key)
            if tomado <= EPS:
                continue
            meta = salida_meta.get(sid, {})
            entrada = {"tipoConsumo": meta.get("tipo"), "cantidad": tomado}
            if meta.get("tipo") == "ordenTrabajo":
                entrada["orden"] = repository.info_orden_trabajo(meta["idOrdenTrabajo"])
                entrada["distribucion"] = repository.distribucion_de_orden_insumo(int(sid[2:]))
            elif meta.get("tipo") == "baja":
                entrada["baja"] = {"idBaja": meta.get("idBaja"), "motivo": meta.get("motivo"), "idCentro": meta.get("idCentro")}
            consumos_de_capa.append(entrada)

        trazas.append(
            {
                "idDetalleRemito": v["idDetalleRemito"],
                "cantidadRemitida": v["cantidadRemitida"],
                "remito": remito,
                "capaCostoUnitario": capa.get("costoUnitario"),
                "capaRestante": capa.get("restante"),
                "consumos": consumos_de_capa,
            }
        )
    return trazas
