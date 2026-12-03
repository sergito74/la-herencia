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


def test_webpush_cifrado_rfc8291_y_vapid_rfc8292():
    """Verifica round-trip criptográfico RFC 8291 (aes128gcm) y firma VAPID ES256 (RFC 8292) sin red."""
    import base64
    import json
    import os
    import struct
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec, utils
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    from src.features.ganaderia import webpush

    pub_vapid, priv_vapid = webpush.generar_claves_vapid()
    auth_hdr = webpush.construir_header_vapid(
        "https://fcm.googleapis.com/fcm/send/demo-token",
        priv_vapid,
        pub_vapid,
        "mailto:admin@laherencia.local",
    )
    assert auth_hdr.startswith("vapid t=") and f", k={pub_vapid}" in auth_hdr
    jwt_token = auth_hdr.split("vapid t=")[1].split(", k=")[0]
    h_b64, c_b64, sig_b64 = jwt_token.split(".")
    # Verificar firma ES256 con clave pública VAPID
    raw_sig = webpush._b64u_decode(sig_b64)
    r_int = int.from_bytes(raw_sig[:32], "big")
    s_int = int.from_bytes(raw_sig[32:], "big")
    vapid_pub_obj = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), webpush._b64u_decode(pub_vapid)
    )
    vapid_pub_obj.verify(
        utils.encode_dss_signature(r_int, s_int),
        f"{h_b64}.{c_b64}".encode("ascii"),
        ec.ECDSA(hashes.SHA256()),
    )

    # Generar par de claves del navegador (UA) y descifrar el paquete aes128gcm
    ua_priv = ec.generate_private_key(ec.SECP256R1())
    ua_pub_bytes = ua_priv.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    auth_secret = os.urandom(16)
    p256dh_b64 = webpush._b64u_encode(ua_pub_bytes)
    auth_b64 = webpush._b64u_encode(auth_secret)

    mensaje_orig = json.dumps({"title": "La Herencia · Sanidad", "body": "Faltan 220 dosis"}).encode("utf-8")
    paquete = webpush.cifrar_payload_aes128gcm(mensaje_orig, p256dh_b64, auth_b64)

    # Parsear header RFC 8188 y descifrar con clave privada del UA
    salt = paquete[:16]
    rs, idlen = struct.unpack("!IB", paquete[16:21])
    assert rs == 4096 and idlen == 65
    as_pub_bytes = paquete[21 : 21 + idlen]
    ciphertext = paquete[21 + idlen :]
    as_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), as_pub_bytes)
    shared = ua_priv.exchange(ec.ECDH(), as_pub)
    ikm = HKDF(
        algorithm=hashes.SHA256(), length=32, salt=auth_secret,
        info=b"WebPush: info\x00" + ua_pub_bytes + as_pub_bytes,
    ).derive(shared)
    cek = HKDF(algorithm=hashes.SHA256(), length=16, salt=salt, info=b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(algorithm=hashes.SHA256(), length=12, salt=salt, info=b"Content-Encoding: nonce\x00").derive(ikm)
    plano = AESGCM(cek).decrypt(nonce, ciphertext, None)
    assert plano == mensaje_orig + b"\x02"
    assert base64.urlsafe_b64encode(ua_pub_bytes) is not None


def test_webpush_endpoints_permisos(monkeypatch):
    monkeypatch.setattr("src.features.ganaderia.router.usuario_actual", lambda req: "sergio")
    monkeypatch.setattr(notificaciones, "config_push_para_usuario", lambda u: {"disponible": False, "publicKey": None, "suscripto": False, "dispositivosActivos": 0})
    monkeypatch.setattr(notificaciones, "registrar_suscripcion_push", lambda d, u: {"idSuscripcion": 1, "activa": True, "consentimientoVerificado": True})
    monkeypatch.setattr(notificaciones, "revocar_suscripcion_push", lambda c, e, u: {"dispositivosActivos": 0, "consentimientoRevocado": True})

    sub_body = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "p256dh": "AAA", "auth": "BBB"}
    assert _cliente("Lectura", 4).get("/api/ganaderia/sanidad/notificaciones/push/config").status_code == 200
    assert _cliente("Lectura", 4).post("/api/ganaderia/sanidad/notificaciones/push/suscripcion", json=sub_body).status_code == 403
    assert _cliente("Lectura", 4).post("/api/ganaderia/sanidad/notificaciones/push/desuscribir", json={}).status_code == 403
    for rol, uid in (("Administrador", 1), ("Campo", 2), ("Veterinario", 3)):
        assert _cliente(rol, uid).post("/api/ganaderia/sanidad/notificaciones/push/suscripcion", json=sub_body).status_code == 201
        assert _cliente(rol, uid).post("/api/ganaderia/sanidad/notificaciones/push/desuscribir", json={}).status_code == 200


def test_iso_dt_normaliza_datetime2_sqlserver():
    """pyodbc sobre SQL Server Express devuelve DATETIME2 como str con espacio y 7 decimales."""
    from datetime import datetime

    dt = datetime(2026, 12, 3, 10, 47, 21)
    assert notificaciones._iso_dt(dt) == "2026-12-03T10:47:21"
    assert notificaciones._iso_dt("2026-12-03 10:47:21.0000000") == "2026-12-03T10:47:21"
    assert notificaciones._iso_dt("2026-12-03 10:47:21.1234567") == "2026-12-03T10:47:21"
    h_dt = notificaciones._hash_consentimiento("sergio", "push", "otorgado", "suscripcion_web_push", notificaciones._iso_dt(dt), "sergio")
    h_str = notificaciones._hash_consentimiento("sergio", "push", "otorgado", "suscripcion_web_push", notificaciones._iso_dt("2026-12-03 10:47:21.0000000"), "sergio")
    assert h_dt == h_str
