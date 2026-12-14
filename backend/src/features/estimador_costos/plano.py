"""054: plano del campo para la versión para aseguradora, desde dbo.LotesPlano (contornos georreferenciados con
Planos/LH Plano Lotes.kmz; ver backend/scripts/crear_lotes_plano_054.py)."""
from __future__ import annotations

import json
import math

from reportlab.graphics.shapes import Drawing, Polygon, String
from reportlab.lib import colors

from src.db.connection import fetch_all

ROTACION_KMZ = 46.75373086881531  # rotación del plano en Google Earth: se deshace para dibujarlo como el plano en papel
NARANJA = colors.HexColor("#E9B949")
FONDO = colors.HexColor("#F6F5F1")
BORDE = colors.HexColor("#8C96A8")
TINTA = colors.HexColor("#1F2A44")


def lote_a_plano(numero: str, planos: list[str]) -> str | None:
    """Lote del sistema → contorno del plano (subdivisiones al lote madre: 3AL → 3A, 10B1 → 10, 1B → 1B1)."""
    n = numero.upper()
    for p in planos:
        if n in p.split(" y "):
            return p
    if n.startswith("1B"):
        return "1B1"
    cand = [p for p in planos if " y " not in p and n.startswith(p)]
    return max(cand, key=len) if cand else None


def cargar() -> dict[str, dict]:
    return {r["Nombre"]: {"rotulo": r["Rotulo"], "contorno": json.loads(r["Contorno"])}
            for r in fetch_all("SELECT Nombre, Rotulo, Contorno FROM dbo.LotesPlano")}


def dibujo(lotes: list[str], cultivo: str, ancho: float, alto: float, planos: dict | None = None) -> Drawing | None:
    planos = planos if planos is not None else cargar()
    if not planos:
        return None
    # Lote dividido en loma y bajo (3A → 3AL y 3AB, 14/12/2026): se dibujan las partes, no el lote madre; el lote
    # madre marcado (campañas sin división) marca las dos partes.
    divididos = {n: [n + "L", n + "B"] for n in planos if n + "L" in planos and n + "B" in planos}
    planos = {n: v for n, v in planos.items() if n not in divididos}
    marcados: dict[str, list[str]] = {}
    for l in lotes:
        p = lote_a_plano(l, list(planos) + list(divididos))
        for q in divididos.get(p, [p] if p else []):
            marcados.setdefault(q, []).append(l)
    todos = [pt for d in planos.values() for pt in d["contorno"]]
    clat = sum(a for a, _ in todos) / len(todos)
    clon = sum(b for _, b in todos) / len(todos)
    k = math.cos(math.radians(clat))
    a = math.radians(-ROTACION_KMZ)

    def xy(lat, lon):
        dx, dy = (lon - clon) * k, lat - clat
        return dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a)

    proy = {n: [xy(*pt) for pt in d["contorno"]] for n, d in planos.items()}
    xs = [x for v in proy.values() for x, _ in v]
    ys = [y for v in proy.values() for _, y in v]
    esc = min(ancho / (max(xs) - min(xs)), alto / (max(ys) - min(ys)))
    ox = (ancho - (max(xs) - min(xs)) * esc) / 2
    oy = (alto - (max(ys) - min(ys)) * esc) / 2

    def pt(x, y):
        return ox + (x - min(xs)) * esc, oy + (y - min(ys)) * esc

    d = Drawing(ancho, alto)
    for n, v in proy.items():
        pts = [c for x, y in v for c in pt(x, y)]
        d.add(Polygon(pts, fillColor=NARANJA if n in marcados else FONDO, strokeColor=TINTA if n in marcados else BORDE,
                      strokeWidth=0.9 if n in marcados else 0.5))
    for n, v in proy.items():
        cx = sum(pt(x, y)[0] for x, y in v) / len(v)
        cy = sum(pt(x, y)[1] for x, y in v) / len(v)
        nombre = " y ".join(marcados[n]) if n in marcados else n
        d.add(String(cx, cy, nombre, fontName="Helvetica-Bold" if n in marcados else "Helvetica",
                     fontSize=10 if n in marcados else 7.5, fillColor=TINTA if n in marcados else BORDE, textAnchor="middle"))
        if n in marcados:
            d.add(String(cx, cy - 9, cultivo, fontName="Helvetica", fontSize=6.5, fillColor=TINTA, textAnchor="middle"))
    return d
