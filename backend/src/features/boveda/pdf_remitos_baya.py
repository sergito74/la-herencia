"""PDF de los remitos de Bayá Casal (23/12/2026, pedido de Sergio).

El portal los ofrece en Insumos → Remitida (merrem/), un enlace por renglón. En cada pasada por el portal (solo
lectura) se baja el PDF de cada remito de Bayá que ya está en el sistema y todavía no tiene archivo, se guarda en
Dropbox/Giamigli de Bolivar SA/Remitos/<ejercicio>/ (aparte de las facturas de Compras) y se vincula al remito
(Remitos_Extra.Archivo, el campo «Foto o PDF del remito» del formulario). Nunca pisa un archivo ya vinculado.
"""

from __future__ import annotations

import base64
import logging
import re
from datetime import date, datetime
from pathlib import Path

from src.db.connection import execute_write, fetch_all, fetch_one

log = logging.getLogger(__name__)

BAYA = 226
BASE = "https://extranet.ebayacasal.com.ar/"
CARPETA = Path.home() / "Dropbox" / "Giamigli de Bolivar SA" / "Remitos"


def _ejercicio(d: date) -> str:
    a = d.year if d.month >= 4 else d.year - 1
    return f"04 {a} - 03 {a + 1}"


def ruta_para(nro: str, fecha: date) -> Path:
    return CARPETA / _ejercicio(fecha) / f"{fecha:%Y%m%d}_BayaCasal_REM {nro}.pdf"


def clave(nro: str | None) -> str | None:
    """Punto de venta y número sin ceros ni espacios: «0043- 00040657» y «0043-00040657» son el mismo remito."""
    m = re.fullmatch(r"\s*(\d{1,5})\s*-\s*(\d{1,8})\s*", nro or "")
    return f"{int(m.group(1))}-{int(m.group(2))}" if m else None


def sin_archivo() -> dict[str, dict]:
    """Remitos de Bayá cargados sin archivo vinculado, por número normalizado."""
    return {k: f for f in fetch_all(
        "SELECT r.IdRemito AS id, r.NroRemito AS nro, r.Fecha AS fecha FROM dbo.Remitos r "
        "LEFT JOIN dbo.Remitos_Extra e ON e.IdRemito = r.IdRemito "
        "WHERE r.IdProveedor = ? AND NULLIF(LTRIM(RTRIM(e.Archivo)), '') IS NULL", (BAYA,)) if (k := clave(f["nro"]))}


def enlaces(pagina, desde: date) -> dict[str, str]:
    """Número de remito → enlace del PDF, leídos de Insumos → Remitida (solo consulta, filtro por fecha)."""
    from src.features.boveda.conectores.espera import cargada, ir

    ir(pagina, BASE + "merrem/", timeout=90000)
    if pagina.locator("[name=desde]").count():
        with pagina.expect_navigation(wait_until="load", timeout=120000):
            pagina.evaluate("""([d, h]) => { const x = document.querySelector('[name=desde]'); x.value = d;
                const y = document.querySelector('[name=hasta]'); if (y) y.value = h; x.form.submit(); }""",
                            [desde.isoformat(), date.today().isoformat()])
        cargada(pagina, timeout=90000)
    filas = pagina.eval_on_selector_all("table tbody tr", """e => e.map(r => [...r.querySelectorAll('td, th')].map(c => {
        const a = c.querySelector('a[href*="obtenerPDF"]'); return a ? 'PDF:' + a.getAttribute('href') : c.innerText.trim(); }))""")
    res: dict[str, str] = {}
    for f in filas:
        pdf = next((c[4:] for c in f if c.startswith("PDF:")), None)
        nro = next((c for c in f if re.fullmatch(r"\d{4,5}-\d{8}", c)), None)
        if pdf and nro:
            res.setdefault(clave(nro), pdf)
    return res


def bajar(pagina, href: str) -> bytes:
    html = pagina.context.request.get(BASE + href.replace("../", ""), timeout=120000).body()
    if html[:4] == b"%PDF":
        return html
    m = re.search(rb"data:application/pdf;base64,([A-Za-z0-9+/=\s]+)", html)
    if not m:
        raise ValueError("el portal no devolvió el PDF")
    return base64.b64decode(re.sub(rb"\s", b"", m.group(1)))


def vincular(id_remito: int, ruta: Path) -> None:
    if fetch_one("SELECT 1 AS x FROM dbo.Remitos_Extra WHERE IdRemito = ?", (id_remito,)):
        execute_write("UPDATE dbo.Remitos_Extra SET Archivo = ? WHERE IdRemito = ? AND NULLIF(LTRIM(RTRIM(Archivo)), '') IS NULL",
                      (str(ruta), id_remito))
    else:
        execute_write("INSERT INTO dbo.Remitos_Extra (IdRemito, Archivo) VALUES (?, ?)", (id_remito, str(ruta)))


def sincronizar(pagina) -> dict:
    faltan = sin_archivo()
    if not faltan:
        return {"pdfRemitos": 0}
    fechas = [f["fecha"].date() if isinstance(f["fecha"], datetime) else f["fecha"] for f in faltan.values() if f["fecha"]]
    desde = max(min(fechas, default=date.today()), date(date.today().year - 10, 1, 1))
    links = enlaces(pagina, desde)
    guardados = 0
    for nro, rem in faltan.items():
        href = links.get(nro)
        if not href:
            continue
        try:
            fecha = rem["fecha"].date() if isinstance(rem["fecha"], datetime) else rem["fecha"]
            ruta = ruta_para(rem["nro"].replace(" ", ""), fecha)
            if not ruta.exists():
                ruta.parent.mkdir(parents=True, exist_ok=True)
                ruta.write_bytes(bajar(pagina, href))
            vincular(rem["id"], ruta)
            guardados += 1
        except Exception:
            log.exception("Remitos Bayá: no se pudo guardar el PDF del remito %s", nro)
    return {"pdfRemitos": guardados}
