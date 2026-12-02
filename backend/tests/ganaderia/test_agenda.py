"""053 Agenda Sanitaria 2027 — recorrido P1 «Revisación de toros» (trabajo veterinario sin producto).

Evidencia sintética y aislada: sin base real ni red (monkeypatch de la capa de datos y de las funciones del 052).
Cubre los 5 Acceptance Scenarios de US1, las reglas de estado/reprogramación y la no-duplicación (FR-005)."""

import contextlib
from datetime import date, timedelta

import pytest

from src.db import connection
from src.features.ganaderia import agenda, veterinaria


# ---------------------------------------------------------------- utilidades de fake de la capa de datos

class FakeDB:
    """Captura las escrituras y sirve filas prearmadas, emulando execute_write_transaction / fetch_one."""

    def __init__(self, filas=None):
        self.filas = filas or []          # respuestas sucesivas de fetch_one
        self.transacciones = []            # cada lote de statements ejecutado
        self._next_id = 100

    def fetch_one(self, sql, params=()):
        return self.filas.pop(0) if self.filas else None

    def fetch_all(self, sql, params=()):
        return []

    def execute_write(self, sql, params=()):
        self.transacciones.append([(sql, params)])
        return 1

    def execute_insert_returning_id(self, sql, params=()):
        self.transacciones.append([(sql, params)])
        self._next_id += 1
        return self._next_id

    def execute_write_transaction(self, statements):
        resueltos, ids = [], []
        for st in statements:
            sql, params = st(ids) if callable(st) else st
            resueltos.append((sql, params))
            if "OUTPUT INSERTED" in sql:
                self._next_id += 1
                ids.append(self._next_id)
            else:
                ids.append(None)
        self.transacciones.append(resueltos)
        return ids

    def sqls(self):
        return [sql for lote in self.transacciones for sql, _ in lote]


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())
    fake = FakeDB()
    for name in ("fetch_one", "fetch_all", "execute_write", "execute_insert_returning_id",
                 "execute_write_transaction"):
        monkeypatch.setattr(connection, name, getattr(fake, name))
    return fake


# ---------------------------------------------------------------- validación del alta (FR-001, FR-010)

def test_crear_tarea_valida_tipo_titulo_alcance_y_trabajo(db):
    with pytest.raises(ValueError, match="tipo de tarea"):
        agenda.crear_tarea({"tipoRecorrido": "pedicura", "titulo": "x", "alcance": "propia",
                            "ejercicio": 2027, "responsable": "Miguel"}, "s")
    with pytest.raises(ValueError, match="título"):
        agenda.crear_tarea({"tipoRecorrido": "trabajo", "titulo": "", "alcance": "propia",
                            "ejercicio": 2027, "responsable": "Miguel", "subtipoTrabajo": "RevisiónToros"}, "s")
    with pytest.raises(ValueError, match="propia o de terceros"):
        agenda.crear_tarea({"tipoRecorrido": "trabajo", "titulo": "x", "alcance": "mixto",
                            "ejercicio": 2027, "responsable": "Miguel", "subtipoTrabajo": "RevisiónToros"}, "s")
    with pytest.raises(ValueError, match="tipo de trabajo"):
        agenda.crear_tarea({"tipoRecorrido": "trabajo", "titulo": "x", "alcance": "propia",
                            "ejercicio": 2027, "responsable": "Miguel"}, "s")
    with pytest.raises(ValueError, match="dueño"):
        agenda.crear_tarea({"tipoRecorrido": "aplicacion", "titulo": "x", "alcance": "terceros",
                            "ejercicio": 2027, "responsable": "Miguel"}, "s")


def test_crear_tarea_sin_ventana_oficial_nace_prevista(db):
    """FR-010/SC-002: una campaña (o trabajo) se planifica sin exigir la ventana oficial 2027."""
    i = agenda.crear_tarea({"tipoRecorrido": "trabajo", "subtipoTrabajo": "RevisiónToros",
                            "titulo": "Revisación de toros", "alcance": "propia", "categoria": 14,
                            "cabezas": 24, "ejercicio": 2027, "fechaProgramada": "2027-06-10",
                            "responsable": "Miguel Basterrechea", "recordatorioDias": 15}, "sergio")
    assert isinstance(i, int)
    sqls = db.sqls()
    assert any("INSERT INTO dbo.GanTarea" in s for s in sqls)
    # Nace 'prevista' y deja su evento de historial.
    assert any("'prevista'" in s and "GanTareaEvento" in s for s in sqls)


# ---------------------------------------------------------------- ciclo de estados (FR-002)

