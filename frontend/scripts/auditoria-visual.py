"""Auditoría visual de la plantilla (29/12/2026): recorre TODAS las pantallas en un navegador real y mide.

Uso:  python scripts/auditoria-visual.py <carpeta_salida> [ancho]
Corre sola, sin ventana: ingresa con el usuario de auditoría «auditoria-ui» (clave en
%LOCALAPPDATA%/LaHerencia/auditoria-ui.json, fuera del repositorio; Sergio pidió automatizarlo, 29/12/2026).
Solo navega (GET): no hace clic en botones ni guarda nada.
Mide por pantalla: alto de la barra global, alto del encabezado, "cromo" (lo que hay antes del primer contenido),
filtros dentro de recuadros, importes partidos en dos líneas, etiquetas en mayúsculas, scroll horizontal.
"""
import json
import os
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = os.environ.get("AUDITORIA_BASE", "http://localhost:3000")
APP = Path(__file__).resolve().parent.parent / "src" / "app"
SALIDA = Path(sys.argv[1])
ANCHO = int(sys.argv[2]) if len(sys.argv) > 2 else 1366
LIMITE_CROMO = 200  # ~190 de la plantilla + tolerancia de redondeo
# Excepciones justificadas (no se miden): pantallas del celular (ancho angosto centrado), el informe para imprimir y el
# simulador (14 pestañas propias debajo de los indicadores, no entran en la fila del título).
EXCEPTUADAS = {
    "/produccion/stock/recuento": "celular", "/ganaderia/stock/recuento": "celular", "/ganaderia/sanidad/aplicar": "celular",
    "/informes/estimador-costos": "informe para imprimir", "/finanzas/simulador": "14 pestañas propias",
}
EXCEPTUADAS_RX = [(r"^/produccion/ordenes/\d+/retiro$", "formulario de retiro para imprimir")]
LIMITE_FORM = 300  # formularios: encabezado + primera sección de datos  # 44 barra + 36 encabezado + 34 filtros + 48 indicadores + separaciones

