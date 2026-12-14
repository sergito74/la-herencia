"""Gastos sin factura de la carpeta "Gastos X" (Sergio, 14/12/2026): Compras/<ejercicio>/Gastos X/AAAAMMDD_Proveedor.ext.

- El proveedor sale del nombre del archivo ("VaninaSilva" = contacto "Vanina Silva") y la fecha, de su prefijo.
- El importe, de la planilla leída con el OCR de Windows. Formato conocido: honorarios de administración = sueldo del
  peón único del período × porcentaje (Vanina Silva). El total resaltado no lo lee el OCR: se calcula.
- La imputación (centro de costos, rubro, destino, campaña) copia la del último gasto X del mismo proveedor; la
  descripción, "Honorarios <primer mes del período> <año>", como los cargados a mano.
- Lo que no se reconoce queda para cargar a mano en la lista de documentos nuevos; nunca se adivina.
"""

from __future__ import annotations

import hashlib
import logging
import os
import re
import subprocess
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from src.db.connection import fetch_all, fetch_one

log = logging.getLogger(__name__)

CARPETA = "Gastos X"
EXTENSIONES = (".jpg", ".jpeg", ".png", ".pdf")
_NOMBRE = re.compile(r"^(\d{8})_([^_]+)(?:_(.+))?$")  # AAAAMMDD_Proveedor[_Socio-Cuenta]
_PERIODO = re.compile(r"SALARIO\s+PE[OÓ]N\s+[UÚ]NICO\s+([A-ZÁÉÍÓÚ]+)\s*[-–]\s*([A-ZÁÉÍÓÚ]+)", re.I)
_IMPORTE = re.compile(r"\$\s*([\d.]+,\d{2})")
_PORCENTAJE = re.compile(r"PORCENTAJE\s*%?\s*\n?\s*([\d]+,\d{1,2})", re.I)


@dataclass
class GastoX:
    fecha: date
    id_contacto: int | None
    total: Decimal | None
    descripcion: str | None
    motivo: str | None = None
    pagador: str | None = None  # "Sergio-ICBC" del nombre del archivo: quién pagó y desde qué cuenta


def _norm(t: str) -> str:
    return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower().replace(" ", "")


def _monto(t: str) -> Decimal:
    return Decimal(t.replace(".", "").replace(",", "."))


def contacto_de_nombre(nombre: str) -> int | None:
    """'VaninaSilva' → contacto cuya razón social, sin espacios ni acentos, es esa. Ambiguo o inexistente: None."""
    clave = _norm(nombre)
    filas = [f for f in fetch_all("SELECT IdContacto AS id, [Razon Social] AS r FROM dbo.Contactos WHERE [Razon Social] IS NOT NULL")
             if _norm(f["r"]) == clave]
    return filas[0]["id"] if len(filas) == 1 else None


def leer_planilla(texto: str) -> tuple[Decimal, str] | None:
    """Honorarios = sueldo del período × porcentaje. Devuelve (total, primer mes del período) o None."""
    periodo, base, pct = _PERIODO.search(texto), _IMPORTE.search(texto), _PORCENTAJE.search(texto)
    if not ("HONORARIOS" in texto.upper() and periodo and base and pct):
        return None
    total = (_monto(base.group(1)) * _monto(pct.group(1)) / 100).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return total, periodo.group(1).lower()


