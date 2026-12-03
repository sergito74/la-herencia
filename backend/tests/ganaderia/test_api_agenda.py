"""053 T008: contrato/recorrido P1 de /api/ganaderia/agenda (Agenda Sanitaria 2027).

Recorre los 5 Acceptance Scenarios de US1 «Revisación de toros» de punta a punta sobre la API real
(FastAPI TestClient), con la capa de datos y las funciones del 052 simuladas (sin base ni red). Verifica,
además de los contratos HTTP, que el cierre crea UN solo `GanTrabajoVeterinario` y un `GanObservado` por
observado a través de `veterinaria.*` (FR-005) y nunca inserta esos registros por fuera del 052.
"""

import contextlib

import pytest
from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.db import connection
from src.features.ganaderia import veterinaria
from src.main import app


def _cliente(rol="Administrador"):
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol=rol))
    return c


class FakeDB:
    """Captura las escrituras y sirve filas prearmadas (igual que test_agenda.py, a nivel de API)."""

    def __init__(self):
        self.filas = []
        self.transacciones = []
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


# ---------------------------------------------------------------- SC-001: alta (crear → prevista)

def test_crear_tarea_nace_prevista(db):
    r = _cliente("Campo").post("/api/ganaderia/agenda", json={
        "tipoRecorrido": "trabajo", "subtipoTrabajo": "RevisiónToros", "titulo": "Revisación de toros",
        "alcance": "propia", "categoria": 14, "cabezas": 24, "ejercicio": 2027,
        "fechaProgramada": "2027-06-10", "responsable": "Miguel Basterrechea", "recordatorioDias": 15})
    assert r.status_code == 201 and isinstance(r.json()["idTarea"], int)
    assert any("INSERT INTO dbo.GanTarea" in s for s in db.sqls())
    assert any("'prevista'" in s and "GanTareaEvento" in s for s in db.sqls())


def test_crear_tarea_422_sin_subtipo(db):
    r = _cliente().post("/api/ganaderia/agenda", json={
        "tipoRecorrido": "trabajo", "titulo": "x", "alcance": "propia", "ejercicio": 2027,
        "responsable": "Miguel"})
    assert r.status_code == 422 and "tipo de trabajo" in r.json()["detail"]


# ---------------------------------------------------------------- SC-002: ciclo de estados

def test_estados_validar_y_aprobar(db):
    db.filas = [{"estado": "prevista"}]
    r = _cliente("Veterinario").post("/api/ganaderia/agenda/1/estado", json={"estado": "validada"})
    assert r.status_code == 200 and r.json()["estado"] == "validada"

    db.filas = [{"estado": "validada"}]
    r = _cliente("Administrador").post("/api/ganaderia/agenda/1/estado", json={"estado": "aprobada"})
    assert r.status_code == 200 and r.json()["estado"] == "aprobada"


def test_aprobar_exige_admin(db):
    # Campo no puede aprobar (prioridad/recursos de Sergio): 403 antes de tocar la base.
    r = _cliente("Campo").post("/api/ganaderia/agenda/1/estado", json={"estado": "aprobada"})
    assert r.status_code == 403


def test_validar_no_lo_hace_campo(db):
    # La validación clínica (→ validada) es del veterinario, no de la carga de campo: 403 sin tocar la base.
    r = _cliente("Campo").post("/api/ganaderia/agenda/1/estado", json={"estado": "validada"})
    assert r.status_code == 403


def test_veterinario_no_aprueba(db):
    # El veterinario valida, pero no aprueba prioridad/recursos (eso es de Sergio/admin): 403.
    r = _cliente("Veterinario").post("/api/ganaderia/agenda/1/estado", json={"estado": "aprobada"})
    assert r.status_code == 403


def test_veterinario_edita_plan_pero_no_cierra_ni_anula(db):
    # TB10 (decisión Sergio 03/12/2026): Veterinario puede proponer/editar/reprogramar el plan,
    # pero NO aprueba recursos, NO anula y NO cierra tareas de agenda (403).
    vet = _cliente("Veterinario")
    assert vet.post("/api/ganaderia/agenda", json={
        "tipoRecorrido": "trabajo", "subtipoTrabajo": "RevisiónToros", "titulo": "x", "alcance": "propia",
        "ejercicio": 2027, "responsable": "Miguel"}).status_code == 201
    assert vet.post("/api/ganaderia/agenda/1/cerrar",
                    json={"fechaEfectiva": "2027-06-11"}).status_code == 403
    assert vet.post("/api/ganaderia/agenda/1/anular",
                    json={"motivo": "x"}).status_code == 403


def test_estado_transicion_invalida_422(db):
    db.filas = [{"estado": "prevista"}]
    r = _cliente().post("/api/ganaderia/agenda/1/estado", json={"estado": "aprobada"})
    assert r.status_code == 422 and "No se puede pasar" in r.json()["detail"]


# ---------------------------------------------------------------- SC-001/SC-004: cierre sin duplicar + seguimiento

def test_cerrar_crea_un_trabajo_y_seguimientos(db, monkeypatch):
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
    r = _cliente("Campo").post("/api/ganaderia/agenda/1/cerrar", json={
        "fechaEfectiva": "2027-06-11", "cabezas": 24, "resultadoPositivo": 22, "resultadoNegativo": 2,
        "observados": [{"caravana": "A123", "motivo": "Aparato reproductor", "responsable": "Miguel",
                        "fechaObjetivo": "2027-09-30"},
                       {"caravana": "A130", "motivo": "Sangrado+", "responsable": "Miguel"}]})
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["estado"] == "hecha" and cuerpo["idTrabajo"] == 55
    assert llamadas["trabajo"] == 1                    # un solo trabajo (no duplicado)
    assert llamadas["observados"] == ["A123", "A130"]  # observados reutilizan GanObservado del 052
    sqls = db.sqls()
    assert sum("INSERT INTO dbo.GanTareaSeguimiento" in s for s in sqls) == 2
    # La agenda NUNCA inserta trabajos/observados por fuera del 052 (van vía veterinaria.*, aquí fakeadas).
    assert not any("INSERT INTO dbo.GanTrabajoVeterinario" in s for s in sqls)
    assert not any("INSERT INTO dbo.GanObservado" in s for s in sqls)


