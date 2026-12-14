"""Validate and preview bank/tarjeta Excel summaries in memory (FR-007/008/009).

Never persists anything in SQL Server or on disk — parses the uploaded
bytes, validates the header shape against the two known real formats
(BNA `.xls`, Galicia `.xlsx`), and returns a preview. Confirmed against
real files on 2026-09-16 (see research.md/data-model.md): BNA has 5
metadata rows before the real header (row 6) and amounts as Argentine-
formatted text; Galicia has a plain header on row 1 of the `Movimientos`
sheet. Neither format carries a structured contact column, so no matching
against compras is attempted here (that only applies to movimientos
already in SQL Server).
"""

from __future__ import annotations

import io
import re
from datetime import date, datetime

import openpyxl
import xlrd

BNA_HEADER = ("Fecha", "Comprobante", "Concepto", "Importe", "Saldo")
BNA_HEADER_FECHA_VALOR = ("Fecha Mvto", "Fecha Valor", "Monto", "Referencia", "Concepto", "Saldo")
# 19/11/2026: el Nación (BNA + Empresas) pasó a llamar "Monto" a la columna del importe. Se aceptan los dos nombres.
_BNA_SINONIMOS = {"monto": "importe"}


def _es_encabezado_bna(valores: list[str]) -> bool:
    norm = [_BNA_SINONIMOS.get(v.strip().lower(), v.strip().lower()) for v in valores[: len(BNA_HEADER)]]
    return norm == [h.lower() for h in BNA_HEADER]
GALICIA_REQUIRED_HEADER = ("Fecha", "Descripción", "Débitos", "Créditos", "Saldo")
GALICIA_SHEET_NAME = "Movimientos"

_IMPORTE_RE = re.compile(r"[^0-9,.\-]")


def _parse_importe_arg(texto: str | float | int | None) -> float | None:
    """Parse `"$ 1.234,56"` / `"$ -9,00"` (Argentine format) into a float."""
    if texto is None:
        return None
    if isinstance(texto, (int, float)):
        return float(texto)
    cleaned = _IMPORTE_RE.sub("", str(texto)).strip()
    if not cleaned:
        return None
    cleaned = cleaned.replace(".", "").replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None


def _procesar_bna(contenido: bytes) -> dict:
    try:
        book = xlrd.open_workbook(file_contents=contenido)
        sheet = book.sheet_by_index(0)
    except Exception:
        return _invalido("No se pudo leer el archivo como .xls (BNA)")

    header_row_index = None
    formato_fecha_valor = False
    for row_idx in range(min(10, sheet.nrows)):
        values = [str(sheet.cell_value(row_idx, col)).strip() for col in range(sheet.ncols)]
        formato_fecha_valor = tuple(values[:len(BNA_HEADER_FECHA_VALOR)]) == BNA_HEADER_FECHA_VALOR
        if formato_fecha_valor or _es_encabezado_bna(values):
            header_row_index = row_idx
            break

    if header_row_index is None:
        return _invalido(
            "No se encontró la fila de encabezado esperada "
            "('Fecha, Comprobante, Concepto, Importe o Monto, Saldo' o "
            "'Fecha Mvto, Fecha Valor, Monto, Referencia, Concepto, Saldo') "
            "en las primeras 10 filas del archivo de Banco Nación"
        )

    col_concepto, col_importe, col_saldo = (4, 2, 5) if formato_fecha_valor else (2, 3, 4)
    movimientos = []
    for row_idx in range(header_row_index + 1, sheet.nrows):
        fecha_cell = sheet.cell(row_idx, 0)
        fecha_vacia = fecha_cell.ctype == xlrd.XL_CELL_EMPTY
        # La referencia bancaria no está acreditada como número de comprobante.
        comprobante = None if formato_fecha_valor else str(sheet.cell_value(row_idx, 1)).strip() or None
        concepto = str(sheet.cell_value(row_idx, col_concepto)).strip() or None
        importe = _parse_importe_arg(sheet.cell_value(row_idx, col_importe))
        # Se salta solo la fila separadora realmente vacía (sin fecha ni datos).
        # Una fila con importe/concepto pero sin fecha NO se descarta: entra con
        # `fecha=None` para contarse como incompleta (FR-006), igual que una
        # fecha inválida.
        if fecha_vacia and comprobante is None and concepto is None and importe is None:
            continue
        fecha = None if fecha_vacia else _xldate_to_date(fecha_cell.value, book.datemode)
        movimientos.append(
            {
                "fecha": fecha,
                "comprobante": comprobante,
                "concepto": concepto,
                "importe": importe,
                "saldo": _parse_importe_arg(sheet.cell_value(row_idx, col_saldo)),
            }
        )

    return {
        "medioDetectado": "bna",
        "valido": True,
        "errores": [],
        "movimientosPrevisualizados": movimientos,
    }


