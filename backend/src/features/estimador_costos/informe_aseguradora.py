"""054: versión para aseguradora (Sergio, 10/12/2026), con el formato del plano usado para cotizar el girasol 26/27
(Dropbox/La Herencia/Planos/Seguros/Plano Lotes Girasol 26-27.pdf): lotes a asegurar, sin datos internos."""
from __future__ import annotations

import math
from datetime import date
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

TITULAR = "Giamigli de Bolívar S.A. · Partido de Bolívar, Buenos Aires · (Lat: 36° 5' 53,52\" S, Long: 60° 50' 15,60\" O)"
REDONDEO_USD_HA = 50  # suma asegurada = costo estimado por ha redondeado hacia arriba (girasol: 387 → 400)


TOPE_REDONDEO = 1.05  # Sergio 10/12/2026: el redondeo no puede superar el costo en más de un 5 %, sin centavos


def suma_asegurada_ha(total_ha: float | None) -> int:
    costo = total_ha or 0
    redondeado = math.ceil(costo / REDONDEO_USD_HA) * REDONDEO_USD_HA
    return int(max(math.ceil(costo), min(redondeado, math.floor(costo * TOPE_REDONDEO))))


def cobertura(cultivo: str) -> str:
    return "Granizo y viento" if cultivo.lower().startswith("girasol") else "Granizo"


def gms(valor: float | None, eje: str) -> str:
    if valor is None:
        return "sin dato"
    v = abs(valor)
    g = int(v)
    m = int((v - g) * 60)
    s = (v - g - m / 60) * 3600
    return f"{g}° {m}'{s:.2f}\"{eje}"


def _ha(v: float) -> str:
    return f"{v:,.1f}".replace(",", "#").replace(".", ",").replace("#", ".").removesuffix(",0") + " ha"


def _usd(v: float) -> str:
    return "USD " + f"{v:,.0f}".replace(",", ".")


def _fecha(f) -> str:
    if isinstance(f, str):
        f = date.fromisoformat(f[:10])
    return f.strftime("%d/%m/%Y") if f else ""


def armar(foto: dict) -> dict:
    sembrado = bool((foto.get("avance") or {}).get("siembra", {}).get("real"))
    por_ha = suma_asegurada_ha(foto.get("totalHa"))
    lotes = [{**l, "fecha": _fecha(l["fechaSiembra"]) if sembrado else "A sembrar"} for l in foto.get("lotes") or []]
    suma_lotes = sum(l["superficie"] for l in lotes)
    total_ha = foto.get("superficie") or suma_lotes
    if suma_lotes and total_ha and abs(suma_lotes - total_ha) > 0.05:
        # Como el plano del girasol 26/27: cada lote prorrateado a la superficie sembrada (20,3 × 70 / 78,1 = 18,2).
        lotes = [{**l, "superficie": round(l["superficie"] * total_ha / suma_lotes, 1)} for l in lotes]
        # El redondeo a un decimal no puede descuadrar el total: la diferencia va al lote más grande.
        dif = round(round(total_ha, 1) - sum(l["superficie"] for l in lotes), 1)
        if dif:
            mayor = max(lotes, key=lambda l: l["superficie"])
            mayor["superficie"] = round(mayor["superficie"] + dif, 1)
    return {"titulo": f"Campo La Herencia — {foto['cultivo']} {foto['campania']}", "lotes": lotes, "porHa": por_ha,
            "cobertura": cobertura(foto["cultivo"]), "totalHa": total_ha, "total": por_ha * total_ha,
            "cultivo": foto["cultivo"],
            "nombreArchivo": f"Plano Lotes {foto['cultivo']} {foto['campania'].replace('/', '-')}"}


EMPRESA = "Giamigli de Bolívar S.A."
CUIT = "30-71211460-2"
UBICACION = "Establecimiento La Herencia · Partido de Bolívar, Buenos Aires · 36° 5' 53,52\" S, 60° 50' 15,60\" O"
NAVY = colors.HexColor("#1F2A44")
VERDE = colors.HexColor("#2E6B4F")
GRIS = colors.HexColor("#6B7280")
LINEA = colors.HexColor("#D6D9E0")
SUAVE = colors.HexColor("#F4F5F7")


