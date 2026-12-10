"""Informe de costo de implantación en Excel (054, US4): hojas Resumen, Avance, Costos y Pendiente."""

from __future__ import annotations

from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

_DOLARES = '"us$" #,##0.00;[Red]-"us$" #,##0.00'
_HA = "#,##0.0"


def _hoja(wb, nombre, columnas):
    ws = wb.active if wb.active.title == "Sheet" else wb.create_sheet()
    ws.title = nombre
    ws.append([c for c, _ in columnas])
    for i, (_, ancho) in enumerate(columnas, start=1):
        c = ws.cell(row=1, column=i)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3D2B")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(i)].width = ancho
    ws.freeze_panes = "A2"
    return ws


def _formato(ws, cols_usd=(), cols_ha=()):
    for row in ws.iter_rows(min_row=2):
        for c in row:
            if c.column in cols_usd:
                c.number_format = _DOLARES
            elif c.column in cols_ha:
                c.number_format = _HA


def generar(inf: dict) -> bytes:
    enc, r = inf["encabezado"], inf["resumen"]
    wb = Workbook()
    ws = _hoja(wb, "Resumen", [("Concepto", 34), ("Valor", 26)])
    for k, v in [("Establecimiento", enc["establecimiento"]), ("Cultivo", enc["cultivo"]), ("Campaña", enc["campania"]),
                 ("Fecha de corte", enc["fechaCorte"]), ("Superficie (ha)", enc["superficie"]),
                 ("Base de superficie", enc["baseSuperficie"]), ("Siembra", enc["siembra"] or "Sin sembrar"),
                 ("Cotización BNA ($)", enc["cotizacion"]), ("Fecha cotización", enc["fechaCotizacion"]),
                 ("Asegurable", "Sí" if enc["asegurable"] else "No")]:
        ws.append([k, v])
    ws.append([])
    for b in r["bloques"]:
        ws.append([f"{b['nombre']} (us$)", b["dolares"]])
        ws.cell(row=ws.max_row, column=2).number_format = _DOLARES
    ws.append(["Total implantación (us$)", r["total"]])
    ws.cell(row=ws.max_row, column=2).number_format = _DOLARES
    ws.cell(row=ws.max_row, column=1).font = Font(bold=True)
    ws.append(["Total por ha (us$/ha)", r["totalHa"]])
    ws.cell(row=ws.max_row, column=2).number_format = _DOLARES
    ws.append(["Incluye condicionales", "Sí" if r["incluyeCondicionales"] else "No"])
    ws.append(["Campañas de referencia", ", ".join(r["campaniasReferencia"])])
    ws.append([])
    for n in inf["notas"]:
        ws.append(["Nota", n])

    ws = _hoja(wb, "Avance", [("Código", 9), ("Etapa", 34), ("Momento", 15), ("Tipo", 12), ("Estado", 12),
                              ("Ha hechas", 10), ("Ha faltantes", 11), ("Evidencia", 60), ("Costo hecho us$", 15),
                              ("Costo pendiente us$", 17)])
    for a in inf["avance"]:
        ws.append([a["codigo"], a["etapa"], a["momento"], a["tipo"], a["estadoTexto"], a["haHechas"],
                   a["haFaltantes"], a["evidencia"], a["costoHecho"], a["costoPendiente"]])
    _formato(ws, cols_usd=(9, 10), cols_ha=(6, 7))

    ws = _hoja(wb, "Costos", [("Bloque", 18), ("Rubro", 20), ("Concepto", 40), ("Ha", 9), ("us$/ha", 12),
                              ("us$", 14), ("Suma al total", 12), ("Origen", 70)])
    for c in inf["costos"]:
        ws.append([c["bloqueNombre"], c["rubro"], c["descripcion"], c["superficie"], c["dolaresHa"], c["dolares"],
                   "Sí" if c["suma"] else "No", c["origen"]])
    ws.append(["", "", "Total", None, r["totalHa"], r["total"], "", ""])
    ws.cell(row=ws.max_row, column=3).font = Font(bold=True)
    _formato(ws, cols_usd=(5, 6), cols_ha=(4,))

    ws = _hoja(wb, "Pendiente", [("Etapa", 42), ("Ha", 9), ("us$/ha", 12), ("us$", 14), ("Suma al total", 12),
                                 ("Campañas de referencia", 60)])
    for p in inf["pendiente"]:
        refs = "; ".join(f"{x['campania']}: {round(x['dolaresHa'], 2) if x.get('ocurrio') and x['dolaresHa'] is not None else 'no se hizo'}"
                         for x in p["referencias"]) or p["origen"]
        ws.append([p["etapa"], p["superficie"], p["dolaresHa"], p["dolares"], "Sí" if p["suma"] else "No", refs])
    _formato(ws, cols_usd=(3, 4), cols_ha=(2,))
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
