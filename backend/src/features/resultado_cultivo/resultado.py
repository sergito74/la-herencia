"""Resultado económico de un Cultivo/Campaña y consolidado de una Campaña:
superficie, rinde, costo, venta, margen y rentabilidad, en pesos y dólares.
Todo se calcula en vivo (FR-005) — no hay caché heredado utilizable."""

from __future__ import annotations

from src.db.connection import fetch_all, fetch_one
from src.features.resultado_cultivo import costos, mapeo

UMBRAL_ADVERTENCIA = 0.20


def _f(v) -> float:
    return float(v) if v is not None else 0.0


def superficie_sembrada(id_cultivo: int, id_campania: int) -> float:
    """18/11/2026 (reglas-superficies.md): superficie sembrada real (facturas de siembra / cosecha); sin siembra
    registrada, la bruta del plan."""
    from src.features.resultado_cultivo.superficies import superficies
    return superficies(id_cultivo, id_campania)["sembrada"]


def superficie_bruta(id_cultivo: int, id_campania: int) -> float:
    fila = fetch_one(
        """
        SELECT SUM(l.Superficie) AS total
        FROM dbo.PlanAgricola p
        JOIN dbo.Lotes l ON l.IdLote = p.IdLote
        WHERE p.IdCultivo = ? AND p.IdCampaña = ?
        """,
        (id_cultivo, id_campania),
    )
    return round(_f(fila["total"]), 2) if fila else 0.0


def superficie_cosechada(id_cultivo: int, id_campania: int) -> dict:
    fila = fetch_one(
        "SELECT SuperficieCosechada AS valor, Observaciones AS obs FROM dbo.ResultadoCultivo_Cierre WHERE IdCultivo = ? AND IdCampaña = ?",
        (id_cultivo, id_campania),
    )
    if fila is None:
        return {"valor": None, "estimada": False}
    obs = fila["obs"] or ""
    return {"valor": _f(fila["valor"]) if fila["valor"] is not None else None, "estimada": "Revisar manualmente" in obs}


def cantidad_cosechada(id_cultivo: int, id_campania: int) -> float | None:
    """`Datos Cosecha` (research.md §2, hallazgo durante la implementación):
    kg entregados/liquidados de la cosecha, por `IdDestino` + `IdCampaña`."""
    id_destino = mapeo.idCultivo_a_destino(id_cultivo)
    if id_destino is None:
        return None
    fila = fetch_one(
        'SELECT SUM([Cantidad a Liquidar]) AS total FROM dbo.[Datos Cosecha] WHERE IdDestino = ? AND IdCampaña = ?',
        (id_destino, id_campania),
    )
    if fila is None or fila["total"] is None:
        return None
    return round(_f(fila["total"]), 2)


def recupero_seguro(id_cultivo: int, id_campania: int) -> dict:
    """17/11/2026: indemnizaciones cobradas por siniestros del cultivo/campaña (ingreso, no costo)."""
    id_destino = mapeo.idCultivo_a_destino(id_cultivo)
    f = fetch_one("SELECT SeguroPesos AS p, SeguroDolares AS d FROM dbo.vw_ResultadosCultivo_Seguros WHERE IdDestino = ? AND IdCampaña = ?",
                  (id_destino, id_campania)) if id_destino is not None else None
    return {"pesos": round(_f((f or {}).get("p")), 2), "dolares": round(_f((f or {}).get("d")), 2)}


def venta_neta(id_cultivo: int, id_campania: int) -> dict:
    id_grano = mapeo.idCultivo_a_grano(id_cultivo)
    if id_grano is None:
        return {"pesos": 0.0, "dolares": 0.0}
    campania_texto = mapeo.campania_id_a_texto(id_campania)
    if campania_texto is None:
        return {"pesos": 0.0, "dolares": 0.0}
    ventas = fetch_one(
        """
        SELECT SUM(v.VentaPesos + ISNULL(v.BonifPesos, 0)) AS pesos, SUM(v.VentaDolares + ISNULL(v.BonifDolares, 0)) AS dolares
        FROM dbo.vw_ResultadosCultivo_Ventas v WHERE v.IdCultivo = ? AND v.Campaña = ?
        """,
        (id_cultivo, campania_texto),
    )
    deducciones = fetch_one(
        "SELECT SUM(Pesos) AS pesos, SUM(Dolares) AS dolares FROM dbo.vw_ResultadosCultivo_Deducciones WHERE IdCultivo = ? AND Campaña = ?",
        (id_cultivo, campania_texto),
    )
    return {
        "pesos": round(_f(ventas["pesos"] if ventas else 0) - _f(deducciones["pesos"] if deducciones else 0), 2),
        "dolares": round(_f(ventas["dolares"] if ventas else 0) - _f(deducciones["dolares"] if deducciones else 0), 2),
    }