def generar(foto: dict) -> bytes:
    from reportlab.platypus import Frame, PageTemplate, BaseDocTemplate

    from src.features.estimador_costos import plano

    a = armar(foto)
    buf = BytesIO()
    W, H = landscape(A4)
    M = 16 * mm
    emitido = date.today().strftime("%d/%m/%Y")

    def marco(c, _doc):
        c.saveState()
        c.setFillColor(VERDE)
        c.rect(0, H - 3 * mm, W, 3 * mm, stroke=0, fill=1)
        c.setFont("Helvetica-Bold", 7.5)
        c.setFillColor(VERDE)
        c.drawString(M, H - 12 * mm, "ESTABLECIMIENTO LA HERENCIA")
        c.setFont("Helvetica", 7.5)
        c.setFillColor(GRIS)
        c.drawRightString(W - M, H - 12 * mm, f"Solicitud de cotización · {emitido}")
        c.restoreState()

    doc = BaseDocTemplate(buf, pagesize=(W, H), title=a["titulo"], author=EMPRESA)
    doc.addPageTemplates([PageTemplate(frames=[Frame(M, 8 * mm, W - 2 * M, H - 25 * mm, 0, 0, 0, 0)], onPage=marco)])

    tit = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=19, leading=23, textColor=NAVY)
    sub = ParagraphStyle("s", fontName="Helvetica", fontSize=9.5, leading=12, textColor=GRIS)
    etq = ParagraphStyle("e", fontName="Helvetica", fontSize=7, leading=9, textColor=GRIS)
    val = ParagraphStyle("v", fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=NAVY)
    h2 = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=9, leading=11, textColor=VERDE)

    # Orden cronológico (como texto, "30/11" quedaba después de "04/12").
    fechas = sorted({l["fecha"] for l in a["lotes"]},
                    key=lambda f: (f[6:], f[3:5], f[:2]) if f[:2].isdigit() else ("9999", f, "")) or ["—"]
    datos_ = [("SUPERFICIE", _ha(a["totalHa"])), ("FECHA DE SIEMBRA", " / ".join(fechas)),
              ("SUMA ASEGURADA POR HA", f"USD {a['porHa']}"), ("SUMA ASEGURADA TOTAL", _usd(a["total"])),
              ("COBERTURA SOLICITADA", a["cobertura"])]
    tarjetas = Table([[[Paragraph(e, etq), Paragraph(v, val)]] for e, v in datos_], colWidths=[62 * mm])
    tarjetas.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -2), 0.5, LINEA), ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("BACKGROUND", (0, 3), (-1, 3), SUAVE), ("LINEBEFORE", (0, 0), (0, -1), 2, VERDE),
    ]))
    # Datos del asegurado en el encabezado (Sergio 10/12/2026: son parte del pedido de cotización).
    campos = [("ASEGURADO", EMPRESA), ("CUIT", CUIT), ("ESTABLECIMIENTO", "La Herencia"),
              ("UBICACIÓN", "Partido de Bolívar, Buenos Aires"), ("COORDENADAS", "36° 5' 53,52\" S · 60° 50' 15,60\" O")]
    dato = ParagraphStyle("d", fontName="Helvetica-Bold", fontSize=10, leading=12.5, textColor=NAVY)
    asegurado = Table([[[Paragraph(e, etq), Paragraph(v, dato)] for e, v in campos]],
                      colWidths=[62 * mm, 40 * mm, 42 * mm, 60 * mm, 61 * mm])
    asegurado.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), SUAVE), ("LINEBEFORE", (1, 0), (-1, -1), 0.5, LINEA),
        ("LINEABOVE", (0, 0), (-1, 0), 1.2, VERDE), ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("LEFTPADDING", (0, 0), (-1, -1), 9), ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    mapa = plano.dibujo([l["lote"] for l in a["lotes"]], a["cultivo"], 185 * mm, 80 * mm)
    arriba = Table([[mapa if mapa is not None else "", tarjetas]], colWidths=[200 * mm, 65 * mm])
    arriba.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))

    filas = [["Lote", "Superficie sembrada", "Cultivo", "Fecha de siembra", "Latitud", "Longitud", "Suma asegurada", "Cobertura"]]
    for l in a["lotes"]:
        filas.append([l["lote"], _ha(l["superficie"]), a["cultivo"], l["fecha"], gms(l["latitud"], "S"),
                      gms(l["longitud"], "O"), f"USD {a['porHa']} / ha", a["cobertura"]])
    filas.append(["Total", _ha(a["totalHa"]), "", "", "", "", _usd(a["total"]), ""])
    t = Table(filas, colWidths=[22 * mm, 36 * mm, 32 * mm, 32 * mm, 33 * mm, 33 * mm, 36 * mm, 41 * mm], repeatRows=1)
    estilo = [
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 7.5), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 0), (-1, 0), NAVY), ("FONT", (0, 1), (-1, -1), "Helvetica", 8.5),
        ("TEXTCOLOR", (0, 1), (-1, -1), NAVY), ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 8.5),
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, NAVY), ("LINEBELOW", (0, 1), (-1, -2), 0.4, LINEA),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("ALIGN", (6, 0), (6, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4.5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4.5), ("LEFTPADDING", (0, 0), (-1, -1), 6), ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]
    estilo += [("BACKGROUND", (0, i), (-1, i), SUAVE) for i in range(2, len(filas) - 1, 2)]
    t.setStyle(TableStyle(estilo))

    doc.build([Paragraph(f"{a['cultivo']} · Campaña {foto['campania']}", tit),
               Paragraph("Lotes a asegurar · Seguro agrícola de costos de implantación", sub), Spacer(1, 3 * mm),
               asegurado, Spacer(1, 3 * mm), arriba, Spacer(1, 4 * mm), Paragraph("DETALLE POR LOTE", h2), Spacer(1, 1.5 * mm), t])
    return buf.getvalue()