def test_cerrar_422_si_no_aprobada(db):
    db.filas = [{"tipo": "trabajo", "subtipo": "RevisiónToros", "estado": "validada", "cabezas": 24}]
    r = _cliente().post("/api/ganaderia/agenda/1/cerrar", json={"fechaEfectiva": "2027-06-11"})
    assert r.status_code == 422 and "aprobada" in r.json()["detail"]


def test_cerrar_seguimiento_ok(db):
    r = _cliente("Campo").post("/api/ganaderia/agenda/1/seguimientos/5/cerrar", json={"motivo": "Recuperado"})
    assert r.status_code == 200 and r.json()["cerrado"] is True


# ---------------------------------------------------------------- SC-003: reprogramación con motivo

def test_reprogramar_exige_motivo_422(db):
    r = _cliente().post("/api/ganaderia/agenda/1/reprogramar", json={"fechaNueva": "2027-06-18", "motivo": ""})
    assert r.status_code == 422


def test_reprogramar_mueve_fecha_y_deja_historial(db):
    db.filas = [{"estado": "aprobada", "fecha": "2027-06-10"}]
    r = _cliente("Campo").post("/api/ganaderia/agenda/1/reprogramar",
                               json={"fechaNueva": "2027-06-18", "motivo": "Manga en reparación"})
    assert r.status_code == 200 and r.json()["fechaProgramada"] == "2027-06-18"
    assert any("Estado = 'reprogramada'" in s for s in db.sqls())
    assert any("'reprograma'" in s for s in db.sqls())


# ---------------------------------------------------------------- 404 de detalle

def test_detalle_404(db):
    db.filas = []  # fetch_one devuelve None → no existe
    r = _cliente("Lectura").get("/api/ganaderia/agenda/999")
    assert r.status_code == 404

@pytest.mark.parametrize("alcance,baja", [("propia", True), ("terceros", False)])
def test_agenda_cierra_aplicacion_por_sanidad(db, monkeypatch, alcance, baja):
    from src.features.ganaderia import sanidad

    db.filas = [{"tipo": "aplicacion", "estado": "aprobada", "alcance": alcance, "establecimiento": 2}]
    llamadas = []

    def registrar(datos, usuario, confirmar):
        llamadas.append(datos["detalle"])
        return {"idAplicacion": 31, "bajaStock": baja, "carenciaDias": None}

    monkeypatch.setattr(sanidad, "registrar_aplicacion", registrar)
    r = _cliente("Campo").post("/api/ganaderia/agenda/1/cerrar", json={"aplicacion": {
        "fecha": "2027-05-01", "establecimiento": 2, "idFrasco": 4,
        "detalle": [{"categoria": 3, "dueno": "propio", "cabezas": 5, "dosisPropia": True}],
    }})
    assert r.status_code == 200 and r.json()["idAplicacion"] == 31
    assert llamadas == [[{"categoria": 3, "dueno": "propio" if baja else "tercero", "cabezas": 5, "dosisPropia": baja}]]
    assert not any("INSERT INTO dbo.GanAplicacionSanitaria" in sql for sql in db.sqls())
    assert any("IdAplicacion =" in sql for sql in db.sqls())


@pytest.mark.parametrize("codigo", [422, 409])
def test_agenda_conserva_error_de_sanidad(db, monkeypatch, codigo):
    from src.features.ganaderia import sanidad

    db.filas = [{"tipo": "aplicacion", "estado": "aprobada", "alcance": "propia"}]

    def registrar(*args):
        if codigo == 422:
            raise sanidad.FrascoVencido("Indica el motivo de vencimiento.")
        raise sanidad.SinStockOConfirmar(["Saldo de prueba insuficiente."])

    monkeypatch.setattr(sanidad, "registrar_aplicacion", registrar)
    r = _cliente("Campo").post("/api/ganaderia/agenda/1/cerrar", json={"aplicacion": {
        "fecha": "2027-05-01", "establecimiento": 2, "idFrasco": 4,
        "detalle": [{"categoria": 3, "dueno": "propio", "cabezas": 5}],
    }})
    assert r.status_code == codigo and not db.sqls()


def test_cierre_campania_conserva_tres_fechas_y_reutiliza_el_acta(db):
    db.filas = [
        {"tipo": "campania", "estado": "aprobada", "establecimiento": 2, "ejercicio": 2027},
        {"fecha": "2027-06-17", "establecimiento": 2}, None, {"id": 8},
    ]
    r = _cliente("Campo").post("/api/ganaderia/agenda/1/cerrar", json={
        "idActa": 4, "ventanaOficialDesde": "2027-06-08", "ventanaOficialHasta": "2027-07-10",
        "fechaProgramada": "2027-06-18",
    })
    assert r.status_code == 200 and r.json()["idActa"] == 4
    assert not any("INSERT INTO dbo.GanActaVacunacion" in sql for sql in db.sqls())
    parametros = db.transacciones[0][0][1]
    assert tuple(str(parametros[i]) for i in (0, 3, 4, 5)) == (
        "2027-06-17", "2027-06-08", "2027-07-10", "2027-06-18")
    assert parametros[6] == 8