def detalle_costos(id_cultivo: int, id_campania: int) -> list[dict]:
    return (costos.costos_heredados(id_cultivo, id_campania) + costos.costos_notas_tc(id_cultivo, id_campania)
            + costos.costo_ordenes_trabajo(id_cultivo, id_campania)
            + costos.costos_alcance(id_cultivo, id_campania))


def _costo_por_hectarea(costo: float, superficie: float | None) -> float | None:
    if not superficie or superficie <= 0:
        return None
    return round(costo / superficie, 2)


def resultado_cultivo(id_cultivo: int, id_campania: int, estimar: bool = True) -> dict:
    cultivo = fetch_one("SELECT Cultivo AS nombre FROM dbo.Cultivos WHERE IdCultivo = ?", (id_cultivo,))
    campania = fetch_one("SELECT Campaña AS nombre FROM dbo.Campañas WHERE IdCampaña = ?", (id_campania,))
    if cultivo is None:
        raise ValueError(f"El cultivo {id_cultivo} no existe.")
    if campania is None:
        raise ValueError(f"La campaña {id_campania} no existe.")

    lineas_costo = detalle_costos(id_cultivo, id_campania)
    costo_pesos = round(sum(_f(l["montoPesos"]) for l in lineas_costo), 2)
    costo_dolares = round(sum(_f(l["montoDolares"]) for l in lineas_costo), 2)
    # 20/11/2026 (Sergio): lo picado para silo (implantación de las ha picadas + confección) es costo de ganadería.
    silo = _costo_silo(id_cultivo, id_campania)
    costo_pesos = round(costo_pesos - silo["pesos"], 2)
    costo_dolares = round(costo_dolares - silo["dolares"], 2)

    sup_sembrada = superficie_sembrada(id_cultivo, id_campania)
    cosecha = superficie_cosechada(id_cultivo, id_campania)
    sup_cosechada = cosecha["valor"]
    cant_cosechada = cantidad_cosechada(id_cultivo, id_campania)
    rinde = round(cant_cosechada / sup_cosechada, 2) if cant_cosechada is not None and sup_cosechada is not None and sup_cosechada > 0 and mapeo.idCultivo_a_grano(id_cultivo) is not None else None

    venta = venta_neta(id_cultivo, id_campania)
    seguro = recupero_seguro(id_cultivo, id_campania)
    venta = {"pesos": round(venta["pesos"] + seguro["pesos"], 2), "dolares": round(venta["dolares"] + seguro["dolares"], 2)}
    margen_pesos = round(venta["pesos"] - costo_pesos, 2)
    margen_dolares = round(venta["dolares"] - costo_dolares, 2)
    rentabilidad_pesos = round(margen_pesos / costo_pesos, 4) if costo_pesos else None
    rentabilidad_dolares = round(margen_dolares / costo_dolares, 4) if costo_dolares else None
    nl = _no_liquidado(id_cultivo, id_campania, estimar)
    econ_pesos = round(margen_pesos + nl["pesos"], 2)
    econ_dolares = round(margen_dolares + nl["dolares"], 2)
    if nl.get("cosechaEstimada"):  # 31/12/2026: costo de cosecha estimado mientras falta la factura (igual que Por cultivo)
        costo_pesos = round(costo_pesos + nl["cosechaEstimada"]["pesos"], 2)
        costo_dolares = round(costo_dolares + nl["cosechaEstimada"]["dolares"], 2)
    if nl.get("margen"):  # misma cifra que Por cultivo, al centavo (los gastos se redondean distinto en cada armado)
        margen_pesos, margen_dolares = nl["margenRealizado"]["pesos"], nl["margenRealizado"]["dolares"]
        econ_pesos, econ_dolares = nl["margen"]["pesos"], nl["margen"]["dolares"]
        rentabilidad_pesos = round(margen_pesos / costo_pesos, 4) if costo_pesos else None
        rentabilidad_dolares = round(margen_dolares / costo_dolares, 4) if costo_dolares else None

    return {
        "idCultivo": id_cultivo,
        "cultivo": cultivo["nombre"] if cultivo else None,
        "idCampania": id_campania,
        "campania": campania["nombre"] if campania else None,
        "superficieSembrada": sup_sembrada,
        "superficieCosechada": sup_cosechada,
        "superficiePicada": None,
        "rinde": rinde,
        "costoTotalPesos": costo_pesos,
        "costoTotalDolares": costo_dolares,
        "costoPorHectareaSembradaPesos": _costo_por_hectarea(costo_pesos, sup_sembrada),
        "costoPorHectareaSembradaDolares": _costo_por_hectarea(costo_dolares, sup_sembrada),
        "costoPorHectareaCosechadaPesos": _costo_por_hectarea(costo_pesos, sup_cosechada),
        "costoPorHectareaCosechadaDolares": _costo_por_hectarea(costo_dolares, sup_cosechada),
        "ventaNetaPesos": venta["pesos"],
        "ventaNetaDolares": venta["dolares"],
        "recuperoSeguroPesos": seguro["pesos"],
        "recuperoSeguroDolares": seguro["dolares"],
        "margenBrutoPesos": margen_pesos,
        "margenBrutoDolares": margen_dolares,
        "rentabilidadPesos": rentabilidad_pesos,
        "rentabilidadDolares": rentabilidad_dolares,
        "costeoDolaresIncompleto": any(l["montoDolares"] is None for l in lineas_costo),
        "supCosechaEstimada": cosecha["estimada"],
        "advertenciaMargenNoRepresentativo": venta["pesos"] > 0 and costo_pesos < UMBRAL_ADVERTENCIA * venta["pesos"],
        # 20/11/2026: lo cosechado y no liquidado (silo fusible de la hacienda). margenBruto* = realizado.
        "costoSiloGanaderiaPesos": silo["pesos"], "costoSiloGanaderiaDolares": silo["dolares"],
        "noLiquidadoKg": nl["kg"], "noLiquidadoPorcentaje": nl["porcentaje"], "noLiquidadoEstado": nl["estado"],
        "noLiquidadoPesos": nl["pesos"], "noLiquidadoDolares": nl["dolares"],
        "margenEconomicoPesos": econ_pesos, "margenEconomicoDolares": econ_dolares,
        "rentabilidadEconomicaPesos": round(econ_pesos / costo_pesos, 4) if costo_pesos else None,
        "rentabilidadEconomicaDolares": round(econ_dolares / costo_dolares, 4) if costo_dolares else None,
    }


