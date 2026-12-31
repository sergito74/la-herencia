"""Lectura de la base descifrada (solo lectura). Esquema de WhatsApp para Android: chat, jid, message, message_media."""
from __future__ import annotations

import re
import sqlite3
import time
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from src.features.whatsapp import agenda
from src.features.whatsapp.descifrado import BASE, CARPETA

TIPOS = {0: "texto", 1: "imagen", 2: "audio", 3: "video", 4: "contacto", 5: "ubicación", 7: "sistema", 9: "documento",
         13: "gif", 15: "eliminado", 20: "sticker", 42: "imagen", 43: "video"}


class SinBase(Exception):
    pass


def _con() -> sqlite3.Connection:
    if not BASE.exists():
        raise SinBase("Todavía no se descifró la copia de WhatsApp.")
    c = sqlite3.connect(f"file:{BASE.as_posix()}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    return c


def _fecha(ms: int | None) -> str | None:
    return datetime.fromtimestamp(ms / 1000).isoformat(timespec="minutes") if ms else None


def _nombre_jid(user: str | None, server: str | None) -> str:
    """Nombre de la agenda del teléfono si está; si no, el número. Los «lid» (identificadores ocultos de las versiones
    nuevas) se traducen al número con la tabla jid_map de la propia copia, cuando existe."""
    if not user:
        return "—"
    if server == "broadcast":
        return "Difusión"
    if server in ("lid", "hosted.lid"):
        lid = user
        user = _lids().get(user, user)
        if user == lid:  # sin número conocido: el nombre que la persona puso en su perfil
            perfil = _perfiles().get(lid)
            return f"~ {perfil}" if perfil else "Sin número"
        server = "s.whatsapp.net"
    if server == "s.whatsapp.net" and user.isdigit():
        return agenda.nombre(user) or f"+{user}"
    return user


@lru_cache(maxsize=1)
def _lids_de(_marca: float) -> dict[str, str]:
    try:
        with _con() as c:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name = 'jid_map'").fetchone():
                return {}
            filas = c.execute("SELECT l.user AS lid, j.user AS tel FROM jid_map m JOIN jid l ON l._id = m.lid_row_id "
                              "JOIN jid j ON j._id = m.jid_row_id").fetchall()
        return {f["lid"]: f["tel"] for f in filas if f["tel"]}
    except sqlite3.Error:
        return {}


@lru_cache(maxsize=1)
def _perfiles_de(_marca: float) -> dict[str, str]:
    try:
        with _con() as c:
            if not c.execute("SELECT 1 FROM sqlite_master WHERE name = 'lid_display_name'").fetchone():
                return {}
            filas = c.execute("SELECT l.user AS lid, d.display_name AS nombre FROM lid_display_name d "
                              "JOIN jid l ON l._id = d.lid_row_id WHERE d.display_name <> ''").fetchall()
        return {f["lid"]: f["nombre"] for f in filas}
    except sqlite3.Error:
        return {}


def _perfiles() -> dict[str, str]:
    return _perfiles_de(BASE.stat().st_mtime if BASE.exists() else 0.0)


def _lids() -> dict[str, str]:
    return _lids_de(BASE.stat().st_mtime if BASE.exists() else 0.0)


@lru_cache(maxsize=1)
def _indice_media(_marca: float) -> dict[str, Path]:
    """Nombre de archivo → ruta, de todo lo copiado en la carpeta de Drive (Media/…). Se rehace si cambia la carpeta."""
    media = CARPETA / "Media"
    return {nombre_archivo(p.name): p for p in media.rglob("*") if p.is_file()} if media.exists() else {}


def nombre_archivo(nombre: str) -> str:
    """Nombre tal como queda en Windows/Drive (sin caracteres prohibidos ni espacios o puntos en los bordes)."""
    return re.sub(r'[<>:"|?*\x00-\x1f]', "_", nombre).strip().rstrip(".").lower()


def _media(ruta: str | None) -> Path | None:
    if not ruta:
        return None
    directa = CARPETA / ruta.replace("\\", "/").lstrip("/")
    if directa.is_file():
        return directa
    # se rehace cada 5 minutos: las subcarpetas nuevas no cambian la fecha de «Media»
    return _indice_media(int(time.time() // 300)).get(nombre_archivo(Path(ruta.replace("\\", "/")).name))


def chats(texto: str | None = None) -> list[dict]:
    with _con() as c:
        filas = c.execute(
            "SELECT ch._id AS id, ch.subject, j.user, j.server, m.ultimo, m.mensajes, COALESCE(a.archivos, 0) AS archivos "
            "FROM chat ch JOIN jid j ON j._id = ch.jid_row_id "
            "JOIN (SELECT chat_row_id, MAX(timestamp) AS ultimo, COUNT(*) AS mensajes FROM message GROUP BY chat_row_id) m "
            "  ON m.chat_row_id = ch._id "
            "LEFT JOIN (SELECT chat_row_id, COUNT(*) AS archivos FROM message_media GROUP BY chat_row_id) a "
            "  ON a.chat_row_id = ch._id").fetchall()
    salida = []
    for f in filas:
        if not f["mensajes"]:
            continue
        nombre = f["subject"] or _nombre_jid(f["user"], f["server"])
        if texto and texto.lower() not in nombre.lower():
            continue
        salida.append({"id": f["id"], "nombre": nombre, "grupo": f["server"] == "g.us", "ultimo": _fecha(f["ultimo"]),
                       "mensajes": f["mensajes"], "archivos": f["archivos"]})
    return sorted(salida, key=lambda x: x["ultimo"] or "", reverse=True)


_SELECT = (
    "SELECT m._id AS id, m.chat_row_id AS chat, m.timestamp, m.from_me, m.message_type, m.text_data, "
    " sj.user AS suser, sj.server AS sserver, ch.subject, cj.user AS cuser, cj.server AS cserver, "
    " mm.file_path, mm.mime_type, mm.media_name, mm.file_size "
    "FROM message m JOIN chat ch ON ch._id = m.chat_row_id JOIN jid cj ON cj._id = ch.jid_row_id "
    "LEFT JOIN jid sj ON sj._id = m.sender_jid_row_id LEFT JOIN message_media mm ON mm.message_row_id = m._id ")


def _mensaje(f: sqlite3.Row) -> dict:
    archivo = None
    if f["file_path"] or f["media_name"] or f["mime_type"]:
        ruta = _media(f["file_path"])
        archivo = {"nombre": f["media_name"] or (Path(f["file_path"]).name if f["file_path"] else None), "mime": f["mime_type"],
                   "tamano": f["file_size"], "disponible": ruta is not None}
    remitente = "Yo" if f["from_me"] else (_nombre_jid(f["suser"], f["sserver"]) if f["suser"] else
                                           (f["subject"] or _nombre_jid(f["cuser"], f["cserver"])))
    return {"id": f["id"], "chat": f["chat"], "chatNombre": f["subject"] or _nombre_jid(f["cuser"], f["cserver"]),
            "fecha": _fecha(f["timestamp"]), "deMi": bool(f["from_me"]), "remitente": remitente,
            "tipo": TIPOS.get(f["message_type"], "otro"), "texto": f["text_data"], "archivo": archivo}


def mensajes(id_chat: int, antes: int | None = None, limite: int = 150, solo_archivos: bool = False) -> list[dict]:
    """Los `limite` mensajes anteriores al id `antes` (los más nuevos si no se da), en orden cronológico."""
    cond, params = ["m.chat_row_id = ?"], [id_chat]
    if antes:
        cond.append("m._id < ?")
        params.append(antes)
    if solo_archivos:
        cond.append("mm.message_row_id IS NOT NULL")
    with _con() as c:
        filas = c.execute(_SELECT + "WHERE " + " AND ".join(cond) + " ORDER BY m._id DESC LIMIT ?", (*params, limite)).fetchall()
    return [_mensaje(f) for f in reversed(filas)]


def buscar(texto: str, limite: int = 200, id_chat: int | None = None) -> list[dict]:
    cond = "(m.text_data LIKE ? OR mm.media_name LIKE ?)"
    params: list = [f"%{texto}%", f"%{texto}%"]
    if id_chat:
        cond += " AND m.chat_row_id = ?"
        params.append(id_chat)
    with _con() as c:
        filas = c.execute(_SELECT + "WHERE " + cond + " ORDER BY m.timestamp DESC LIMIT ?", (*params, limite)).fetchall()
    return [_mensaje(f) for f in filas]


def imagenes_de(remitente: str, chat: str, desde_ms: int = 0) -> list[tuple[str, Path]]:
    """Imágenes (fecha, archivo) que mandó a un chat de grupo quien tenga `remitente` en el nombre de agenda.
    31/12/2026: las órdenes de Matías llegan como fotos al grupo La Herencia."""
    try:
        con = _con()
    except SinBase:
        return []
    with con as c:
        filas = c.execute(
            "SELECT m.timestamp, sj.user, sj.server, mm.file_path FROM message m JOIN chat ch ON ch._id = m.chat_row_id "
            "JOIN message_media mm ON mm.message_row_id = m._id JOIN jid sj ON sj._id = m.sender_jid_row_id "
            "WHERE m.message_type IN (1, 42) AND m.timestamp >= ? AND TRIM(LOWER(ch.subject)) = ? ORDER BY m.timestamp",
            (desde_ms, chat.strip().lower())).fetchall()
    salida = []
    for f in filas:
        if remitente.lower() in _nombre_jid(f["user"], f["server"]).lower():
            ruta = _media(f["file_path"])
            if ruta:
                salida.append((_fecha(f["timestamp"]), ruta))
    return salida


def archivo(id_mensaje: int) -> tuple[Path, str | None] | None:
    with _con() as c:
        f = c.execute("SELECT file_path, mime_type FROM message_media WHERE message_row_id = ?", (id_mensaje,)).fetchone()
    ruta = _media(f["file_path"]) if f else None
    if ruta is None:
        return None
    raiz = CARPETA.resolve()
    if raiz not in ruta.resolve().parents:  # nunca fuera de la carpeta de WhatsApp
        return None
    return ruta, f["mime_type"]
