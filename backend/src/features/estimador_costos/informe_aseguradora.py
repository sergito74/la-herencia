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
    return {"titulo": f"Campo La Herencia — {foto['cultivo']} {foto['campania']}", "lotes": lotes, "porHa": por_ha,
            "cobertura": cobertura(foto["cultivo"]), "totalHa": total_ha, "total": por_ha * total_ha,
            "cultivo": foto["cultivo"],
            "nombreArchivo": f"Plano Lotes {foto['cultivo']} {foto['campania'].replace('/', '-')}"}


def generar(foto: dict) -> bytes:
    a = armar(foto)
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=10 * mm, bottomMargin=8 * mm, title=a["titulo"])
    tit = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=18, alignment=1, textColor=colors.HexColor("#1F2A44"))
    sub = ParagraphStyle("s", fontName="Helvetica", fontSize=10, alignment=1)
    h2 = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=13, alignment=1, textColor=colors.HexColor("#1F2A44"))
    filas = [["Lote", "Superficie sembrada", "Cultivo", "Fecha de siembra", "Latitud", "Longitud", "Suma asegurada", "Cobertura"]]
    for l in a["lotes"]:
        filas.append([l["lote"], _ha(l["superficie"]), a["cultivo"], l["fecha"], gms(l["latitud"], "S"),
                      gms(l["longitud"], "O"), f"USD {a['porHa']} / ha", a["cobertura"]])
    filas.append(["Total", _ha(a["totalHa"]), "", "", "", "", _usd(a["total"]), ""])
    t = Table(filas, colWidths=[20 * mm, 36 * mm, 28 * mm, 32 * mm, 32 * mm, 32 * mm, 34 * mm, 34 * mm], repeatRows=1)
    t.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 9), ("FONT", (0, 1), (-1, -1), "Helvetica", 9),
        ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#FFE38A")),
        ("GRID", (0, 0), (-1, -1), 0.6, colors.HexColor("#1F2A44")),
        ("ALIGN", (1, 1), (1, -1), "RIGHT"), ("ALIGN", (6, 1), (6, -1), "RIGHT"), ("ALIGN", (0, 0), (-1, 0), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    from src.features.estimador_costos import plano
    mapa = plano.dibujo([l["lote"] for l in a["lotes"]], a["cultivo"], 220 * mm, 92 * mm)
    cuerpo = [Paragraph(a["titulo"], tit), Spacer(1, 3 * mm), Paragraph(TITULAR, sub), Spacer(1, 4 * mm)]
    if mapa is not None:
        mapa.hAlign = "CENTER"
        cuerpo += [mapa, Spacer(1, 4 * mm)]
    else:
        cuerpo.append(Spacer(1, 8 * mm))
    doc.build(cuerpo + [Paragraph("Lotes a asegurar", h2), Spacer(1, 3 * mm), t])
    return buf.getvalue()
