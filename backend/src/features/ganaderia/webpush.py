"""Soporte Web Push estándar (RFC 8291 aes128gcm + RFC 8292 VAPID ES256) sin dependencias extra.

Reutiliza `cryptography` y `httpx` ya presentes en el backend.
Las claves VAPID se leen únicamente desde variables de entorno (`LAHERENCIA_VAPID_PUBLIC_KEY`,
`LAHERENCIA_VAPID_PRIVATE_KEY`, `LAHERENCIA_VAPID_SUBJECT`) y nunca se guardan en Git ni se loguean.
"""

from __future__ import annotations

import base64
import json
import os
import struct
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

ENV_VAPID_PUBLIC = "LAHERENCIA_VAPID_PUBLIC_KEY"
ENV_VAPID_PRIVATE = "LAHERENCIA_VAPID_PRIVATE_KEY"
ENV_VAPID_SUBJECT = "LAHERENCIA_VAPID_SUBJECT"
ENV_VAPID_FILE = "LAHERENCIA_VAPID_FILE"


def ruta_archivo_vapid() -> Path:
    """Ruta local fuera de Git donde se pueden guardar las claves VAPID del servidor."""
    custom = (os.environ.get(ENV_VAPID_FILE) or "").strip()
    if custom:
        return Path(custom)
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "LaHerencia" / "webpush_vapid.json"


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(texto: str) -> bytes:
    limpio = (texto or "").strip()
    pad = "=" * ((4 - len(limpio) % 4) % 4)
    return base64.urlsafe_b64decode(limpio + pad)


def config_vapid() -> dict | None:
    """Devuelve la configuración VAPID desde entorno o archivo local fuera de Git, o None si falta."""
    pub = (os.environ.get(ENV_VAPID_PUBLIC) or "").strip()
    priv = (os.environ.get(ENV_VAPID_PRIVATE) or "").strip()
    subj = (os.environ.get(ENV_VAPID_SUBJECT) or "mailto:admin@laherencia.local").strip()
    if pub and priv:
        return {"publicKey": pub, "privateKey": priv, "subject": subj}

    ruta = ruta_archivo_vapid()
    if ruta.is_file():
        try:
            data = json.loads(ruta.read_text(encoding="utf-8"))
            f_pub = (data.get("publicKey") or "").strip()
            f_priv = (data.get("privateKey") or "").strip()
            f_subj = (data.get("subject") or subj).strip()
            if f_pub and f_priv:
                return {"publicKey": f_pub, "privateKey": f_priv, "subject": f_subj}
        except Exception:
            return None
    return None


def guardar_claves_vapid_local(
    *, subject: str = "mailto:admin@laherencia.local", ruta: Path | None = None, forzar: bool = False
) -> Path:
    """Genera y guarda claves VAPID en un archivo local fuera de Git (nunca devuelve la clave privada)."""
    destino = ruta or ruta_archivo_vapid()
    if destino.exists() and not forzar:
        return destino
    pub, priv = generar_claves_vapid()
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(
        json.dumps({"publicKey": pub, "privateKey": priv, "subject": subject}, indent=2),
        encoding="utf-8",
    )
    return destino


def generar_claves_vapid() -> tuple[str, str]:
    """Genera un par de claves P-256 (public_b64url, private_b64url) para configuración externa (.env)."""
    priv = ec.generate_private_key(ec.SECP256R1())
    pub_bytes = priv.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    priv_num = priv.private_numbers().private_value.to_bytes(32, "big")
    return _b64u_encode(pub_bytes), _b64u_encode(priv_num)


