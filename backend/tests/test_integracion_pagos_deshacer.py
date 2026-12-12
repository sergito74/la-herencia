"""056 T011/T012: registrar y deshacer propagaciones, con una base en memoria (sin escribir en WC)."""

import json
from contextlib import contextmanager
from datetime import date
from decimal import Decimal as D

import pytest

from src.features.integracion_pagos import propagacion as p
from src.features.integracion_pagos.reglas import Decision


class Base:
    """Lo mínimo de las tablas que toca la propagación, interpretando las sentencias por su forma."""

    def __init__(self):
        self.props, self.efectos, self.apps, self.vinculos = {}, [], {}, {}
        self.ordenes = {7: "Emitida"}
        self.medios = {1: (7, D("600")), 2: (7, D("400"))}
        self.corte = None

    def insert(self, sql, params):
        if "IntegracionPropagaciones (" in sql:
            i = len(self.props) + 1
            self.props[i] = {"Evento": params[0], "medio": params[1], "mov": params[2], "Estado": params[5]}
            return i
        if "OrdenesPago_MediosMovimientos" in sql:
            i = len(self.vinculos) + 1
            self.vinculos[i] = {"medio": params[0], "prop": params[4]}
            return i
        raise AssertionError(sql)

    def write(self, sql, params):
        if sql.startswith("DELETE FROM dbo.IntegracionPropagaciones"):
            pass  # descarte de pendientes/propuestas abiertas del mismo movimiento
        elif "IntegracionPropagacionesEfectos" in sql:
            self.efectos.append(dict(zip(["prop", "modulo", "accion", "tabla", "id", "va", "contacto", "importe"], params)))
        elif sql.startswith("UPDATE dbo.AplicacionesPago SET IdPropagacion"):
            self.apps[params[1]]["prop"] = params[0]
        elif sql.startswith("UPDATE dbo.AplicacionesPago SET Anulada=1"):
            self.apps[params[2]]["anulada"] = True
        elif sql.startswith("UPDATE dbo.OrdenesPago SET Estado='Pagada'"):
            self.ordenes[params[0]] = "Pagada"
        elif sql.startswith("UPDATE dbo.OrdenesPago SET Estado=?"):
            self.ordenes[params[1]] = params[0]
        elif sql.startswith("DELETE FROM dbo.OrdenesPago_MediosMovimientos"):
            self.vinculos.pop(params[0])
        elif sql.startswith("UPDATE dbo.IntegracionPropagaciones SET Estado='Revertida'"):
            self.props[params[2]]["Estado"] = "Revertida"
        return 1

    def one(self, sql, params=()):
        if "FROM dbo.IntegracionPropagaciones WHERE Evento" in sql:
            hit = [i for i, r in self.props.items() if (r["Evento"], r["medio"], r["mov"]) == params and r["Estado"] == "Aplicada"]
            return {"id": hit[0]} if hit else None
        if "FROM dbo.IntegracionPropagaciones WHERE IdPropagacion" in sql:
            r = self.props.get(params[0])
            return r and {"id": params[0], "estado": r["Estado"], "medio": r["medio"], "mov": r["mov"]}
        if "Importe AS importe FROM dbo.OrdenesPago_Medios" in sql:
            return {"importe": self.medios[params[0]][1]}
        if "COUNT(*) AS n FROM dbo.OrdenesPago_Medios" in sql:
            usados = {v["medio"] for v in self.vinculos.values()}
            return {"n": sum(1 for m, (o, _) in self.medios.items() if o == params[0] and m not in usados)}
        if "Estado AS estado, Version" in sql or "Estado AS estado FROM dbo.OrdenesPago" in sql:
            return {"estado": self.ordenes[params[0]], "version": 1}
        if "FROM dbo.AplicacionesPago WHERE IdAplicacion" in sql:
            a = self.apps.get(params[0])
            return a and {"anulada": a.get("anulada", False), "prop": a.get("prop")}
        if "FROM dbo.OrdenesPago_MediosMovimientos WHERE IdMedioMovimiento" in sql:
            v = self.vinculos.get(params[0])
            return {"x": 1} if v and v["prop"] == params[1] else None
        if "RevisionFichas" in sql:
            return {"corte": self.corte} if self.corte else None
        raise AssertionError(sql)

    def all(self, sql, params=()):
        return [{"id": n, "modulo": e["modulo"], "accion": e["accion"], "tabla": e["tabla"], "idRegistro": e["id"],
                 "valorAnterior": e["va"], "idContacto": e["contacto"], "importe": e["importe"]}
                for n, e in enumerate(self.efectos) if e["prop"] == params[0]]


