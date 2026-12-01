"""Contrasta créditos de actividad mixta y deudas al corte con datos sintéticos."""

from datetime import date
from unittest.mock import patch

import pyodbc
from src.features.auditoria_cuentas import bimonetaria
from src.features.ganaderia import conciliacion


def acceso_inesperado(*args, **kwargs):
    raise AssertionError("El control usa exclusivamente datos sintéticos")


inicio = date(2026, 3, 31)
cierre = date(2027, 3, 31)
cuenta = {
    7: {
        "filas": [
            {"fecha": "2026-03-01", "origenTipo": "Venta Hacienda", "idOrigen": 10,
             "creditoPesos": 100, "deudaPesos": 0, "saldoPesos": 100},
            {"fecha": "2026-10-01", "origenTipo": "Venta Granos", "idOrigen": 20,
             "creditoPesos": 250, "deudaPesos": 0, "saldoPesos": 350},
        ],
    },
}
with (
    patch.object(pyodbc, "connect", side_effect=acceso_inesperado),
    patch.object(conciliacion, "fetch_all", side_effect=[[{"id": 7}], []]),
    patch.object(bimonetaria, "cargar_cuentas", return_value=cuenta),
):
    saldos = conciliacion._creditos_ganaderia(inicio, cierre, "ARS")

print(f"Créditos ganaderos esperados: (100.0, 100.0). Obtenidos: {saldos}")
assert saldos == (100.0, 100.0), "Una venta de granos altera el crédito ganadero"

cuenta[7]["filas"].extend([
    {"fecha": "2026-11-03", "origenTipo": "Banco Nacion", "idOrigen": 33,
     "creditoPesos": 0, "deudaPesos": 80, "saldoPesos": 270},
    {"fecha": "2026-12-03", "origenTipo": "Banco Nacion", "idOrigen": 34,
     "creditoPesos": 0, "deudaPesos": 15, "saldoPesos": 255},
])
aplicaciones = [
    {"origen": "bna", "idMovimiento": 33, "tipoDocumento": "VentaHacienda", "idDocumento": 10, "importe": 40},
    {"origen": "bna", "idMovimiento": 33, "tipoDocumento": "VentaGranos", "idDocumento": 20, "importe": 30},
]
with (
    patch.object(pyodbc, "connect", side_effect=acceso_inesperado),
    patch.object(conciliacion, "fetch_all", side_effect=[[{"id": 7}], [], aplicaciones, []]),
    patch.object(bimonetaria, "cargar_cuentas", return_value=cuenta),
):
    detalle = conciliacion._creditos_ganaderia_detalle(inicio, cierre, "ARS")

esperado = {"inicio": 100.0, "cierre": 60.0, "sinVinculo": {"cantidad": 2, "importe": 25.0}}
print(f"Con cobros mixtos, esperado: {esperado}. Obtenido: {detalle}")
assert detalle == esperado

compras = [
    {"idCompra": 1, "fecha": "2027-01-01", "pesos": 500, "usd": 5, "totalDocArs": 500},
    {"idCompra": 2, "fecha": "2027-01-01", "pesos": 400, "usd": 4, "totalDocArs": 400},
    {"idCompra": 3, "fecha": "2027-02-01", "pesos": 300, "usd": 3, "totalDocArs": 600},
]
cuotas = {
    1: [{"fechaVto": "2027-02-01", "importe": 500}],
    2: [{"fechaVto": "2027-04-01", "importe": 400}],
    3: [{"fechaVto": "2027-03-01", "importe": 300}, {"fechaVto": "2027-04-01", "importe": 300}],
}
pagos = {
    2: [{"fecha": "2027-02-01", "importeArs": 400}],
    3: [{"fecha": "2027-03-10", "importeArs": 100}, {"fecha": "2027-04-02", "importeArs": 500}],
}
with patch.object(pyodbc, "connect", side_effect=acceso_inesperado):
    deuda = conciliacion.saldo_deudas_impagas_al(compras, cuotas, cierre, pagos_por_compra=pagos)
    deuda_usd = conciliacion.saldo_deudas_impagas_al(compras, cuotas, cierre, "USD", pagos_por_compra=pagos)
assert deuda == {"saldo": 750.0, "desglose": {"vencido": 600.0, "aVencer": 150.0, "sinVencimiento": 0.0}}, deuda
assert deuda_usd["saldo"] == 7.5, deuda_usd
print("Deudas: la cuota vencida impaga permanece, el pago anticipado cancela y el parcial mixto se prorratea.")