def _costo_silo(id_cultivo: int, id_campania: int) -> dict:
    """Mismo cálculo que FrmCostos de Access: implantación/ha × ha picadas + Confección Silo."""
    from src.features.resultado_cultivo.formularios_access import formulario_costos
    try:
        s = formulario_costos(id_cultivo, id_campania).get("silo") or {}
    except ValueError:
        s = {}
    return {"pesos": round(_f(s.get("pesos")), 2), "dolares": round(_f(s.get("dolares")), 2)}


def _no_liquidado(id_cultivo: int, id_campania: int, estimar: bool = True) -> dict:
    """Mismo cálculo que la vista Por cultivo (formularios_access), para que ambas pantallas den igual."""
    from src.features.resultado_cultivo.formularios_access import formulario_resultados
    vacio = {"kg": 0, "porcentaje": 0.0, "estado": None, "pesos": 0.0, "dolares": 0.0}
    try:
        f = formulario_resultados(id_cultivo, id_campania, estimar)
    except ValueError:
        return vacio
    n = f.get("noLiquidado")
    if not n:
        return vacio
    margenes = {"margen": f["margenBruto"], "margenRealizado": f["margenRealizado"],
                "cosechaEstimada": f["cosecha"] if f.get("cosechaEstimada") else None}
    if not n["kg"]:
        return {**vacio, **margenes}
    return {"kg": n["kg"], "porcentaje": n["porcentaje"], "estado": n["estado"], "pesos": n["pesos"], "dolares": n["dolares"], **margenes}


