"""Lector de WhatsApp sobre una base armada con el esquema de Android (sin datos reales)."""
import sqlite3

from src.features.whatsapp import lectura


def _base(tmp_path):
    db = tmp_path / "msgstore.db"
    c = sqlite3.connect(db)
    c.executescript("""
        CREATE TABLE jid(_id INTEGER PRIMARY KEY, user TEXT, server TEXT, raw_string TEXT);
        CREATE TABLE chat(_id INTEGER PRIMARY KEY, jid_row_id INTEGER, subject TEXT);
        CREATE TABLE message(_id INTEGER PRIMARY KEY, chat_row_id INTEGER, from_me INTEGER, key_id TEXT,
            sender_jid_row_id INTEGER, timestamp INTEGER, message_type INTEGER, text_data TEXT);
        CREATE TABLE message_media(message_row_id INTEGER, chat_row_id INTEGER, file_path TEXT, file_size INTEGER,
            mime_type TEXT, media_name TEXT);
        INSERT INTO jid VALUES (1,'5492314000000','s.whatsapp.net',NULL),(2,'1203630','g.us',NULL),(3,'5492314111111','s.whatsapp.net',NULL);
        INSERT INTO chat VALUES (1,1,NULL),(2,2,'Campo La Herencia');
        INSERT INTO message VALUES (1,1,0,'a',NULL,1767000000000,0,'Hola'),
            (2,2,0,'b',3,1767100000000,1,'Orden de fumigación lote 5'),
            (3,2,1,'c',NULL,1767200000000,0,'Recibido');
        INSERT INTO message_media VALUES (2,2,'Media/WhatsApp Images/IMG-1.jpg',10,'image/jpeg',NULL);
    """)
    c.commit(); c.close()
    carpeta = tmp_path / "drive"
    (carpeta / "Media" / "WhatsApp Images").mkdir(parents=True)
    (carpeta / "Media" / "WhatsApp Images" / "IMG-1.jpg").write_bytes(b"x")
    return db, carpeta


def test_chats_mensajes_y_archivo(tmp_path, monkeypatch):
    db, carpeta = _base(tmp_path)
    monkeypatch.setattr(lectura, "BASE", db)
    monkeypatch.setattr(lectura, "CARPETA", carpeta)
    cs = lectura.chats()
    assert [c["nombre"] for c in cs] == ["Campo La Herencia", "+5492314000000"]
    assert cs[0]["grupo"] and cs[0]["archivos"] == 1
    ms = lectura.mensajes(2)
    assert [m["texto"] for m in ms] == ["Orden de fumigación lote 5", "Recibido"]
    assert ms[0]["remitente"] == "+5492314111111" and ms[1]["remitente"] == "Yo"
    assert ms[0]["archivo"]["disponible"] and ms[0]["tipo"] == "imagen"
    assert [m["id"] for m in lectura.buscar("fumigación")] == [2]
    ruta, mime = lectura.archivo(2)
    assert ruta.name == "IMG-1.jpg" and mime == "image/jpeg"
    assert lectura.archivo(1) is None
