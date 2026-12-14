from datetime import date
from types import SimpleNamespace

from src.features.tesoreria import excel_import as e


def test_encabezado_bna_acepta_monto_o_importe():
    assert e._es_encabezado_bna(["Fecha", "Comprobante", "Concepto", "Monto", "Saldo"])
    assert e._es_encabezado_bna(["Fecha", "Comprobante", "Concepto", "Importe", "Saldo"])
    assert not e._es_encabezado_bna(["Fecha", "Descripción", "Débitos", "Créditos", "Saldo"])


def test_fecha_como_texto():
    assert e._xldate_to_date("11/11/2026", 0) == date(2026, 11, 11)


def test_bna_movimientos_con_fecha_valor(monkeypatch):
    rows = [
        ["Fecha Mvto", "Fecha Valor", "Monto", "Referencia", "Concepto", "Saldo"],
        ["12/11/2026", "13/11/2026", "$ -1.234,56", "987", "Transferencia", "$ 2.000,00"],
    ]
    sheet = SimpleNamespace(
        nrows=len(rows),
        ncols=len(rows[0]),
        cell_value=lambda row, col: rows[row][col],
        cell=lambda row, col: SimpleNamespace(value=rows[row][col], ctype=e.xlrd.XL_CELL_TEXT),
    )
    book = SimpleNamespace(datemode=0, sheet_by_index=lambda index: sheet)
    monkeypatch.setattr(e.xlrd, "open_workbook", lambda **kwargs: book)

    resultado = e.validar_y_previsualizar("movimientos.xls", b"sintetico")

    assert resultado["medioDetectado"] == "bna"
    assert resultado["valido"]
    assert resultado["movimientosPrevisualizados"] == [{
        "fecha": date(2026, 11, 12),
        "comprobante": None,
        "concepto": "Transferencia",
        "importe": -1234.56,
        "saldo": 2000.0,
    }]
