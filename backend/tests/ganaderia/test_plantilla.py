"""053 Tablero de Sanidad · TB06: pruebas aisladas de plantilla versionada y arrastre (sin ODBC ni red).

Verifica permisos vigentes (sin modificar `permisos.py`), normalización de etiqueta
«Revisación de toros», valores «A confirmar» para dosis y fechas clínicas no validadas,
y validaciones de arrastre entre años.
"""

import contextlib
from datetime import date

import pytest
from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.db import connection
from src.features.ganaderia import plantilla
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
        self._next_id = 800

    def fetch_one(self, sql, params=()):
        return self.fetch_one_queue.pop(0) if self.fetch_one_queue else None

    def fetch_all(self, sql, params=()):
        return self.fetch_all_queue.pop(0) if self.fetch_all_queue else []

    def execute_write(self, sql, params=()):
        self.writes.append((sql, params))
        return 1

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
    for name in ("fetch_one", "fetch_all", "execute_write", "execute_write_transaction"):
        monkeypatch.setattr(connection, name, getattr(fake, name))
    return fake


def _payload_piloto():
    return {
        "idEstablecimiento": 1,
        "nombre": "Plan base piloto 2027 · La Herencia",
        "items": [
            {
                "claveActividad": "destete",
                "actividad": "Destete",
                "titulo": "Destete general e identificación electrónica",
                "tipoRecorrido": "destete",
                "mesDesde": 4,
                "mesHasta": 4,
                "diaTentativo": 15,
                "responsable": "Antonio Marcelo Sierra",
                "fuentePlan": "Respuestas de Sergio (01/12/2026) + lineamientos SENASA",
                "estadoConsenso": "confirmado",
            },
            {
                "claveActividad": "tacto",
                "actividad": "Tacto",
                "titulo": "Tacto de diagnóstico de preñez",
                "tipoRecorrido": "trabajo",
                "subtipoTrabajo": "Tacto",
                "mesDesde": 4,
                "mesHasta": 5,
                "diaTentativo": 20,
                "responsable": "Miguel Basterrechea",
                "fuentePlan": "Respuestas de Sergio (01/12/2026); fecha clínica por lote con Miguel",
                "estadoConsenso": "pendiente_miguel",
            },
            {
                "claveActividad": "revisacion_toros",
                "actividad": "RevisiónToros",
                "titulo": "Revisación de toros",
                "tipoRecorrido": "trabajo",
                "subtipoTrabajo": "RevisiónToros",
                "mesDesde": 6,
                "mesHasta": 6,
                "diaTentativo": 10,
                "responsable": "Miguel Basterrechea",
                "fuentePlan": "Respuestas de Sergio (01/12/2026); controles venéreos a confirmar con Miguel",
                "estadoConsenso": "pendiente_miguel",
            },
        ],
    }


def test_permisos_tb06_respetan_roles_vigentes(db):
    """TB10 (decisión Sergio 03/12/2026): Veterinario puede editar plantillas; Lectura sigue 403."""
    payload = _payload_piloto()
    db.fetch_one_queue = [{"v": 0}]
    assert _cliente("Veterinario").post("/api/ganaderia/sanidad/plantillas", json=payload).status_code == 201
    assert _cliente("Lectura").post("/api/ganaderia/sanidad/plantillas", json=payload).status_code == 403
    assert _cliente("Lectura").post("/api/ganaderia/sanidad/plantillas/1/publicar").status_code == 403
    assert _cliente("Lectura").post(
        "/api/ganaderia/sanidad/plantillas/generar-mes",
        json={"idEstablecimiento": 1, "anio": 2027, "mes": 4},
    ).status_code == 403
    assert _cliente("Lectura").post(
        "/api/ganaderia/agenda/1/arrastrar",
        json={"fechaNueva": "2028-04-15", "motivo": "Diferido"},
    ).status_code == 403


def test_crear_version_deja_dosis_y_fecha_clinica_a_confirmar_y_normaliza_etiqueta(db):
    db.fetch_one_queue = [{"v": 0}]
    r = _cliente("Campo").post("/api/ganaderia/sanidad/plantillas", json=_payload_piloto())
    assert r.status_code == 201
    body = r.json()
    assert body["version"] == 1
    assert body["estado"] == "borrador"
    assert body["cantidadItems"] == 3
    # Revisar parámetros del 3er item (Revisación de toros)
    _, params_toros = db.writes[3]
    assert params_toros[2] == "Revisación de toros"  # Actividad visible
    assert params_toros[5] == "RevisiónToros"        # Valor interno preservado
    assert params_toros[15] == "A confirmar"         # DosisClinica por defecto
    assert params_toros[16] == "A confirmar"         # FechaClinicaEstado por defecto


def test_arrastre_rechaza_mismo_anio_y_tarea_hecha(db):
    db.fetch_one_queue = [
        {"idTarea": 1, "estado": "aprobada", "ejercicio": 2027, "fechaProgramada": date(2027, 6, 10)},
    ]
    r = _cliente("Campo").post(
        "/api/ganaderia/agenda/1/arrastrar",
        json={"fechaNueva": "2027-08-10", "motivo": "Mismo año"},
    )
    assert r.status_code == 422
    assert "año posterior" in r.json()["detail"].lower()

    db.fetch_one_queue = [
        {"idTarea": 1, "estado": "hecha", "ejercicio": 2027, "fechaProgramada": date(2027, 6, 10)},
    ]
    r2 = _cliente("Campo").post(
        "/api/ganaderia/agenda/1/arrastrar",
        json={"fechaNueva": "2028-06-10", "motivo": "Ya cerrada"},
    )
    assert r2.status_code == 422
    assert "ya está hecha" in r2.json()["detail"].lower()