_FORMATOS_FECHA_TEXTO = ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d")


def normalizar_fecha(valor) -> date | None:
    """TEC-005: única normalización de fecha para validación, vista previa y confirmación.

    Devuelve el día calendario (sin hora: se guarda a medianoche) o `None`
    si el valor no es una fecha válida; `None` hace que la fila cuente como
    incompleta (FR-006). Acepta celda fecha/hora, `date`, texto "dd/mm/aaaa",
    "dd/mm/aa" e ISO con o sin hora (`2026-11-28T17:42:13`, `2026-11-28 17:42`).
    """
    if valor is None:
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    if not isinstance(valor, str):
        return None
    texto = valor.strip()
    if not texto:
        return None
    for formato in _FORMATOS_FECHA_TEXTO:
        try:
            return datetime.strptime(texto, formato).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(texto).date()
    except ValueError:
        return None


def _xldate_to_date(value: float | str, datemode: int) -> date | None:
    if isinstance(value, str):
        # 19/11/2026: el Nación ahora manda la fecha como texto "dd/mm/aaaa".
        return normalizar_fecha(value)
    try:
        return xlrd.xldate_as_datetime(value, datemode).date()
    except (ValueError, TypeError):
        return None


def _procesar_galicia(contenido: bytes) -> dict:
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(contenido), data_only=True, read_only=True)
    except Exception:
        return _invalido("No se pudo leer el archivo como .xlsx (Galicia)")

    if GALICIA_SHEET_NAME not in workbook.sheetnames:
        return _invalido(
            f"No se encontró la hoja '{GALICIA_SHEET_NAME}' esperada para el formato Galicia"
        )
    sheet = workbook[GALICIA_SHEET_NAME]

    rows = sheet.iter_rows(values_only=True)
    try:
        header = [str(cell).strip() if cell is not None else "" for cell in next(rows)]
    except StopIteration:
        return _invalido("La hoja 'Movimientos' está vacía")

    if not all(col in header for col in GALICIA_REQUIRED_HEADER):
        return _invalido(
            "No se encontró la fila de encabezado esperada "
            "('Fecha, Comprobante, Concepto, Importe o Monto, Saldo' para BNA, "
            "o 'Fecha, Descripción, ...' para Galicia) en las primeras 10 filas"
        )

    index = {name: header.index(name) for name in header if name}
    leyenda_cols = [
        index[c]
        for c in (
            "Leyendas Adicionales 1",
            "Leyendas Adicionales 2",
            "Leyendas Adicionales 3",
            "Leyendas Adicionales 4",
        )
        if c in index
    ]

    movimientos = []
    for row in rows:
        fecha_valor = row[index["Fecha"]]
        descripcion_valor = row[index["Descripción"]]
        debitos_valor = row[index["Débitos"]]
        creditos_valor = row[index["Créditos"]]
        # Se salta solo la fila separadora realmente vacía (sin fecha ni datos).
        # Una fila con importe/descripción pero sin fecha NO se descarta: entra
        # con `fecha=None` para contarse como incompleta (FR-006), igual que una
        # fecha inválida.
        if (
            fecha_valor is None
            and descripcion_valor is None
            and debitos_valor is None
            and creditos_valor is None
        ):
            continue
        fecha = normalizar_fecha(fecha_valor)
        comprobante_col = index.get("Número de Comprobante")
        comprobante_valor = row[comprobante_col] if comprobante_col is not None else None
        movimientos.append(
            {
                "fecha": fecha,
                "descripcion": descripcion_valor,
                "debitos": debitos_valor,
                "creditos": creditos_valor,
                "numeroComprobante": (
                    str(comprobante_valor) if comprobante_valor is not None else None
                ),
                "leyendas": [row[i] for i in leyenda_cols],
                "saldo": row[index["Saldo"]],
            }
        )

    return {
        "medioDetectado": "galicia",
        "valido": True,
        "errores": [],
        "movimientosPrevisualizados": movimientos,
    }


def _invalido(mensaje: str) -> dict:
    return {
        "medioDetectado": None,
        "valido": False,
        "errores": [mensaje],
        "movimientosPrevisualizados": [],
    }


def validar_y_previsualizar(filename: str, contenido: bytes) -> dict:
    nombre = filename.lower()
    if nombre.endswith(".xls"):
        return _procesar_bna(contenido)
    if nombre.endswith(".xlsx"):
        return _procesar_galicia(contenido)
    return _invalido(
        "Formato de archivo no reconocido: se espera .xls (BNA) o .xlsx (Galicia)"
    )
