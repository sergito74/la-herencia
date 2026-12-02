"""Tablero anual de Sanidad · TB09: pruebas unitarias y de contrato aisladas (sin ODBC ni red).

Verifica:
- Adaptador por defecto solo-pantalla (degradación segura, cero envíos reales).
- Resolución de destinatarios previstos por la especificación (faltante a 10 días y ventana sin fecha → Sergio;
  diagnóstico → Miguel o destinatario configurado).
- Claves de deduplicación determinísticas.
- Etiquetas en lenguaje de negocio sin términos internos (FR-015 / PA-09 / PA-16).
- Permisos vigentes del 053 (sin tocar permisos.py) y pedido manual de Sergio intacto.
"""

from __future__ import annotations

from datetime import date

from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.features.ganaderia import notificaciones, presupuesto
from src.main import app


def _cliente(rol: str = "Administrador", id_usuario: int = 1, nombre_usuario: str | None = None) -> TestClient:
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=id_usuario, rol=rol))
    return c


def test_adaptador_por_defecto_no_envia_y_degrada_seguro():
    adp = notificaciones.AdaptadorSoloPantalla()
    res = adp.enviar(
        destinatario_clave="sergio",
        destino_ref=None,
        mensaje="Faltan 220 dosis de Vacuna Aftosa.",
        clave_deduplicacion="faltante-insumo:est1:j1:t1:p101:2027-06-01:sergio",
        intento=1,
    )
    assert res.estado == "canal_indisponible"
    assert res.referencia_proveedor is None


def test_destinatarios_previstos_por_especificacion():
    # Faltante a 10 días (FR-T10 / resp. 41-42) → Sergio
    assert notificaciones.destinatario_para_aviso({"tipo": "faltante-insumo"}) == ("sergio", "Sergio")
    # Ventana oficial sin fecha (FR-T14 / resp. 32) → Sergio
    assert notificaciones.destinatario_para_aviso({"tipo": "ventana-sin-fecha"}) == ("sergio", "Sergio")
    # Diagnóstico (FR-T15 / resp. 39) → Miguel por defecto, o destinatario configurado
    assert notificaciones.destinatario_para_aviso({"tipo": "diagnostico-vencido"}) == (
        "miguel",
        "Miguel Basterrechea",
    )
    assert notificaciones.destinatario_para_aviso(
        {"tipo": "diagnostico-sin-revision", "destinatario": "Dr. Gómez"}
    ) == ("dr-gomez", "Dr. Gómez")


def test_clave_deduplicacion_deterministica_y_discriminante():
    av1 = {"tipo": "faltante-insumo", "idJornada": 5, "idTarea": 12, "idProducto": 101}
    av2 = {"tipo": "faltante-insumo", "idJornada": 5, "idTarea": 12, "idProducto": 102}
    k1a = notificaciones.clave_deduplicacion_aviso(av1, fecha_ref=date(2027, 6, 1), id_establecimiento=1)
    k1b = notificaciones.clave_deduplicacion_aviso(av1, fecha_ref=date(2027, 6, 1), id_establecimiento=1)
    k2 = notificaciones.clave_deduplicacion_aviso(av2, fecha_ref=date(2027, 6, 1), id_establecimiento=1)
    assert k1a == k1b
    assert k1a != k2
    assert k1a.endswith(":sergio")


def test_etiquetas_tablero_en_lenguaje_de_negocio():
    prohibidos = ("id", "tabla", "codigo", "adaptador", "webhook", "sql", "http", "error", "500")
    for estado, etiqueta in notificaciones.ETIQUETAS_TABLERO.items():
        assert estado in notificaciones.ESTADOS_ENTREGA
        palabras = [p.strip(".,·:").lower() for p in etiqueta.split()]
        for malo in prohibidos:
            assert malo not in palabras, f"Término interno '{malo}' en etiqueta '{etiqueta}'"