MEDIR = r"""
() => {
  const r = (e) => e ? e.getBoundingClientRect() : null;
  const nav = document.querySelector('header.sticky');
  const ph = document.querySelector('main header');
  const main = document.querySelector('main') || document.body;
  // primer contenido: tabla, sección de formulario o panel de pestaña con contenido real
  const cands = [...main.querySelectorAll('table, section.rounded-lg, form section, [role=tabpanel] > *, .grid > .rounded-lg, ul > li.rounded-lg, div.rounded-md.border, section.rounded-md, div.border-dashed')]
    .filter(e => r(e).height > (e.matches('div.rounded-md.border') ? 48 : 40) && r(e).top > 0);
  const primero = cands.sort((a, b) => r(a).top - r(b).top)[0];
  // filtros dentro de recuadro: contenedor con borde+fondo cuyo contenido son controles, arriba del primer contenido
  const recuadros = [...main.querySelectorAll('div,form,section')].filter(e => {
    const cs = getComputedStyle(e); const b = r(e);
    if (!primero || b.top >= r(primero).top || b.height > 120 || b.height < 30) return false;
    if (cs.borderTopWidth === '0px' || cs.borderStyle === 'none' || cs.borderTopColor === 'rgba(0, 0, 0, 0)') return false;
    const controles = e.querySelectorAll('input:not([type=checkbox]), select').length;
    return controles > 0 && controles <= 6 && !e.querySelector('table');
  }).map(e => (e.className || '').toString().slice(0, 80));
  // importes partidos: celdas/elementos con "$" cuyo texto ocupa más de una línea
  const partidos = [...main.querySelectorAll('td, span, b, strong, p')].filter(e => {
    const t = (e.innerText || '').trim();
    if (!/^-?(us)?\$ ?-?[\d.]+,\d\d$/.test(t)) return false;
    const rg = document.createRange(); rg.selectNodeContents(e);
    const tops = [...rg.getClientRects()].filter(x => x.width > 0).map(x => x.top);
    return tops.length > 1 && Math.max(...tops) - Math.min(...tops) > 6;
  }).length;
  // celdas cuyo contenido se sale y se pisa con la de al lado
  const desbordes = [...main.querySelectorAll('td, th')].filter(e => {
    const cs = getComputedStyle(e);
    return cs.overflowX === 'visible' && e.scrollWidth > e.clientWidth + 2;
  }).length;
  // fechas sin formatear (aaaa-mm-dd) en texto visible
  const fechasIso = [...main.querySelectorAll('td, p, span, div')].filter(e => e.children.length === 0
    && /^\s*(19|20)\d\d-\d\d-\d\d/.test(e.textContent || '') && !e.closest('[role=dialog]')).length;
  // contenido pegado al borde izquierdo (página sin margen)
  const sinMargen = [...main.querySelectorAll('h1, h2, table, section')].some(e => { const b = r(e); return b.width > 0 && b.left < 6; });
  // margen lateral distinto al resto: el título (o el primer bloque) tiene que empezar a 16 px del borde
  const t0 = main.querySelector('h1, header, nav, table');
  const margenX = t0 ? Math.round(r(t0).left) : null;
  // tablas cortadas a la derecha dentro de su recuadro (obligan a desplazar de costado). Las matrices de períodos
  // (data-matriz, ej. flujo por rubro mes a mes) se desplazan de costado a propósito.
  const tablasCortadas = [...main.querySelectorAll('table:not([data-matriz])')].filter(t => {
    const c = t.parentElement; if (!c) return false;
    return ['auto', 'scroll', 'hidden'].includes(getComputedStyle(c).overflowX) && c.scrollWidth > c.clientWidth + 4;
  }).length;
  // barra de filtros en más de una fila (la plantilla pide una sola, ~34 px). Se mide el alto de la fila de
  // controles de cada formulario arriba del contenido, sin contar el bloque "Más filtros" desplegado.
  const filtrosAltos = [...main.querySelectorAll('form')].filter(f => {
    if (f.closest('[role=dialog]') || f.querySelector('table, textarea')) return false;
    const n = f.querySelectorAll('input:not([type=checkbox]):not([type=hidden]), select').length;
    if (n === 0 || n > 14) return false;
    const b = r(f); if (b.top > 320) return false;
    const filas = new Set([...f.children].filter(c => r(c).height > 0 && !c.matches('.w-full') && (c.matches('input, select, button, label') || c.querySelector('input, select, button'))).map(c => Math.round((r(c).top + r(c).height / 2) / 24)));
    return filas.size > 1;
  }).length;
  // segunda barra de desplazamiento vertical dentro de la página (una sola barra: la de la página)
  // Cabecera fija que tapa el primer renglón (sticky con un desplazamiento que no corresponde a su contenedor).
  const cabeceraTapa = [...document.querySelectorAll('table')].filter(t => {
    const h = t.querySelector('thead'), f = t.querySelector('tbody tr');
    if (!h || !f || getComputedStyle(h).position !== 'sticky') return false;
    return h.getBoundingClientRect().bottom - f.getBoundingClientRect().top > 2;
  }).length;
  const dobleScroll = [...main.querySelectorAll('*')].filter(e => {
    if (e.closest('[role=dialog], [role=listbox], [role=menu], aside')) return false;
    const oy = getComputedStyle(e).overflowY;
    return (oy === 'auto' || oy === 'scroll') && e.scrollHeight > e.clientHeight + 4 && e.clientHeight > 120;
  }).length;
  const mayus = [...main.querySelectorAll('*')].filter(e => getComputedStyle(e).textTransform === 'uppercase' && (e.innerText||'').trim().length > 2).length;
  const textos = [...main.querySelectorAll('p')].filter(e => (e.innerText||'').length > 140 && r(e).height > 40 && !e.closest('table, [role=dialog]')).length;
  return {
    nav: nav ? Math.round(r(nav).height) : null,
    encabezado: ph ? Math.round(r(ph).height) : null,
    cromo: primero ? Math.round(r(primero).top + window.scrollY) : null,
    aviso: [...main.querySelectorAll('[data-aviso]')].reduce((t, e) => t + r(e).height + 6, 0),
    primero: primero ? primero.tagName + '.' + (primero.className||'').toString().slice(0, 40) : null,
    recuadros, partidos, desbordes, fechasIso, sinMargen, margenX, tablasCortadas, filtrosAltos, dobleScroll, cabeceraTapa, mayus, textosLargos: textos,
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


# Pantallas de detalle o edición sin enlace directo: el número de ejemplo sale del listado (primer registro). Si el
# listado viene vacío, se puede pasar la ruta a mano en AUDITORIA_EXTRA (separadas por coma).
LISTADOS = [
    ("/api/compras?page=1", "idCompra", ["/compras/{}"]),
    ("/api/remitos?page=1", "idRemito", ["/produccion/remitos/{}", "/produccion/remitos/{}/editar"]),
    ("/api/ordenes?page=1", "idOrden", ["/produccion/ordenes/{}/retiro"]),
    ("/api/ventas-granos?page=1", "idVenta", ["/ventas/granos/{}/editar"]),
    ("/api/tarjetas-resumenes?page=1", "idResumen", ["/finanzas/tarjetas/resumenes/{}", "/finanzas/tarjetas/resumenes/{}/editar"]),
    ("/api/tarjetas-cuotas?page=1", "idPagoTarjeta", ["/finanzas/tarjetas/compras-en-cuotas/{}"]),
]


def ejemplos_dinamicos(pg) -> list[str]:
    rutas = [r.strip() for r in os.environ.get("AUDITORIA_EXTRA", "").split(",") if r.strip()]
    for url, clave, plantillas in LISTADOS:
        try:
            datos = pg.evaluate("async (u) => { const x = await fetch(u); return x.ok ? await x.json() : null; }", url)
        except Exception:  # noqa: BLE001
            datos = None
        items = (datos or {}).get("items") or []
        if items and items[0].get(clave) is not None:
            rutas += [t.format(items[0][clave]) for t in plantillas]
    return rutas


def main() -> None:
    SALIDA.mkdir(parents=True, exist_ok=True)
    fijas, dinamicas = rutas()
    resultados, enlaces = [], set()
    with sync_playwright() as pw:
        nav = pw.chromium.launch(headless=True, args=[f"--unsafely-treat-insecure-origin-as-secure={BASE}"])
        ctx = nav.new_context(viewport={"width": ANCHO, "height": 800})
        ctx.add_init_script("if(!crypto.randomUUID){crypto.randomUUID=()=>'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g,c=>{const r=Math.random()*16|0;return (c=='x'?r:(r&3|8)).toString(16)})}")
        pg = ctx.new_page()
        cred = json.loads((Path(os.environ["LOCALAPPDATA"]) / "LaHerencia" / "auditoria-ui.json").read_text(encoding="utf-8"))
        pg.goto(BASE + "/login")
        campos = pg.locator("input")
        campos.nth(0).fill(cred["usuario"])
        campos.nth(1).fill(cred["clave"])
        pg.get_by_role("button", name="Ingresar").click()
        try:
            pg.wait_for_url(lambda u: "/login" not in u, timeout=20_000)
        except Exception:  # noqa: BLE001
            sys.exit("No se pudo ingresar con el usuario de auditoría")
        cola = list(fijas) + ejemplos_dinamicos(pg)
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
        nav.close()
    def limite(r):
        return (LIMITE_FORM if re.search(r"/(nueva|nuevo|editar)$", r["ruta"]) else LIMITE_CROMO) + (r.get("aviso") or 0)
    def exceptuada(r):
        return r["ruta"] in EXCEPTUADAS or any(re.match(x, r["ruta"]) for x, _ in EXCEPTUADAS_RX)
    malos = [r for r in resultados if not exceptuada(r) and (
        (r["cromo"] or 0) > limite(r) or r["recuadros"] or r["partidos"] or r["desbordes"] or r["fechasIso"] or r["sinMargen"]
        or (r["margenX"] is not None and not 14 <= r["margenX"] <= 18)
        or (r["nav"] or 0) > 46 or r["scrollX"] or r["tablasCortadas"] or r["dobleScroll"] or r["cabeceraTapa"] or (r["filtrosAltos"] and not re.search(r"/(nueva|nuevo|editar)$", r["ruta"])) or r["mayus"] or r["textosLargos"])]
    (SALIDA / "resultado.json").write_text(json.dumps(resultados, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nPANTALLAS {len(resultados)} · FUERA DE ESPECIFICACIÓN {len(malos)}")
    for r in malos:
        print(f"  {r['ruta']}: cromo={r['cromo']} nav={r['nav']} recuadros={r['recuadros'][:2]} partidos={r["partidos"]} desbordes={r["desbordes"]} iso={r["fechasIso"]} sinMargen={r["sinMargen"]} x={r["margenX"]} cortadas={r["tablasCortadas"]} filtros={r["filtrosAltos"]} scroll2={r["dobleScroll"]} tapa={r["cabeceraTapa"]} "
              f"mayus={r['mayus']} textos={r['textosLargos']} scrollX={r['scrollX']}")
    def patron(d):
        return "^" + re.sub(r"\\\[[^/]+?\\\]", r"[^/]+", re.escape(d)) + "$"
    sin_visitar = [d for d in dinamicas if not any(re.match(patron(d), v) for v in vistos)]
    if sin_visitar:
        print("Sin enlace para visitar:", ", ".join(sin_visitar))


if __name__ == "__main__":
    main()
