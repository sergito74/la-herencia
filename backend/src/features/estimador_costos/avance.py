"""Contraste de la campaña contra la plantilla teórica (054, US0, FR-018, research R11)."""

from __future__ import annotations

from datetime import date

from src.features.estimador_costos import datos, plantillas, seguimiento, siembra
from src.features.estimador_costos.datos import dia

UMBRAL_CUMPLIDA = 0.95
TOLERANCIA_DIAS = 30
PENALIDAD_SIN_CONTROL = 25
PREFERENCIA_RESIDUAL = 10


def _campania(id_campania: int) -> str:
    from src.features.resultado_cultivo.formularios_access import _campania as nombre
    return nombre(id_campania)


def _superficie(id_cultivo: int, id_campania: int) -> tuple[float, str]:
    from src.features.resultado_cultivo.superficies import superficies
    sup = superficies(id_cultivo, id_campania)
    s = float(sup.get("sembrada") or 0)
    if s > 0:
        # Sin siembra registrada, "sembrada" es la del plan (teórica): se informa como planificada (14/12/2026).
        return s, "planificada" if sup.get("teorica") else "sembrada"
    return datos.superficie_planificada(id_cultivo, id_campania), "planificada"


def _distancia(d: int, etapa: dict) -> int:
    v = etapa["ventana"]
    if d < v["desdeDiasSiembra"]:
        return v["desdeDiasSiembra"] - d
    if d > v["hastaDiasSiembra"]:
        return d - v["hastaDiasSiembra"]
    return 0


def _candidata(o: dict, etapa: dict) -> bool:
    if etapa["momento"] in ("siembra", "seguimiento") or o["labor"] not in etapa["labores"]:
        return False
    fam = set(etapa["familias"])
    return not fam or bool(fam & o["familias"])