def _ocr(path: Path) -> str:
    windows = os.environ.get("SystemRoot")
    if not windows:
        raise ValueError("El reconocimiento de texto requiere Windows.")
    imagen = path
    if path.suffix.lower() == ".pdf":
        import tempfile

        import pypdfium2 as pdfium
        tmp = Path(tempfile.mkdtemp(prefix="gastos-x-")) / "pagina.png"
        with pdfium.PdfDocument(path.read_bytes()) as doc:
            doc[0].render(scale=3).to_pil().save(tmp)
        imagen = tmp
    script = Path(__file__).with_name("ocr_recibo.ps1")
    r = subprocess.run([str(Path(windows) / "System32/WindowsPowerShell/v1.0/powershell.exe"), "-NoProfile",
                        "-NonInteractive", "-File", str(script), str(imagen)],
                       capture_output=True, encoding="utf-8", timeout=30, check=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return r.stdout


def leer(path: Path, texto: str | None = None) -> GastoX | None:
    m = _NOMBRE.match(path.stem)
    if not m:
        return None
    fecha = datetime.strptime(m.group(1), "%Y%m%d").date()
    pagador = m.group(3)
    id_contacto = contacto_de_nombre(m.group(2))
    if id_contacto is None:
        return GastoX(fecha, None, None, None, f"No hay un contacto que se llame '{m.group(2)}'")
    try:
        texto = texto if texto is not None else _ocr(path)
    except Exception:
        log.exception("Gastos X: no se pudo leer %s", path.name)
        return GastoX(fecha, id_contacto, None, None, "No se pudo leer la imagen")
    leido = leer_planilla(texto)
    if not leido:
        return GastoX(fecha, id_contacto, None, None, "Formato de gasto sin factura no reconocido: cargar a mano")
    total, mes = leido
    anio = fecha.year - 1 if mes == "diciembre" and fecha.month == 1 else fecha.year
    return GastoX(fecha, id_contacto, total, f"Honorarios {mes} {anio}", pagador=pagador)


def _modelo(id_contacto: int) -> dict | None:
    """Imputación del último gasto X (sin factura) del proveedor."""
    return fetch_one(
        "SELECT TOP 1 d.IdCentroCostos AS cc, d.IdRubro AS rubro, d.IdDestino AS destino, d.[Campaña] AS campania "
        "FROM dbo.Compras c JOIN dbo.Det_Compras d ON d.IdCompra = c.IdDeuda "
        "WHERE c.IdContacto = ? AND c.Tipo = 'X' ORDER BY c.Fecha DESC, c.IdDeuda DESC", (id_contacto,))


def ya_cargado(g: GastoX) -> int | None:
    f = fetch_one("SELECT TOP 1 c.IdDeuda AS id FROM dbo.Compras c JOIN dbo.Det_Compras d ON d.IdCompra = c.IdDeuda "
                  "WHERE c.IdContacto = ? AND c.Tipo = 'X' AND d.[Producto/Servicio] = ?", (g.id_contacto, g.descripcion))
    return f["id"] if f else None


def cargar(g: GastoX, ruta: str) -> int | None:
    """Alta en Compras como los cargados a mano (X, S/D, sin IVA). Sin modelo de imputación: None (a mano)."""
    from src.features.compras import repository as compras

    m = _modelo(g.id_contacto)
    if not m:
        return None
    cab = {"idContacto": g.id_contacto, "fecha": g.fecha.isoformat(), "tipo": "X", "tipoDocumento": "Factura",
           "numeroDocumento": "S/D", "moneda": "Pesos", "tipoDeCambio": 1.0, "ajustaTipoCambio": False,
           "documentoOriginal": ruta}
    for campo in compras.CAMPOS_IMPORTE_CABECERA:
        cab.setdefault(campo, 0.0)
    linea = {"productoServicio": g.descripcion[:50], "cantidad": 1.0, "precioUnitario": float(g.total), "iva": 0.0,
             "unidad": "UNIDAD", "idCentroCosto": m["cc"], "idDestino": m["destino"], "idRubro": m["rubro"],
             "campaña": m["campania"] or "No Aplica", "ajusteFinanciero": False}
    return compras.create_compra(cab, [linea], [])


def pagador(texto: str | None) -> tuple[int, str] | None:
    """'Sergio-ICBC' → (socio, cuenta), con la cuenta tal como figura en los medios de ese socio. El socio paga a veces
    uno y a veces otro (Sergio 14/12/2026): sin indicación en el nombre del archivo no se supone nada."""
    from src.features.cuentas_socios import repository as socios

    if not texto or "-" not in texto:
        return None
    nombre, cuenta = (x.strip() for x in texto.split("-", 1))
    socio = next((f["id"] for f in fetch_all("SELECT IdSocio AS id, Nombre AS n FROM dbo.Socios")
                  if _norm(f["n"]) == _norm(nombre)), None)
    if socio is None:
        return None
    medios = socios.medios_de(socio)
    medio = next((m for m in medios if _norm(m) == _norm(cuenta)), None)
    if medio is None:  # "Galicia" = "Banco Galicia", "Efectivo" = "Efectivo del socio", si hay una sola que coincide
        parecidas = [m for m in medios if _norm(cuenta) and _norm(cuenta) in _norm(m)]
        medio = parecidas[0] if len(parecidas) == 1 else None
    return (socio, medio) if medio else None


def registrar_pago(g: GastoX, id_compra: int) -> int | None:
    """Pago por socio cuando el nombre del archivo dice quién pagó y desde qué cuenta (…_Sergio-ICBC.jpeg), con la
    fecha del archivo, aplicado al comprobante. Sin esa indicación: None (se registra a mano)."""
    from src.features.cuentas_socios import repository as socios

    quien = pagador(g.pagador)
    if not quien:
        return None
    mov = socios.registrar_pago_proveedor(
        quien[0], g.id_contacto, float(g.total), g.fecha, quien[1], g.descripcion, "sistema (Gastos X)",
        [{"tipoDocumento": "CompraDeuda", "idDocumento": id_compra, "importe": float(g.total)}])
    return mov.get("idMovimiento")


def procesar(id_corrida: int | None, path: Path) -> str | None:
    """Un archivo de Gastos X no vinculado: lo carga o lo deja para cargar a mano. Devuelve el estado."""
    from src.features.documentos_nuevos import repository

    contenido = path.read_bytes()
    sha = hashlib.sha256(contenido).hexdigest()
    if repository.existente(sha):
        return None
    g = leer(path)
    if g is None:
        return None
    ya = ya_cargado(g) if g.total is not None else None
    if ya:  # ese período ya está cargado (a mano, con otro archivo)
        estado, motivo, id_registro = "ya_estaba", None, ya
    else:
        id_registro = cargar(g, str(path)) if g.total is not None else None
        estado = "cargado_solo" if id_registro else "para_cargar"
        motivo = g.motivo or (None if id_registro else "Gasto sin factura sin un gasto X anterior del proveedor: cargar a mano")
        if id_registro:
            try:
                if registrar_pago(g, id_registro) is None:
                    motivo = ("Cargado; falta registrar el pago por socio (el nombre del archivo no dice quién pagó "
                              "ni desde qué cuenta, ej. _Sergio-ICBC)")
            except Exception:
                log.exception("Gastos X: no se pudo registrar el pago por socio de %s", path.name)
                motivo = "Cargado; no se pudo registrar el pago por socio: registrarlo a mano"
    repository.registrar_documento({
        "idRutinaCorrida": id_corrida, "mailEntryId": None, "mailRemitente": "Carpeta local (Dropbox)",
        "mailAsunto": path.name, "mailRecibido": datetime.fromtimestamp(path.stat().st_mtime), "origen": "mail",
        "sha256": sha, "ruta": str(path), "tipo": "factura", "modulo": "compras", "idContacto": g.id_contacto,
        "fecha": g.fecha, "numero": "S/D", "total": float(g.total) if g.total is not None else None,
        "estado": estado, "motivo": motivo, "idRegistro": id_registro})
    return estado
