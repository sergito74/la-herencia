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


if __name__ == "__main__":
    main()
