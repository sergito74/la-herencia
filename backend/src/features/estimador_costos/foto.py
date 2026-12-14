"""Foto del costo de implantación en US$: A hecho y valuado, B hecho sin valuar, C pendiente (054, US1/US2)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from src.features.estimador_costos import vigencia, avance, cotizacion, datos, pasadas, tarifas

RUBRO_SEGURO = "Seguros Agricolas"


def _miles(v: float) -> str:
    return f"{v:,.0f}".replace(",", ".")


def _dec(v: float) -> str:
    return f"{v:,.2f}".replace(",", "#").replace(".", ",").replace("#", ".")


def _r(bloque, rubro, desc, sup, usd, origen_tipo, origen_texto, momento=None, editable=False, extra=None):
    d = {"bloque": bloque, "rubro": rubro, "descripcion": desc, "momento": momento, "superficie": sup,
         "dolares": round(usd, 2) if usd is not None else None,
         "dolaresHa": round(usd / sup, 2) if usd is not None and sup else None,
         "origen": {"tipo": origen_tipo, "texto": origen_texto}, "editable": editable}
    if extra:
        d.update(extra)
    return d


def _bloque_a(av: dict) -> tuple[list[dict], list[dict]]:
    por = defaultdict(float)
    seguro = 0.0
    for l in av["_lineas"]:
        if l.get("rubroNombre") == RUBRO_SEGURO:
            seguro += float(l.get("montoDolares") or 0)
            continue
        por[l.get("rubroNombre") or "Sin rubro"] += float(l.get("montoDolares") or 0)
    sup = av["superficie"]
    filas = [_r("A", rub, rub, sup, usd, "sistema", "Costos imputados al cultivo (facturas y órdenes de trabajo)")
             for rub, usd in sorted(por.items()) if abs(usd) >= 0.005]
    info = [_r("I", RUBRO_SEGURO, "Seguro agrícola ya contratado (informativo, no suma)", sup, seguro, "sistema",
               "Costos imputados al cultivo")] if abs(seguro) >= 0.005 else []
    return filas, info


def _bloque_b(av: dict, corte: date, cot: dict | None) -> tuple[list[dict], list[str]]:
    filas, avisos = [], []
    lineas = av["_lineas"]
    ejec = av["_ejecutadas"]
    etapa_de = {oid: e for e in av["etapas"] for oid in e["_ordenes"]}
    for o in ejec:
        rubro = tarifas.RUBRO_LABOR.get(o["labor"])
        momento = etapa_de[o["id"]]["momento"] if o["id"] in etapa_de else None
        nombre = etapa_de[o["id"]]["nombre"] if o["id"] in etapa_de else (o["laborNombre"] or "Labor")
        con_labor = any(l.get("idOrdenTrabajo") == o["id"] and l.get("rubroNombre") == rubro for l in lineas)
        # La labor está facturada si este cultivo tiene su costo por esa orden (una orden de varios cultivos puede
        # tener factura de uno solo: la 168 tenía la de soja y no la del sorgo).
        if rubro and not con_labor:
            t = tarifas.tarifa(rubro, corte, o["contratista"])
            ha = o["superficie"]
            fecha = f"{o['ejecucion']:%d/%m/%Y}"
            if t is None:
                filas.append(_r("B", rubro, f"{nombre} (labor sin factura)", ha, None, "tarifa",
                                f"Orden {o['id']} del {fecha} · sin tarifa: cargar a mano", momento, True))
                avisos.append(f"Orden {o['id']}: labor sin factura y sin tarifa de referencia.")
                continue
            usd_ha = tarifas.a_dolares(t, cot["valor"] if cot else None)
            moneda = "us$" if t["moneda"] == "USD" else "$"
            texto = f"Orden {o['id']} del {fecha} · tarifa {t['comprobante']} {moneda}{_miles(t['precioHa'])}/ha"
            if t["otraTarifa"]:
                texto += " (tarifa de otro contratista)"
            filas.append(_r("B", rubro, f"{nombre} (labor sin factura)", ha,
                            usd_ha * ha if usd_ha is not None else None, "tarifa", texto, momento))
        # Insumos aplicados sin precio (FR-003 / C1)
        for pid, cant in o["cantidades"].items():
            rubro_tipo = datos.RUBRO_DE_TIPO.get(o["tipos"].get(pid) or "")
            # Cubierto si la orden ya tiene costo de ese producto o de su mismo tipo (marca equivalente, FIFO 049/050).
            if cant <= 0 or any(l.get("idOrdenTrabajo") == o["id"] and (l.get("idProducto") == pid or
                                (rubro_tipo and l.get("rubroNombre") == rubro_tipo)) for l in lineas):
                continue
            p = datos.ultimo_precio_usd(pid, corte)
            prod = o["insumos"].get(pid, "Insumo")
            if p is None:
                # Nunca se compró: ingresó por recuento y su costo es 0 (criterio de Sergio, caso Flumeyt 01/12).
                continue
            factor = datos.factor_unidad(p["unidad"], o["unidades"].get(pid))
            if factor is None:
                filas.append(_r("B", "Insumos", f"{prod} aplicado sin factura", o["superficie"], None, "orden",
                                f"Orden {o['id']} · {_dec(cant)} {o['unidades'].get(pid) or ''}: la unidad de la última compra "
                                f"({p['texto']}) no permite valuarlo; cargar a mano", momento, True))
                continue
            filas.append(_r("B", "Insumos", f"{prod} aplicado sin factura", o["superficie"],
                            p["precioUsd"] * factor * cant, "orden",
                            f"Orden {o['id']} · {_dec(cant)} {o['unidades'].get(pid) or ''} a precio de referencia {p['texto']}",
                            momento))
    return filas, avisos


def _referencia_sin_antecedentes(et: dict, corte: date) -> dict | None:
    """Pasada sin campañas de referencia: tratamiento de referencia de la plantilla (especialista agrícola, 14/12/2026).
    Cada producto al precio de su última compra en el sistema; si nunca se compró, al precio de mercado declarado."""
    ref = et.get("sinAntecedentes") or {}
    total, partes = 0.0, []
    for prod in ref.get("productos") or []:
        precio = datos.ultimo_precio_usd(int(prod["idProducto"]), corte) if prod.get("idProducto") else None
        if precio:
            usd, origen = precio["precioUsd"], f"última compra {precio['texto']}"
        elif prod.get("precioUsd"):
            usd, origen = float(prod["precioUsd"]), prod.get("origenPrecio") or "precio de mercado, a confirmar"
        else:
            return None
        dosis = float(prod["dosisHa"])
        total += usd * dosis
        partes.append(f"{prod['producto']} {_dec(dosis)} {prod.get('unidad', '')}/ha × us$ {_dec(usd)} ({origen})")
    return {"usdHa": total, "texto": "; ".join(partes)} if partes else None


def _bloque_c(av: dict, corte: date, cot: dict | None, refs: list[dict], incluir_cond: bool) -> list[dict]:
    filas = []
    sup = av["superficie"]
    ref_costos = pasadas.costos_referencias(av["idCultivo"], refs)
    sembradoras = {o["id"] for o in av["_ordenes"] if o["labor"] == 3}
    for e in av["etapas"]:
        et = e["_etapa"]
        if e["momento"] == "seguimiento":
            sg = av["seguimiento"]
            if sg["pendientes"]:
                filas.append(_r("C", "Seguimiento cultivos", f"{e['nombre']}: {sg['pendientes']} cuotas pendientes de 12",
                                sup, sg["pendientesUsd"], "cuotas",
                                f"{sg['pendientes']} × última cuota us$ {_dec(sg['ultimaCuotaUsd'])} ({sg['ultimaCuota']})",
                                "seguimiento", True))
            continue
        if e["estado"] not in ("pendiente", "parcial", "condicional") or not e["haFaltantes"]:
            continue
        detalle = [{"campania": rc["campania"], "dolaresHa": rc["etapas"].get(e["codigo"], {}).get("usdHa"),
                    "ocurrio": rc["etapas"].get(e["codigo"], {}).get("ocurrio", False)} for rc in ref_costos]
        valores = [d["dolaresHa"] for d in detalle if d["ocurrio"] and d["dolaresHa"] is not None]
        rubro_labor = tarifas.RUBRO_LABOR.get((et.get("labores") or [None])[0])
        t = tarifas.tarifa(rubro_labor, corte) if rubro_labor else None
        labor_ha = tarifas.a_dolares(t, cot["valor"] if cot else None) if t else 0.0
        ha = e["haFaltantes"]
        condicional = e["estado"] == "condicional"
        extra = {"detalleReferencia": detalle, "codigo": e["codigo"], "condicional": condicional,
                 "suma": (not condicional) or incluir_cond}
        referencia = _referencia_sin_antecedentes(et, corte) if not valores else None
        if referencia:
            usd_ha = referencia["usdHa"] + (labor_ha or 0.0)
            texto = f"Sin campañas con esta pasada: tratamiento de referencia ({referencia['texto']})"
            if t:
                texto += f" + labor a tarifa vigente {t['comprobante']} (us$ {_dec(labor_ha)}/ha)"
            filas.append(_r("C", e["nombre"], e["nombre"] + (" (condicional)" if condicional else ""), ha, usd_ha * ha,
                            "referencia", texto, e["momento"], True, extra))
            continue
        if not valores and not (et["momento"] == "presiembra" and et.get("rubrosFactura")):
            filas.append(_r("C", e["nombre"], f"{e['nombre']} (sin antecedentes: cargar a mano)", ha, None,
                            "campanias", "Sin campañas de referencia con esta pasada", e["momento"], True, extra))
            continue
        prom = sum(valores) / len(valores) if valores else 0.0
        usadas = ", ".join(d["campania"] for d in detalle if d["ocurrio"]) or "—"
        texto = f"Productos: promedio {usadas} (us$ {_dec(prom)}/ha)"
        if et["momento"] == "siembra":
            # Semilla y fertilizante de base ya comprados para esta siembra están en A: no se cuentan dos veces.
            ya = sum(float(l.get("montoDolares") or 0) for l in av["_lineas"]
                     if l.get("rubroNombre") in ("Semillas", "Fertilizantes")
                     and (not l.get("idOrdenTrabajo") or l.get("idOrdenTrabajo") in sembradoras)) / sup if sup else 0.0
            if ya > 0:
                prom = max(prom - ya, 0.0)
                texto += f" menos lo ya comprado us$ {_dec(ya)}/ha"
        usd_ha = prom + (labor_ha or 0.0)
        dispersas = len(valores) >= 2 and min(valores) > 0 and max(valores) / min(valores) > 2.5
        if t:
            texto += f" + labor a tarifa vigente {t['comprobante']} (us$ {_dec(labor_ha)}/ha)"
        if dispersas:
            texto += ". Las campañas de referencia son muy distintas entre sí: revisar"
        filas.append(_r("C", e["nombre"], e["nombre"] + (" (condicional)" if condicional else ""), ha, usd_ha * ha,
                        "campanias", texto, e["momento"], True, extra))
    return filas


def calcular(id_cultivo: int, id_campania: int, corte: date | None = None, referencias: list[int] | None = None,
             incluir_condicionales: bool = True) -> dict:
    corte = corte or date.today()
    if corte > date.today():
        raise OverflowError("La fecha de corte no puede ser futura.")
    vigencia.exigir(id_cultivo, id_campania)
    av = avance.armar(id_cultivo, id_campania, corte)
    cot = cotizacion.bna(corte)
    avisos = []
    if cot is None:
        avisos.append("No hay cotización BNA cargada: lo no facturado queda sin pasar a dólares.")
    elif cot["fecha"] != corte:
        avisos.append(f"Cotización BNA del {cot['fecha']:%d/%m/%Y} (última disponible).")
    if av["baseSuperficie"] == "planificada":
        avisos.append("El cultivo todavía no está sembrado: el costo por hectárea usa la superficie planificada.")
    refs = pasadas.campanias_referencia(id_cultivo, id_campania)
    if referencias is not None:
        from src.features.resultado_cultivo.formularios_access import campanias_de_cultivo
        nombres = {c["idCampania"]: c["campania"] for c in campanias_de_cultivo(id_cultivo)}
        refs = [{"idCampania": i, "campania": nombres[i]} for i in referencias if i in nombres and i != id_campania]
    a, info = _bloque_a(av)
    b, av_b = _bloque_b(av, corte, cot)
    avisos += av_b
    c = _bloque_c(av, corte, cot, refs, incluir_condicionales)
    sup = av["superficie"]

    def tot(fs):
        return round(sum(f["dolares"] or 0 for f in fs if f.get("suma", True)), 2)
    bloques = {k: {"dolares": tot(v), "dolaresHa": round(tot(v) / sup, 2) if sup else None}
               for k, v in (("A", a), ("B", b), ("C", c))}
    total = round(sum(x["dolares"] for x in bloques.values()), 2)
    # El costo de cada etapa pendiente vuelve al avance.
    pend = {f.get("codigo"): f["dolares"] for f in c if f.get("codigo")}
    for e in av["etapas"]:
        e["costoPendiente"] = pend.get(e["codigo"], av["seguimiento"]["pendientesUsd"] if e["momento"] == "seguimiento" else 0)
    sin_valuar = [f for f in a + b + c if f["dolares"] is None]
    if sin_valuar:
        avisos.append(f"{len(sin_valuar)} renglón(es) sin valuar: revisar y cargar a mano.")
    return {
        "idCultivo": id_cultivo, "cultivo": av["plantilla"]["cultivo"], "idCampania": id_campania,
        "campania": av["campania"], "fechaCorte": corte, "superficie": sup, "baseSuperficie": av["baseSuperficie"],
        "asegurable": av["plantilla"]["asegurable"], "versionPlantilla": av["plantilla"]["version"],
        "cotizacion": cot, "campaniasReferencia": refs, "incluirCondicionales": incluir_condicionales,
        "bloques": bloques, "total": total, "totalHa": round(total / sup, 2) if sup else None,
        "renglones": a + b + c, "informativos": info, "avance": avance.publico(av), "avisos": avisos,
        "lotes": datos.lotes_cultivo(id_cultivo, id_campania, av["_ordenes"], av["siembra"]["fecha"]),
    }