def test_cambiar_estado_transiciones_validas_e_invalidas(db):
    db.filas = [{"estado": "prevista"}]
    r = agenda.cambiar_estado(1, "validada", None, "miguel")
    assert r["estado"] == "validada"
    assert any("GanTareaEvento" in s and "'estado'" in s for s in db.sqls())

    db.filas = [{"estado": "prevista"}]
    with pytest.raises(ValueError, match="No se puede pasar"):
        agenda.cambiar_estado(1, "aprobada", None, "sergio")  # salto no permitido

    with pytest.raises(ValueError, match="cerrando o reprogramando"):
        agenda.cambiar_estado(1, "hecha", None, "x")

    db.filas = [{"estado": "aprobada"}]
    with pytest.raises(ValueError, match="motivo"):
        agenda.cambiar_estado(1, "pendiente", None, "miguel")  # cambio clínico exige motivo


def test_derivacion_atrasada():
    ayer = (date.today() - timedelta(days=1)).isoformat()
    manana = (date.today() + timedelta(days=1)).isoformat()
    assert agenda._atrasada(ayer, "aprobada") is True
    assert agenda._atrasada(ayer, "hecha") is False       # una tarea hecha no está atrasada
    assert agenda._atrasada(manana, "aprobada") is False
    assert agenda._atrasada(None, "prevista") is False


# ---------------------------------------------------------------- reprogramación (FR-003, SC-003)

def test_reprogramada_requiere_validacion_antes_de_aprobar(db):
    db.filas = [{"estado": "reprogramada"}]
    with pytest.raises(ValueError, match="No se puede pasar"):
        agenda.cambiar_estado(1, "aprobada", None, "sergio")
    assert db.sqls() == []


def test_reprogramar_exige_motivo_y_mueve_fecha(db):
    with pytest.raises(ValueError, match="motivo"):
        agenda.reprogramar(1, "2027-06-18", "", "miguel")
    db.filas = [{"estado": "aprobada", "fecha": date(2027, 6, 10)}]
    r = agenda.reprogramar(1, "2027-06-18", "Manga en reparación", "miguel")
    assert r["fechaProgramada"] == "2027-06-18"
    sqls = db.sqls()
    assert any("Estado = 'reprogramada'" in s for s in sqls)
    assert any("'reprograma'" in s for s in sqls)  # queda en el historial


def test_reprogramar_rechaza_tarea_hecha(db):
    db.filas = [{"estado": "hecha", "fecha": date(2027, 6, 10)}]
    with pytest.raises(ValueError, match="ya está hecha"):
        agenda.reprogramar(1, "2027-06-18", "motivo", "miguel")


# ---------------------------------------------------------------- cierre: enlace al 052 sin duplicar (FR-005)

def test_cerrar_trabajo_crea_un_solo_trabajo_y_seguimientos(db, monkeypatch):
    llamadas = {"trabajo": 0, "observados": []}

    def fake_crear_trabajo(datos, usuario):
        llamadas["trabajo"] += 1
        assert datos["tipo"] == "RevisiónToros"
        return 55

    def fake_crear_observado(datos, usuario):
        llamadas["observados"].append(datos["caravana"])
        return 900 + len(llamadas["observados"])

    monkeypatch.setattr(veterinaria, "crear_trabajo", fake_crear_trabajo)
    monkeypatch.setattr(veterinaria, "crear_observado", fake_crear_observado)

    db.filas = [{"tipo": "trabajo", "subtipo": "RevisiónToros", "estado": "aprobada", "cabezas": 24}]
    r = agenda.cerrar_trabajo(1, {
        "fechaEfectiva": "2027-06-11", "cabezas": 24, "resultadoPositivo": 22, "resultadoNegativo": 2,
        "observados": [{"caravana": "A123", "motivo": "Aparato reproductor", "responsable": "Miguel",
                        "fechaObjetivo": "2027-09-30"},
                       {"caravana": "A130", "motivo": "Sangrado+", "responsable": "Miguel"}],
    }, "miguel")

    assert r["estado"] == "hecha" and r["idTrabajo"] == 55
    assert llamadas["trabajo"] == 1                      # UN solo trabajo (no duplicado)
    assert llamadas["observados"] == ["A123", "A130"]    # observados reutilizan GanObservado del 052
    sqls = db.sqls()
    assert sum("INSERT INTO dbo.GanTareaSeguimiento" in s for s in sqls) == 2
    assert any("Estado = 'hecha'" in s for s in sqls)
    assert any("'cierre'" in s for s in sqls)


