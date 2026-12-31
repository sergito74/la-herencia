"""Teléfonos de los contactos del sistema, vinculados desde la agenda del teléfono.

Propone para cada nombre de la agenda los contactos cuya razón social comparte
las palabras del nombre; nada se graba sin que Sergio lo confirme.
"""
from __future__ import annotations

import re
import unicodedata

from src.db.connection import execute_write_transaction, fetch_all

_VACIAS = {"s", "a", "sa", "srl", "sas", "sh", "y", "de", "la", "el", "los", "las", "del", "e",
           "hijos", "hnos", "cia", "dr", "dra", "ing", "sr", "sra", "agro", "agropecuaria"}


def palabras(texto: str | None) -> frozenset[str]:
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9 ]", " ", t)
    return frozenset(w for w in t.split() if len(w) > 2 and w not in _VACIAS)


def _candidatos(nombre: str, contactos: list[tuple[int, str, str, frozenset]]) -> list[dict]:
    pa = palabras(nombre)
    if not pa:
        return []
    salida = []
    for idc, rs, tipo, pc in contactos:
        comun = pa & pc
        if not comun or not (pa <= pc or pc <= pa):
            continue
        salida.append({"idContacto": idc, "razonSocial": rs, "tipo": tipo,
                       "fuerte": len(comun) >= 2})
    salida.sort(key=lambda c: (not c["fuerte"], c["razonSocial"]))
    return salida[:4]


def listado() -> dict:
    contactos = [(r["IdContacto"], r["Razon Social"], r["Tipo Contacto"], palabras(r["Razon Social"]))
                 for r in fetch_all("SELECT IdContacto, [Razon Social], [Tipo Contacto] FROM dbo.Contactos")]
    vinculados = fetch_all(
        """SELECT t.IdContactoTelefono, t.IdContacto, c.[Razon Social] AS RazonSocial, t.Telefono, t.NombreAgenda
           FROM dbo.ContactoTelefonos t JOIN dbo.Contactos c ON c.IdContacto = t.IdContacto
           ORDER BY c.[Razon Social], t.Telefono""")
    ya = {v["Telefono"] for v in vinculados}
    agenda: dict[str, list[str]] = {}
    for r in fetch_all("SELECT Nombre, Telefono FROM dbo.WhatsappAgenda ORDER BY Nombre"):
        if r["Telefono"] not in ya and r["Telefono"] not in agenda.setdefault(r["Nombre"], []):
            agenda[r["Nombre"]].append(r["Telefono"])
    pendientes = [{"nombre": n, "telefonos": tel, "candidatos": _candidatos(n, contactos)}
                  for n, tel in agenda.items() if tel]
    return {
        "pendientes": pendientes,
        "vinculados": [{"idContactoTelefono": v["IdContactoTelefono"], "idContacto": v["IdContacto"],
                        "razonSocial": v["RazonSocial"], "telefono": v["Telefono"],
                        "nombreAgenda": v["NombreAgenda"]} for v in vinculados],
    }


def vincular(vinculos: list[dict]) -> int:
    """vinculos: [{idContacto, nombreAgenda, telefonos: [...]}]. No duplica."""
    ops = []
    for v in vinculos:
        for tel in v["telefonos"]:
            tel = re.sub(r"\D", "", tel)
            if len(tel) < 6:
                continue
            ops.append((
                """INSERT INTO dbo.ContactoTelefonos (IdContacto, Telefono, Ultimos8, NombreAgenda)
                   SELECT ?, ?, ?, ? WHERE NOT EXISTS
                   (SELECT 1 FROM dbo.ContactoTelefonos WHERE IdContacto = ? AND Telefono = ?)""",
                (v["idContacto"], tel, tel[-8:], (v.get("nombreAgenda") or "")[:120] or None, v["idContacto"], tel),
            ))
    if ops:
        execute_write_transaction(ops)
    return len(ops)


def desvincular(id_contacto_telefono: int) -> None:
    execute_write_transaction([("DELETE FROM dbo.ContactoTelefonos WHERE IdContactoTelefono = ?",
                                (id_contacto_telefono,))])


def vincular_seguros() -> int:
    """Vincula solo, sin preguntar, cuando no hay duda: un único contacto contiene
    todas las palabras (2 o más) del nombre de la agenda. El resto queda como propuesta."""
    vinculos = []
    for p in listado()["pendientes"]:
        pa = palabras(p["nombre"])
        seguros = [c for c in p["candidatos"] if c["fuerte"]]
        if len(seguros) == 1 and pa <= palabras(seguros[0]["razonSocial"]):
            vinculos.append({"idContacto": seguros[0]["idContacto"], "nombreAgenda": p["nombre"],
                             "telefonos": p["telefonos"]})
    return vincular(vinculos) if vinculos else 0
