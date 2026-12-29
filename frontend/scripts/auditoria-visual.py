"""Auditoría visual de la plantilla (29/12/2026): recorre TODAS las pantallas en un navegador real y mide.

Uso:  python scripts/auditoria-visual.py <carpeta_salida> [ancho]
Abre una ventana de Chromium con perfil propio; si pide ingresar, el usuario inicia sesión ahí (la clave nunca pasa
por el script). Solo navega (GET): no hace clic en botones ni guarda nada.
Mide por pantalla: alto de la barra global, alto del encabezado, "cromo" (lo que hay antes del primer contenido),
filtros dentro de recuadros, importes partidos en dos líneas, etiquetas en mayúsculas, scroll horizontal.
"""
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://localhost:3000"
APP = Path(__file__).resolve().parent.parent / "src" / "app"
SALIDA = Path(sys.argv[1])
ANCHO = int(sys.argv[2]) if len(sys.argv) > 2 else 1366
LIMITE_CROMO = 190  # 44 barra + 36 encabezado + 34 filtros + 48 indicadores + separaciones

MEDIR = r"""
() => {
  const r = (e) => e ? e.getBoundingClientRect() : null;
  const nav = document.querySelector('header.sticky');
  const ph = document.querySelector('main header');
  const main = document.querySelector('main') || document.body;
  // primer contenido: tabla, sección de formulario o panel de pestaña con contenido real
  const cands = [...main.querySelectorAll('table, section.rounded-lg, form section, [role=tabpanel] > *, .grid > .rounded-lg, ul > li.rounded-lg')]
    .filter(e => r(e).height > 40 && r(e).top > 0);
  const primero = cands.sort((a, b) => r(a).top - r(b).top)[0];
  // filtros dentro de recuadro: contenedor con borde+fondo cuyo contenido son controles, arriba del primer contenido
  const recuadros = [...main.querySelectorAll('div,form,section')].filter(e => {
    const cs = getComputedStyle(e); const b = r(e);
    if (!primero || b.top >= r(primero).top || b.height > 120 || b.height < 30) return false;
    if (cs.borderTopWidth === '0px' || cs.borderStyle === 'none') return false;
    const controles = e.querySelectorAll('input:not([type=checkbox]), select').length;
    return controles > 0 && !e.querySelector('table');
  }).map(e => (e.className || '').toString().slice(0, 80));
  // importes partidos: celdas/elementos con "$" cuyo texto ocupa más de una línea
  const partidos = [...main.querySelectorAll('td, span, b, strong, p')].filter(e => {
    const t = (e.innerText || '').trim();
    if (!/^-?(us)?\$ ?-?[\d.]+,\d\d$/.test(t)) return false;
    const lh = parseFloat(getComputedStyle(e).lineHeight) || 18;
    return r(e).height > lh * 1.6;
  }).length;
  const mayus = [...main.querySelectorAll('*')].filter(e => getComputedStyle(e).textTransform === 'uppercase' && (e.innerText||'').trim().length > 2).length;
  const textos = [...main.querySelectorAll('p')].filter(e => (e.innerText||'').length > 140 && r(e).height > 40 && !e.closest('table, [role=dialog]')).length;
  return {
    nav: nav ? Math.round(r(nav).height) : null,
    encabezado: ph ? Math.round(r(ph).height) : null,
    cromo: primero ? Math.round(r(primero).top + window.scrollY) : null,
    primero: primero ? primero.tagName + '.' + (primero.className||'').toString().slice(0, 40) : null,
    recuadros, partidos, mayus, textosLargos: textos,
    scrollX: document.documentElement.scrollWidth > window.innerWidth + 2,
  };
}
"""


def rutas() -> tuple[list[str], list[str]]:
    fijas, dinamicas = [], []
    for p in sorted(APP.rglob("page.tsx")):
        rel = "/" + p.parent.relative_to(APP).as_posix()
        rel = "/" if rel == "/." else rel
        (dinamicas if "[" in rel else fijas).append(rel)
    return [r for r in fijas if r != "/login"], dinamicas


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    fijas, dinamicas = rutas()
    resultados, enlaces = [], set()
    with sync_playwright() as pw:
        ctx = pw.chromium.launch_persistent_context(str(SALIDA / "perfil"), headless=False,
                                                    viewport={"width": ANCHO, "height": 800})
        pg = ctx.pages[0] if ctx.pages else ctx.new_page()
        pg.goto(BASE + "/")
        if "/login" in pg.url:
            print("ESPERANDO INGRESO: iniciá sesión en la ventana que se abrió…", flush=True)
            pg.wait_for_url(lambda u: "/login" not in u, timeout=900_000)
        cola = list(fijas)
        vistos = set()
        while cola:
            ruta = cola.pop(0)
            if ruta in vistos:
                continue
            vistos.add(ruta)
            try:
                pg.goto(BASE + ruta, wait_until="networkidle", timeout=45_000)
            except Exception:  # noqa: BLE001 — pantallas que nunca quedan quietas: se mide igual
                pass
            pg.wait_for_timeout(600)
            datos = pg.evaluate(MEDIR)
            datos["ruta"] = ruta
            nombre = re.sub(r"[^\w]+", "_", ruta).strip("_") or "inicio"
            pg.screenshot(path=str(SALIDA / f"{nombre}.png"))
            resultados.append(datos)
            for h in pg.eval_on_selector_all("a[href^='/']", "as => as.map(a => a.getAttribute('href'))"):
                enlaces.add(h.split("?")[0].split("#")[0])
            # dinámicas: primer enlace que calce con cada patrón
            for d in dinamicas:
                rx = "^" + re.sub(r"\\\[[^/]+?\\\]", r"[^/]+", re.escape(d)) + "$"
                if d not in vistos and not any(re.match(rx, v) for v in vistos):
                    hit = next((e for e in sorted(enlaces) if re.match(rx, e)), None)
                    if hit:
                        cola.append(hit)
                        vistos.add(d)
            print(f"{ruta}: cromo={datos['cromo']} nav={datos['nav']} recuadros={len(datos['recuadros'])} "
                  f"partidos={datos['partidos']}", flush=True)
        ctx.close()
    malos = [r for r in resultados if (r["cromo"] or 0) > LIMITE_CROMO or r["recuadros"] or r["partidos"]
             or (r["nav"] or 0) > 46 or r["scrollX"] or r["mayus"] or r["textosLargos"]]
    (SALIDA / "resultado.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nPANTALLAS {len(resultados)} · FUERA DE ESPECIFICACIÓN {len(malos)}")
    for r in malos:
        print(f"  {r['ruta']}: cromo={r['cromo']} nav={r['nav']} recuadros={r['recuadros'][:2]} partidos={r['partidos']} "
              f"mayus={r['mayus']} textos={r['textosLargos']} scrollX={r['scrollX']}")
    sin_visitar = [d for d in dinamicas if d not in vistos]
    if sin_visitar:
        print("Sin enlace para visitar:", ", ".join(sin_visitar))


if __name__ == "__main__":
    main()
