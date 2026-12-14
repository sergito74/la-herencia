"""Resúmenes de tarjeta con lector probado: qué lector corresponde a un PDF y la carga común.

Cada lector expone `ID_TARJETA`, `leer(texto)`, `contacto_de(detalle)` y `total_calculado(resumen)`.
"""

from __future__ import annotations

import io
from datetime import datetime
from types import ModuleType

CENTAVO_TXT = "0.01"


def lector_de(texto: str) -> ModuleType | None:
    from src.features.documentos_nuevos.lectores import bna_corporativa, visa_galicia

    if visa_galicia.es_visa_galicia(texto):
        return visa_galicia
    if bna_corporativa.es_bna_corporativa(texto):
        return bna_corporativa
    return None


def cargar(lector: ModuleType, pdf: bytes, ruta: str) -> dict:
    """`{estadoCarga, motivo, idRegistro}` con los estados de `boveda.carga` (cargado_auto, ya_cargado, pendiente)."""
    from decimal import Decimal

    import pdfplumber

    from src.db.connection import execute_write_transaction, fetch_one

    with pdfplumber.open(io.BytesIO(pdf)) as d:
        texto = "\n".join((p.extract_text() or "") for p in d.pages)
    r = lector.leer(texto)
    if r is None:
        return {"estadoCarga": "pendiente", "motivo": "Formato de resumen no reconocido", "idRegistro": None}
    ya = fetch_one("SELECT IdResumen AS id FROM dbo.Tarjetas_Resumenes WHERE IdTarjeta = ? AND ResumenCodigo = ?",
                   (lector.ID_TARJETA, r["codigo"]))
    if ya:
        return {"estadoCarga": "ya_cargado", "motivo": None, "idRegistro": ya["id"]}
    calculado, impreso = lector.total_calculado(r), r["totalPagar"].quantize(Decimal(CENTAVO_TXT))
    if calculado != impreso:
        return {"estadoCarga": "pendiente", "idRegistro": None,
                "motivo": f"No cierra al centavo: calculado {calculado}, impreso {impreso}: importar a mano"}
    cols = list(r["cargos"])
    stmts: list = [(
        f"INSERT INTO dbo.Tarjetas_Resumenes (IdTarjeta, ResumenCodigo, FechaCierre, FechaVencimiento, EstadoResumen, "
        f"SoloCabecera, Observaciones, ArchivoOrigen, {', '.join(cols)}) OUTPUT INSERTED.IdResumen "
        f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, {', '.join('?' for _ in cols)})",
        (lector.ID_TARJETA, r["codigo"], r["cierre"], r["vencimiento"], "Cargado", None,
         f"Cargado solo desde el PDF el {datetime.now():%Y-%m-%d} (rutina 043)", ruta) + tuple(r["cargos"][c] for c in cols),
    )]
    for l in r["lineas"]:
        stmts.append(lambda res, l=l: (
            "INSERT INTO dbo.Tarjetas_Resumenes_Lineas (IdResumen, FechaCompra, Detalle, Importe, IdContacto, NroDocumento) "
            "VALUES (?, ?, ?, ?, ?, ?)", (res[0], l["fechaCompra"], l["detalle"], l["importe"], lector.contacto_de(l["detalle"]), None)))
    id_resumen = execute_write_transaction(stmts)[0]
    return {"estadoCarga": "cargado_auto", "motivo": None, "idRegistro": id_resumen}
