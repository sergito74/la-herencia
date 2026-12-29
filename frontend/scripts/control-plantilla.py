"""Control automático de la plantilla minimalista (paleta B, 29/12/2026).

Recorre frontend/src y lista todo lo que no cumple el criterio. Uso:
    python scripts/control-plantilla.py            # resumen por archivo
    python scripts/control-plantilla.py -v         # con cada línea
Sale con código 1 si hay incumplimientos (salvo los archivos exceptuados).
"""
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent / "src"

# Documentos imprimibles y componentes base que definen el propio estilo.
EXCEPTUADOS = {
    "components/ordenes/FormularioRetiroDocumento.tsx",
    "components/ui/PageHeader.tsx",
    "components/ui/Tabs.tsx",
    "components/ui/Button.tsx",
    "components/layout/NavHeader.tsx",
    "app/login/page.tsx",
    "components/layout/GuardiaMovil.tsx",
    "lib/cultivos.ts",  # código de colores de cultivos (12/11/2026), a propósito
    "components/estimador-costos/InformeEstimador.tsx",
}

COLORES = r"(?:black|slate|gray|zinc|neutral|stone|red|green|blue|amber|emerald|yellow|orange|indigo|sky|teal|lime|rose|violet|purple|pink|cyan|fuchsia)"
REGLAS = [
    ("h1 propio (usar PageHeader)", re.compile(r"<h1\b")),
    ("título grande text-xl/2xl/3xl", re.compile(r"(?<![:\w-])text-(?:xl|2xl|3xl|4xl)\b")),
    ("BackLink en fila aparte (usar volver)", re.compile(r"\bBackLink\b")),
    ("color a mano fuera de la paleta", re.compile(rf"(?<![\w-])(?:hover:|focus:)?(?:(?:bg|border|ring|divide|from|to)-white|(?:bg|text|border|ring|divide|from|to)-{COLORES})(?:-\d{{2,3}})?(?:/\d+)?\b")),
    ("sombra en tarjeta (solo menús/modales)", re.compile(r"(?<![\w-])shadow(?:-sm|-md)?(?=[\s\"`])")),
    ("margen grande (máx. 12px entre bloques)", re.compile(r"(?<![\w-])(?:mt|mb|my|pt|pb|py)-(?:5|6|7|8|10|12|16)\b")),
    ("relleno grande (máx. p-4)", re.compile(r"(?<![\w-])p-(?:5|6|7|8|10|12)\b")),
    ("separación grande (máx. space-y-3/gap-4)", re.compile(r"(?<![\w-])(?:space-y|gap|gap-y)-(?:5|6|7|8|10|12)\b")),
    ("pestañas a mano (usar Tabs o SubNav en PageHeader)", re.compile(r"rounded px-3 py-1\.5 text-sm \$\{|\? \"bg-accion text-white\"|\"bg-accion text-white\" :")),
    ("botón principal fuera de medida (h-8/h-7)", re.compile(r"[\"`](?=[^\"`]*\bbg-accion\b)(?=[^\"`]*\bp[xy]-)(?![^\"`]*\b(?:h-8|h-7|min-h-\[|py-3)\b)[^\"`]*[\"`]")),
    ("radio fuera de escala (rounded-2xl/3xl)", re.compile(r"\brounded-(?:2xl|3xl)\b")),
    ("etiqueta en mayúsculas (uppercase)", re.compile(r"(?<![:-])\buppercase\b")),
    ("botón secundario azul (usar borde neutro)", re.compile(r"\brounded(?:-sm)? border border-finance px-[234] (?:py-[0-9.]+ )?text-(?:sm|xs) text-finance")),
    ("cabecera fija desalineada (top-[53px]/top-16)", re.compile(r"\btop-(?:\[53px\]|16)\b")),
]


VALIDOS = {"surface", "surface-sunken", "border", "border-strong", "ink-primary", "ink-secondary", "ink-muted", "accion",
           "accion-hover", "nav", "nav-item", "nav-activo", "nav-borde", "agro", "agro-light", "livestock", "livestock-light",
           "finance", "finance-light", "background", "status-success", "status-success-bg", "status-warning",
           "status-warning-bg", "status-danger", "status-danger-bg", "status-neutral", "status-neutral-bg", "white",
           "transparent", "current", "inherit", "black"}
RX_TOKEN = re.compile(r"(?<![\w\[-])(?:[a-z-]+:)*(bg|text|border-[lrtbxy]|border|ring|divide)-([a-z][a-z-]*?)(?:/\d+)?(?![\w-])")
NO_COLOR = re.compile(r"^(?:xs|sm|base|lg|xl|\dxl|left|right|center|justify|wrap|nowrap|ellipsis|clip|balance|pretty|collapse|separate|"
                      r"solid|dashed|dotted|double|none|inset|cover|contain|no-repeat|fixed|spacing|gradient-to-[a-z]+|[trblxy]|offset)$")


def tokens_invalidos(linea: str) -> list[str]:
    malos = []
    for m in RX_TOKEN.finditer(linea):
        v = m.group(2)
        if v in VALIDOS or NO_COLOR.match(v) or re.match(r"^(?:[trblxy]-)?\d", v) or v.startswith(("spacing", "opacity")):
            continue
        malos.append(m.group(0))
    return malos


def main() -> int:
    detalle = "-v" in sys.argv
    total = 0
    por_regla: dict[str, int] = {}
    for f in sorted([*RAIZ.rglob("*.tsx"), *RAIZ.rglob("*.ts")]):
        rel = f.relative_to(RAIZ).as_posix()
        if rel in EXCEPTUADOS or rel.endswith(".test.tsx"):
            continue
        hallazgos = []
        for n, linea in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if "<h1" in linea and ("sr-only" in linea or "print:" in linea):
                continue
            if tokens_invalidos(linea) and not linea.lstrip().startswith(("//", "*", "/*")):
                hallazgos.append((n, "color inexistente en la paleta", ", ".join(tokens_invalidos(linea))))
            for nombre, rx in REGLAS:
                if nombre.startswith("sombra") and re.search(r"absolute|fixed|role=\"dialog\"|Flotante|shadow-lg", linea):
                    continue
                if rx.search(linea):
                    hallazgos.append((n, nombre, linea.strip()[:110]))
        if hallazgos:
            print(f"{rel}: {len(hallazgos)}")
            for n, nombre, txt in hallazgos:
                por_regla[nombre] = por_regla.get(nombre, 0) + 1
                if detalle:
                    print(f"   {n}: [{nombre}] {txt}")
            total += len(hallazgos)
    print("\nPor regla:")
    for k, v in sorted(por_regla.items(), key=lambda x: -x[1]):
        print(f"  {v:4d}  {k}")
    print(f"TOTAL {total}")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())
