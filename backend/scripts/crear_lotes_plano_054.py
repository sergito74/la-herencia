"""054: contorno georreferenciado de cada lote (Sergio, 10/12/2026: "usá estos puntos, está dibujado en Google Earth").
Fuente: Dropbox/La Herencia/Planos/LH Plano Lotes.kmz (imagen del plano ubicada con LatLonBox + rotación) y el dibujo
vectorial del mismo plano en Planos/Seguros/Plano Lotes Girasol 26-27.pdf (contornos y nombres).
Verificación: superficies calculadas ≈ las del plano (3B 56,4 vs 54,9 ha) y a 50–160 m de los puntos de los planos de
seguros. Completa dbo.LotesCoordenadas con el centro del contorno solo para los lotes que no tenían. Re-corrible."""
from __future__ import annotations

import json
import math
import re
import sys
import zipfile

import pdfplumber
import pyodbc

sys.path.insert(0, ".")
from src.db.connection import CONNECTION_STRING, _assert_target_is_wc  # noqa: E402
from src.features.vinculos.backup import backup_verificado  # noqa: E402

KMZ = r"C:/Users/Sergio/Dropbox/La Herencia/Planos/LH Plano Lotes.kmz"
PDF = r"C:/Users/Sergio/Dropbox/La Herencia/Planos/Seguros/Plano Lotes Girasol 26-27.pdf"
# Extensión del dibujo en el PDF (puntos) y en la imagen del KMZ (píxeles), para alinear uno con otro.
PDF_CAJA = (154.1663, 684.1903, 68.7441, 397.7245)
IMG_CAJA = (87, 2075, 148, 1383)
DDL = """IF OBJECT_ID('dbo.LotesPlano') IS NULL
CREATE TABLE dbo.LotesPlano (
    Nombre nvarchar(20) NOT NULL PRIMARY KEY,
    Rotulo nvarchar(60) NOT NULL,
    Contorno nvarchar(max) NOT NULL,  -- JSON [[lat, lon], ...]
    Fuente nvarchar(120) NOT NULL, FechaActualizado datetime2 NOT NULL DEFAULT SYSDATETIME())"""


def _kmz():
    z = zipfile.ZipFile(KMZ)
    k = z.read("doc.kml").decode("utf8")
    v = {t: float(re.search(rf"<{t}>(.*?)</{t}>", k).group(1)) for t in ("north", "south", "east", "west", "rotation")}
    from PIL import Image
    import io
    w, h = Image.open(io.BytesIO(z.read("files/Lotes La Herencia.jpg"))).size
    return v, w, h


def _dentro(x, y, pts) -> bool:
    c = False
    for i in range(len(pts)):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % len(pts)]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            c = not c
    return c


def contornos() -> dict[str, dict]:
    g, W, H = _kmz()
    clat, clon = (g["north"] + g["south"]) / 2, (g["east"] + g["west"]) / 2
    k = math.cos(math.radians(clat))
    a = math.radians(g["rotation"])
    X0, X1, Y0, Y1 = PDF_CAJA
    U0, U1, V0, V1 = IMG_CAJA

    def geo(x, y):
        u = U0 + (x - X0) * (U1 - U0) / (X1 - X0)
        v = V0 + (y - Y0) * (V1 - V0) / (Y1 - Y0)
        dx = (g["west"] + u / W * (g["east"] - g["west"]) - clon) * k
        dy = g["north"] - v / H * (g["north"] - g["south"]) - clat
        return (round(clat + dx * math.sin(a) + dy * math.cos(a), 7),
                round(clon + (dx * math.cos(a) - dy * math.sin(a)) / k, 7))

    p = pdfplumber.open(PDF).pages[0]
    nombres, rotulos = [], []
    for w in p.extract_words(extra_attrs=["size"]):
        t = w["text"]
        cx, cy = (w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2
        if w["size"] > 9 and 60 < w["top"] < 420:
            t = t[::2] if len(t) % 2 == 0 and t[::2] == t[1::2] else t
            if t not in ("Girasol", "y", "Lotes", "a", "asegurar"):
                nombres.append((t, cx, cy))
    for linea in p.extract_text_lines():
        if linea["text"].startswith("Lote ") and "Has" in linea["text"]:
            rotulos.append((linea["text"], (linea["x0"] + linea["x1"]) / 2, (linea["top"] + linea["bottom"]) / 2))
    out = {}
    for c in p.curves:
        pts = [(x, y) for x, y in c["pts"]]
        ns = sorted({t for t, x, y in nombres if _dentro(x, y, pts)})
        if not ns:
            continue
        rot = next((t for t, x, y in rotulos if _dentro(x, y, pts)), "Lote " + " y ".join(ns))
        out[" y ".join(ns)] = {"rotulo": rot, "contorno": [geo(x, y) for x, y in pts]}
    return out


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


def main() -> None:
    _assert_target_is_wc()
    cs = contornos()
    print("Contornos:", sorted(cs))
    print("Backup:", backup_verificado("pre_lotes_plano_054"))
    with pyodbc.connect(CONNECTION_STRING) as conn:
        cur = conn.cursor()
        if cur.execute("SELECT DB_NAME()").fetchone()[0] != "WC":
            raise RuntimeError("Solo WC")
        cur.execute(DDL)
        for nombre, d in cs.items():
            cur.execute("MERGE dbo.LotesPlano T USING (SELECT ? AS Nombre) S ON T.Nombre = S.Nombre "
                        "WHEN MATCHED THEN UPDATE SET Rotulo = ?, Contorno = ?, Fuente = ?, FechaActualizado = SYSDATETIME() "
                        "WHEN NOT MATCHED THEN INSERT (Nombre, Rotulo, Contorno, Fuente) VALUES (?, ?, ?, ?);",
                        nombre, d["rotulo"], json.dumps(d["contorno"]), "LH Plano Lotes.kmz",
                        nombre, d["rotulo"], json.dumps(d["contorno"]), "LH Plano Lotes.kmz")
        nuevos = []
        for idl, num in cur.execute("SELECT IdLote, [Numero Lote] FROM dbo.Lotes L WHERE NOT EXISTS "
                                    "(SELECT 1 FROM dbo.LotesCoordenadas C WHERE C.IdLote = L.IdLote)").fetchall():
            p = lote_a_plano(num, list(cs))
            if not p:
                continue
            pts = cs[p]["contorno"]
            la, lo = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
            cur.execute("INSERT INTO dbo.LotesCoordenadas (IdLote, Latitud, Longitud, Fuente) VALUES (?, ?, ?, ?)",
                        idl, la, lo, f"Centro del lote {p} en LH Plano Lotes.kmz")
            nuevos.append(num)
        conn.commit()
        print("Coordenadas agregadas:", nuevos)


if __name__ == "__main__":
    main()
