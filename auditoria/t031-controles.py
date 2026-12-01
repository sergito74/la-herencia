"""Controles T031 sin SQL. Ejecutar desde backend con PYTHONPATH=."""

import io
import os
import struct
from unittest.mock import patch

import openpyxl
import pyodbc
from fastapi import FastAPI
from fastapi.testclient import TestClient

incompletos = 2 if os.environ.get("T031_CORREGIDO") == "1" else 1
resumen_esperado = {"nuevos": 1, "omitidosDuplicado": 0, "omitidosIncompletos": incompletos,
                    "total": 1 + incompletos}

def record(code, data=b""):
    return struct.pack("<HH", code, len(data)) + data


def synthetic_xls(*extra_rows):
    rows = [
        ("Fecha", "Comprobante", "Concepto", "Monto", "Saldo"),
        ("29/11/2026", "83291", "AUDITORIA T031", "-29,25", "1000"),
        *extra_rows,
    ]
    parts = [record(9, struct.pack("<HH", 0, 16))]
    for row, cells in enumerate(rows):
        for col, cell in enumerate(cells):
            if cell is None:
                continue
            label = cell.encode("ascii")
            parts.append(record(4, struct.pack("<HH3xB", row, col, len(label)) + label))
    return b"".join([*parts, record(10)])


with patch.object(pyodbc, "connect", side_effect=AssertionError("SQL prohibido en este control")) as sql:
    from src.errors import register_error_handlers
    from src.features.tesoreria import confirmacion_carga, router

    app = FastAPI()
    app.include_router(router.router)
    register_error_handlers(app)
    client = TestClient(app)

    def upload(op):
        return client.post(f"/api/tesoreria/excel/{op}", files={"archivo": ("t031.xls", synthetic_xls())})

    response = upload("validar")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["valido"] and body["medioDetectado"] == "bna", body
    row, = body["movimientosPrevisualizados"]
    assert (row["fecha"], row["importe"], row["concepto"]) == ("2026-11-29", -29.25, "AUDITORIA T031"), row
    print("XLS BIFF sintetico: HTTP 200, fecha, importe y concepto correctos; lector BNA real.")

    with patch.object(
        confirmacion_carga, "bank_statement_import_transaction",
        side_effect=ValueError("Otra carga de este banco está en curso. Volvé a intentar."),
    ) as lock, patch.object(confirmacion_carga, "_confirmar_en_transaccion") as confirm:
        response = upload("confirmar")
        assert response.status_code == 400 and response.json() == {"detail": "Solicitud invalida"}, response.text
        lock.assert_called_once_with("bna")
        confirm.assert_not_called()
        print("Fallo de bloqueo simulado: HTTP 400 generico, sin entrar a la confirmacion.")
    sql.assert_not_called()

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Movimientos"
    ws.append(["Fecha", "Descripción", "Débitos", "Créditos", "Saldo"])
    ws.append(["2026-11-29T15:20:00", "ISO", 1, None, 100])
    ws.append(["31/02/2026", "INVALIDA", 2, None, 98])
    ws.append([None] * 5)
    ws.append([None, "SIN FECHA", 3, None, 95])
    raw = io.BytesIO()
    wb.save(raw)
    with patch.object(confirmacion_carga, "fetch_all", return_value=[]):
        response = client.post("/api/tesoreria/excel/previsualizar-confirmacion",
                               files={"archivo": ("t031.xlsx", raw.getvalue())})
    assert response.status_code == 200, response.text
    summary = response.json()["resumen"]
    assert summary == resumen_esperado, summary
    print(f"Galicia XLSX con lectura SQL simulada: {summary}")

    bna = synthetic_xls(
        ("31/02/2026", "83292", "INVALIDA", "-2", "998"),
        (),
        (None, "83293", "SIN FECHA", "-3", "995"),
    )
    with patch.object(confirmacion_carga, "fetch_all", return_value=[]):
        response = client.post("/api/tesoreria/excel/previsualizar-confirmacion",
                               files={"archivo": ("t031.xls", bna)})
    assert response.status_code == 200, response.text
    summary = response.json()["resumen"]
    assert summary == resumen_esperado, summary
    print(f"BNA XLS con lectura SQL simulada: {summary}")
    sql.assert_not_called()