def test_cerrar_trabajo_enlaza_existente_sin_recrear(db, monkeypatch):
    """Edge «doble registro»: si el trabajo ya existe se enlaza, no se crea otro; y 422 si ya está enlazado."""
    def no_crear(*a, **k):
        raise AssertionError("no debe crear un trabajo nuevo cuando se enlaza uno existente")

    monkeypatch.setattr(veterinaria, "crear_trabajo", no_crear)

    # tarea aprobada; el trabajo existe y no está anulado; el control de enlace devuelve None (libre)
    db.filas = [{"tipo": "trabajo", "subtipo": "RevisiónToros", "estado": "aprobada", "cabezas": 24},
                {"anulado": 0}, None]
    r = agenda.cerrar_trabajo(1, {"fechaEfectiva": "2027-06-11", "idTrabajo": 77}, "miguel")
    assert r["idTrabajo"] == 77 and r["estado"] == "hecha"

    # ahora el trabajo ya está enlazado a otra tarea
    db.filas = [{"tipo": "trabajo", "subtipo": "RevisiónToros", "estado": "aprobada", "cabezas": 24},
                {"anulado": 0}, {"idTarea": 9}]
    with pytest.raises(ValueError, match="ya está enlazado"):
        agenda.cerrar_trabajo(1, {"fechaEfectiva": "2027-06-11", "idTrabajo": 77}, "miguel")


def test_cerrar_trabajo_enlace_existente_valida_trabajo(db, monkeypatch):
    """Enlazar un trabajo inexistente o anulado se rechaza antes de marcar la tarea hecha."""
    monkeypatch.setattr(veterinaria, "crear_trabajo",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no debe crear")))

    db.filas = [{"tipo": "trabajo", "subtipo": "RevisiónToros", "estado": "aprobada", "cabezas": 24}, None]
    with pytest.raises(ValueError, match="no existe"):
        agenda.cerrar_trabajo(1, {"fechaEfectiva": "2027-06-11", "idTrabajo": 77}, "miguel")

    db.filas = [{"tipo": "trabajo", "subtipo": "RevisiónToros", "estado": "aprobada", "cabezas": 24},
                {"anulado": 1}]
    with pytest.raises(ValueError, match="anulado"):
        agenda.cerrar_trabajo(1, {"fechaEfectiva": "2027-06-11", "idTrabajo": 77}, "miguel")


def test_cerrar_trabajo_exige_aprobada_y_tipo_trabajo(db):
    db.filas = [{"tipo": "trabajo", "subtipo": "RevisiónToros", "estado": "validada", "cabezas": 24}]
    with pytest.raises(ValueError, match="aprobada"):
        agenda.cerrar_trabajo(1, {"fechaEfectiva": "2027-06-11"}, "miguel")
    db.filas = [{"tipo": "aplicacion", "subtipo": None, "estado": "aprobada", "cabezas": 24}]
    with pytest.raises(ValueError, match="datos de la aplicación"):
        agenda.cerrar_trabajo(1, {"fechaEfectiva": "2027-06-11"}, "miguel")


# ---------------------------------------------------------------- presupuesto sin disparar compras (FR-012, SC-005)

def test_necesidad_no_dispara_compra(db):
    i = agenda.agregar_necesidad(1, {"concepto": "Tacto a campo", "cantidadEstimada": 1, "unidad": "servicio"}, "s")
    assert isinstance(i, int)
    sqls = db.sqls()
    assert any("INSERT INTO dbo.GanTareaNecesidad" in s for s in sqls)
    # No toca Compras ni genera orden/aviso: solo escribe en la tabla de necesidades.
    assert not any("Compras" in s or "Orden" in s for s in sqls)
    with pytest.raises(ValueError, match="insumo o servicio"):
        agenda.agregar_necesidad(1, {"concepto": ""}, "s")

def test_destete_guarda_identificacion_antes_del_movimiento_sin_trabajo(db):
    datos = {"fechaEfectiva": "2027-04-15", "fechaIdentificacion": "2027-04-11", "constanciaSigsa": "PRUEBA"}
    tarea = {"tipo": "destete", "estado": "aprobada", "movimiento": "2027-04-10"}
    db.filas = [tarea]
    with pytest.raises(ValueError, match="antes del primer movimiento"):
        agenda.cerrar_trabajo(1, datos, "marcelo")
    assert not db.sqls()
    db.filas = [tarea]
    datos["fechaIdentificacion"] = "2027-04-09"
    assert agenda.cerrar_trabajo(1, datos, "marcelo")["idTrabajo"] is None
    assert any("FechaIdentificacion" in statement for statement in db.sqls())
    assert not any("GanTrabajoVeterinario" in statement for statement in db.sqls())