def armar(id_cultivo: int, id_campania: int, corte: date | None) -> dict:
    """Devuelve el avance por etapa y los datos crudos que usan la foto y las referencias."""
    pl = plantillas.cargar(id_cultivo)
    campania = _campania(id_campania)
    ords = datos.ordenes(id_cultivo, id_campania)
    por_id = {o["id"]: o for o in ords}
    lineas = datos.lineas_implantacion(id_cultivo, id_campania)
    compras = datos.fechas_compras({l.get("idCompra") for l in lineas})
    for l in lineas:
        o = por_id.get(l.get("idOrdenTrabajo"))
        c = compras.get(l.get("idCompra")) or {}
        l["fecha"] = (o["ejecucion"] or o["pedido"]) if o else c.get("fecha")
        l["comprobante"] = c.get("texto")
    if corte:
        lineas = [l for l in lineas if not l["fecha"] or l["fecha"] <= corte]
        ejecutadas = [o for o in ords if o["ejecucion"] and o["ejecucion"] <= corte]
    else:
        ejecutadas = [o for o in ords if o["ejecucion"]]
    sup, base = _superficie(id_cultivo, id_campania)

    s = siembra.fecha_siembra(ords, [l for l in lineas if l.get("rubroNombre") == "Siembra"], campania,
                              pl["siembraTipica"], corte)
    S = s["fecha"]
    if base == "planificada" and s["real"]:
        # Sembrado sin superficie facturada propia (ej. una factura de siembra para maíz y maíz diferido juntos):
        # la superficie es la de la orden de siembra, no "sin sembrar".
        en_orden = sum(sum(o["lotes"].values()) for o in ords if o["labor"] == 3 and o["ejecucion"])
        if en_orden > 0:
            sup, base = round(en_orden, 2), "sembrada"  # con las ha de la orden (BaseSuperficie admite 12 caracteres)
    etapas = {e["codigo"]: {**e, "ordenes": [], "lineasFactura": []} for e in pl["etapas"]}

    # Siembra: la orden de Siembra (aunque esté planificada por otros cultivos) pertenece a la etapa siembra.
    et_siembra = next((e for e in etapas.values() if e["momento"] == "siembra"), None)
    asignadas: set[int] = set()
    if et_siembra:
        for o in ords:
            if o["labor"] == 3 and (o["ejecucion"] or s["real"]):
                et_siembra["ordenes"].append(o)
                asignadas.add(o["id"])

    # Asignación global: pares (orden, etapa) por distancia a la ventana; una etapa por orden y una orden por etapa.
    pares = []
    for o in ejecutadas:
        if o["id"] in asignadas:
            continue
        d = (o["ejecucion"] - S).days
        for e in etapas.values():
            v = e.get("ventana")
            # Antes de la siembra solo etapas de presiembra; después, solo las posteriores (nunca un barbecho post siembra).
            if v and ((v["hastaDiasSiembra"] < 0 and d >= 0) or (v["desdeDiasSiembra"] > 0 and d <= 0)):
                continue
            if _candidata(o, e):
                dist = _distancia(d, e)
                if e.get("control") and not datos.activos_de_control(o["activos"], e["control"]):
                    dist += PENALIDAD_SIN_CONTROL  # sin el principio activo de la etapa: solo si no hay otra mejor
                elif e.get("control") == "residual":
                    dist -= PREFERENCIA_RESIDUAL  # con residual: es la prueba más específica de la etapa
                if dist <= TOLERANCIA_DIAS:
                    pares.append((dist, o["ejecucion"], o["id"], e["codigo"]))
    # Una etapa admite varias órdenes solo si se complementan en lotes (misma pasada partida en dos órdenes).
    lotes_etapa: dict[str, set] = {}
    for dist, _, oid, cod in sorted(pares):
        if oid in asignadas:
            continue
        lotes = set(por_id[oid]["lotes"])
        if cod in lotes_etapa and lotes_etapa[cod] & lotes:
            continue
        etapas[cod]["ordenes"].append(por_id[oid])
        lotes_etapa.setdefault(cod, set()).update(lotes)
        asignadas.add(oid)
    # Repaso sobre lotes ya tratados (ej. post-emergente en dos órdenes que comparten lotes): si cae dentro de la
    # ventana de una etapa candidata, se suma a esa etapa en vez de quedar fuera de plantilla.
    for dist, _, oid, cod in sorted(pares):
        if oid not in asignadas and dist == 0:
            etapas[cod]["ordenes"].append(por_id[oid])
            asignadas.add(oid)
    fuera = [o for o in ejecutadas if o["id"] not in asignadas]

    # Evidencia por factura (rolo, siembra, seguimiento): rubros sin orden.
    for e in etapas.values():
        rub = set(e.get("rubrosFactura") or [])
        if rub:
            e["lineasFactura"] = [l for l in lineas if l.get("rubroNombre") in rub and not l.get("idOrdenTrabajo")]

    seg = seguimiento.resumen(lineas, campania)
    antecesor = None
    resultado = []
    for e in sorted(etapas.values(), key=lambda x: x["orden"]):
        ids = {o["id"] for o in e["ordenes"]}
        costo = sum(float(l.get("montoDolares") or 0) for l in lineas if l.get("idOrdenTrabajo") in ids)
        costo += sum(float(l.get("montoDolares") or 0) for l in e["lineasFactura"])
        ha = sum(o["superficie"] for o in e["ordenes"] if o["ejecucion"] or e["momento"] == "siembra")
        if e["momento"] == "siembra" and e["lineasFactura"] and not any(o["ejecucion"] for o in e["ordenes"]):
            ha = sup  # siembra facturada con la orden abierta por otros cultivos (cumplida parcial de la orden)
        if e["momento"] != "siembra" and not e["ordenes"] and e["lineasFactura"]:
            ha = sup
        ha = min(ha, sup) if sup else ha
        esperada_ha = sup
        if e.get("esperadaSiAntecesor"):
            if antecesor is None:
                antecesor = siembra.antecesor_por_lote(id_cultivo, id_campania)
            esperada_ha = sum(v["superficie"] for v in antecesor.values()
                              if v["antecesores"] & set(e["esperadaSiAntecesor"]))
        if e["momento"] == "seguimiento":
            estado = "cumplida" if seg["pendientes"] == 0 else ("parcial" if seg["facturadas"] else "pendiente")
            ha_hechas, ha_falt = sup, 0.0
            costo = seg["hechoUsd"]
        else:
            ha_hechas = round(ha, 2)
            hasta = e["ventana"]["hastaDiasSiembra"]
            # Presiembra: se cierra con la siembra (nunca se hace después); el resto, con la tolerancia.
            ventana_cerrada = corte is not None and (corte - S).days > hasta + (0 if hasta < 0 else TOLERANCIA_DIAS)
            if sup and ha_hechas >= UMBRAL_CUMPLIDA * sup:
                estado, ha_falt = "cumplida", 0.0
            elif ha_hechas > 0 and corte is not None and (corte - S).days > e["ventana"]["hastaDiasSiembra"]:
                # La pasada se hizo en parte de la superficie y su momento ya pasó: no queda nada por hacer.
                estado, ha_falt = "cumplida", 0.0
            elif ha_hechas > 0:
                estado, ha_falt = "parcial", round(sup - ha_hechas, 2)
            elif (e["momento"] != "siembra" and e["tipo"] != "condicional" and corte is not None
                  and (corte - S).days > e["ventana"]["hastaDiasSiembra"]):
                # Su momento ya pasó (Sergio 10/12/2026: por la evolución del tiempo y del cultivo hay pasadas que no se
                # hicieron y nunca se van a hacer; un barbecho nunca va después de la siembra): no se hizo, nada pendiente.
                estado, ha_falt = "no_realizada", 0.0
            elif e.get("esperadaSiAntecesor") and esperada_ha > 0:
                estado, ha_falt = "pendiente", round(min(esperada_ha, sup), 2)
            elif e["tipo"] == "condicional":
                estado = "no_aplica" if ventana_cerrada else "condicional"
                ha_falt = 0.0 if ventana_cerrada else sup
            else:
                estado, ha_falt = "pendiente", sup
        # Control por productos (Sergio 10/12/2026): la etapa se valida con el principio activo aplicado, no solo la fecha.
        control = None
        hechas = [o for o in e["ordenes"] if o["ejecucion"]]
        if e.get("control") and hechas:
            por_orden = {o["id"]: datos.activos_de_control(o["activos"], e["control"]) for o in hechas}
            faltan = [oid for oid, act in por_orden.items() if not act]
            control = {"tipo": e["control"], "ok": not faltan, "sinControl": faltan,
                       "activos": sorted({a for act in por_orden.values() for a in act})}
            if faltan and estado in ("cumplida", "parcial"):
                estado = "revisar"
        evid = [{"orden": o["id"], "fecha": o["ejecucion"] or o["pedido"], "estadoOrden": o["estado"],
                 "superficie": o["superficie"], "insumos": sorted(o["insumos"].values()), "comprobante": None}
                for o in e["ordenes"]]
        evid += [{"orden": None, "fecha": l.get("fecha"), "estadoOrden": None, "superficie": None, "insumos": [],
                  "comprobante": l.get("comprobante")} for l in e["lineasFactura"] if e["momento"] != "seguimiento"]
        resultado.append({
            "codigo": e["codigo"], "nombre": e["nombre"], "momento": e["momento"], "tipo": e["tipo"],
            "disparador": e.get("disparador"), "ventana": e.get("ventana"), "estado": estado,
            "haHechas": ha_hechas, "haFaltantes": ha_falt, "evidencias": evid, "costoHecho": round(costo, 2),
            "control": control,
            "_ordenes": [o["id"] for o in e["ordenes"]], "_etapa": e,
        })
    return {
        "plantilla": {"cultivo": pl["cultivo"], "version": pl["version"], "asegurable": pl.get("asegurable", True)},
        "idCultivo": id_cultivo, "idCampania": id_campania, "campania": campania,
        "siembra": {"fecha": S, "fuente": s["fuente"], "real": s["real"]},
        "superficie": round(sup, 2), "baseSuperficie": base,
        "etapas": resultado, "seguimiento": seg,
        "fueraDePlantilla": [{"orden": o["id"], "fecha": o["ejecucion"], "labor": o["laborNombre"],
                              "superficie": o["superficie"], "insumos": sorted(o["insumos"].values()),
                              "costo": round(sum(float(l.get("montoDolares") or 0) for l in lineas
                                                 if l.get("idOrdenTrabajo") == o["id"]), 2)} for o in fuera],
        "_lineas": lineas, "_ordenes": ords, "_ejecutadas": ejecutadas,
    }


def publico(av: dict) -> dict:
    """Saca las claves internas (_x) para la API."""
    out = {k: v for k, v in av.items() if not k.startswith("_") and k != "seguimiento"}
    out["etapas"] = [{k: v for k, v in e.items() if not k.startswith("_")} for e in av["etapas"]]
    sg = av["seguimiento"]
    out["seguimiento"] = {k: sg[k] for k in ("facturadas", "total", "pendientes", "ultimaCuotaUsd")}
    return out
