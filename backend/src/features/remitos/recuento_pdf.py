"""PDF de un recuento físico grabado (por ejemplo el cargado desde el celular) y su copia en
Dropbox/La Herencia/Stocks, junto a los recuentos anteriores ("Recuento Insumos <Mes> <Año>.pdf").

Columnas como la planilla de stock del campo: Tipo · Producto · Principio activo · Unidad ·
Stock (lo que decía el sistema) · Recuento (lo contado) · Diferencia."""

from __future__ import annotations

from datetime import date
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from src.db.connection import fetch_all, fetch_one
from src.features.remitos import recuento, stock_datos
from src.features.remitos.repository import RequiereConfirmacion

CARPETA = Path.home() / "Dropbox" / "La Herencia" / "Stocks"

_MESES = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio", "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
_DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

GRIS = colors.HexColor("#6B6B6B")
LINEA = colors.HexColor("#D9D6CF")
FONDO = colors.HexColor("#F2F0EB")
ROJO = colors.HexColor("#B42318")

_base = ParagraphStyle("base", fontName="Helvetica", fontSize=8.5, leading=10.5)
_neg = ParagraphStyle("neg", parent=_base, fontName="Helvetica-Bold")
_der = ParagraphStyle("der", parent=_base, alignment=2)
_der_rojo = ParagraphStyle("derrojo", parent=_der, textColor=ROJO)
_chico = ParagraphStyle("chico", parent=_base, fontSize=7.5, leading=9, textColor=GRIS)


class ArchivoExistente(RequiereConfirmacion):
    """Ya hay un archivo con ese nombre en la carpeta: hace falta confirmar el reemplazo."""


def _p(texto: str, estilo: ParagraphStyle = _base) -> Paragraph:
    return Paragraph((texto or "").replace("&", "&amp;").replace("<", "&lt;"), estilo)


def _num(v: float) -> str:
    texto = f"{v:,.2f}"
    return texto.replace(",", "§").replace(".", ",").replace("§", ".")


def _cabecera(id_recuento: int) -> dict:
    r = fetch_one("SELECT Fecha AS fecha, Motivo AS motivo, Anulado AS anulado FROM dbo.Stock_Recuentos WHERE IdRecuento = ?", (id_recuento,))
    if r is None:
        raise ValueError(["No existe ese recuento."])
    if r["anulado"]:
        raise ValueError(["El recuento está anulado."])
    r["fecha"] = date.fromisoformat(str(r["fecha"])[:10])
    return r


def nombre_archivo(fecha: date) -> str:
    return f"Recuento Insumos {_MESES[fecha.month - 1]} {fecha.year}.pdf"


def recuento_pdf(id_recuento: int) -> tuple[bytes, str]:
    cab = _cabecera(id_recuento)
    filas = recuento.detalle(id_recuento) or []
    ia = {r["idProducto"]: r["ingredienteActivo"] for r in fetch_all(
        "SELECT d.IdProducto AS idProducto, p.IngredienteActivo AS ingredienteActivo FROM dbo.Stock_Recuentos_Detalle d "
        "LEFT JOIN dbo.vw_ProductosBase p ON p.IdProducto = d.IdProducto WHERE d.IdRecuento = ?", (id_recuento,))}
    unidades = stock_datos.unidades_base()
    filas.sort(key=lambda r: ((r["tipo"] or "").lower(), r["producto"].lower()))

    f = cab["fecha"]
    titulo = Table([[_p("La Herencia - Stock Agroquímicos", ParagraphStyle("t", parent=_neg, fontSize=13, leading=16)),
                     _p(f"{_DIAS[f.weekday()]}, {f.day} de {_MESES[f.month - 1].lower()} de {f.year}", ParagraphStyle("f", parent=_base, fontSize=10, alignment=2))]],
                   colWidths=[120 * mm, 70 * mm])
    titulo.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "BOTTOM"), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0)]))

    datos = [[_p(h, _neg) for h in ("Tipo", "Producto", "Principio activo", "Unidad")] + [_p(h, ParagraphStyle("hd", parent=_neg, alignment=2)) for h in ("Stock", "Recuento", "Diferencia")]]
    for r in filas:
        dif = r["diferencia"]
        datos.append([
            _p(r["tipo"] or ""), _p(r["producto"]), _p(ia.get(r["idProducto"]) or ""), _p(unidades.get(r["idProducto"]) or ""),
            _p(_num(r["sistema"]), _der), _p(_num(r["contado"]), _der),
            _p("—" if dif == 0 else ("+" if dif > 0 else "") + _num(dif), _der_rojo if dif < 0 else _der),
        ])
    tabla = Table(datos, colWidths=[22 * mm, 50 * mm, 48 * mm, 13 * mm, 19 * mm, 19 * mm, 19 * mm], repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), FONDO),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINEA),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
    ]))
    con_dif = sum(1 for r in filas if r["diferencia"] != 0)
    pie = _p(f"{len(filas)} productos contados · {con_dif} con diferencia. Stock: existencia del sistema a la fecha del recuento. "
             "Diferencia: recuento menos stock.", _chico)

    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=10 * mm, rightMargin=10 * mm, topMargin=12 * mm, bottomMargin=12 * mm,
                            title=nombre_archivo(f)[:-4])
    doc.build([titulo, Spacer(1, 5 * mm), tabla, Spacer(1, 4 * mm), pie])
    return buf.getvalue(), nombre_archivo(f)


def guardar_en_stocks(id_recuento: int, reemplazar: bool = False) -> dict:
    contenido, nombre = recuento_pdf(id_recuento)
    destino = CARPETA / nombre
    if destino.exists() and not reemplazar:
        raise ArchivoExistente([f"Ya hay un «{nombre}» en la carpeta Stocks."])
    CARPETA.mkdir(parents=True, exist_ok=True)
    destino.write_bytes(contenido)
    return {"archivo": nombre, "carpeta": "Dropbox › La Herencia › Stocks"}
