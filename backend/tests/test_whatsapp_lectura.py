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


def test_vcf_con_acentos_y_varios_telefonos():
    from src.features.whatsapp import agenda
    vcf = ("BEGIN:VCARD\r\nVERSION:2.1\r\nN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:P=C3=A9rez;Juan;;;\r\n"
           "FN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:Juan P=C3=A9rez fumiga=\r\nciones\r\n"
           "TEL;CELL:+54 9 2314 41-1234\r\nTEL;HOME:02314 15411234\r\nEND:VCARD\r\n"
           "BEGIN:VCARD\r\nVERSION:3.0\r\nFN:Bay\\, Juan\r\nTEL;TYPE=CELL:2314-555666\r\nEND:VCARD\r\n")
    filas = agenda.leer_vcf(vcf)
    # el mismo celular escrito de dos formas queda una sola vez, en formato WhatsApp
    assert (filas[0]["nombre"], filas[0]["telefono"]) == ("Juan Pérez fumigaciones", "5492314411234")
    assert len([f for f in filas if f["nombre"].startswith("Juan")]) == 1
    assert (filas[1]["nombre"], filas[1]["telefono"]) == ("Bay, Juan", "5492314555666")


def test_normalizar_numeros_argentinos():
    from src.features.whatsapp.agenda import normalizar
    assert normalizar("5492314411234") == "5492314411234"
    assert normalizar("0231415411234") == "5492314411234"
    assert normalizar("0111523456789") == "5491123456789"
    assert normalizar("15411234") == "5492314411234"
    assert normalizar("0034612345678") == "34612345678"
    assert normalizar("1544123456") == "5491144123456"
    assert normalizar("5402314411234") == "5492314411234"


def test_nombre_de_agenda_en_los_chats(tmp_path, monkeypatch):
    from src.features.whatsapp import agenda
    db, carpeta = _base(tmp_path)
    monkeypatch.setattr(lectura, "BASE", db)
    monkeypatch.setattr(lectura, "CARPETA", carpeta)
    monkeypatch.setattr(agenda, "_nombres", lambda: {"14000000": "Perez fumigaciones"})
    assert [c["nombre"] for c in lectura.chats()] == ["Campo La Herencia", "Perez fumigaciones"]


def test_candidatos_telefonos():
    from src.features.whatsapp.telefonos import _candidatos, palabras
    cs = [(1, "Castillo, Belisario", "Proveedor", palabras("Castillo, Belisario")),
          (2, "Ortiz, Dario", "Empleado", palabras("Ortiz, Dario")),
          (3, "Agropecuaria Fal SA", "Comprador", palabras("Agropecuaria Fal SA"))]
    assert [c["idContacto"] for c in _candidatos("Belisario Castillo", cs)] == [1]
    assert _candidatos("Belisario Castillo", cs)[0]["fuerte"]
    assert not _candidatos("Ortiz", cs)[0]["fuerte"]
    assert _candidatos("Mamá", cs) == []


def test_candidatos_por_empresa_y_mail():
    from src.features.whatsapp.telefonos import _candidatos, dominio, palabras
    cs = [(226, "Enrique Baya Casal S.A.", "Proveedor", palabras("Enrique Baya Casal S.A.")),
          (258, "Cargill", "Comprador", palabras("Cargill")),
          (386, "Giamigli de Bolivar", "Multiple", palabras("Giamigli de Bolivar"))]
    c = _candidatos("Mercedes", cs, empresa="Baya Casal")
    assert [x["idContacto"] for x in c] == [226] and c[0]["fuerte"] and c[0]["motivos"] == ["empresa"]
    c = _candidatos("Diego", cs, email="diego_marcos@cargill.com")
    assert c[0]["idContacto"] == 258 and "mail" in c[0]["motivos"] and c[0]["fuerte"]
    assert _candidatos("Pepe", cs, empresa="Giamigli") == []  # la propia empresa no identifica
    assert dominio("x@gmail.com") is None and dominio("a@ebayacasal.com.ar") == "ebayacasal"


def test_vcf_con_empresa_y_mail():
    from src.features.whatsapp.agenda import leer_vcf
    vcf = "BEGIN:VCARD\r\nFN:Diego Marcos\r\nORG:Cargill;\r\nEMAIL;TYPE=WORK:Diego_Marcos@cargill.com\r\nTEL:+54 9 11 5555-1234\r\nEND:VCARD\r\n"
    f = leer_vcf(vcf)[0]
    assert f["empresa"] == "Cargill" and f["email"] == "diego_marcos@cargill.com" and f["telefono"] == "5491155551234"
