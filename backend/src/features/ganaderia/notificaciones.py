"""Tablero anual de Sanidad · TB09: puerto de notificación al celular, consentimiento verificable,
estado de entrega, reintentos acotados y deduplicación (FR-T11 / §6 / R6 / PA-09).

Principios:
- **Fuente de verdad = el tablero.** El aviso al celular es un espejo; nunca reemplaza ni oculta el
  aviso visible en el tablero. Si falta consentimiento, el canal está indisponible o falla la entrega,
  el aviso permanece visible en el tablero y la operación nunca se bloquea.
- **Sin envíos reales no autorizados.** El adaptador por defecto es `AdaptadorSoloPantalla`
  (devuelve `canal_indisponible` sin salir a red). Para pruebas aisladas y LocalDB con datos sintéticos
  se provee `AdaptadorCelularSimulado`. Un proveedor real (WhatsApp/SMS/push) requiere decisión previa
  de Sergio y prueba real autorizada.
- **Deduplicación en tres capas:**
  1. Clave determinística `ClaveDeduplicacion` + índice `UNIQUE` (`UX_GanNotifEnv_Dedup`).
  2. Serialización con `ganaderia_transaction("agenda")` (`sp_getapplock`) ante ejecuciones concurrentes.
  3. Clave única `ClaveEvento` (`UX_GanNotifInt_ClaveEvento`) ante reintentos y confirmaciones repetidas.
- **Sin datos sensibles ni términos internos** en mensajes o etiquetas de pantalla (Constitución / FR-015).
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Protocol

CANALES = ("pantalla", "celular_simulado", "whatsapp", "sms", "push")
ESTADOS_CONSENTIMIENTO = ("pendiente", "otorgado", "revocado")
ESTADOS_ENTREGA = (
    "pendiente_envio",
    "sin_consentimiento",
    "canal_indisponible",
    "reintento_pendiente",
    "enviado",
    "entregado",
    "fallido",
)
RESULTADOS_ENVIO = (
    "aceptado",
    "entregado",
    "falla_transitoria",
    "falla_permanente",
    "canal_indisponible",
)

DESTINATARIOS_POR_TIPO = {
    "faltante-insumo": ("sergio", "Sergio"),
    "ventana-sin-fecha": ("sergio", "Sergio"),
    "diagnostico-vencido": ("miguel", "Miguel Basterrechea"),
    "diagnostico-sin-revision": ("miguel", "Miguel Basterrechea"),
    "diagnostico-seguimiento": ("miguel", "Miguel Basterrechea"),
}

# Etiquetas en lenguaje de negocio para el tablero (FR-015: nunca términos internos ni códigos).
ETIQUETAS_TABLERO = {
    "pendiente_envio": "Visible en el tablero · pendiente de envío",
    "sin_consentimiento": "Visible en el tablero · falta autorización del destinatario",
    "canal_indisponible": "Visible en el tablero · canal celular próximamente",
    "reintento_pendiente": "Visible en el tablero · envío pendiente",
    "enviado": "Aviso enviado al celular",
    "entregado": "Aviso entregado al celular",
    "fallido": "Visible en el tablero · aviso no enviado",
}

MINUTOS_BACKOFF_BASE = 5
MAX_INTENTOS_DEFAULT = 3


# ---------------------------------------------------------------- puerto y adaptadores (R6)


@dataclass(frozen=True)
class ResultadoEnvio:
    estado: str  # aceptado | entregado | falla_transitoria | falla_permanente | canal_indisponible
    referencia_proveedor: str | None = None
    detalle: str | None = None


class CanalNotificacion(Protocol):
    """Puerto desacoplado de envío al celular (spec §6 / R6)."""

    nombre_canal: str

    def enviar(
        self,
        *,
        destinatario_clave: str,
        destino_ref: str | None,
        mensaje: str,
        clave_deduplicacion: str,
        intento: int,
    ) -> ResultadoEnvio: ...


class AdaptadorSoloPantalla:
    """Implementación por defecto segura: no envía nada fuera del sistema (degradación segura)."""

    nombre_canal: str = "pantalla"

    def enviar(
        self,
        *,
        destinatario_clave: str,
        destino_ref: str | None,
        mensaje: str,
        clave_deduplicacion: str,
        intento: int,
    ) -> ResultadoEnvio:
        return ResultadoEnvio(
            estado="canal_indisponible",
            referencia_proveedor=None,
            detalle="Canal celular aún no configurado; aviso conservado en el tablero.",
        )


class AdaptadorCelularSimulado:
    """Adaptador simulado para verificar TB09 con datos sintéticos sin envíos reales.

    Admite:
    - `comportamiento`: estado fijo o lista de resultados secuenciales por intento
      (p. ej. `["falla_transitoria", "falla_transitoria", "aceptado"]`).
    - `por_clave`: mapa opcional `clave_deduplicacion -> lista de estados`.
    Registra cada invocación en `self.llamadas` para verificar deduplicación estricta.
    """

    nombre_canal: str = "celular_simulado"

    def __init__(
        self,
        comportamiento: str | list[str] = "aceptado",
        *,
        por_clave: dict[str, list[str]] | None = None,
        prefijo_ref: str = "SIM",
    ) -> None:
        self._secuencia = [comportamiento] if isinstance(comportamiento, str) else list(comportamiento)
        self._por_clave = {k: list(v) for k, v in (por_clave or {}).items()}
        self._prefijo_ref = prefijo_ref
        self._contador = 0
        self.llamadas: list[dict] = []

    def enviar(
        self,
        *,
        destinatario_clave: str,
        destino_ref: str | None,
        mensaje: str,
        clave_deduplicacion: str,
        intento: int,
    ) -> ResultadoEnvio:
        self._contador += 1
        seq = self._por_clave.get(clave_deduplicacion, self._secuencia)
        idx = min(max(intento - 1, 0), len(seq) - 1) if seq else 0
        estado = seq[idx] if seq else "aceptado"
        if estado not in RESULTADOS_ENVIO:
            raise ValueError(f"Estado simulado inválido: {estado}")

        ref = f"{self._prefijo_ref}-{self._contador:04d}" if estado in ("aceptado", "entregado") else None
        self.llamadas.append({
            "destinatarioClave": destinatario_clave,
            "destinoRef": destino_ref,
            "claveDeduplicacion": clave_deduplicacion,
            "intento": intento,
            "estado": estado,
            "referenciaProveedor": ref,
        })
        detalles = {
            "aceptado": "Aceptado por adaptador simulado.",
            "entregado": "Entregado por adaptador simulado.",
            "falla_transitoria": "Timeout transitorio simulado del proveedor.",
            "falla_permanente": "Destino rechazado en forma permanente (simulado).",
            "canal_indisponible": "Proveedor celular temporalmente no disponible (simulado).",
        }
        return ResultadoEnvio(estado=estado, referencia_proveedor=ref, detalle=detalles[estado])


class AdaptadorWebPush:
    """Adaptador real de Notificación Push en el celular desde la web (RFC 8291/8292).

    - Lee claves VAPID desde entorno (`webpush.config_vapid()`): si no están configuradas,
      degrada de forma segura devolviendo `canal_indisponible` (nunca bloquea ni falla).
    - Si el destinatario no tiene suscripciones activas, devuelve `canal_indisponible`.
    - Mapea 200/201/202 → `aceptado`; 404/410 → desactiva suscripción expirada y si todas
      expiraron devuelve `falla_permanente`; 429/5xx/error de red → `falla_transitoria`.
    - Permite inyectar `http_post` para pruebas aisladas sin salida a red.
    """

    nombre_canal: str = "push"

    def __init__(self, *, http_post=None, vapid_cfg: dict | None = None) -> None:
        self._http_post = http_post
        self._vapid_cfg = vapid_cfg

    def enviar(
        self,
        *,
        destinatario_clave: str,
        destino_ref: str | None,
        mensaje: str,
        clave_deduplicacion: str,
        intento: int,
    ) -> ResultadoEnvio:
        from src.db.connection import execute_write, fetch_all
        from src.features.ganaderia import webpush

        cfg = self._vapid_cfg if self._vapid_cfg is not None else webpush.config_vapid()
        if not cfg:
            return ResultadoEnvio(
                estado="canal_indisponible",
                referencia_proveedor=None,
                detalle="Notificaciones push web aún no configuradas en el servidor.",
            )
        if not _tabla_existe("GanNotificacionSuscripcionPush"):
            return ResultadoEnvio(
                estado="canal_indisponible",
                referencia_proveedor=None,
                detalle="Tabla de suscripciones push pendiente de migración.",
            )

        subs = fetch_all(
            "SELECT IdSuscripcion AS idSuscripcion, Endpoint AS endpoint, "
            "P256dh AS p256dh, AuthSecret AS authSecret "
            "FROM dbo.GanNotificacionSuscripcionPush "
            "WHERE DestinatarioClave = ? AND Activa = 1 AND Anulado = 0 "
            "ORDER BY IdSuscripcion DESC",
            (destinatario_clave,),
        )
        if not subs:
            return ResultadoEnvio(
                estado="canal_indisponible",
                referencia_proveedor=None,
                detalle="El destinatario no tiene ningún celular suscripto todavía.",
            )

        payload = {
            "title": "La Herencia · Sanidad",
            "body": mensaje,
            "url": "/ganaderia/sanidad/tablero",
            "tag": clave_deduplicacion[:64],
        }

        aceptados: list[str] = []
        hubo_transitoria = False
        ultimo_err: str | None = None

        for s in subs:
            try:
                status, ref = webpush.enviar_web_push(
                    s["endpoint"],
                    s["p256dh"],
                    s["authSecret"],
                    payload,
                    vapid_public=cfg["publicKey"],
                    vapid_private=cfg["privateKey"],
                    vapid_subject=cfg["subject"],
                    http_post=self._http_post,
                )
            except Exception as exc:
                hubo_transitoria = True
                ultimo_err = f"Error de conexión push ({type(exc).__name__})."
                execute_write(
                    "UPDATE dbo.GanNotificacionSuscripcionPush SET UltimoError = ? WHERE IdSuscripcion = ?",
                    (ultimo_err[:160], s["idSuscripcion"]),
                )
                continue

            if status in (200, 201, 202):
                ref_ok = (ref or f"push-{s['idSuscripcion']}-{intento}")[:80]
                aceptados.append(ref_ok)
                execute_write(
                    "UPDATE dbo.GanNotificacionSuscripcionPush "
                    "SET UltimoError = NULL, FechaUltimoEnvio = SYSDATETIME() WHERE IdSuscripcion = ?",
                    (s["idSuscripcion"],),
                )
            elif status in (404, 410):
                ultimo_err = f"Suscripción expirada (HTTP {status})."
                execute_write(
                    "UPDATE dbo.GanNotificacionSuscripcionPush "
                    "SET Activa = 0, UltimoError = ? WHERE IdSuscripcion = ?",
                    (ultimo_err[:160], s["idSuscripcion"]),
                )
            else:
                hubo_transitoria = True
                ultimo_err = f"Respuesta transitoria del servicio push (HTTP {status})."
                execute_write(
                    "UPDATE dbo.GanNotificacionSuscripcionPush SET UltimoError = ? WHERE IdSuscripcion = ?",
                    (ultimo_err[:160], s["idSuscripcion"]),
                )

        if aceptados:
            return ResultadoEnvio(
                estado="aceptado",
                referencia_proveedor=aceptados[0],
                detalle=f"Notificación push aceptada en {len(aceptados)} dispositivo(s).",
            )
        if hubo_transitoria:
            return ResultadoEnvio(
                estado="falla_transitoria",
                referencia_proveedor=None,
                detalle=ultimo_err or "Falla transitoria al enviar notificación push.",
            )
        return ResultadoEnvio(
            estado="falla_permanente",
            referencia_proveedor=None,
            detalle=ultimo_err or "Suscripción push vencida o inválida.",
        )


def _hash_endpoint(endpoint: str) -> str:
    return hashlib.sha256(endpoint.strip().encode("utf-8")).hexdigest()


def config_push_para_usuario(usuario: str | None) -> dict:
    """Devuelve si el canal push está disponible en el servidor y si el usuario ya está suscripto."""
    from src.db.connection import fetch_one
    from src.features.ganaderia import webpush

    cfg = webpush.config_vapid()
    dest_clave = normalizar_destinatario_clave(usuario)
    suscripto = False
    dispositivos = 0
    if _tabla_existe("GanNotificacionSuscripcionPush"):
        row = fetch_one(
            "SELECT COUNT(*) AS n FROM dbo.GanNotificacionSuscripcionPush "
            "WHERE DestinatarioClave = ? AND Activa = 1 AND Anulado = 0",
            (dest_clave,),
        )
        dispositivos = int(row["n"] or 0) if row else 0
        suscripto = dispositivos > 0
    return {
        "disponible": bool(cfg),
        "publicKey": cfg["publicKey"] if cfg else None,
        "suscripto": suscripto,
        "dispositivosActivos": dispositivos,
    }


def registrar_suscripcion_push(datos: dict, usuario: str | None) -> dict:
    """Guarda la suscripción Web Push del celular y registra consentimiento verificable `push`."""
    from urllib.parse import urlparse
    from src.db.connection import execute_insert_returning_id, execute_write, fetch_one, ganaderia_transaction

    endpoint = (datos.get("endpoint") or "").strip()
    p256dh = (datos.get("p256dh") or "").strip()
    auth = (datos.get("auth") or "").strip()
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("La suscripción del navegador debe usar una dirección segura (HTTPS).")
    if not p256dh or not auth:
        raise ValueError("Faltan las claves de cifrado de la suscripción del navegador.")

    dest_nombre = (datos.get("destinatarioNombre") or usuario or "").strip() or "Usuario"
    dest_clave = normalizar_destinatario_clave(datos.get("destinatarioClave") or dest_nombre)
    label = (datos.get("dispositivoLabel") or "Celular web").strip()[:80]
    ep_hash = _hash_endpoint(endpoint)

    with ganaderia_transaction("agenda"):
        ya = fetch_one(
            "SELECT IdSuscripcion AS idSuscripcion FROM dbo.GanNotificacionSuscripcionPush "
            "WHERE EndpointHash = ? AND Anulado = 0",
            (ep_hash,),
        )
        if ya is None:
            id_sub = int(execute_insert_returning_id(
                "INSERT INTO dbo.GanNotificacionSuscripcionPush "
                "(DestinatarioClave, EndpointHash, Endpoint, P256dh, AuthSecret, DispositivoLabel, Activa, Usuario) "
                "OUTPUT INSERTED.IdSuscripcion VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
                (dest_clave, ep_hash, endpoint[:1000], p256dh[:200], auth[:100], label, usuario),
            ))
        else:
            id_sub = int(ya["idSuscripcion"])
            execute_write(
                "UPDATE dbo.GanNotificacionSuscripcionPush "
                "SET DestinatarioClave = ?, Endpoint = ?, P256dh = ?, AuthSecret = ?, "
                "DispositivoLabel = ?, Activa = 1, UltimoError = NULL, Usuario = ? "
                "WHERE IdSuscripcion = ?",
                (dest_clave, endpoint[:1000], p256dh[:200], auth[:100], label, usuario, id_sub),
            )

        cons = registrar_consentimiento(
            {
                "destinatarioClave": dest_clave,
                "destinatarioNombre": dest_nombre,
                "canal": "push",
                "destinoRef": f"webpush:{ep_hash[:12]}",
                "estado": "otorgado",
                "fuenteVerificacion": "suscripcion_web_push",
                "nota": label,
            },
            usuario,
        )

    return {
        "idSuscripcion": id_sub,
        "destinatarioClave": dest_clave,
        "canal": "push",
        "activa": True,
        "consentimientoVerificado": cons["verificado"],
    }


def revocar_suscripcion_push(
    destinatario_clave: str,
    endpoint: str | None,
    usuario: str | None,
) -> dict:
    """Desactiva una o todas las suscripciones push del destinatario y revoca consentimiento si no quedan activas."""
    from src.db.connection import execute_write, fetch_one, ganaderia_transaction

    clave = normalizar_destinatario_clave(destinatario_clave)
    with ganaderia_transaction("agenda"):
        if endpoint:
            execute_write(
                "UPDATE dbo.GanNotificacionSuscripcionPush SET Activa = 0 "
                "WHERE DestinatarioClave = ? AND EndpointHash = ? AND Anulado = 0",
                (clave, _hash_endpoint(endpoint)),
            )
        else:
            execute_write(
                "UPDATE dbo.GanNotificacionSuscripcionPush SET Activa = 0 "
                "WHERE DestinatarioClave = ? AND Anulado = 0",
                (clave,),
            )

        restantes = fetch_one(
            "SELECT COUNT(*) AS n FROM dbo.GanNotificacionSuscripcionPush "
            "WHERE DestinatarioClave = ? AND Activa = 1 AND Anulado = 0",
            (clave,),
        )
        n_rest = int(restantes["n"] or 0) if restantes else 0
        if n_rest == 0:
            registrar_consentimiento(
                {
                    "destinatarioClave": clave,
                    "destinatarioNombre": clave.title(),
                    "canal": "push",
                    "estado": "revocado",
                    "fuenteVerificacion": "desuscripcion_web_push",
                },
                usuario,
            )

    return {
        "destinatarioClave": clave,
        "dispositivosActivos": n_rest,
        "consentimientoRevocado": n_rest == 0,
    }


# ---------------------------------------------------------------- helpers puros


def normalizar_destinatario_clave(nombre: str | None) -> str:
    """Convierte un nombre de destinatario en clave estable (p. ej. 'Miguel Basterrechea' → 'miguel')."""
    texto = unicodedata.normalize("NFKD", (nombre or "").strip().lower())
    texto = "".join(ch for ch in texto if not unicodedata.combining(ch))
    tokens = re.findall(r"[a-z0-9]+", texto)
    if not tokens:
        return "sergio"
    if tokens[0] in ("sergio", "miguel", "sierra"):
        return tokens[0]
    return "-".join(tokens)[:60]


def destinatario_para_aviso(aviso: dict) -> tuple[str, str]:
    """Devuelve `(destinatario_clave, destinatario_nombre)` respetando la especificación."""
    tipo = (aviso.get("tipo") or "").strip()
    por_defecto = DESTINATARIOS_POR_TIPO.get(tipo, ("sergio", "Sergio"))
    explicit = (aviso.get("destinatario") or "").strip()
    if explicit:
        return normalizar_destinatario_clave(explicit), explicit[:80]
    return por_defecto


def clave_deduplicacion_aviso(
    aviso: dict,
    *,
    fecha_ref: date,
    id_establecimiento: int | None = None,
) -> str:
    """Genera la clave determinística de negocio para deduplicar el aviso."""
    tipo = (aviso.get("tipo") or "aviso").strip().lower()
    dest_clave, _ = destinatario_para_aviso(aviso)
    est = id_establecimiento if id_establecimiento is not None else 0
    j_id = aviso.get("idJornada") or 0
    t_id = aviso.get("idTarea") or 0
    p_id = aviso.get("idProducto") or 0
    if tipo == "faltante-insumo":
        clave = f"faltante-insumo:est{est}:j{j_id}:t{t_id}:p{p_id}:{fecha_ref.isoformat()}:{dest_clave}"
    elif tipo == "ventana-sin-fecha":
        clave = f"ventana-sin-fecha:est{est}:j{j_id}:t{t_id}:{fecha_ref.isoformat()}:{dest_clave}"
    else:
        clave = f"{tipo}:est{est}:j{j_id}:t{t_id}:{fecha_ref.isoformat()}:{dest_clave}"
    return clave[:120]


def _hash_consentimiento(
    destinatario_clave: str,
    canal: str,
    estado: str,
    fuente: str,
    fecha_iso: str,
    usuario: str | None,
) -> str:
    base = f"{destinatario_clave}|{canal}|{estado}|{fuente}|{fecha_iso}|{(usuario or '').strip().lower()}"
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def _limpiar_mensaje(texto: str) -> str:
    limpio = " ".join((texto or "").split()).strip()
    if not limpio:
        raise ValueError("El aviso necesita un texto en lenguaje de negocio.")
    return limpio[:300]


def _tabla_existe(nombre: str) -> bool:
    from src.db.connection import fetch_one

    row = fetch_one("SELECT OBJECT_ID(?) AS obj", (f"dbo.{nombre}",))
    return bool(row and row["obj"] is not None)


def _ahora_dt(ahora: datetime | None = None) -> datetime:
    dt = ahora or datetime.now()
    return dt.replace(microsecond=0)


def _iso_dt(val) -> str | None:
    if val is None:
        return None
    if hasattr(val, "isoformat"):
        return val.isoformat(timespec="seconds") if isinstance(val, datetime) else val.isoformat()
    s = str(val).strip()
    try:
        # SQL Server Express / pyodbc devuelve DATETIME2 como str 'YYYY-MM-DD HH:MM:SS.0000000'
        s_norm = s.replace(" ", "T")
        if "." in s_norm:
            base, frac = s_norm.split(".", 1)
            frac_digits = "".join(ch for ch in frac if ch.isdigit())
            s_norm = f"{base}.{frac_digits[:6]}" if frac_digits else base
        return datetime.fromisoformat(s_norm).isoformat(timespec="seconds")
    except ValueError:
        return s


# ---------------------------------------------------------------- consentimiento verificable


def registrar_consentimiento(
    datos: dict,
    usuario: str | None,
    *,
    ahora: datetime | None = None,
) -> dict:
    """Registra o actualiza el consentimiento verificable de un destinatario para un canal.

    Persiste fuente de verificación, sello temporal, autor y hash SHA-256 verificable.
    """
    from src.db.connection import execute_insert_returning_id, execute_write, fetch_one, ganaderia_transaction

    dest_nombre = (datos.get("destinatarioNombre") or datos.get("destinatarioClave") or "").strip()
    if not dest_nombre:
        raise ValueError("Indicá el destinatario del consentimiento.")
    dest_clave = normalizar_destinatario_clave(datos.get("destinatarioClave") or dest_nombre)

    canal = (datos.get("canal") or "").strip()
    if canal not in CANALES:
        raise ValueError("Elegí un canal válido para el consentimiento.")

    estado = (datos.get("estado") or "").strip()
    if estado not in ESTADOS_CONSENTIMIENTO:
        raise ValueError("Elegí un estado de consentimiento válido (pendiente, otorgado o revocado).")

    fuente = (datos.get("fuenteVerificacion") or "").strip()
    if not fuente:
        raise ValueError("Indicá cómo se verificó el consentimiento del destinatario.")

    destino_ref = (datos.get("destinoRef") or "").strip()[:80] or None
    nota = (datos.get("nota") or "").strip()[:300] or None
    ts = _ahora_dt(ahora)
    fecha_rev = ts if estado == "revocado" else None
    comprobante = _hash_consentimiento(dest_clave, canal, estado, fuente, ts.isoformat(timespec="seconds"), usuario)

    with ganaderia_transaction("agenda"):
        existente = fetch_one(
            "SELECT IdConsentimiento AS idConsentimiento FROM dbo.GanNotificacionConsentimiento "
            "WHERE DestinatarioClave = ? AND Canal = ? AND Anulado = 0",
            (dest_clave, canal),
        )
        if existente is None:
            id_cons = int(execute_insert_returning_id(
                "INSERT INTO dbo.GanNotificacionConsentimiento "
                "(DestinatarioClave, DestinatarioNombre, Canal, DestinoRef, Estado, FuenteVerificacion, "
                "ComprobanteHash, FechaConsentimiento, FechaRevocacion, Nota, Usuario) "
                "OUTPUT INSERTED.IdConsentimiento "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    dest_clave,
                    dest_nombre[:80],
                    canal,
                    destino_ref,
                    estado,
                    fuente[:60],
                    comprobante,
                    ts,
                    fecha_rev,
                    nota,
                    usuario,
                ),
            ))
        else:
            id_cons = int(existente["idConsentimiento"])
            execute_write(
                "UPDATE dbo.GanNotificacionConsentimiento "
                "SET DestinatarioNombre = ?, DestinoRef = COALESCE(?, DestinoRef), Estado = ?, "
                "FuenteVerificacion = ?, ComprobanteHash = ?, FechaConsentimiento = ?, "
                "FechaRevocacion = ?, Nota = ?, Usuario = ? "
                "WHERE IdConsentimiento = ?",
                (
                    dest_nombre[:80],
                    destino_ref,
                    estado,
                    fuente[:60],
                    comprobante,
                    ts,
                    fecha_rev,
                    nota,
                    usuario,
                    id_cons,
                ),
            )

    return {
        "idConsentimiento": id_cons,
        "destinatarioClave": dest_clave,
        "destinatarioNombre": dest_nombre[:80],
        "canal": canal,
        "destinoRef": destino_ref,
        "estado": estado,
        "fuenteVerificacion": fuente[:60],
        "comprobanteHash": comprobante,
        "fechaConsentimiento": ts.isoformat(timespec="seconds"),
        "fechaRevocacion": fecha_rev.isoformat(timespec="seconds") if fecha_rev else None,
        "verificado": estado == "otorgado",
    }


def _consentimiento_vigente(destinatario_clave: str, canal: str) -> dict | None:
    """Devuelve el consentimiento otorgado y con comprobante íntegro, o None si falta/fue revocado."""
    from src.db.connection import fetch_one

    row = fetch_one(
        "SELECT IdConsentimiento AS idConsentimiento, DestinatarioClave AS destinatarioClave, "
        "DestinatarioNombre AS destinatarioNombre, Canal AS canal, DestinoRef AS destinoRef, "
        "Estado AS estado, FuenteVerificacion AS fuenteVerificacion, ComprobanteHash AS comprobanteHash, "
        "FechaConsentimiento AS fechaConsentimiento, FechaRevocacion AS fechaRevocacion, Usuario AS usuario "
        "FROM dbo.GanNotificacionConsentimiento "
        "WHERE DestinatarioClave = ? AND Canal = ? AND Anulado = 0",
        (destinatario_clave, canal),
    )
    if row is None or row["estado"] != "otorgado":
        return None
    fecha_iso = _iso_dt(row["fechaConsentimiento"]) or ""
    esperado = _hash_consentimiento(
        row["destinatarioClave"],
        row["canal"],
        row["estado"],
        row["fuenteVerificacion"],
        fecha_iso,
        row.get("usuario"),
    )
    if row["comprobanteHash"] != esperado:
        return None
    return row


def listar_consentimientos(destinatario_clave: str | None = None) -> list[dict]:
    """Lista consentimientos registrados (solo lectura; devuelve vacío si falta el DDL)."""
    from src.db.connection import fetch_all

    if not _tabla_existe("GanNotificacionConsentimiento"):
        return []
    filtros = ["Anulado = 0"]
    params: list = []
    if destinatario_clave:
        filtros.append("DestinatarioClave = ?")
        params.append(normalizar_destinatario_clave(destinatario_clave))
    filas = fetch_all(
        "SELECT IdConsentimiento AS idConsentimiento, DestinatarioClave AS destinatarioClave, "
        "DestinatarioNombre AS destinatarioNombre, Canal AS canal, DestinoRef AS destinoRef, "
        "Estado AS estado, FuenteVerificacion AS fuenteVerificacion, ComprobanteHash AS comprobanteHash, "
        "FechaConsentimiento AS fechaConsentimiento, FechaRevocacion AS fechaRevocacion, Nota AS nota, "
        "Usuario AS usuario "
        f"FROM dbo.GanNotificacionConsentimiento WHERE {' AND '.join(filtros)} "
        "ORDER BY DestinatarioClave, Canal",
        tuple(params),
    )
    for f in filas:
        f["fechaConsentimiento"] = _iso_dt(f.get("fechaConsentimiento"))
        f["fechaRevocacion"] = _iso_dt(f.get("fechaRevocacion"))
        esperado = _hash_consentimiento(
            f["destinatarioClave"],
            f["canal"],
            f["estado"],
            f["fuenteVerificacion"],
            f["fechaConsentimiento"] or "",
            f.get("usuario"),
        )
        f["verificado"] = bool(f["estado"] == "otorgado" and f["comprobanteHash"] == esperado)
    return filas


# ---------------------------------------------------------------- despacho, reintentos y deduplicación


def _registrar_evento_intento(
    id_notificacion: int,
    numero_intento: int,
    tipo_evento: str,
    clave_evento: str,
    resultado: str,
    referencia_proveedor: str | None,
    detalle: str | None,
    usuario: str | None,
    ts: datetime,
) -> bool:
    """Inserta en `GanNotificacionIntento` de forma idempotente por `ClaveEvento`.

    Devuelve True si insertó un evento nuevo, False si ya existía (duplicado).
    """
    from src.db.connection import execute_write, fetch_one

    ya = fetch_one(
        "SELECT IdIntento FROM dbo.GanNotificacionIntento WHERE ClaveEvento = ?",
        (clave_evento[:120],),
    )
    if ya is not None:
        return False
    execute_write(
        "INSERT INTO dbo.GanNotificacionIntento "
        "(IdNotificacion, NumeroIntento, TipoEvento, ClaveEvento, Resultado, "
        "ReferenciaProveedor, Detalle, FechaEvento, Usuario) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            id_notificacion,
            numero_intento,
            tipo_evento,
            clave_evento[:120],
            resultado,
            (referencia_proveedor or "")[:80] or None,
            (detalle or "")[:200] or None,
            ts,
            usuario,
        ),
    )
    return True


def _ejecutar_envio_en_tx(
    *,
    envio: dict,
    adaptador: CanalNotificacion,
    usuario: str | None,
    ts: datetime,
    forzar_reintento: bool,
) -> dict:
    """Evalúa consentimiento, deduplicación, backoff y ejecuta el envío dentro de la transacción activa."""
    from src.db.connection import execute_write

    id_notif = int(envio["idNotificacion"])
    estado_actual = envio["estadoEntrega"]
    canal = envio["canal"]
    dest_clave = envio["destinatarioClave"]
    clave_dedup = envio["claveDeduplicacion"]
    intentos_previos = int(envio["intentos"])
    max_intentos = int(envio["maxIntentos"])

    # 1. Deduplicación: si ya fue enviado o entregado, jamás volver a enviar.
    if estado_actual in ("enviado", "entregado"):
        return {
            "idNotificacion": id_notif,
            "claveDeduplicacion": clave_dedup,
            "tipoAviso": envio["tipoAviso"],
            "destinatarioClave": dest_clave,
            "destinatarioNombre": envio["destinatarioNombre"],
            "canal": canal,
            "estadoEntrega": estado_actual,
            "etiquetaTablero": ETIQUETAS_TABLERO[estado_actual],
            "intentos": intentos_previos,
            "maxIntentos": max_intentos,
            "referenciaProveedor": envio.get("referenciaProveedor"),
            "duplicado": True,
            "envioRealizado": False,
            "visibleEnTablero": True,
        }

    # 2. Si agotó reintentos y no se forzó manualmente, no reenviar.
    if estado_actual == "fallido" and not forzar_reintento:
        return {
            "idNotificacion": id_notif,
            "claveDeduplicacion": clave_dedup,
            "tipoAviso": envio["tipoAviso"],
            "destinatarioClave": dest_clave,
            "destinatarioNombre": envio["destinatarioNombre"],
            "canal": canal,
            "estadoEntrega": estado_actual,
            "etiquetaTablero": ETIQUETAS_TABLERO[estado_actual],
            "intentos": intentos_previos,
            "maxIntentos": max_intentos,
            "referenciaProveedor": envio.get("referenciaProveedor"),
            "duplicado": True,
            "envioRealizado": False,
            "visibleEnTablero": True,
        }

    # 3. Respetar ventana de backoff en reintento pendiente salvo que se fuerce.
    proximo = envio.get("fechaProximoReintento")
    if (
        estado_actual == "reintento_pendiente"
        and proximo is not None
        and not forzar_reintento
        and isinstance(proximo, datetime)
        and ts < proximo
    ):
        return {
            "idNotificacion": id_notif,
            "claveDeduplicacion": clave_dedup,
            "tipoAviso": envio["tipoAviso"],
            "destinatarioClave": dest_clave,
            "destinatarioNombre": envio["destinatarioNombre"],
            "canal": canal,
            "estadoEntrega": estado_actual,
            "etiquetaTablero": ETIQUETAS_TABLERO[estado_actual],
            "intentos": intentos_previos,
            "maxIntentos": max_intentos,
            "referenciaProveedor": envio.get("referenciaProveedor"),
            "fechaProximoReintento": _iso_dt(proximo),
            "duplicado": False,
            "pendienteBackoff": True,
            "envioRealizado": False,
            "visibleEnTablero": True,
        }

    # 4. Consentimiento verificable obligatorio para cualquier canal externo al tablero.
    cons = None
    if canal != "pantalla":
        cons = _consentimiento_vigente(dest_clave, canal)
        if cons is None:
            execute_write(
                "UPDATE dbo.GanNotificacionEnvio "
                "SET EstadoEntrega = N'sin_consentimiento', IdConsentimiento = NULL, "
                "UltimoResultado = N'Falta consentimiento verificable del destinatario.', "
                "FechaProximoReintento = NULL, FechaUltimoIntento = ? "
                "WHERE IdNotificacion = ?",
                (ts, id_notif),
            )
            _registrar_evento_intento(
                id_notif,
                intentos_previos,
                "bloqueo",
                f"bloqueo:{id_notif}:sin-consentimiento:{intentos_previos}",
                "sin_consentimiento",
                None,
                "Envío retenido por falta de consentimiento verificable; aviso visible en el tablero.",
                usuario,
                ts,
            )
            return {
                "idNotificacion": id_notif,
                "claveDeduplicacion": clave_dedup,
                "tipoAviso": envio["tipoAviso"],
                "destinatarioClave": dest_clave,
                "destinatarioNombre": envio["destinatarioNombre"],
                "canal": canal,
                "estadoEntrega": "sin_consentimiento",
                "etiquetaTablero": ETIQUETAS_TABLERO["sin_consentimiento"],
                "intentos": intentos_previos,
                "maxIntentos": max_intentos,
                "referenciaProveedor": None,
                "duplicado": False,
                "envioRealizado": False,
                "visibleEnTablero": True,
            }

    # 5. Invocar al puerto/adaptador
    num_intento = intentos_previos + 1
    res = adaptador.enviar(
        destinatario_clave=dest_clave,
        destino_ref=cons["destinoRef"] if cons else None,
        mensaje=envio["mensajeResumen"],
        clave_deduplicacion=clave_dedup,
        intento=num_intento,
    )
    if res.estado not in RESULTADOS_ENVIO:
        raise ValueError(f"El adaptador devolvió un resultado no reconocido: {res.estado}")

    nuevo_estado: str
    prox_reintento: datetime | None = None
    fecha_entrega: datetime | None = None
    nuevo_intentos = num_intento

    if res.estado == "aceptado":
        nuevo_estado = "enviado"
    elif res.estado == "entregado":
        nuevo_estado = "entregado"
        fecha_entrega = ts
    elif res.estado == "canal_indisponible":
        nuevo_estado = "canal_indisponible"
        # No quema el tope de reintentos mientras el canal no esté disponible
        nuevo_intentos = intentos_previos
    elif res.estado == "falla_transitoria":
        if num_intento < max_intentos:
            nuevo_estado = "reintento_pendiente"
            prox_reintento = ts + timedelta(minutes=MINUTOS_BACKOFF_BASE * num_intento)
        else:
            nuevo_estado = "fallido"
    else:  # falla_permanente
        nuevo_estado = "fallido"

    execute_write(
        "UPDATE dbo.GanNotificacionEnvio "
        "SET IdConsentimiento = ?, EstadoEntrega = ?, Intentos = ?, UltimoResultado = ?, "
        "ReferenciaProveedor = COALESCE(?, ReferenciaProveedor), "
        "FechaProximoReintento = ?, FechaUltimoIntento = ?, FechaEntrega = COALESCE(?, FechaEntrega) "
        "WHERE IdNotificacion = ?",
        (
            int(cons["idConsentimiento"]) if cons else None,
            nuevo_estado,
            nuevo_intentos,
            (res.detalle or res.estado)[:160],
            res.referencia_proveedor,
            prox_reintento,
            ts,
            fecha_entrega,
            id_notif,
        ),
    )
    clave_ev = (
        f"canal-indisp:{id_notif}:{ts.isoformat(timespec='seconds')}:{nuevo_intentos}"
        if res.estado == "canal_indisponible"
        else f"envio:{id_notif}:{num_intento}"
    )
    _registrar_evento_intento(
        id_notif,
        nuevo_intentos,
        "envio" if res.estado != "canal_indisponible" else "bloqueo",
        clave_ev,
        res.estado,
        res.referencia_proveedor,
        res.detalle,
        usuario,
        ts,
    )

    return {
        "idNotificacion": id_notif,
        "claveDeduplicacion": clave_dedup,
        "tipoAviso": envio["tipoAviso"],
        "destinatarioClave": dest_clave,
        "destinatarioNombre": envio["destinatarioNombre"],
        "canal": canal,
        "estadoEntrega": nuevo_estado,
        "etiquetaTablero": ETIQUETAS_TABLERO[nuevo_estado],
        "intentos": nuevo_intentos,
        "maxIntentos": max_intentos,
        "referenciaProveedor": res.referencia_proveedor or envio.get("referenciaProveedor"),
        "fechaProximoReintento": _iso_dt(prox_reintento),
        "fechaEntrega": _iso_dt(fecha_entrega),
        "duplicado": False,
        "envioRealizado": res.estado in ("aceptado", "entregado"),
        "visibleEnTablero": True,
    }


def despachar_aviso(
    aviso: dict,
    *,
    canal: str | None = None,
    adaptador: CanalNotificacion | None = None,
    fecha_ref: date | None = None,
    id_establecimiento: int | None = None,
    max_intentos: int = MAX_INTENTOS_DEFAULT,
    usuario: str | None = None,
    ahora: datetime | None = None,
    forzar_reintento: bool = False,
) -> dict:
    """Encola y despacha un aviso del Tablero de forma idempotente y serializada.

    Por defecto usa `AdaptadorSoloPantalla` (nunca realiza envíos reales no autorizados).
    """
    from src.db.connection import execute_insert_returning_id, fetch_one, ganaderia_transaction

    if max_intentos < 1 or max_intentos > 10:
        raise ValueError("El máximo de reintentos debe estar entre 1 y 10.")

    adp = adaptador or AdaptadorSoloPantalla()
    canal_eff = (canal or adp.nombre_canal).strip()
    if canal_eff not in CANALES:
        raise ValueError("Elegí un canal válido.")

    ref = fecha_ref or date.today()
    ts = _ahora_dt(ahora)
    tipo_aviso = (aviso.get("tipo") or "aviso").strip()[:40]
    mensaje = _limpiar_mensaje(aviso.get("texto") or "")
    dest_clave, dest_nombre = destinatario_para_aviso(aviso)
    clave_dedup = (aviso.get("claveDeduplicacion") or "").strip()[:120] or clave_deduplicacion_aviso(
        aviso, fecha_ref=ref, id_establecimiento=id_establecimiento
    )

    with ganaderia_transaction("agenda"):
        envio = fetch_one(
            "SELECT IdNotificacion AS idNotificacion, ClaveDeduplicacion AS claveDeduplicacion, "
            "TipoAviso AS tipoAviso, IdEstablecimiento AS idEstablecimiento, IdJornada AS idJornada, "
            "IdTarea AS idTarea, DestinatarioClave AS destinatarioClave, "
            "DestinatarioNombre AS destinatarioNombre, Canal AS canal, IdConsentimiento AS idConsentimiento, "
            "MensajeResumen AS mensajeResumen, EstadoEntrega AS estadoEntrega, Intentos AS intentos, "
            "MaxIntentos AS maxIntentos, ReferenciaProveedor AS referenciaProveedor, "
            "FechaProximoReintento AS fechaProximoReintento, FechaEntrega AS fechaEntrega "
            "FROM dbo.GanNotificacionEnvio "
            "WHERE ClaveDeduplicacion = ? AND Anulado = 0",
            (clave_dedup,),
        )
        if envio is None:
            id_notif_nuevo = int(execute_insert_returning_id(
                "INSERT INTO dbo.GanNotificacionEnvio "
                "(ClaveDeduplicacion, TipoAviso, IdEstablecimiento, IdJornada, IdTarea, "
                "DestinatarioClave, DestinatarioNombre, Canal, MensajeResumen, EstadoEntrega, "
                "Intentos, MaxIntentos, Usuario) "
                "OUTPUT INSERTED.IdNotificacion "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, N'pendiente_envio', 0, ?, ?)",
                (
                    clave_dedup,
                    tipo_aviso,
                    id_establecimiento,
                    aviso.get("idJornada"),
                    aviso.get("idTarea"),
                    dest_clave,
                    dest_nombre,
                    canal_eff,
                    mensaje,
                    max_intentos,
                    usuario,
                ),
            ))
            envio = {
                "idNotificacion": id_notif_nuevo,
                "claveDeduplicacion": clave_dedup,
                "tipoAviso": tipo_aviso,
                "idEstablecimiento": id_establecimiento,
                "idJornada": aviso.get("idJornada"),
                "idTarea": aviso.get("idTarea"),
                "destinatarioClave": dest_clave,
                "destinatarioNombre": dest_nombre,
                "canal": canal_eff,
                "idConsentimiento": None,
                "mensajeResumen": mensaje,
                "estadoEntrega": "pendiente_envio",
                "intentos": 0,
                "maxIntentos": max_intentos,
                "referenciaProveedor": None,
                "fechaProximoReintento": None,
                "fechaEntrega": None,
            }

        return _ejecutar_envio_en_tx(
            envio=envio,
            adaptador=adp,
            usuario=usuario,
            ts=ts,
            forzar_reintento=forzar_reintento,
        )


def reintentar_notificacion(
    id_notificacion: int,
    *,
    adaptador: CanalNotificacion | None = None,
    usuario: str | None = None,
    ahora: datetime | None = None,
    forzar: bool = False,
) -> dict:
    """Reintenta el envío de una notificación pendiente/fallida respetando consentimiento e idempotencia."""
    from src.db.connection import execute_insert_returning_id, fetch_one, ganaderia_transaction

    adp = adaptador or AdaptadorSoloPantalla()
    ts = _ahora_dt(ahora)

    with ganaderia_transaction("agenda"):
        envio = fetch_one(
            "SELECT IdNotificacion AS idNotificacion, ClaveDeduplicacion AS claveDeduplicacion, "
            "TipoAviso AS tipoAviso, IdEstablecimiento AS idEstablecimiento, IdJornada AS idJornada, "
            "IdTarea AS idTarea, DestinatarioClave AS destinatarioClave, "
            "DestinatarioNombre AS destinatarioNombre, Canal AS canal, IdConsentimiento AS idConsentimiento, "
            "MensajeResumen AS mensajeResumen, EstadoEntrega AS estadoEntrega, Intentos AS intentos, "
            "MaxIntentos AS maxIntentos, ReferenciaProveedor AS referenciaProveedor, "
            "FechaProximoReintento AS fechaProximoReintento, FechaEntrega AS fechaEntrega "
            "FROM dbo.GanNotificacionEnvio "
            "WHERE IdNotificacion = ? AND Anulado = 0",
            (id_notificacion,),
        )
        if envio is None:
            raise LookupError("Esa notificación no existe.")
        return _ejecutar_envio_en_tx(
            envio=envio,
            adaptador=adp,
            usuario=usuario,
            ts=ts,
            forzar_reintento=forzar,
        )


def confirmar_entrega(
    referencia_proveedor: str,
    clave_confirmacion: str,
    *,
    estado_final: str = "entregado",
    detalle: str | None = None,
    usuario: str | None = None,
    ahora: datetime | None = None,
) -> dict:
    """Registra una confirmación de entrega (o fallo) del proveedor de forma idempotente.

    Confirmaciones repetidas (misma `clave_confirmacion` o llegada posterior a `entregado`)
    devuelven `confirmacionDuplicada=True` sin duplicar bitácora ni revertir el estado.
    """
    from src.db.connection import execute_insert_returning_id, execute_write, fetch_one, ganaderia_transaction

    ref = (referencia_proveedor or "").strip()[:80]
    clave_conf = (clave_confirmacion or "").strip()[:60]
    if not ref or not clave_conf:
        raise ValueError("Indicá la referencia del envío y la clave de confirmación.")
    if estado_final not in ("entregado", "falla_permanente"):
        raise ValueError("La confirmación solo puede informar entregado o falla_permanente.")

    ts = _ahora_dt(ahora)
    clave_evento = f"conf:{ref}:{clave_conf}"[:120]

    with ganaderia_transaction("agenda"):
        envio = fetch_one(
            "SELECT IdNotificacion AS idNotificacion, ClaveDeduplicacion AS claveDeduplicacion, "
            "EstadoEntrega AS estadoEntrega, FechaEntrega AS fechaEntrega "
            "FROM dbo.GanNotificacionEnvio "
            "WHERE ReferenciaProveedor = ? AND Anulado = 0",
            (ref,),
        )
        if envio is None:
            raise LookupError("No se encontró un envío con esa referencia.")

        id_notif = int(envio["idNotificacion"])
        estado_actual = envio["estadoEntrega"]

        # Confirmación ya procesada (exacta)
        ya = fetch_one(
            "SELECT IdIntento FROM dbo.GanNotificacionIntento WHERE ClaveEvento = ?",
            (clave_evento,),
        )
        if ya is not None:
            return {
                "idNotificacion": id_notif,
                "referenciaProveedor": ref,
                "estadoEntrega": estado_actual,
                "etiquetaTablero": ETIQUETAS_TABLERO[estado_actual],
                "fechaEntrega": _iso_dt(envio.get("fechaEntrega")),
                "confirmacionDuplicada": True,
                "visibleEnTablero": True,
            }

        # Estado terminal ya entregado: no regresa ni duplica
        if estado_actual == "entregado":
            return {
                "idNotificacion": id_notif,
                "referenciaProveedor": ref,
                "estadoEntrega": "entregado",
                "etiquetaTablero": ETIQUETAS_TABLERO["entregado"],
                "fechaEntrega": _iso_dt(envio.get("fechaEntrega")),
                "confirmacionDuplicada": True,
                "visibleEnTablero": True,
            }

        nuevo_estado = "entregado" if estado_final == "entregado" else "fallido"
        fecha_ent = ts if nuevo_estado == "entregado" else None
        _registrar_evento_intento(
            id_notif,
            0,
            "confirmacion",
            clave_evento,
            estado_final,
            ref,
            detalle or f"Confirmación de proveedor: {estado_final}.",
            usuario,
            ts,
        )
        execute_write(
            "UPDATE dbo.GanNotificacionEnvio "
            "SET EstadoEntrega = ?, UltimoResultado = ?, "
            "FechaEntrega = COALESCE(?, FechaEntrega), FechaProximoReintento = NULL "
            "WHERE IdNotificacion = ?",
            (nuevo_estado, (detalle or f"Confirmado: {nuevo_estado}")[:160], fecha_ent, id_notif),
        )
        return {
            "idNotificacion": id_notif,
            "referenciaProveedor": ref,
            "estadoEntrega": nuevo_estado,
            "etiquetaTablero": ETIQUETAS_TABLERO[nuevo_estado],
            "fechaEntrega": _iso_dt(fecha_ent),
            "confirmacionDuplicada": False,
            "visibleEnTablero": True,
        }


def despachar_avisos_tablero(
    ejercicio: int,
    modo: str = "calendario",
    alcance: str | None = None,
    *,
    hoy: date | None = None,
    id_establecimiento: int | None = None,
    canal: str | None = None,
    adaptador: CanalNotificacion | None = None,
    tipos: list[str] | None = None,
    usuario: str | None = None,
    ahora: datetime | None = None,
) -> dict:
    """Evalúa los avisos actuales del Tablero y los despacha por el puerto de notificación.

    Si no se inyecta adaptador, usa `AdaptadorSoloPantalla` (sin envíos reales).
    Los avisos siguen visibles en el tablero independientemente del resultado.
    """
    from src.features.ganaderia import tablero as mod_tablero

    ref = hoy or date.today()
    vista = mod_tablero.tablero(
        ejercicio, modo, alcance, hoy=ref, id_establecimiento=id_establecimiento
    )
    filtro_tipos = set(tipos) if tipos else None
    resultados = []
    for aviso in vista["avisos"]:
        if filtro_tipos and aviso.get("tipo") not in filtro_tipos:
            continue
        resultados.append(
            despachar_aviso(
                aviso,
                canal=canal,
                adaptador=adaptador,
                fecha_ref=ref,
                id_establecimiento=id_establecimiento,
                usuario=usuario,
                ahora=ahora,
            )
        )
    return {
        "ejercicio": ejercicio,
        "hoy": ref.isoformat(),
        "canal": canal or (adaptador.nombre_canal if adaptador else "pantalla"),
        "procesados": len(resultados),
        "items": resultados,
    }


# ---------------------------------------------------------------- lectura y proyección al Tablero


def listar_notificaciones(
    *,
    destinatario_clave: str | None = None,
    estado_entrega: str | None = None,
    tipo_aviso: str | None = None,
    limite: int = 100,
) -> list[dict]:
    """Lista el estado de entrega de notificaciones (solo lectura; vacío si falta DDL)."""
    from src.db.connection import fetch_all

    if not _tabla_existe("GanNotificacionEnvio"):
        return []
    top = max(1, min(int(limite), 500))
    filtros = ["Anulado = 0"]
    params: list = []
    if destinatario_clave:
        filtros.append("DestinatarioClave = ?")
        params.append(normalizar_destinatario_clave(destinatario_clave))
    if estado_entrega:
        filtros.append("EstadoEntrega = ?")
        params.append(estado_entrega)
    if tipo_aviso:
        filtros.append("TipoAviso = ?")
        params.append(tipo_aviso)

    filas = fetch_all(
        f"SELECT TOP ({top}) IdNotificacion AS idNotificacion, ClaveDeduplicacion AS claveDeduplicacion, "
        "TipoAviso AS tipoAviso, IdEstablecimiento AS idEstablecimiento, IdJornada AS idJornada, "
        "IdTarea AS idTarea, DestinatarioClave AS destinatarioClave, "
        "DestinatarioNombre AS destinatarioNombre, Canal AS canal, IdConsentimiento AS idConsentimiento, "
        "MensajeResumen AS mensajeResumen, EstadoEntrega AS estadoEntrega, Intentos AS intentos, "
        "MaxIntentos AS maxIntentos, ReferenciaProveedor AS referenciaProveedor, "
        "FechaProximoReintento AS fechaProximoReintento, FechaUltimoIntento AS fechaUltimoIntento, "
        "FechaEntrega AS fechaEntrega, FechaAlta AS fechaAlta "
        f"FROM dbo.GanNotificacionEnvio WHERE {' AND '.join(filtros)} "
        "ORDER BY IdNotificacion DESC",
        tuple(params),
    )
    for f in filas:
        for k in ("fechaProximoReintento", "fechaUltimoIntento", "fechaEntrega", "fechaAlta"):
            f[k] = _iso_dt(f.get(k))
        f["etiquetaTablero"] = ETIQUETAS_TABLERO.get(f["estadoEntrega"], ETIQUETAS_TABLERO["pendiente_envio"])
        f["visibleEnTablero"] = True
    return filas


def enriquecer_avisos_tablero(
    avisos: list[dict],
    *,
    hoy: date,
    id_establecimiento: int | None = None,
) -> list[dict]:
    """Adjunta el estado de entrega al celular a cada aviso del Tablero (SOLO LECTURA).

    Nunca oculta un aviso del Tablero: si falta consentimiento, el canal está indisponible,
    falla la entrega o el DDL de TB09 todavía no está aplicado, el aviso sigue visible con
    su etiqueta en lenguaje de negocio (FR-T11 / PA-09).
    """
    from src.db.connection import fetch_all

    if not avisos:
        return avisos

    claves = [
        clave_deduplicacion_aviso(a, fecha_ref=hoy, id_establecimiento=id_establecimiento)
        for a in avisos
    ]

    por_clave: dict[str, dict] = {}
    if _tabla_existe("GanNotificacionEnvio"):
        unicas = sorted(set(claves))
        marcas = ",".join("?" for _ in unicas)
        filas = fetch_all(
            "SELECT IdNotificacion AS idNotificacion, ClaveDeduplicacion AS claveDeduplicacion, "
            "Canal AS canal, EstadoEntrega AS estadoEntrega, Intentos AS intentos, "
            "FechaEntrega AS fechaEntrega "
            f"FROM dbo.GanNotificacionEnvio WHERE Anulado = 0 AND ClaveDeduplicacion IN ({marcas})",
            tuple(unicas),
        )
        for f in filas:
            por_clave[f["claveDeduplicacion"]] = f

    salida: list[dict] = []
    for aviso, clave in zip(avisos, claves):
        enriquecido = dict(aviso)
        dest_clave, dest_nombre = destinatario_para_aviso(enriquecido)
        enriquecido.setdefault("destinatario", dest_nombre)
        enriquecido["destinatarioClave"] = dest_clave
        reg = por_clave.get(clave)
        if reg is not None:
            est = reg["estadoEntrega"]
            enriquecido["estadoCelular"] = est
            enriquecido["etiquetaCelular"] = ETIQUETAS_TABLERO.get(est, ETIQUETAS_TABLERO["pendiente_envio"])
            enriquecido["intentosEnvio"] = int(reg["intentos"])
            enriquecido["visibleEnTablero"] = True
        else:
            enriquecido["estadoCelular"] = "canal_indisponible"
            enriquecido["etiquetaCelular"] = ETIQUETAS_TABLERO["canal_indisponible"]
            enriquecido["intentosEnvio"] = 0
            enriquecido["visibleEnTablero"] = True
        salida.append(enriquecido)
    return salida


# ---------------------------------------------------------------- proceso normal de despacho periódico (Web Push)

_DESPACHADOR_INICIADO = False


def ciclo_despacho_push(
    *,
    hoy: date | None = None,
    ahora: datetime | None = None,
    id_establecimiento: int | None = None,
    adaptador: CanalNotificacion | None = None,
    usuario: str = "planificador_sanidad",
) -> dict:
    """Recorre el circuito normal desde el Tablero hasta el canal Web Push (sin endpoint de diagnóstico).

    1. Verifica si el canal push está configurado y si existen las tablas TB09 (degrada sin fallar).
    2. Toma los avisos vigentes del Tablero (`tablero.tablero(...)`) y los despacha por `canal="push"`
       con consentimiento verificable y deduplicación.
    3. Reintenta notificaciones en `reintento_pendiente` cuya ventana de espera ya venció.
    """
    from src.db.connection import fetch_all
    from src.features.ganaderia import webpush

    adp = adaptador or AdaptadorWebPush()
    if adaptador is None and webpush.config_vapid() is None:
        return {"activo": False, "motivo": "sin_claves_vapid", "despachados": 0, "reintentados": 0, "items": []}
    if not _tabla_existe("GanNotificacionEnvio") or not _tabla_existe("GanNotificacionSuscripcionPush"):
        return {"activo": False, "motivo": "tablas_pendientes", "despachados": 0, "reintentados": 0, "items": []}

    ref = hoy or date.today()
    ts = _ahora_dt(ahora)
    res_tablero = despachar_avisos_tablero(
        ref.year,
        "calendario",
        None,
        hoy=ref,
        id_establecimiento=id_establecimiento,
        canal="push",
        adaptador=adp,
        usuario=usuario,
        ahora=ts,
    )

    pendientes_reintento = fetch_all(
        "SELECT IdNotificacion AS idNotificacion FROM dbo.GanNotificacionEnvio "
        "WHERE Anulado = 0 AND Canal = N'push' AND EstadoEntrega = N'reintento_pendiente' "
        "AND (FechaProximoReintento IS NULL OR FechaProximoReintento <= ?)",
        (ts,),
    )
    reintentos_out = []
    ya_procesados = {int(it["idNotificacion"]) for it in res_tablero["items"]}
    for row in pendientes_reintento:
        nid = int(row["idNotificacion"])
        if nid in ya_procesados:
            continue
        reintentos_out.append(
            reintentar_notificacion(nid, adaptador=adp, usuario=usuario, ahora=ts)
        )

    return {
        "activo": True,
        "hoy": ref.isoformat(),
        "despachados": len(res_tablero["items"]),
        "reintentados": len(reintentos_out),
        "items": res_tablero["items"] + reintentos_out,
    }


def arrancar_despachador_push() -> None:
    """Arranca el hilo demonio periódico que despacha avisos del Tablero por Web Push.

    Solo corre cuando hay claves VAPID configuradas fuera de Git y no está activo
    `LA_HERENCIA_SIN_PLANIFICADOR=1`. Intervalo configurable con `LAHERENCIA_PUSH_INTERVALO_SEG` (default 300s).
    """
    global _DESPACHADOR_INICIADO
    import logging
    import os
    import threading
    import time
    from src.features.ganaderia import webpush

    if _DESPACHADOR_INICIADO:
        return
    if os.environ.get("LA_HERENCIA_SIN_PLANIFICADOR") == "1":
        return
    if webpush.config_vapid() is None:
        return

    _DESPACHADOR_INICIADO = True
    log = logging.getLogger("src.features.ganaderia.notificaciones")
    intervalo = max(30, int(os.environ.get("LAHERENCIA_PUSH_INTERVALO_SEG", "300")))

    def _loop() -> None:
        # Pequeña espera inicial al arrancar el servidor para no competir con el startup
        time.sleep(15)
        while True:
            try:
                ciclo_despacho_push()
            except Exception as exc:
                log.warning("Ciclo de despacho push Sanidad con error recuperable: %s", type(exc).__name__)
            time.sleep(intervalo)

    threading.Thread(target=_loop, daemon=True, name="despachador-push-sanidad").start()
