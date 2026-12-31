"""Lectura de las órdenes de pulverización que Matías manda por WhatsApp (30/12/2026, Sergio).

Las fotos se guardan en ORDENES_FOTOS. Cada foto es una captura de la solapa "orden pulv LH":
CAMPO | POTRERO | CULTIVO | FECHA | SUP | PRODUCT/LABOR | DOSIS | TOT UNI | Moment
con CAMPO y TOT UNI en amarillo y CULTIVO en naranja.

El texto se reconoce con el lector de Windows (local: nada sale de la PC). Ese lector descarta textos sueltos muy
cortos ("8A", "Sj"), así que el potrero y el cultivo se recortan celda por celda y se leen dentro de una frase
("Potrero numero 8A campo"). Los colores de las celdas marcan dónde empieza y termina cada columna.
Devuelve las mismas filas que leía la planilla de Excel; lo dudoso queda para revisar con la foto a la vista.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import os
import re
import subprocess
import tempfile
from collections import Counter
from datetime import date
from pathlib import Path

ORDENES_FOTOS = Path(r"C:\Users\Sergio\Documents\La Herencia\Agricultura\Produccion Granos y Forrajes\Ordenes fumigaciones")
_SCRIPT = Path(__file__).with_name("ocr_windows.ps1")
_EXT = {".jpg", ".jpeg", ".png", ".bmp"}
_CACHE = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "LaHerencia" / "fotos_matias.json"
_VERSION = 4  # subir si cambia la forma de leer, para que se relean las fotos

_RE_FECHA = re.compile(r"(\d{1,2})/(\d{1,2})/(\d{2,4})")
_RE_NUM = re.compile(r"\d+(?:[.,]\d+)?")
_CULTIVOS_LEIDOS = {"TR": "TR", "GR": "GR", "SJ": "SJ", "SI": "SJ", "S]": "SJ", "MZ": "MZ", "MZ DIF": "MZ DIF", "MZDIF": "MZ DIF",
                    "SORGO": "SORGO", "AV": "AV", "PAST": "PAST", "PI": "PI", "CB": "CB", "SG": "SG"}


# ------------------------------------------------------------------ lector de Windows

def reconocer(imagen: Path) -> list[dict]:
    r = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(_SCRIPT), str(imagen)],
                       capture_output=True, timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError("No se pudo leer la foto " + imagen.name)
    texto = r.stdout.decode("utf-8", "replace").strip()
    return json.loads(texto) if texto else []


def fotos_carpeta(carpeta: Path = ORDENES_FOTOS) -> list[Path]:
    return sorted(p for p in carpeta.iterdir() if p.suffix.lower() in _EXT) if carpeta.exists() else []


# 31/12/2026 (Sergio): las órdenes son fotos que Matías manda al grupo La Herencia; se toman de la copia de WhatsApp.
# Solo desde marzo de 2026 (lo anterior se cargó a mano y no debe crear órdenes).
WHATSAPP_DESDE = date(2026, 3, 1)


def copiar_de_whatsapp(carpeta: Path = ORDENES_FOTOS) -> list[str]:
    """31/12/2026 (Sergio): las fotos del grupo que son órdenes se guardan en la carpeta de órdenes (las demás no).
    No repite una imagen que ya esté en la carpeta. Devuelve los nombres copiados."""
    import shutil
    from datetime import datetime

    from src.features.whatsapp import lectura

    ms = int(datetime.combine(WHATSAPP_DESDE, datetime.min.time()).timestamp() * 1000)
    try:
        enviadas = lectura.imagenes_de("Aramburu", "La Herencia", ms)
    except Exception:  # sin copia de WhatsApp o sin Drive
        return []
    if not enviadas:
        return []
    carpeta.mkdir(parents=True, exist_ok=True)
    hay = {hashlib.sha1(p.read_bytes()).hexdigest() for p in fotos_carpeta(carpeta)}
    copiadas = []
    for fecha, ruta in enviadas:
        if ruta.suffix.lower() not in _EXT:
            continue
        clave = hashlib.sha1(ruta.read_bytes()).hexdigest()
        if clave in hay or not leer_foto(ruta):
            continue
        nombre = f"WhatsApp Image {fecha[:10]} at {fecha[11:16].replace(':', '.')}{ruta.suffix.lower()}"
        destino = carpeta / nombre
        n = 1
        while destino.exists():
            destino = carpeta / f"{Path(nombre).stem} ({n}){ruta.suffix.lower()}"
            n += 1
        shutil.copy2(ruta, destino)
        hay.add(clave)
        copiadas.append(destino.name)
    return copiadas


def fotos(carpeta: Path = ORDENES_FOTOS) -> list[Path]:
    return fotos_carpeta(carpeta)


# ------------------------------------------------------------------ geometría de la tabla

def _clase(c) -> str:
    r, g, b = c[:3]
    if r > 225 and g > 225 and b < 215:
        return "Y"  # amarillo
    if r > 215 and 165 < g < 225 and b < 200 and r - b > 45:
        return "O"  # naranja
    return "W" if min(r, g, b) > 225 else "."


def _franjas(img, y0: int, y1: int) -> list[tuple[str, int, int]]:
    """Tramos de color de un renglón (amarillo, naranja, blanco), de izquierda a derecha."""
    px = img.load()
    out: list[list] = []
    for x in range(img.width):
        cnt = Counter(_clase(px[x, y]) for y in range(y0, y1))
        k = max((k for k in cnt if k != "."), key=lambda k: cnt[k], default=".")
        if out and out[-1][0] == k:
            out[-1][2] = x
        else:
            out.append([k, x, x])
    return [(k, a, b) for k, a, b in out if b - a >= 6 and k != "."]


def _celdas(img, fecha_tok: dict) -> dict | None:
    """Límites x de las celdas del renglón a partir de los colores."""
    y0, y1 = int(fecha_tok["y"]) + 1, int(fecha_tok["y"] + fecha_tok["h"]) - 1
    fr = _franjas(img, y0, y1)
    xf = fecha_tok["x"]
    izq = [f for f in fr if f[1] < xf]
    nar = [f for f in izq if f[0] == "O"]
    ama = [f for f in izq if f[0] == "Y" and (not nar or f[2] < nar[0][1])]
    if not ama:
        return None
    pot = (ama[-1][2] + 2, nar[0][1] - 1 if nar else int(xf) - 4)
    cul = (nar[0][1] + 1, nar[-1][2]) if nar else None
    return {"potrero": pot, "cultivo": cul}


def _renglon_de(palabras: list[dict], ancla: dict) -> list[dict]:
    c = ancla["y"] + ancla["h"] / 2
    return sorted((p for p in palabras if abs(p["y"] + p["h"] / 2 - c) <= max(5, ancla["h"] * 0.6)), key=lambda p: p["x"])


def _tinta(celda):
    """Recorta la celda a lo escrito (sin fondo de color ni bordes), en blanco y negro."""
    from PIL import ImageOps

    c = ImageOps.autocontrast(celda, cutoff=1)
    caja = ImageOps.invert(c.point(lambda v: 0 if v < 150 else 255)).getbbox()
    if not caja:
        return None
    c = c.point(lambda v: 255 if v > 200 else v)  # fondo de color → blanco, la letra queda con sus bordes suaves
    return c.crop((max(caja[0] - 2, 0), max(caja[1] - 2, 0), min(caja[2] + 2, c.width), min(caja[3] + 2, c.height)))


def _leer_celdas(img, recortes: list[tuple[int, int, int, int] | None], prefijo: str) -> list[str]:
    """Varios intentos (tamaño de letra y frase distintos) solo para las celdas que siguen sin leerse."""
    out = [""] * len(recortes)
    for alto, frase in ((56, prefijo), (40, "El " + prefijo.lower()), (72, prefijo), (48, "Dato " + prefijo.lower()), (64, "El " + prefijo.lower())):
        faltan = [i for i, r in enumerate(recortes) if r and not out[i]]
        if not faltan:
            break
        leidos = _leer_celdas_vez(img, [recortes[i] for i in faltan], frase, alto)
        for i, t in zip(faltan, leidos):
            out[i] = t
    return out


def _leer_celdas_vez(img, recortes: list[tuple[int, int, int, int] | None], prefijo: str, ALTO: int = 56,
                     guardar: str | None = None) -> list[str]:
    """Lee celdas cortas armando una imagen con una frase por renglón: '<prefijo> <celda> campo', con la letra
    dibujada del mismo tamaño que la de la celda (el lector de Windows descarta textos sueltos de dos letras)."""
    from PIL import Image, ImageDraw, ImageFont

    out = [""] * len(recortes)
    gris = img.convert("L")
    validos = []
    for i, r in enumerate(recortes):
        if r and r[2] - r[0] > 4:
            t = _tinta(gris.crop((r[0] + 2, r[1] + 2, r[2] - 2, r[3] - 2)))
            if t:
                f = ALTO / max(t.height - 4, 1)
                validos.append((i, t.resize((max(int(t.width * f), 1), max(int(t.height * f), 1)), Image.LANCZOS)))
    for desde in range(0, len(validos), 25):
        tiles = validos[desde:desde + 25]
        alto = max(t.height for _, t in tiles)
        fuente = ImageFont.truetype("arial.ttf", int(ALTO / 0.72))
        d0 = ImageDraw.Draw(Image.new("L", (1, 1)))
        ancho_pre = int(d0.textlength(prefijo + " ", font=fuente))
        espacio = int(d0.textlength(" ", font=fuente))
        W = 40 + ancho_pre + max(t.width for _, t in tiles) + espacio + int(d0.textlength(" campo", font=fuente)) + 40
        paso = alto * 2 + 40
        lienzo = Image.new("L", (W, paso * len(tiles) + 40), 255)
        d = ImageDraw.Draw(lienzo)
        centros = []
        for n, (i, t) in enumerate(tiles):
            y = 20 + n * paso
            base = y + alto  # renglón de base común: la celda apoyada sobre la misma línea que el texto dibujado
            asc = fuente.getbbox("P")[3]
            d.text((20, base - asc), prefijo, font=fuente, fill=0)
            lienzo.paste(t, (20 + ancho_pre, base - t.height + int(t.height - ALTO) // 2))
            d.text((20 + ancho_pre + t.width + espacio, base - asc), "campo", font=fuente, fill=0)
            centros.append((i, base - alto / 2, 20 + ancho_pre - espacio // 2, 20 + ancho_pre + t.width + espacio // 2))
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "celdas.png"
            lienzo.save(ruta)
            if guardar:
                lienzo.save(guardar)
            palabras = reconocer(ruta)
        for i, cy, xa, xb in centros:
            pal = sorted((p for p in palabras if abs(p["y"] + p["h"] / 2 - cy) <= alto
                          and xa < p["x"] + p["w"] / 2 < xb), key=lambda p: p["x"])
            out[i] = " ".join(p["t"] for p in pal).strip()
    return out


# ------------------------------------------------------------------ interpretación de un renglón

def _num(t: str) -> float | None:
    t = t.strip().rstrip(".").replace("O", "0").replace("o", "0")
    return float(t.replace(",", ".")) if _RE_NUM.fullmatch(t) else None


def _unir_numeros(tokens: list[str]) -> list[str]:
    """'4,' '375' → '4,375' (el lector a veces corta un número en dos)."""
    out: list[str] = []
    for t in tokens:
        if out and out[-1].endswith(",") and t.isdigit():
            out[-1] += t
        else:
            out.append(t)
    return out


def _norm_txt(t: str) -> str:
    return re.sub(r"\s+", " ", t.upper()).strip(" .|")


def _fecha(t: str) -> date | None:
    m = _RE_FECHA.fullmatch(t.strip())
    if not m:
        return None
    d, mes, a = map(int, m.groups())
    try:
        return date(a + 2000 if a < 100 else a, mes, d)
    except ValueError:
        return None


_RE_SUP = re.compile(r"\d+[,.]\d")  # la superficie va con un decimal (17,5 · 9,0)
_RE_DOSIS = re.compile(r"\d+[,.]\d\d")  # la dosis siempre va con dos decimales (1,00 · 0,25)


def parte_derecha(tokens: list[str]) -> dict:
    """Pura: superficie, producto, dosis, total y momento de lo que está a la derecha de la fecha.
    Superficie = primer número; dosis = el primer número con dos decimales después del producto; total = lo que sigue."""
    t = _unir_numeros([x.replace("O,", "0,").replace("o,", "0,") for x in tokens])
    sup = _num(t[0]) if t and _RE_SUP.fullmatch(t[0]) else None
    resto = t[1:] if sup is not None else t
    k = next((n for n, x in enumerate(resto) if n > 0 and _RE_DOSIS.fullmatch(x)), None)
    if k is None and resto and _norm_txt(resto[0]) == "PULV":  # la labor: la dosis es siempre 1
        return {"sup": sup, "producto": "PULV", "dosis": 1.0, "total": None, "momento": " ".join(x for x in resto[1:] if _num(x) is None)}
    if k is None:
        return {"sup": sup, "producto": " ".join(resto), "dosis": None, "total": None, "momento": ""}
    producto, dosis, cola = " ".join(resto[:k]), _num(resto[k]), resto[k + 1:]
    total, n = None, 0
    if cola and _num(cola[0].rstrip(",")) is not None:
        txt, n = cola[0], 1
        if txt.endswith(",") or (len(cola) > 1 and re.fullmatch(r"\d{3}", cola[1]) and txt in {"0", "1", "2", "3", "4", "5", "6", "7", "8", "9"}):
            if len(cola) > 1 and cola[1].isdigit():
                txt, n = txt.rstrip(",") + "," + cola[1], 2
        total = _num(txt)
    return {"sup": sup, "producto": producto, "dosis": dosis, "total": total, "momento": " ".join(cola[n:]).strip()}


def _leer_foto(ruta: Path) -> list[dict]:
    from PIL import Image

    img = Image.open(ruta).convert("RGB")
    palabras = reconocer(ruta)
    anclas = sorted((p for p in palabras if _fecha(p["t"])), key=lambda p: p["y"])
    renglones, rec_pot, rec_cul = [], [], []
    for a in anclas:
        celdas = _celdas(img, a)
        y0, y1 = int(a["y"]) - 3, int(a["y"] + a["h"]) + 3
        ren = _renglon_de(palabras, a)
        der = parte_derecha([p["t"] for p in ren if p["x"] > a["x"] + a["w"] / 2])
        renglones.append({"foto": ruta.name, "y": a["y"], "fecha": _fecha(a["t"]).isoformat(), **der})
        rec_pot.append((celdas["potrero"][0], y0, celdas["potrero"][1], y1) if celdas else None)
        rec_cul.append((celdas["cultivo"][0], y0, celdas["cultivo"][1], y1) if celdas and celdas["cultivo"] else None)
    pots = _leer_celdas(img, rec_pot, "Potrero numero") if renglones else []
    culs = _leer_celdas(img, rec_cul, "Cultivo tipo") if renglones else []
    for r, p, c in zip(renglones, pots, culs):
        r["potrero"], r["cultivo"] = p, c
    return renglones


def leer_foto(ruta: Path) -> list[dict]:
    """Renglones crudos de una foto (con memoria: una foto ya leída no se vuelve a leer)."""
    clave = hashlib.sha1(ruta.read_bytes()).hexdigest()
    try:
        cache = json.loads(_CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    if cache.get("version") != _VERSION:
        cache = {"version": _VERSION}
    if clave not in cache:
        cache[clave] = _leer_foto(ruta)
        _CACHE.parent.mkdir(parents=True, exist_ok=True)
        _CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return [{**r, "foto": ruta.name} for r in cache[clave]]  # la misma imagen puede estar con otro nombre


# ------------------------------------------------------------------ corrección con lo conocido

_PARECIDOS = {"8": "B", "B": "8", "I": "1", "L": "1", "|": "1", "1": "I", "O": "0", "0": "O", "Q": "0", "S": "5", "5": "S"}


def corregir_potrero(leido: str, es_valido) -> str | None:
    """Pura: el nombre de potrero válido más cercano a lo leído (8↔B, I↔1, O↔0), o None."""
    t = re.sub(r"[^0-9A-Z/ ]", "", leido.upper().replace("L.", "L").replace("'", "")).strip()
    t = re.sub(r"\s+", " ", t).replace("LONNA", "LOMA").replace("LORNA", "LOMA")
    if not t:
        return None
    variantes = {t}
    for _ in range(3):
        variantes |= {v[:i] + _PARECIDOS[ch] + v[i + 1:] for v in variantes for i, ch in enumerate(v) if ch in _PARECIDOS}
    validos = [v for v in variantes if es_valido(v)]
    if not validos:
        return None
    return min(validos, key=lambda v: (sum(a != b for a, b in zip(v, t)), v))


def corregir_cultivo(leido: str) -> str | None:
    t = re.sub(r"\s+", " ", leido.upper().replace("J", "J")).strip()
    return _CULTIVOS_LEIDOS.get(t) or _CULTIVOS_LEIDOS.get(t.replace(" ", ""))


def corregir_producto(leido: str, conocidos: list[str]) -> str:
    """Pura: nombre del producto de la planilla. La foto corta los nombres largos ('ACEITE VEGETAL METII')."""
    t = re.sub(r"\s+", " ", leido.upper()).strip(" .|")
    if not t:
        return t
    if t in conocidos:
        return t
    cortados = [c for c in conocidos if len(t) >= 10 and c.startswith(t[:-2])]
    if len(cortados) == 1:
        return cortados[0]
    cerca = difflib.get_close_matches(t, conocidos, n=1, cutoff=0.82)
    return cerca[0] if cerca else t


def _momento(t: str) -> str:
    return re.sub(r"\s+", " ", t.replace("Prern", "Prem").replace("Prevn", "Prem").replace("Prcm", "Prem")).strip()


def _cierra(sup: float, dosis: float, total: float) -> bool:
    return abs(sup * dosis - total) <= 0.02 * max(sup * dosis, total)


def armar_filas(crudos: list[dict], es_valido, conocidos: list[str]) -> tuple[list[dict], list[str]]:
    """Pura: renglones crudos de las fotos de una fecha → filas como las de la planilla + avisos de lectura.

    Cada potrero de Matías es un bloque que empieza con PULV. Dentro del bloque el potrero y el cultivo son los mismos:
    se toma lo que más se repite entre lo leído; la superficie se completa solo si es la misma en todo el bloque."""
    avisos: list[str] = []
    filas = []
    for r in crudos:
        filas.append({**r, "producto": corregir_producto(r.get("producto") or "", conocidos),
                      "potrero": corregir_potrero(r.get("potrero") or "", es_valido),
                      "cultivo": corregir_cultivo(r.get("cultivo") or ""), "momento": _momento(r.get("momento") or "")})
    # Bloques: corte en cada PULV, en cada foto nueva y cuando cambia el momento.
    bloques: list[list[dict]] = []
    for f in filas:
        if (not bloques or f["producto"] == "PULV" or f["foto"] != bloques[-1][-1]["foto"]
                or (f["potrero"] and any(g["potrero"] and g["potrero"] != f["potrero"] for g in bloques[-1]))):
            bloques.append([f])
        else:
            bloques[-1].append(f)
    out = []
    for b in bloques:
        for campo in ("potrero", "cultivo", "momento"):
            votos = Counter(f[campo] for f in b if f[campo])
            if votos:
                ganador = votos.most_common(1)[0][0]
                for f in b:
                    f[campo] = ganador
        sups = Counter(f["sup"] for f in b if f["sup"])
        mayor = sups.most_common(1)[0][0] if sups else None
        for f in b:
            if not f["sup"] and len(sups) == 1:
                f["sup"] = mayor
            # Superficie mal leída (17,5 → 11,5): se corrige solo si la del resto del bloque cierra con dosis y total.
            if mayor and f["sup"] != mayor and f["dosis"] and f["total"] and _cierra(mayor, f["dosis"], f["total"]) \
                    and not _cierra(f["sup"], f["dosis"], f["total"]):
                f["sup"] = mayor
            # Dosis no leída: sale del total y la superficie solo si da un número de dos decimales justos.
            if f["dosis"] is None and f["total"] and f["sup"]:
                d = f["total"] / f["sup"]
                if abs(d * 100 - round(d * 100)) < 0.01:
                    f["dosis"] = round(d, 2)
            if not f["potrero"]:
                avisos.append(f"No se pudo leer el potrero de {f['producto'].capitalize() or 'un renglón'} en la foto {f['foto']}.")
                continue
            if f["dosis"] is None or not f["sup"] or not f["producto"]:
                avisos.append(f"No se pudo leer bien el renglón de {f['producto'].capitalize() or 'un producto'} del potrero "
                              f"{f['potrero']} en la foto {f['foto']}.")
                continue
            out.append({"fila": f"{f['foto']}", "potrero": f["potrero"], "cultivo": f["cultivo"] or "", "sup": float(f["sup"]),
                        "producto": f["producto"], "dosis": float(f["dosis"]), "total": float(f["total"] or 0),
                        "momento": f["momento"], "foto": f["foto"]})
    # La misma orden mandada en dos fotos: el renglón idéntico se toma una vez.
    vistos, unicas = set(), []
    for f in out:
        k = (f["potrero"], f["producto"], f["sup"], f["dosis"])
        if k in vistos and any(g["foto"] != f["foto"] and (g["potrero"], g["producto"], g["sup"], g["dosis"]) == k for g in unicas):
            continue
        vistos.add(k)
        unicas.append(f)
    return unicas, list(dict.fromkeys(avisos))
