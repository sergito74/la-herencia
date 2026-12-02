"""053 Tablero de Sanidad · TB05 (Corte 2): pruebas aisladas de servicio y API (sin ODBC ni red).

Verifica contratos HTTP, permisos vigentes (sin modificar `permisos.py`, PA-14),
etiqueta visible «Revisación de toros» preservando el valor interno «RevisiónToros»,
validaciones de jornada multi-intervención, idempotencia y proyección en el Tablero.
"""

import contextlib
from datetime import date

import pytest
from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.db import connection
from src.features.ganaderia import agenda, jornadas, muestras, tablero
from src.main import app


def _cliente(rol: str = "Administrador") -> TestClient:
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol=rol))
    return c


class FakeDB:
    def __init__(self):
        self.fetch_one_queue = []
        self.fetch_all_queue = []
        self.writes = []
        self._next_id = 500

    def fetch_one(self, sql, params=()):
        return self.fetch_one_queue.pop(0) if self.fetch_one_queue else None

    def fetch_all(self, sql, params=()):
        return self.fetch_all_queue.pop(0) if self.fetch_all_queue else []

    def execute_write(self, sql, params=()):
        self.writes.append((sql, params))
        return 1

    def execute_insert_returning_id(self, sql, params=()):
        self.writes.append((sql, params))
        self._next_id += 1
        return self._next_id

    def execute_write_transaction(self, statements):
        ids = []
        for st in statements:
            sql, params = st(ids) if callable(st) else st
            self.writes.append((sql, params))
            if "OUTPUT INSERTED" in sql:
                self._next_id += 1
                ids.append(self._next_id)
            else:
                ids.append(None)
        return ids


@pytest.fixture
def db(monkeypatch):
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())
    fake = FakeDB()
    for name in (
        "fetch_one",
        "fetch_all",
        "execute_write",
        "execute_insert_returning_id",
        "execute_write_transaction",
    ):
        monkeypatch.setattr(connection, name, getattr(fake, name))
    return fake


# ---------------------------------------------------------------- permisos vigentes (PA-14)

def test_permisos_tb05_respetan_roles_053(db):
    """Veterinario y Lectura no pueden crear/ejecutar/cerrar jornadas (403); Campo y Admin sí."""
    payload = {
        "actividad": "Aftosa 1ª",
        "titulo": "Aftosa 1ª · Jornada 1",
        "alcance": "propia",
        "ejercicio": 2027,
        "responsable": "Sierra",
        "idTareas": [1],
    }
    assert _cliente("Veterinario").post("/api/ganaderia/sanidad/jornadas", json=payload).status_code == 403
    assert _cliente("Lectura").post("/api/ganaderia/sanidad/jornadas", json=payload).status_code == 403
    assert _cliente("Veterinario").post(
        "/api/ganaderia/sanidad/jornadas/1/ejecuciones",
        json={"cabezasEjecutadas": 50, "claveIdempotencia": "k1"},
    ).status_code == 403
    assert _cliente("Veterinario").post(
        "/api/ganaderia/sanidad/jornadas/1/cierre-acta",
        json={"idActa": 10, "claveIdempotencia": "k2"},
    ).status_code == 403


def test_crear_jornada_normaliza_etiqueta_revisacion_de_toros(db):
    """Al crear una jornada con actividad interna «RevisiónToros», se guarda «Revisación de toros»."""
    # _validar_tareas_vinculadas: 1) fetch GanTarea, 2) fetch conflicto en otra jornada (None)
    db.fetch_one_queue = [
        {
            "idTarea": 1,
            "tipoRecorrido": "trabajo",
            "subtipoTrabajo": "RevisiónToros",
            "titulo": "Revisación de toros",
            "cabezas": 24,
            "alcance": "propia",
            "idEstablecimiento": 1,
            "idCampaniaOficial": None,
        },
        None,
    ]
    r = _cliente("Campo").post(
        "/api/ganaderia/sanidad/jornadas",
        json={
            "actividad": "RevisiónToros",
            "titulo": "Encierre junio · Toros",
            "alcance": "propia",
            "ejercicio": 2027,
            "fechaTentativa": "2027-06-10",
            "certeza": "confirmado",
            "responsable": "Miguel Basterrechea",
            "idTareas": [1],
        },
    )
    assert r.status_code == 201
    body = r.json()
    assert body["cabezasPrevistas"] == 24
    assert body["estadoJornada"] == "planificada"
    # Verificar que en el INSERT de GanJornada se almacenó la etiqueta visible
    sql_j, params_j = db.writes[0]
    assert "INSERT INTO dbo.GanJornada" in sql_j
    assert params_j[1] == "Revisación de toros"