def test_permisos_053_en_rutas_tb09_y_pedido_manual(monkeypatch):
    # Simular consultas de usuario para el router sin tocar BD
    monkeypatch.setattr("src.features.ganaderia.router.usuario_actual", lambda req: (
        "sergio" if (getattr(req.state, "usuario", None) or {}).get("rol") == "Administrador"
        else "sierra" if (getattr(req.state, "usuario", None) or {}).get("rol") == "Campo"
        else "miguel" if (getattr(req.state, "usuario", None) or {}).get("rol") == "Veterinario"
        else "lectura"
    ))
    monkeypatch.setattr(notificaciones, "registrar_consentimiento", lambda datos, u: {"ok": True, "usuario": u})
    monkeypatch.setattr(notificaciones, "despachar_avisos_tablero", lambda *a, **k: {"procesados": 0, "items": []})
    monkeypatch.setattr(notificaciones, "reintentar_notificacion", lambda *a, **k: {"idNotificacion": 1})
    monkeypatch.setattr(notificaciones, "confirmar_entrega", lambda *a, **k: {"confirmacionDuplicada": False})
    monkeypatch.setattr(presupuesto, "generar_pedido_manual", lambda *a, **k: {"estado": "borrador_manual"})

    body_cons_sergio = {
        "destinatarioClave": "sergio",
        "destinatarioNombre": "Sergio",
        "canal": "celular_simulado",
        "estado": "otorgado",
        "fuenteVerificacion": "panel_tablero",
    }
    body_cons_sierra = {
        "destinatarioClave": "sierra",
        "destinatarioNombre": "Antonio Marcelo Sierra",
        "canal": "celular_simulado",
        "estado": "otorgado",
        "fuenteVerificacion": "panel_tablero",
    }

    # Campo no puede otorgar consentimiento por otro usuario (403), pero sí el propio (201)
    assert _cliente("Campo", 2).post("/api/ganaderia/sanidad/notificaciones/consentimientos", json=body_cons_sergio).status_code == 403
    assert _cliente("Campo", 2).post("/api/ganaderia/sanidad/notificaciones/consentimientos", json=body_cons_sierra).status_code == 201
    # Lectura bloqueado en escritura (403)
    assert _cliente("Lectura", 4).post("/api/ganaderia/sanidad/notificaciones/consentimientos", json=body_cons_sergio).status_code == 403
    # Admin puede gestionar cualquier destinatario (201)
    assert _cliente("Administrador", 1).post("/api/ganaderia/sanidad/notificaciones/consentimientos", json=body_cons_sergio).status_code == 201

    # Despachar, reintentar y confirmar reservados a Administrador (403 para Campo/Veterinario/Lectura)
    for rol, uid in (("Campo", 2), ("Veterinario", 3), ("Lectura", 4)):
        c = _cliente(rol, uid)
        assert c.post("/api/ganaderia/sanidad/notificaciones/despachar", json={"ejercicio": 2027}).status_code == 403
        assert c.post("/api/ganaderia/sanidad/notificaciones/1/reintentar").status_code == 403
        assert c.post(
            "/api/ganaderia/sanidad/notificaciones/confirmar",
            json={"referenciaProveedor": "SIM-1", "claveConfirmacion": "ack-1"},
        ).status_code == 403
        # Pedido manual de Sergio sigue reservado a Administrador (403)
        assert c.post("/api/ganaderia/sanidad/pedidos", json={"ejercicio": 2027}).status_code == 403

    c_admin = _cliente("Administrador", 1)
    assert c_admin.post("/api/ganaderia/sanidad/notificaciones/despachar", json={"ejercicio": 2027}).status_code == 200
    assert c_admin.post("/api/ganaderia/sanidad/notificaciones/1/reintentar").status_code == 200
    assert c_admin.post(
        "/api/ganaderia/sanidad/notificaciones/confirmar",
        json={"referenciaProveedor": "SIM-1", "claveConfirmacion": "ack-1"},
    ).status_code == 200
    assert c_admin.post("/api/ganaderia/sanidad/pedidos", json={"ejercicio": 2027}).status_code == 201
