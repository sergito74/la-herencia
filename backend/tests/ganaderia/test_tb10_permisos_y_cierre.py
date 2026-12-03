"""Tablero anual de Sanidad · TB10: verificación de matriz de permisos efectivos por rol (API 053 + Tablero).

No modifica `permisos.py` ni los gates vigentes: comprueba los casos permitidos y denegados para los
4 roles (`Administrador`, `Campo`, `Veterinario`, `Lectura`) distinguiendo las 4 responsabilidades:
1. Aprobación / edición del plan (plantillas, generación mensual, alta/reprogramación de agenda y jornadas, anulación).
2. Aprobación de recursos (`validada → aprobada`, pedido manual de insumos, despacho de avisos).
3. Registro de resultados (cierre de tarea, ejecución y cierre con acta de jornada, carga de muestras/resultados).
4. Validación clínica (`prevista → validada`, revisión clínica de muestras, retorno a `pendiente`).

Corre 100 % aislado (sin ODBC ni red).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.features.ganaderia import agenda, jornadas, muestras, notificaciones, plantilla, presupuesto
from src.main import app


def _cliente(rol: str, id_usuario: int) -> TestClient:
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=id_usuario, rol=rol))
    return c


ROLES = {
    "Administrador": 1,
    "Campo": 2,
    "Veterinario": 3,
    "Lectura": 4,
}


@pytest.fixture
def stubs_tb10(monkeypatch):
    """Stubs de servicios para probar exclusivamente los gates HTTP y middleware de permisos."""
    monkeypatch.setattr("src.features.ganaderia.router.usuario_actual", lambda req: (
        "sergio" if (getattr(req.state, "usuario", None) or {}).get("rol") == "Administrador"
        else "sierra" if (getattr(req.state, "usuario", None) or {}).get("rol") == "Campo"
        else "miguel" if (getattr(req.state, "usuario", None) or {}).get("rol") == "Veterinario"
        else "lectura"
    ))
    monkeypatch.setattr(agenda, "crear_tarea", lambda d, u: 1)
    monkeypatch.setattr(agenda, "cambiar_estado", lambda i, e, m, u: {"idTarea": i, "estado": e})
    monkeypatch.setattr(agenda, "reprogramar", lambda i, f, m, u: {"idTarea": i, "estado": "reprogramada"})
    monkeypatch.setattr(agenda, "cerrar_trabajo", lambda i, d, u: {"idTarea": i, "estado": "hecha"})
    monkeypatch.setattr(agenda, "anular_tarea", lambda i, m, u: {"idTarea": i, "anulado": True})
    monkeypatch.setattr(plantilla, "crear_version", lambda d, u: {"idPlantilla": 1, "version": 1})
    monkeypatch.setattr(plantilla, "publicar_version", lambda i, u: {"idPlantilla": i, "estado": "publicada"})
    monkeypatch.setattr(plantilla, "generar_mes", lambda *a, **k: {"creadas": 1})
    monkeypatch.setattr(jornadas, "crear_jornada", lambda d, u: {"idJornada": 1})
    monkeypatch.setattr(jornadas, "registrar_ejecucion", lambda *a, **k: {"idEjecucion": 1})
    monkeypatch.setattr(jornadas, "cerrar_con_acta", lambda *a, **k: {"idJornadaActa": 1})
    monkeypatch.setattr(muestras, "registrar_muestras", lambda *a, **k: {"creadas": 1})
    monkeypatch.setattr(muestras, "registrar_resultado", lambda *a, **k: {"idMuestra": 1})
    monkeypatch.setattr(muestras, "marcar_revisada", lambda *a, **k: {"idMuestra": 1, "pendienteRevision": False})
    monkeypatch.setattr(presupuesto, "generar_pedido_manual", lambda *a, **k: {"estado": "borrador_manual"})
    monkeypatch.setattr(notificaciones, "despachar_avisos_tablero", lambda *a, **k: {"procesados": 0})


@pytest.mark.parametrize(
    "accion, metodo, ruta, payload, permitidos",
    [
        # 1. Aprobación / gestión del plan (plantillas, alta de tarea/jornada, anulación)
        (
            "crear_plantilla",
            "POST",
            "/api/ganaderia/sanidad/plantillas",
            {
                "idEstablecimiento": 1,
                "nombre": "Plan 2027",
                "items": [{
                    "claveActividad": "destete", "actividad": "Destete", "titulo": "Destete",
                    "tipoRecorrido": "destete", "mesDesde": 4, "responsable": "Sierra",
                    "fuentePlan": "Sintético",
                }],
            },
            {"Administrador", "Campo", "Veterinario"},
        ),
        (
            "publicar_plantilla",
            "POST",
            "/api/ganaderia/sanidad/plantillas/1/publicar",
            {},
            {"Administrador", "Campo", "Veterinario"},
        ),
        (
            "generar_mes_plantilla",
            "POST",
            "/api/ganaderia/sanidad/plantillas/generar-mes",
            {"idEstablecimiento": 1, "anio": 2027, "mes": 4},
            {"Administrador", "Campo", "Veterinario"},
        ),
        (
            "crear_tarea_agenda",
            "POST",
            "/api/ganaderia/agenda",
            {
                "tipoRecorrido": "campania", "titulo": "Aftosa 1ª", "alcance": "propia",
                "ejercicio": 2027, "responsable": "Sierra",
            },
            {"Administrador", "Campo", "Veterinario"},
        ),
        (
            "anular_tarea_agenda",
            "POST",
            "/api/ganaderia/agenda/1/anular",
            {"motivo": "Duplicada"},
            {"Administrador"},
        ),
        # 2. Aprobación de recursos (validada → aprobada, pedido manual, despacho de avisos)
        (
            "aprobar_recursos_tarea",
            "POST",
            "/api/ganaderia/agenda/1/estado",
            {"estado": "aprobada"},
            {"Administrador"},
        ),
        (
            "generar_pedido_manual",
            "POST",
            "/api/ganaderia/sanidad/pedidos",
            {"ejercicio": 2027},
            {"Administrador"},
        ),
        (
            "despachar_notificaciones",
            "POST",
            "/api/ganaderia/sanidad/notificaciones/despachar",
            {"ejercicio": 2027},
            {"Administrador"},
        ),
        # 3. Registro de resultados (cierres/ejecuciones de agenda y jornadas vs muestras diagnósticas)
        (
            "cerrar_tarea_agenda",
            "POST",
            "/api/ganaderia/agenda/1/cerrar",
            {"fechaEfectiva": "2027-06-10", "cabezas": 24},
            {"Administrador", "Campo"},
        ),
        (
            "registrar_ejecucion_jornada",
            "POST",
            "/api/ganaderia/sanidad/jornadas/1/ejecuciones",
            {"cabezasEjecutadas": 150, "claveIdempotencia": "k1"},
            {"Administrador", "Campo"},
        ),
        (
            "cerrar_jornada_con_acta",
            "POST",
            "/api/ganaderia/sanidad/jornadas/1/cierre-acta",
            {"idActa": 10, "claveIdempotencia": "k2"},
            {"Administrador", "Campo"},
        ),
        (
            "cargar_resultado_muestra",
            "POST",
            "/api/ganaderia/sanidad/muestras/1/resultado",
            {"estadoResultado": "negativo"},
            {"Administrador", "Campo", "Veterinario"},
        ),
        # 4. Validación clínica (prevista → validada, revisar muestra, volver a pendiente)
        (
            "validar_clinicamente_tarea",
            "POST",
            "/api/ganaderia/agenda/1/estado",
            {"estado": "validada"},
            {"Administrador", "Veterinario"},
        ),
        (
            "revisar_clinicamente_muestra",
            "POST",
            "/api/ganaderia/sanidad/muestras/1/revisar",
            {"nota": "Revisado por veterinario"},
            {"Administrador", "Veterinario"},
        ),
        (
            "volver_tarea_a_pendiente",
            "POST",
            "/api/ganaderia/agenda/1/estado",
            {"estado": "pendiente", "motivo": "Cambio clínico"},
            {"Administrador", "Campo", "Veterinario"},
        ),
    ],
)
def test_matriz_permisos_tb10_por_rol(stubs_tb10, accion, metodo, ruta, payload, permitidos):
    for rol, uid in ROLES.items():
        c = _cliente(rol, uid)
        resp = c.request(metodo, ruta, json=payload)
        if rol in permitidos:
            assert resp.status_code in (200, 201), (
                f"{accion}: se esperaba permitido para {rol}, devolvió {resp.status_code} ({resp.text})"
            )
        else:
            assert resp.status_code == 403, (
                f"{accion}: se esperaba 403 para {rol}, devolvió {resp.status_code} ({resp.text})"
            )
