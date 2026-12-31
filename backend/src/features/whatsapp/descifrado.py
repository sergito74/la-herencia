"""Descifra la copia más nueva (msgstore*.crypt15) de la carpeta de Drive a la base local, con la clave de la bóveda."""
from __future__ import annotations

import json
import os
import sqlite3
import zlib
from datetime import datetime
from pathlib import Path

from src.db.connection import fetch_one
from src.features.boveda import cifrado, repository

CARPETA = Path(os.environ.get("LA_HERENCIA_WHATSAPP", r"G:\Mi unidad\WhatsApp La Herencia"))
LOCAL = Path(os.environ.get("LOCALAPPDATA", ".")) / "LaHerencia" / "whatsapp"
BASE = LOCAL / "msgstore.db"
ESTADO = LOCAL / "estado.json"
NOMBRE_CLAVE = "WhatsApp - clave de copia cifrada"


class SinClave(Exception):
    pass


class SinCopia(Exception):
    pass


def copia_mas_nueva() -> Path | None:
    candidatos = [p for p in CARPETA.rglob("msgstore*.crypt15") if p.is_file()] if CARPETA.exists() else []
    return max(candidatos, key=lambda p: p.stat().st_mtime) if candidatos else None


def _clave() -> str:
    f = fetch_one("SELECT IdCredencial AS id FROM dbo.Boveda_Credenciales WHERE Nombre = ? AND Activo = 1", (NOMBRE_CLAVE,))
    blob = repository.leer_clave_cifrada(f["id"]) if f else None
    if not blob:
        raise SinClave("Falta guardar la clave de 64 dígitos (acceso «WhatsApp - clave de la copia» del escritorio).")
    return cifrado.descifrar(blob, cifrado.aad_clave(f["id"])).valor()


def estado() -> dict:
    datos = json.loads(ESTADO.read_text(encoding="utf-8")) if ESTADO.exists() else {}
    copia = copia_mas_nueva()
    datos["copiaDisponible"] = copia.name if copia else None
    datos["fechaCopiaDisponible"] = datetime.fromtimestamp(copia.stat().st_mtime).isoformat(timespec="minutes") if copia else None
    datos["hayBase"] = BASE.exists()
    datos["carpeta"] = str(CARPETA)
    vcf = next(iter(sorted(CARPETA.glob("*.vcf"), key=lambda p: p.stat().st_mtime, reverse=True)), None) if CARPETA.exists() else None
    datos["agendaDisponible"] = vcf.name if vcf else None
    datos["desactualizada"] = bool(copia) and datos.get("fechaCopia") != datos["fechaCopiaDisponible"]
    return datos


def descifrar() -> dict:
    from wa_crypt_tools.lib.db.dbfactory import DatabaseFactory
    from wa_crypt_tools.lib.key.keyfactory import KeyFactory

    copia = copia_mas_nueva()
    if copia is None:
        raise SinCopia(f"No hay ninguna copia msgstore…crypt15 en {CARPETA}.")
    key = KeyFactory.new(_clave())
    with copia.open("rb") as f:
        db = DatabaseFactory.from_file(f)
        datos = db.decrypt(key, f.read())
    try:
        plano = zlib.decompressobj().decompress(datos)
    except zlib.error:
        plano = bytes(datos)
    if not plano.startswith(b"SQLite format 3"):
        raise ValueError("La clave no corresponde a esta copia (o la copia está dañada).")
    LOCAL.mkdir(parents=True, exist_ok=True)
    tmp = BASE.with_suffix(".tmp")
    tmp.write_bytes(plano)
    c = sqlite3.connect(tmp)  # verifica que abra antes de reemplazar la anterior
    try:
        mensajes = c.execute("SELECT COUNT(*) FROM message").fetchone()[0]
        # La copia de WhatsApp viene sin índices: sin ellos cada chat recorre todos los mensajes.
        for sql in ("CREATE INDEX IF NOT EXISTS lh_message_chat ON message(chat_row_id, _id)",
                    "CREATE INDEX IF NOT EXISTS lh_media_mensaje ON message_media(message_row_id)",
                    "CREATE INDEX IF NOT EXISTS lh_media_chat ON message_media(chat_row_id)"):
            c.execute(sql)
        c.commit()
    finally:
        c.close()
    os.replace(tmp, BASE)
    info = {"copia": copia.name, "fechaCopia": datetime.fromtimestamp(copia.stat().st_mtime).isoformat(timespec="minutes"),
            "descifrada": datetime.now().isoformat(timespec="minutes"), "mensajes": mensajes}
    from src.features.whatsapp import agenda
    info["agenda"] = agenda.importar()
    ESTADO.write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    return info
