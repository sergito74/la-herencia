"""Normalización mecánica a la plantilla (29/12/2026): colores a mano → tokens de la paleta B y
botones principales a mano → medidas estándar (h-8 / h-7). Re-corrible (idempotente)."""
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent / "src"
EXCEPTUADOS = {
    "components/ordenes/FormularioRetiroDocumento.tsx",
    "components/estimador-costos/InformeEstimador.tsx",
    "components/layout/NavHeader.tsx",
    "components/ui/PageHeader.tsx",
    "components/ui/Button.tsx",
}

GRISES = "slate|gray|zinc|neutral|stone"


def color(m: re.Match) -> str:
    pre, prop, fam, tono, alfa = m.group(1) or "", m.group(2), m.group(3), m.group(4), m.group(5) or ""
    t = int(tono) if tono else 500
    if fam == "white":
        nuevo = {"bg": "surface", "text": "white", "border": "surface"}.get(prop, "surface")
        if prop == "text":
            return m.group(0)
    elif fam == "black":
        nuevo = "ink-primary"
    elif re.fullmatch(GRISES, fam):
        if prop == "bg":
            nuevo = "surface-sunken" if t <= 200 else ("border-strong" if t <= 400 else "ink-secondary" if t <= 600 else "ink-primary")
        elif prop in ("border", "divide", "ring"):
            nuevo = "border" if t <= 200 else "border-strong"
        else:
            nuevo = "ink-muted" if t <= 400 else ("ink-secondary" if t <= 600 else "ink-primary")
    else:
        familia = {"red": "danger", "rose": "danger", "pink": "danger",
                   "green": "success", "emerald": "success", "lime": "success", "teal": "success",
                   "amber": "warning", "yellow": "warning", "orange": "warning",
                   "blue": "finance", "sky": "finance", "indigo": "finance", "cyan": "finance",
                   "violet": "finance", "purple": "finance", "fuchsia": "finance"}[fam]
        claro = t <= 200
        if familia == "finance":
            nuevo = "finance-light" if (prop == "bg" and claro) else ("finance/30" if prop in ("border", "ring") and claro else "finance")
        else:
            if prop == "bg":
                nuevo = f"status-{familia}-bg" if claro else f"status-{familia}"
            elif prop in ("border", "ring", "divide"):
                nuevo = f"status-{familia}/40" if claro or t <= 400 else f"status-{familia}"
            else:
                nuevo = f"status-{familia}"
    if "/" in nuevo:
        alfa = ""
    return f"{pre}{prop}-{nuevo}{alfa}"


RX_COLOR = re.compile(
    r"(?<![\w-])((?:hover:|focus:|disabled:|group-hover:)?)(bg|text|border|ring|divide)-"
    r"(white|black|slate|gray|zinc|neutral|stone|red|green|blue|amber|emerald|yellow|orange|indigo|sky|teal|lime|rose|violet|purple|pink|cyan|fuchsia)"
    r"(?:-(\d{2,3}))?(/\d+)?(?![\w-])")

QUITAR = re.compile(r"^(?:p[xy]?-[\d.]+|h-\d+|text-(?:xs|sm|base)|font-(?:medium|semibold)|rounded(?:-\w+)?|inline-flex|flex|items-center|justify-center|gap-[\d.]+|hover:bg-accion-hover|transition-colors|bg-accion|text-white|disabled:opacity-\d+|disabled:cursor-not-allowed)$")


def boton(m: re.Match) -> str:
    q, s = m.group(1), m.group(2)
    if "${" in s:
        return m.group(0)
    clases = s.split()
    if not ("bg-accion" in clases and "text-white" in clases):
        return m.group(0)
    # Solo clases completas de botón (con relleno o alto); los fragmentos de un ternario se dejan.
    if not any(re.match(r"^(?:p[xy]?-[\d.]+|h-\d+)$", c) for c in clases):
        return m.group(0)
    # Botones grandes de celular (min-h / text-base) quedan como están.
    if any(c.startswith("min-h-") or c in ("text-base", "text-lg", "py-3") for c in clases):
        return m.group(0)
    chico = "text-xs" in clases
    resto = [c for c in clases if not QUITAR.match(c)]
    base = ("inline-flex items-center justify-center gap-1.5 rounded-md font-medium bg-accion text-white hover:bg-accion-hover "
            "disabled:cursor-not-allowed disabled:opacity-60 " + ("h-7 px-2.5 text-xs" if chico else "h-8 px-3 text-sm"))
    return q + " ".join([base] + resto).strip() + q