def _cultivos_con_datos(id_campania: int) -> list[int]:
    """Cultivos con algún dato (costeo heredado, orden de trabajo o venta) en
    esta Campaña — universo a consolidar en `resultado_campania`."""
    filas = fetch_all(
        """
        SELECT DISTINCT m.IdCultivo AS idCultivo
        FROM dbo.Map_CultivoResultado m
        WHERE m.Activo = 1 AND (
            EXISTS (SELECT 1 FROM dbo.RepartosGastoCaja d JOIN dbo.GastoCajaEfectivo g ON g.IdGasto=d.IdGasto
                    JOIN dbo.OperacionesCajaEfectivo op ON op.IdOperacion=g.IdOperacion
                    WHERE d.IdDestino=m.IdDestino AND d.IdCampania=? AND g.Anulada=0 AND op.Estado='Vigente') OR
            EXISTS (SELECT 1 FROM dbo.vw_ResultadosCultivo_CostosBase c WHERE c.IdDestino = m.IdDestino AND c.IdCampaña = ?)
            OR EXISTS (SELECT 1 FROM dbo.PlanAgricola p WHERE p.IdCultivo = m.IdCultivo AND p.IdCampaña = ?)
            OR EXISTS (SELECT 1 FROM dbo.ResultadoCultivo_Cierre rc WHERE rc.IdCultivo = m.IdCultivo AND rc.IdCampaña = ?)
            OR EXISTS (SELECT 1 FROM dbo.vw_ResultadosCultivo_Seguros s WHERE s.IdDestino = m.IdDestino AND s.IdCampaña = ?)
            OR EXISTS (SELECT 1 FROM dbo.Ordenes_Trabajo_Distrib d
                       JOIN dbo.Ordenes_Trabajo_Insumos i ON i.IdOrdenInsumo = d.IdOrdenInsumo
                       JOIN dbo.Ordenes_Trabajo o ON o.IdOrdenTrabajo = i.IdOrdenTrabajo
                       WHERE d.IdCultivo = m.IdCultivo AND d.IdCampania = ? AND d.Aplicar = 1 AND o.Estado <> 'Anulada')
            OR EXISTS (SELECT 1 FROM dbo.ImputacionPropuestas p  -- 048: reparto aprobado de contratista
                       WHERE p.Origen = 'Contratista' AND p.Estado = 'Aprobada' AND p.IdOrdenTrabajo IS NOT NULL
                         AND p.IdCultivo = m.IdCultivo AND p.IdCampania = ?)

            OR EXISTS (
                SELECT 1 FROM dbo.vw_ResultadosCultivo_Ventas v
                JOIN dbo.Campañas ca ON ca.Campaña = v.Campaña
                WHERE v.IdCultivo = m.IdCultivo AND ca.IdCampaña = ?
            )
        )
        """,
        (id_campania,) * 8,
    )
    return [f["idCultivo"] for f in filas]


def costo_sin_clasificar(id_campania: int) -> dict | None:
    from src.features.imputacion.repository import RUBROS_FUERA_REPARTO
    from src.features.resultado_cultivo.costos import _FUERA, _REPARTO_VIGENTE
    fila = fetch_one(
        f"""
        SELECT SUM(ABS(c.Pesos) * c.Signo) AS pesos, SUM(ABS(c.Dolares) * c.Signo) AS dolares
        FROM dbo.vw_ResultadosCultivo_CostosBase c
        WHERE (c.IdCampaña IS NULL OR (c.IdCampaña = ?
          AND NOT EXISTS (SELECT 1 FROM dbo.Map_CultivoResultado m WHERE m.IdDestino = c.IdDestino)))
          AND NOT EXISTS (  -- 048: ya repartido a cultivos por las órdenes de trabajo
              SELECT 1 FROM dbo.Det_Compras dd LEFT JOIN dbo.Rubros rr ON rr.IdRubro = dd.IdRubro
              WHERE dd.IdDetalleCompra = c.IdDetalleCompra AND c.IdCompra IN (SELECT rv.idCompra FROM {_REPARTO_VIGENTE} rv)
                AND (rr.Rubro IS NULL OR rr.Rubro NOT IN ({_FUERA})))
        """,
        (id_campania, *RUBROS_FUERA_REPARTO),
    )
    caja = fetch_one(
        "SELECT SUM(d.ImportePesos) pesos,SUM(g.ImporteUSD*d.ImportePesos/g.ImportePesos) dolares,"
        "SUM(CASE WHEN g.ImporteUSD IS NULL THEN 1 ELSE 0 END) noValuados "
        "FROM dbo.RepartosGastoCaja d JOIN dbo.GastoCajaEfectivo g ON g.IdGasto=d.IdGasto "
        "JOIN dbo.OperacionesCajaEfectivo op ON op.IdOperacion=g.IdOperacion "
        "WHERE g.Anulada=0 AND op.Estado='Vigente' "
        # 20/11/2026 (Sergio): solo Agricultura. Ganadería/Adm. general no llevan campaña salvo que vayan a un cultivo.
        "AND d.IdCentroCostos = 1 AND (d.IdCampania IS NULL OR (d.IdCampania=? "
        "AND NOT EXISTS (SELECT 1 FROM dbo.Map_CultivoResultado m WHERE m.IdDestino=d.IdDestino AND m.Activo=1)))",
        (id_campania,),
    )
    if (fila is None or (fila["pesos"] is None and fila["dolares"] is None)) and not (caja and caja['pesos'] is not None):
        return None
    motivo = "Sin cultivo asociado en esta campaña o sin campaña asignada (todas las campañas). No incluido en los totales."
    incomplete = bool((caja or {}).get('noValuados'))
    if incomplete:
        motivo += ' Incluye gastos de caja pendientes de valuar en dólares.'
    return {"montoPesos": round(_f((fila or {}).get('pesos')) + _f((caja or {}).get('pesos')), 2),
            "montoDolares": round(_f((fila or {}).get('dolares')) + _f((caja or {}).get('dolares')), 2),
            "valuacionDolaresIncompleta": incomplete, "motivo": motivo}