def test_ejecucion_exige_clave_idempotencia(db):
    r = _cliente("Campo").post(
        "/api/ganaderia/sanidad/jornadas/1/ejecuciones",
        json={"cabezasEjecutadas": 50},
    )
    assert r.status_code == 422
    assert "clave de idempotencia" in r.json()["detail"].lower()


def test_reintento_ejecucion_con_header_idempotency_key_devuelve_reprocesado(db):
    """Si la clave ya existe en GanJornadaEjecucion, devuelve reprocesado=True sin escribir nada."""
    db.fetch_one_queue = [
        {
            "idEjecucion": 77,
            "idJornada": 5,
            "idTarea": 10,
            "fechaEjecucion": date(2027, 6, 10),
            "cabezasEjecutadas": 150,
            "esParcial": True,
            "idTrabajo": None,
            "idAplicacion": 901,
            "claveIdempotencia": "hdr-retry-1",
        },
        {
            "cabezasPrevistas": 150,
            "cabezasEjecutadas": 150,
            "estadoJornada": "ejecutada",
            "actaPendiente": True,
            "idTareaCampania": None,
        },
    ]
    r = _cliente("Campo").post(
        "/api/ganaderia/sanidad/jornadas/5/ejecuciones",
        headers={"Idempotency-Key": "hdr-retry-1"},
        json={"cabezasEjecutadas": 150, "esParcial": True},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["reprocesado"] is True
    assert body["idEjecucion"] == 77
    assert body["idAplicacion"] == 901
    assert db.writes == []


def test_tablero_proyecta_jornadas_con_acta_pendiente_y_no_duplica_tareas(monkeypatch):
    """Las tareas agrupadas en una jornada no se duplican como burbujas sueltas en el tablero."""
    monkeypatch.setattr(
        agenda,
        "tareas",
        lambda **k: {
            "items": [
                {
                    "idTarea": 10,
                    "tipoRecorrido": "campania",
                    "subtipoTrabajo": None,
                    "titulo": "Aftosa 1ª",
                    "alcance": "propia",
                    "dueno": "La Herencia",
                    "cabezas": 260,
                    "responsable": "Sierra",
                    "ejercicio": 2027,
                    "estado": "aprobada",
                    "fechaProgramada": "2027-04-15",
                    "fechaEfectiva": None,
                    "ventanaOficialDesde": "2027-04-01",
                    "ventanaOficialHasta": "2027-05-31",
                    "atrasada": False,
                },
                {
                    "idTarea": 20,
                    "tipoRecorrido": "trabajo",
                    "subtipoTrabajo": "RevisiónToros",
                    "titulo": "Revisación de toros",
                    "alcance": "propia",
                    "dueno": "La Herencia",
                    "cabezas": 24,
                    "responsable": "Miguel",
                    "ejercicio": 2027,
                    "estado": "aprobada",
                    "fechaProgramada": "2027-06-10",
                    "fechaEfectiva": None,
                    "ventanaOficialDesde": None,
                    "ventanaOficialHasta": None,
                    "atrasada": False,
                },
            ],
            "recordatorios": [],
        },
    )
    monkeypatch.setattr(
        jornadas,
        "listar_para_tablero",
        lambda **k: [
            {
                "idJornada": 1,
                "actividad": "Aftosa 1ª",
                "titulo": "Aftosa 1ª · Jornada 1",
                "idTareaCampania": 10,
                "alcance": "propia",
                "dueno": "La Herencia",
                "fechaTentativa": "2027-04-15",
                "certeza": "oficial",
                "estadoJornada": "ejecutada",
                "responsable": "Sierra",
                "cabezasPrevistas": 150,
                "cabezasPreparadas": 150,
                "cabezasEjecutadas": 150,
                "saldoCampania": 110,
                "actaPendiente": True,
                "tareas": [
                    {
                        "idTarea": 10,
                        "tipoRecorrido": "campania",
                        "estado": "aprobada",
                        "ventanaOficialDesde": date(2027, 4, 1),
                        "ventanaOficialHasta": date(2027, 5, 31),
                    }
                ],
            }
        ],
    )
    monkeypatch.setattr(muestras, "avisos_para_tablero", lambda *a, **k: [])
    t = tablero.tablero(2027, "calendario", hoy=date(2027, 6, 1))
    burbujas = [b for f in t["banda"] for m in f["meses"] for b in m["jornadas"]]
    assert len(burbujas) == 2  # 1 jornada de Aftosa (no duplicada con tarea 10) + 1 tarea suelta Revisación
    aftosa = next(b for b in burbujas if b["idJornada"] == 1)
    assert aftosa["actaPendiente"] is True
    assert aftosa["saldoCampania"] == 110
    assert aftosa["cabezasEjecutadas"] == 150
    toros = next(b for b in burbujas if b["idTarea"] == 20)
    assert toros["actividad"] == "Revisación de toros"
