"""Informe de costo de implantación en PDF, generado en el servidor con reportlab (054, US4, FR-013)."""

from __future__ import annotations

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

VERDE = colors.HexColor("#1F3D2B")
VERDE_CLARO = colors.HexColor("#E8F0EA")
GRIS = colors.HexColor("#6B6B6B")
LINEA = colors.HexColor("#D9D6CF")
COLOR_ESTADO = {"cumplida": colors.HexColor("#2E7D32"), "parcial": colors.HexColor("#B7791F"),
                "pendiente": colors.HexColor("#C62828"), "condicional": colors.HexColor("#6B6B6B"),
                "no_aplica": colors.HexColor("#9E9E9E"), "no_realizada": colors.HexColor("#9E9E9E"), "revisar": colors.HexColor("#C62828")}

_b = ParagraphStyle("b", fontName="Helvetica", fontSize=8.5, leading=10.5)
_chico = ParagraphStyle("c", parent=_b, fontSize=7, leading=8.5, textColor=GRIS)
_neg = ParagraphStyle("n", parent=_b, fontName="Helvetica-Bold")
_der = ParagraphStyle("d", parent=_b, alignment=2)
_h2 = ParagraphStyle("h2", parent=_b, fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=VERDE,
                     spaceBefore=8, spaceAfter=4)


def num(v, dec: int = 2) -> str:
    if v is None:
        return "—"
    t = f"{float(v):,.{dec}f}"
    return t.replace(",", "§").replace(".", ",").replace("§", ".")


def usd(v, dec: int = 2) -> str:
    return "—" if v is None else f"us$ {num(v, dec)}"


def _p(t, st=_b) -> Paragraph:
    return Paragraph(str(t if t is not None else "—").replace("&", "&amp;").replace("<", "&lt;"), st)


