"""Objeto Informe único: fuente de la pestaña, el PDF y el Excel (054, US4, SC-007)."""

from __future__ import annotations

from datetime import date, datetime

ESTABLECIMIENTO = "Establecimiento La Herencia"  # Sergio, 10/12/2026
ESTADOS = {"cumplida": "Cumplida", "parcial": "Parcial", "pendiente": "Pendiente",
           "condicional": "Condicional", "no_aplica": "No aplica", "no_realizada": "No se hizo",
           "revisar": "A revisar"}
MOMENTOS = {"presiembra": "Presiembra", "siembra": "Siembra", "post_emergente": "Post-emergente",
            "proteccion": "Protección", "refertilizacion": "Refertilización", "seguimiento": "Seguimiento",
            "otra_post": "Post-siembra"}
BLOQUES = {"A": "Hecho y valuado", "B": "Hecho sin valuar", "C": "Pendiente estimado"}


def _f(d) -> str:
    if not d:
        return "—"
    if isinstance(d, str):
        d = date.fromisoformat(d[:10])
    return d.strftime("%d/%m/%Y")


def _control(e: dict) -> str | None:
    c = e.get("control")
    if not c:
        return None
    nombre = {"residual": "herbicida residual", "graminicida": "graminicida"}.get(c["tipo"], "herbicida quemante")
    if c["ok"]:
        return f"{nombre[0].upper() + nombre[1:]}: {', '.join(a.lower() for a in c['activos'])}"
    ordenes = ", ".join(str(o) for o in c["sinControl"])
    return f"Revisar: la orden {ordenes} no tiene {nombre} para esta etapa"


def armar(foto: dict) -> dict:
    av = foto["avance"]
    cot = foto.get("cotizacion")
    pendientes = [r for r in foto["renglones"] if r["bloque"] == "C"]
    notas = list(foto.get("avisos") or [])
    if not foto.get("asegurable", True):
        notas.insert(0, "Este cultivo no se asegura: la estimación sirve para el flujo de caja, no para cotizar cobertura.")
    if foto.get("incluirCondicionales"):
        notas.append("Las labores condicionales (dependen del monitoreo de plagas, enfermedades o malezas) están "
                     "incluidas en el total: se estima el escenario completo.")
    else:
        notas.append("Las labores condicionales NO están incluidas en el total.")
    notas.append("Lo facturado se toma en dólares al tipo de cambio de cada comprobante; lo no facturado se pasa a "
                 "dólares con la cotización BNA indicada.")
    notas.append(f"Plantilla teórica de implantación versión {foto['versionPlantilla']} (agente agrícola, aprobada por Sergio).")
    return {
        "encabezado": {
            "establecimiento": ESTABLECIMIENTO, "titulo": "Costo de implantación",
            "cultivo": foto["cultivo"], "campania": foto["campania"], "fechaCorte": _f(foto["fechaCorte"]),
            "superficie": foto["superficie"], "baseSuperficie": foto["baseSuperficie"],
            "cotizacion": cot["valor"] if cot else None, "fechaCotizacion": _f(cot["fecha"]) if cot else None,
            "siembra": _f(av["siembra"]["fecha"]) if av["siembra"]["real"] else None,
            "asegurable": foto.get("asegurable", True), "emitido": datetime.now().strftime("%d/%m/%Y %H:%M"),
        },
        "resumen": {
            "total": foto["total"], "totalHa": foto["totalHa"],
            "bloques": [{"codigo": k, "nombre": BLOQUES[k], **foto["bloques"][k]} for k in ("A", "B", "C")],
            "incluyeCondicionales": foto.get("incluirCondicionales", True),
            "campaniasReferencia": [c["campania"] for c in foto.get("campaniasReferencia") or []],
        },
        "avance": [{
            "codigo": e["codigo"], "etapa": e["nombre"], "momento": MOMENTOS.get(e["momento"], e["momento"]),
            "tipo": "Condicional" if e["tipo"] == "condicional" else "Obligatoria", "estado": e["estado"],
            "estadoTexto": ESTADOS[e["estado"]], "haHechas": e["haHechas"], "haFaltantes": e["haFaltantes"],
            "evidencia": "; ".join(
                (f"Orden {x['orden']} ({_f(x['fecha'])}, {str(round(x['superficie'], 2)).replace('.', ',')} ha)" if x["orden"] else
                 f"Factura {x['comprobante']} ({_f(x['fecha'])})") for x in e["evidencias"]) or
                (f"{av['seguimiento']['facturadas']} de 12 cuotas facturadas" if e["momento"] == "seguimiento" else "—"),
            "disparador": _control(e) or (None if e["estado"] in ("cumplida", "parcial") else e.get("disparador")),
            "costoHecho": e["costoHecho"], "costoPendiente": e.get("costoPendiente") or 0,
        } for e in av["etapas"]],
        "fueraDePlantilla": [{"orden": f["orden"], "fecha": _f(f["fecha"]), "labor": f["labor"],
                              "superficie": f["superficie"], "costo": f["costo"]} for f in av["fueraDePlantilla"]],
        "costos": [{"bloque": r["bloque"], "bloqueNombre": BLOQUES[r["bloque"]], "rubro": r["rubro"],
                    "descripcion": r["descripcion"], "superficie": r["superficie"], "dolares": r["dolares"],
                    "dolaresHa": r["dolaresHa"], "origen": r["origen"]["texto"], "suma": r.get("suma", True)}
                   for r in foto["renglones"]],
        "informativos": [{"descripcion": r["descripcion"], "dolares": r["dolares"]} for r in foto.get("informativos") or []],
        "pendiente": [{"etapa": r["descripcion"], "superficie": r["superficie"], "dolaresHa": r["dolaresHa"],
                       "dolares": r["dolares"], "suma": r.get("suma", True), "origen": r["origen"]["texto"],
                       "referencias": r.get("detalleReferencia") or []} for r in pendientes],
        "notas": notas,
        "nombreArchivo": f"Costo implantación – {foto['cultivo']} {foto['campania'].replace('/', '-')} – "
                         f"{foto['fechaCorte']:%Y-%m-%d}" if isinstance(foto["fechaCorte"], date) else "Costo implantación",
    }
