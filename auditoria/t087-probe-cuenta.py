import os
import runpy
from contextlib import ExitStack
from datetime import date
from unittest.mock import patch
import pytest

original = pytest.main
old, recent = date(2024, 12, 20), date(2025, 1, 4)
cards = {i: {"idTarjeta": i, "nombre": f"Tarjeta {i}", "activa": True} for i in range(1, 6)}
contacts = {i: 100 + i for i in range(1, 5)}

def main(args):
    from src.features.tarjetas import repository as tarjetas
    from src.features.tarjetas_cuenta import repository as cuenta, control_datos, cruces, router

    def vista(contacto, hasta):
        assert contacto in contacts.values()
        return [
            {"Fecha": fecha, "Origen": origen, "IdOrigen": id_origen, "Deuda": deuda, "Credito": credito}
            for fecha, origen, id_origen, deuda, credito in (
                (old, "Tarjeta consumo", 1, 100, 0),
                (old, "Tarjeta cargo", 100, 5, 0),
                (recent, "Banco Nacion", 18093, 0, 40),
                (recent, "Tarjeta devolución", 1, 0, 10),
            ) if fecha <= hasta
        ]

    def raw_control():
        return dict(
            hoy=recent,
            tarjetas=[{**card, "idContacto": contacts.get(i)} for i, card in cards.items()],
            contactosTarjeta=set(contacts.values()),
            pagos=[dict(idPago=1, idTarjeta=4, idResumen=1, fecha=recent, importe=40,
                        medio="bna", idMovimientoOrigen=7, importeMovimiento=-40, contactoMovimiento=200)],
            movimientosTarjeta=[], debitosTarjeta=[], creditosSinContacto=[],
            crucesVigentes={("bna", 9426)}, resumenes=[], consumos=[], saldos=[],
        )

    cross = {"idCruce": 1, "tipo": "devolucion-debito", "idTarjeta": 4, "medioOrigen": "bna",
             "idMovimientoOrigen": 9426, "medioDestino": "bna", "idMovimientoDestino": 18093,
             "importe": 10, "sugerido": False, "usuario": "Auditoria 052", "fecha": recent, "deshecho": False}

    def cross_rows(sql, params=()):
        if "AS idCruce" in sql and "FROM dbo.TarjetasCruces" in sql:
            return [cross]
        assert "dbo.[Movimientos" in sql
        if "Movimientos BNA" in sql and " = 0" in sql:
            return [{"id": 9426, "fecha": recent, "importe": 10, "concepto": "Devolucion sintetica"}]
        if "Movimientos BNA" in sql and " IN " in sql:
            return [{"id": 18093, "fecha": recent, "importe": 10, "concepto": "Pago sintetico", "c": 104}]
        return []

    class Probe:
        @pytest.hookimpl(wrapper=True)
        def pytest_runtest_call(self, item):
            if item.path.name != "test_tarjetas_cuenta_api.py":
                return (yield)
            with ExitStack() as stack:
                p = lambda module, name, **kwargs: stack.enter_context(patch.object(module, name, **kwargs))
                p(tarjetas, "get_tarjetas", return_value=list(cards.values()))
                p(tarjetas, "get_tarjeta", side_effect=cards.get)
                p(tarjetas, "get_id_contacto_tarjeta", side_effect=contacts.get)
                p(cuenta, "_cargar_vista", side_effect=vista)
                p(cuenta, "_cargar_resumenes", return_value=({1: old}, {1: "S1"}))
                p(cuenta, "_cargar_pagos", return_value=({("BNA", 18093): 1}, {}))
                p(cuenta, "_cargar_consumos", return_value={1: {"idResumen": 1, "importe": 100}})
                p(cuenta, "_contactos_anteriores", return_value={})
                p(cuenta, "get_compensaciones", return_value={1: {"saldoPendiente": 55}})
                p(cuenta, "fetch_all", return_value=[
                    {"c": c, "deuda": 105, "credito": 50, "ultimo": recent} for c in contacts.values()
                ])
                p(control_datos, "cargar_control", side_effect=raw_control)
                p(cruces, "_vigentes", return_value=[{"MedioOrigen": "bna", "IdMovimientoOrigen": 9426}])
                p(cruces, "fetch_all", side_effect=cross_rows)
                p(cruces, "fetch_one", return_value=None)
                p(cruces, "_movimiento", side_effect=lambda medio, ident: {"medio": medio, "idMovimiento": ident} if ident == 9426 else None)
                p(router, "fetch_one", return_value={"n": "Auditoria 052"})
                insert = p(cruces, "execute_insert_returning_id", side_effect=AssertionError("Escritura inesperada"))
                update = p(cruces, "execute_write", side_effect=AssertionError("Escritura inesperada"))
                result = yield
                insert.assert_not_called()
                update.assert_not_called()
                return result

    return original(args, plugins=[Probe()])

pytest.main = main
runpy.run_path(os.environ["T087_RUNNER"], run_name="__main__")