RX_CADENA = re.compile(r"([\"`])([^\"`\n]*)\1")


def main() -> None:
    cambiados = 0
    for f in sorted(RAIZ.rglob("*.tsx")):
        rel = f.relative_to(RAIZ).as_posix()
        if rel in EXCEPTUADOS:
            continue
        s = f.read_text(encoding="utf-8")
        o = s
        s = RX_COLOR.sub(color, s)
        s = RX_CADENA.sub(boton, s)
        if s != o:
            f.write_text(s, encoding="utf-8")
            cambiados += 1
            if "-v" in sys.argv:
                print(rel)
    print("archivos normalizados:", cambiados)


if __name__ == "__main__" and "--segunda" not in sys.argv:
    main()


# --- Segunda pasada (29/12/2026): cabeceras fijas, tablas, botones secundarios y campos ---
def _clases(etiqueta: str, fn, s: str) -> str:
    rx = re.compile(r'(<' + etiqueta + r'\b[^>]*?className=)(\"[^\"]*\"|\{`[^`]*`\})', re.S)
    return rx.sub(lambda m: m.group(1) + fn(m.group(2)), s)


def _sub_clases(cad: str, pares) -> str:
    for a, b in pares:
        cad = re.sub(r'(?<![\w:\-\[])' + a + r'(?![\w\-])', b, cad)
    return cad


def celdas(c: str) -> str:
    return _sub_clases(c, [(r"py-2\.5", "py-2"), (r"py-3", "py-2"), (r"py-2", "py-1.5"), (r"p-2", "px-2 py-1.5")])


def campo(c: str) -> str:
    if "border" not in c or "min-h-" in c or "text-base" in c:
        return c
    return _sub_clases(c, [(r"p-2", "px-2 py-1"), (r"py-2", "py-1"), (r"py-1\.5", "py-1"), (r"rounded-sm", "rounded-md"), (r"rounded", "rounded-md")])


def boton_secundario(c: str) -> str:
    if "bg-accion" in c or "buttonClass" in c or "min-h-" in c or "text-base" in c or "border" not in c:
        return c
    if not re.search(r"(?<![\w:-])p[xy]-", c) or re.search(r"(?<![\w:-])py-0\.5", c):
        return c
    chico = re.search(r"(?<![\w:-])text-xs(?![\w-])", c)
    c = re.sub(r"(?<![\w:\-\[])(?:p[xy]-[\d.]+|h-\d+|rounded(?:-sm|-md)?|text-sm|text-xs)(?![\w\-])", "", c)
    base = "inline-flex h-7 items-center rounded-md px-2.5 text-xs" if chico else "inline-flex h-8 items-center rounded-md px-3 text-sm"
    c = c.replace("inline-flex ", "").replace(" items-center", "")
    q = c[0] + ("`" if c.startswith("{`") else "")
    if c.startswith('"'):
        return '"' + base + " " + " ".join(c[1:-1].split()) + '"'
    return "{`" + base + " " + " ".join(c[2:-2].split()) + "`}"


def segunda_pasada() -> None:
    n = 0
    for f in sorted(RAIZ.rglob("*.tsx")):
        rel = f.relative_to(RAIZ).as_posix()
        if rel in EXCEPTUADOS:
            continue
        s = f.read_text(encoding="utf-8")
        o = s
        s = s.replace("sticky top-[53px]", "sticky top-[45px]").replace("sticky top-16", "sticky top-[45px]")
        s = _clases("th", celdas, s)
        s = _clases("td", celdas, s)
        s = _clases("input", campo, s)
        s = _clases("select", campo, s)
        s = _clases("button", boton_secundario, s)
        if s != o:
            f.write_text(s, encoding="utf-8")
            n += 1
    print("segunda pasada, archivos:", n)


if __name__ == "__main__" and "--segunda" in sys.argv:
    segunda_pasada()