def resultado_campania(id_campania: int, estimar: bool = True) -> dict:
    campania = fetch_one("SELECT Campaña AS nombre FROM dbo.Campañas WHERE IdCampaña = ?", (id_campania,))
    if campania is None:
        raise ValueError([f"La campaña {id_campania} no existe."])

    # 052 FR-004 (Sergio 25/11/2026): Sorgo, Maíz diferido, Avena y Pastura son ganaderos; su costo y el del maíz
    # picado para silo pasan a Ganadería y no suman en el resultado agrícola.
    ganaderos = cultivos_ganaderos()
    todos = [resultado_cultivo(idc, id_campania, estimar) for idc in _cultivos_con_datos(id_campania)]
    cultivos = [c for c in todos if c["idCultivo"] not in ganaderos]
    pasa = pasa_a_ganaderia([c for c in todos if c["idCultivo"] in ganaderos], cultivos)
    sin_clasificar = costo_sin_clasificar(id_campania)

    sup_total = round(sum(c["superficieSembrada"] for c in cultivos), 2)
    cosechadas_con_dato = [c["superficieCosechada"] for c in cultivos if c["superficieCosechada"] is not None]
    cosecha_completa = bool(cultivos) and len(cosechadas_con_dato) == len(cultivos)
    sup_cosechada = round(sum(cosechadas_con_dato), 2) if cosechadas_con_dato else None
    costo_pesos = round(sum(c["costoTotalPesos"] for c in cultivos), 2)
    costo_dolares = round(sum(c["costoTotalDolares"] for c in cultivos), 2)
    venta_pesos = round(sum(c["ventaNetaPesos"] for c in cultivos), 2)
    venta_dolares = round(sum(c["ventaNetaDolares"] for c in cultivos), 2)
    margen_pesos = round(venta_pesos - costo_pesos, 2)
    margen_dolares = round(venta_dolares - costo_dolares, 2)
    nl_pesos = round(sum(c.get("noLiquidadoPesos", 0.0) for c in cultivos), 2)
    nl_dolares = round(sum(c.get("noLiquidadoDolares", 0.0) for c in cultivos), 2)
    econ_pesos, econ_dolares = round(margen_pesos + nl_pesos, 2), round(margen_dolares + nl_dolares, 2)

    return {
        "idCampania": id_campania,
        "campania": campania["nombre"],
        "superficieSembrada": sup_total,
        "superficieCosechada": sup_cosechada,
        "superficieCosechadaCompleta": cosecha_completa,
        "superficiePicada": None,
        "costoTotalPesos": costo_pesos,
        "costoTotalDolares": costo_dolares,
        "costoPorHectareaSembradaPesos": _costo_por_hectarea(costo_pesos, sup_total),
        "costoPorHectareaSembradaDolares": _costo_por_hectarea(costo_dolares, sup_total),
        "costoPorHectareaCosechadaPesos": _costo_por_hectarea(costo_pesos, sup_cosechada) if cosecha_completa else None,
        "costoPorHectareaCosechadaDolares": _costo_por_hectarea(costo_dolares, sup_cosechada) if cosecha_completa else None,
        "ventaNetaPesos": venta_pesos,
        "ventaNetaDolares": venta_dolares,
        "margenBrutoPesos": margen_pesos,
        "margenBrutoDolares": margen_dolares,
        "rentabilidadPesos": round(margen_pesos / costo_pesos, 4) if costo_pesos else None,
        "rentabilidadDolares": round(margen_dolares / costo_dolares, 4) if costo_dolares else None,
        "costeoDolaresIncompleto": any(c.get("costeoDolaresIncompleto", False) for c in cultivos),
        "noLiquidadoPesos": nl_pesos, "noLiquidadoDolares": nl_dolares,
        "hayNoLiquidadoEstimado": any(c.get("noLiquidadoEstado") == "estimado" for c in cultivos),
        "margenEconomicoPesos": econ_pesos, "margenEconomicoDolares": econ_dolares,
        "rentabilidadEconomicaPesos": round(econ_pesos / costo_pesos, 4) if costo_pesos else None,
        "rentabilidadEconomicaDolares": round(econ_dolares / costo_dolares, 4) if costo_dolares else None,
        "cultivos": cultivos,
        "costoSinClasificar": sin_clasificar,
        "otrosIngresos": otros_ingresos(campania["nombre"]),
        "pasaAGanaderia": pasa,
    }