def _tabla(filas, anchos, cab=True, alinear_der=()):
    t = Table(filas, colWidths=anchos, repeatRows=1 if cab else 0)
    estilo = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.3, LINEA),
              ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
    if cab:
        estilo += [("BACKGROUND", (0, 0), (-1, 0), VERDE), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    t.setStyle(TableStyle(estilo))
    return t


def _cab(textos):
    st = ParagraphStyle("cab", parent=_neg, textColor=colors.white, fontSize=7.5)
    return [_p(x, st) for x in textos]


def generar(inf: dict) -> bytes:
    buf = BytesIO()
    ancho = A4[0] - 30 * mm
    enc = inf["encabezado"]

    def pie(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(GRIS)
        canvas.drawString(15 * mm, 10 * mm, f"{enc['establecimiento']} · Costo de implantación {enc['cultivo']} "
                                             f"{enc['campania']} · Emitido {enc['emitido']}")
        canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Página {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=14 * mm,
                            bottomMargin=16 * mm, title=inf["nombreArchivo"], author=enc["establecimiento"])
    el = []
    titulo = Table([[
        [_p(enc["establecimiento"], ParagraphStyle("e", parent=_b, fontName="Helvetica-Bold", fontSize=9, textColor=colors.white)),
         _p(f"{enc['titulo']} · {enc['cultivo']} {enc['campania']}",
            ParagraphStyle("t", parent=_b, fontName="Helvetica-Bold", fontSize=16, leading=19, textColor=colors.white))],
        [_p("Fecha de corte", ParagraphStyle("x", parent=_chico, textColor=colors.white, alignment=2)),
         _p(enc["fechaCorte"], ParagraphStyle("y", parent=_neg, fontSize=12, textColor=colors.white, alignment=2))],
    ]], colWidths=[ancho - 40 * mm, 40 * mm])
    titulo.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), VERDE), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                                ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    el += [titulo, Spacer(1, 4)]
    datos = [
        ["Superficie", f"{num(enc['superficie'], 1)} ha ({enc['baseSuperficie']})", "Siembra", enc["siembra"] or "Sin sembrar"],
        ["Cotización BNA", f"$ {num(enc['cotizacion'])} ({enc['fechaCotizacion']})" if enc["cotizacion"] else "—",
         "Asegurable", "Sí" if enc["asegurable"] else "No"],
    ]
    t = Table([[_p(a, _chico), _p(b), _p(c, _chico), _p(d)] for a, b, c, d in datos],
              colWidths=[28 * mm, ancho / 2 - 28 * mm, 28 * mm, ancho / 2 - 28 * mm])
    t.setStyle(TableStyle([("LINEBELOW", (0, -1), (-1, -1), 0.6, LINEA)]))
    el.append(t)

    r = inf["resumen"]
    el.append(_p("Resumen", _h2))
    tarjetas = [[_p("Total de implantación", _chico)] + [_p(b["nombre"], _chico) for b in r["bloques"]],
                [_p(usd(r["total"], 0), ParagraphStyle("tt", parent=_neg, fontSize=14, leading=17, textColor=VERDE))]
                + [_p(usd(b["dolares"], 0), ParagraphStyle("tb", parent=_neg, fontSize=11, leading=14)) for b in r["bloques"]],
                [_p(f"{usd(r['totalHa'])} por ha", _neg)] + [_p(f"{usd(b['dolaresHa'])}/ha", _chico) for b in r["bloques"]]]
    t = Table(tarjetas, colWidths=[ancho * 0.31] + [ancho * 0.23] * 3)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (0, -1), VERDE_CLARO), ("BOX", (0, 0), (-1, -1), 0.6, LINEA),
                           ("INNERGRID", (1, 0), (-1, -1), 0.3, LINEA)]))
    el.append(t)
    if r["campaniasReferencia"]:
        el.append(_p(f"Pendiente estimado con las campañas {', '.join(r['campaniasReferencia'])}. "
                     f"{'Incluye' if r['incluyeCondicionales'] else 'No incluye'} labores condicionales.", _chico))

    el.append(_p("Avance contra la plantilla teórica", _h2))
    filas = [_cab(["Etapa", "Momento", "Estado", "Ha hechas", "Ha faltan", "Evidencia", "Hecho", "Pendiente"])]
    for a in inf["avance"]:
        est = ParagraphStyle("es", parent=_neg, fontSize=7.5, textColor=COLOR_ESTADO[a["estado"]])
        filas.append([_p(f"{a['codigo']} {a['etapa']}" + (" (cond.)" if a["tipo"] == "Condicional" else "")),
                      _p(a["momento"], _chico), _p(a["estadoTexto"], est), _p(num(a["haHechas"], 1), _der),
                      _p(num(a["haFaltantes"], 1), _der), _p(a["evidencia"], _chico),
                      _p(usd(a["costoHecho"], 0), _der), _p(usd(a["costoPendiente"], 0), _der)])
    el.append(_tabla(filas, [38 * mm, 17 * mm, 20 * mm, 12 * mm, 12 * mm, ancho - 141 * mm, 21 * mm, 21 * mm]))
    if inf["fueraDePlantilla"]:
        el.append(_p("Pasadas fuera de plantilla (su costo está en lo hecho): " + "; ".join(
            f"Orden {f['orden']} {f['labor']} {f['fecha']}" for f in inf["fueraDePlantilla"]), _chico))

    el.append(_p("Costos por bloque y rubro", _h2))
    filas = [_cab(["Bloque", "Concepto", "Ha", "us$/ha", "us$", "Origen"])]
    for c in inf["costos"]:
        filas.append([_p(c["bloqueNombre"], _chico), _p(c["descripcion"] + ("" if c["suma"] else " (no suma)")),
                      _p(num(c["superficie"], 1), _der), _p(num(c["dolaresHa"]), _der), _p(num(c["dolares"]), _der),
                      _p(c["origen"], _chico)])
    filas.append([_p(""), _p("Total", _neg), _p(""), _p(num(r["totalHa"]), _der), _p(num(r["total"]), _neg), _p("")])
    el.append(_tabla(filas, [24 * mm, 52 * mm, 13 * mm, 17 * mm, 22 * mm, ancho - 128 * mm]))
    for i in inf["informativos"]:
        el.append(_p(f"Informativo: {i['descripcion']} {usd(i['dolares'])}.", _chico))

    if inf["pendiente"]:
        el.append(_p("Detalle del pendiente", _h2))
        filas = [_cab(["Etapa pendiente", "Ha", "us$/ha", "us$", "Campañas de referencia"])]
        for p in inf["pendiente"]:
            refs = "; ".join(f"{x['campania']}: {usd(x['dolaresHa']) if x.get('ocurrio') else 'no se hizo'}"
                             for x in p["referencias"]) or p["origen"]
            filas.append([_p(p["etapa"] + ("" if p["suma"] else " (no suma)")), _p(num(p["superficie"], 1), _der),
                          _p(num(p["dolaresHa"]), _der), _p(num(p["dolares"]), _der), _p(refs, _chico)])
        el.append(_tabla(filas, [55 * mm, 13 * mm, 18 * mm, 22 * mm, ancho - 108 * mm]))

    el.append(KeepTogether([_p("Notas", _h2)] + [_p(f"• {n}", _chico) for n in inf["notas"]]))
    doc.build(el, onFirstPage=pie, onLaterPages=pie)
    return buf.getvalue()