def construir_header_vapid(
    endpoint: str,
    private_key_b64: str,
    public_key_b64: str,
    subject: str,
    *,
    ttl_segundos: int = 3600,
) -> str:
    """Arma la cabecera `Authorization: vapid t=<jwt>, k=<pub>` según RFC 8292 (ES256)."""
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("El endpoint de notificación push debe usar HTTPS.")
    aud = f"{parsed.scheme}://{parsed.netloc}"

    header = _b64u_encode(json.dumps({"typ": "JWT", "alg": "ES256"}, separators=(",", ":")).encode("utf-8"))
    claims = _b64u_encode(
        json.dumps(
            {"aud": aud, "exp": int(time.time()) + ttl_segundos, "sub": subject},
            separators=(",", ":"),
        ).encode("utf-8")
    )
    signing_input = f"{header}.{claims}".encode("ascii")

    priv_int = int.from_bytes(_b64u_decode(private_key_b64), "big")
    priv_key = ec.derive_private_key(priv_int, ec.SECP256R1())
    der_sig = priv_key.sign(signing_input, ec.ECDSA(hashes.SHA256()))
    r, s = utils.decode_dss_signature(der_sig)
    raw_sig = r.to_bytes(32, "big") + s.to_bytes(32, "big")
    token = f"{header}.{claims}.{_b64u_encode(raw_sig)}"
    return f"vapid t={token}, k={public_key_b64}"


def cifrar_payload_aes128gcm(
    payload_bytes: bytes,
    p256dh_b64: str,
    auth_b64: str,
    *,
    salt: bytes | None = None,
    as_private_key: ec.EllipticCurvePrivateKey | None = None,
) -> bytes:
    """Cifra un payload Web Push según RFC 8291 + RFC 8188 (`Content-Encoding: aes128gcm`)."""
    ua_pub_bytes = _b64u_decode(p256dh_b64)
    auth_secret = _b64u_decode(auth_b64)
    ua_pub = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua_pub_bytes)

    as_priv = as_private_key or ec.generate_private_key(ec.SECP256R1())
    as_pub_bytes = as_priv.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    ecdh_secret = as_priv.exchange(ec.ECDH(), ua_pub)
    salt_bytes = salt if salt is not None else os.urandom(16)

    # RFC 8291 §3.3: IKM = HKDF(salt=auth_secret, ikm=ecdh_secret, info="WebPush: info\0" || ua_pub || as_pub, L=32)
    key_info = b"WebPush: info\x00" + ua_pub_bytes + as_pub_bytes
    ikm = HKDF(algorithm=hashes.SHA256(), length=32, salt=auth_secret, info=key_info).derive(ecdh_secret)

    # RFC 8291 §3.4: CEK (16 bytes) y Nonce (12 bytes)
    cek = HKDF(algorithm=hashes.SHA256(), length=16, salt=salt_bytes, info=b"Content-Encoding: aes128gcm\x00").derive(ikm)
    nonce = HKDF(algorithm=hashes.SHA256(), length=12, salt=salt_bytes, info=b"Content-Encoding: nonce\x00").derive(ikm)

    # RFC 8188: plaintext || 0x02 (final record delimiter)
    ciphertext = AESGCM(cek).encrypt(nonce, payload_bytes + b"\x02", None)

    # RFC 8188 header: salt(16) || rs(4, big-endian uint32=4096) || idlen(1=65) || keyid(as_pub_bytes)
    header = salt_bytes + struct.pack("!IB", 4096, len(as_pub_bytes)) + as_pub_bytes
    return header + ciphertext


def enviar_web_push(
    endpoint: str,
    p256dh: str,
    auth: str,
    payload: dict,
    *,
    vapid_public: str,
    vapid_private: str,
    vapid_subject: str,
    ttl: int = 86400,
    http_post=None,
) -> tuple[int, str | None]:
    """Envía una notificación Web Push cifrada (aes128gcm + VAPID).

    Devuelve `(status_code, referencia_o_detalle)`. `http_post` es inyectable para pruebas aisladas.
    """
    body = cifrar_payload_aes128gcm(
        json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        p256dh,
        auth,
    )
    auth_header = construir_header_vapid(endpoint, vapid_private, vapid_public, vapid_subject)
    headers = {
        "Authorization": auth_header,
        "Content-Encoding": "aes128gcm",
        "Content-Type": "application/octet-stream",
        "TTL": str(ttl),
    }
    post_fn = http_post or httpx.post
    resp = post_fn(endpoint, content=body, headers=headers, timeout=10.0)
    ref = resp.headers.get("location") or resp.headers.get("x-message-id")
    return int(resp.status_code), ref