def costo_cultivo_para_ganaderia(id_cultivo: int, id_campania: int) -> dict:
    """052: solo el costo (el mismo que calcula resultado_cultivo) y el silo picado, sin ventas ni no liquidado."""
    cultivo = fetch_one("SELECT Cultivo AS nombre FROM dbo.Cultivos WHERE IdCultivo = ?", (id_cultivo,))
    lineas = detalle_costos(id_cultivo, id_campania)
    silo = _costo_silo(id_cultivo, id_campania)
    return {"idCultivo": id_cultivo, "cultivo": cultivo["nombre"] if cultivo else str(id_cultivo),
            "costoTotalPesos": round(sum(_f(l["montoPesos"]) for l in lineas) - silo["pesos"], 2),
            "costoTotalDolares": round(sum(_f(l["montoDolares"]) for l in lineas) - silo["dolares"], 2),
            "costoSiloGanaderiaPesos": silo["pesos"], "costoSiloGanaderiaDolares": silo["dolares"]}


def cultivos_ganaderos() -> set[int]:
    """052: cultivos cuyo costo va a Ganadería (Map_CultivoResultado.EsGanaderia)."""
    try:
        return {f["c"] for f in fetch_all("SELECT IdCultivo AS c FROM dbo.Map_CultivoResultado WHERE EsGanaderia = 1")}
    except Exception:  # columna todavía no creada
        return set()


def pasa_a_ganaderia(ganaderos: list[dict], agricolas: list[dict]) -> dict:
    """Costo que sale del resultado agrícola hacia Ganadería: cultivos ganaderos enteros + silo picado de los agrícolas.
    Invariante (SC-005): costo agrícola anterior = costo agrícola actual + este total."""
    items = [{"cultivo": c["cultivo"], "concepto": "Cultivo ganadero", "pesos": c["costoTotalPesos"],
              "dolares": c["costoTotalDolares"]} for c in ganaderos]
    items += [{"cultivo": c["cultivo"], "concepto": "Picado para silo", "pesos": c.get("costoSiloGanaderiaPesos") or 0.0,
               "dolares": c.get("costoSiloGanaderiaDolares") or 0.0}
              for c in agricolas + ganaderos if (c.get("costoSiloGanaderiaPesos") or c.get("costoSiloGanaderiaDolares"))]
    return {"items": items, "pesos": round(sum(_f(i["pesos"]) for i in items), 2),
            "dolares": round(sum(_f(i["dolares"]) for i in items), 2)}


def otros_ingresos(campania: str) -> list[dict]:
    """039: ingresos que no son de un cultivo (pastaje, neto de IVA, por establecimiento). No entran al margen de cultivos."""
    from src.features.pastaje.service import ingresos_por_campania

    return [{"concepto": "Pastaje", "establecimiento": r["establecimiento"] or "La Herencia", "netoPesos": round(float(r["neto"]), 2)}
            for r in ingresos_por_campania(campania) if r["neto"] is not None]