@pytest.fixture
def base(monkeypatch):
    b = Base()

    @contextmanager
    def tx():
        yield

    monkeypatch.setattr(p, "integracion_pagos_transaction", tx)
    monkeypatch.setattr(p, "execute_insert_returning_id", b.insert)
    monkeypatch.setattr(p, "execute_write", b.write)
    monkeypatch.setattr(p, "fetch_one", b.one)
    monkeypatch.setattr(p, "fetch_all", b.all)
    monkeypatch.setattr(p, "_fecha_movimiento", lambda m, i: date(2026, 11, 11))

    def insertar(origen, mov, apps, usuario):
        ids = []
        for a in apps:
            i = len(b.apps) + 100
            b.apps[i] = {"doc": a["idDocumento"], "importe": a["importeAplicado"]}
            ids.append(i)
        return ids

    from src.features.aplicaciones_pago import repository as aplicaciones
    monkeypatch.setattr(aplicaciones, "insertar_aplicaciones", insertar)
    return b


def origen(mov=3547):
    return p.Origen("conciliar-renglon", "galicia", mov, date(2026, 11, 11), 467)


def test_aplicar_medio_imputa_vincula_y_paga_orden_completa(base):
    p.registrar(origen(), Decision("aplicar", None, [(50, D("600"))], 7, 1), "Sergio")
    assert base.ordenes[7] == "Emitida"  # falta el segundo medio
    p.registrar(origen(3659), Decision("aplicar", None, [(51, D("400"))], 7, 2), "Sergio")
    assert base.ordenes[7] == "Pagada" and len(base.vinculos) == 2 and all(a["prop"] for a in base.apps.values())


def test_idempotente(base):
    r1 = p.registrar(origen(), Decision("aplicar", None, [(50, D("600"))], 7, 1), "Sergio")
    r2 = p.registrar(origen(), Decision("aplicar", None, [(50, D("600"))], 7, 1), "Sergio")
    assert r1["idPropagacion"] == r2["idPropagacion"] and len(base.apps) == 1


def test_simular_no_escribe(base):
    r = p.registrar(origen(), Decision("aplicar", None, [(50, D("600"))], 7, 1), "Sergio", simular=True)
    assert r["estado"] == "Aplicada" and not base.props and not base.apps


def test_propuesta_no_aplica(base):
    p.registrar(origen(), Decision("proponer", "Resumen propio", [(50, D("600"))]), "Sergio")
    assert not base.apps and base.efectos[0]["tabla"] == "propuesta:AplicacionesPago"


def test_deshacer_revierte_todo_en_cascada(base):
    p.registrar(origen(), Decision("aplicar", None, [(50, D("600"))], 7, 1), "Sergio")
    r = p.registrar(origen(3659), Decision("aplicar", None, [(51, D("400"))], 7, 2), "Sergio")
    p.deshacer(r["idPropagacion"], "Sergio")
    assert base.ordenes[7] == "Emitida" and len(base.vinculos) == 1
    assert base.apps[101].get("anulada") and not base.apps[100].get("anulada")
    with pytest.raises(p.Conflicto):
        p.deshacer(r["idPropagacion"], "Sergio")


def test_deshacer_frena_si_se_modifico_despues(base):
    r = p.registrar(origen(), Decision("aplicar", None, [(50, D("600"))], 7, 1), "Sergio")
    base.apps[100]["anulada"] = True  # alguien la anuló a mano
    with pytest.raises(p.Conflicto):
        p.deshacer(r["idPropagacion"], "Sergio")


def test_deshacer_en_cuenta_cerrada_pide_confirmacion(base):
    r = p.registrar(origen(), Decision("aplicar", None, [(50, D("600"))], 7, 1), "Sergio")
    base.corte = date(2026, 11, 30)
    with pytest.raises(p.CuentaCerrada):
        p.deshacer(r["idPropagacion"], "Sergio")
    assert p.deshacer(r["idPropagacion"], "Sergio", confirmar_cuenta_cerrada=True)["requiereRevision"]
