"""Teléfonos de los contactos del sistema, vinculados desde la agenda del teléfono.

Para cada nombre de la agenda propone los contactos que se le parecen por el nombre,
por la empresa anotada en la tarjeta o por el dominio del mail. Solo se vinculan
solos los casos sin duda; el resto lo confirma Sergio.
"""
from __future__ import annotations

import re
import unicodedata

from src.db.connection import execute_write_transaction, fetch_all

_VACIAS = {"s", "a", "sa", "srl", "sas", "sh", "y", "de", "la", "el", "los", "las", "del", "e",
           "hijos", "hnos", "cia", "dr", "dra", "ing", "sr", "sra", "agro", "agropecuaria"}
# La propia empresa: muchos contactos personales la tienen anotada y no identifica a nadie.
_PROPIAS = {"giamigli", "herencia"}
_MAIL_GENERICO = {"gmail", "hotmail", "yahoo", "outlook", "live", "icloud", "fibertel", "speedy",
                  "arnet", "ciudad", "msn", "aol", "me", "proton", "protonmail", "coopbolivar"}


def _plano(texto: str | None) -> str:
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]", " ", t)


def palabras(texto: str | None) -> frozenset[str]:
    return frozenset(w for w in _plano(texto).split() if len(w) > 2 and w not in _VACIAS)


def dominio(email: str | None) -> str | None:
    """«ventas@ebayacasal.com.ar» → «ebayacasal»; None si es un correo genérico."""
    if not email or "@" not in email:
        return None
    partes = email.split("@", 1)[1].lower().split(".")
    base = partes[0] if partes else ""
    return None if not base or base in _MAIL_GENERICO else base


def _por_palabras(pa: frozenset, pc: frozenset) -> tuple[bool, bool] | None:
    """(coincide, fuerte) comparando dos conjuntos de palabras."""
    comun = pa & pc
    if not comun or not (pa <= pc or pc <= pa):
        return None
    return True, len(comun) >= 2 or (pa == pc and len(next(iter(comun))) >= 5)


def _candidatos(nombre: str, contactos: list[tuple], empresa: str | None = None,
                email: str | None = None) -> list[dict]:
    pn = palabras(nombre)
    pe = palabras(empresa) - _PROPIAS if empresa else frozenset()
    dom = dominio(email)
    salida: dict[int, dict] = {}
    for idc, rs, tipo, pc in contactos:
        if not pc or pc & _PROPIAS:
            continue
        motivos, fuerte = [], False
        if pn and (r := _por_palabras(pn, pc)):
            motivos.append("nombre")
            fuerte = fuerte or (r[1] and len(pn & pc) >= 2)
        if pe and (r := _por_palabras(pe, pc)):
            motivos.append("empresa")
            fuerte = fuerte or r[1]
        if dom:
            junto = "".join(w for w in _plano(rs).split() if w not in _VACIAS)
            if len(junto) >= 5 and junto in dom:
                motivos.append("mail"); fuerte = True
            elif any(len(w) >= 5 and w in dom for w in pc):
                motivos.append("mail")
        if motivos:
            exacto = (len(pc) >= 2 or len(next(iter(pc))) >= 5) and (pc == pn or pc == pe)
            salida[idc] = {"idContacto": idc, "razonSocial": rs, "tipo": tipo, "fuerte": fuerte or exacto,
                           "exacto": exacto, "motivos": motivos}
    orden = sorted(salida.values(), key=lambda c: (not c["exacto"], not c["fuerte"], -len(c["motivos"]), c["razonSocial"]))
    return orden[:5]


def _actividad() -> dict[int, dict]:
    """Último movimiento y cantidad de movimientos de cada contacto (cuenta corriente)."""
    return {r["IdContacto"]: {"ultimo": r["f"], "movimientos": r["n"]} for r in fetch_all(
        "SELECT IdContacto, MAX(Fecha) AS f, COUNT(*) AS n FROM dbo.vw_MovimientosCuenta_Base GROUP BY IdContacto")}


def listado() -> dict:
    contactos_db = fetch_all("SELECT IdContacto, [Razon Social], [Tipo Contacto], [CUIT/CUIL] AS Cuit FROM dbo.Contactos")
    contactos = [(r["IdContacto"], r["Razon Social"], r["Tipo Contacto"], palabras(r["Razon Social"])) for r in contactos_db]
    cuit = {r["IdContacto"]: r["Cuit"] for r in contactos_db}
    act = _actividad()

    def detalle(c: dict) -> dict:
        a = act.get(c["idContacto"], {})
        return {**c, "cuit": cuit.get(c["idContacto"]), "ultimoMovimiento": a.get("ultimo"),
                "movimientos": a.get("movimientos", 0)}

    vinculados = fetch_all(
        """SELECT t.IdContactoTelefono, t.IdContacto, c.[Razon Social] AS RazonSocial, c.[Tipo Contacto] AS Tipo,
                  t.Telefono, t.NombreAgenda
           FROM dbo.ContactoTelefonos t JOIN dbo.Contactos c ON c.IdContacto = t.IdContacto
           ORDER BY c.[Razon Social], t.Telefono""")
    descartes = fetch_all("SELECT Telefono, IdContacto FROM dbo.ContactoTelefonosDescartes")
    nunca = {d["Telefono"] for d in descartes if d["IdContacto"] is None}
    no_con: dict[str, set] = {}
    for d in descartes:
        if d["IdContacto"] is not None:
            no_con.setdefault(d["Telefono"], set()).add(d["IdContacto"])
    ya = {v["Telefono"] for v in vinculados} | nunca
    agenda: dict[str, dict] = {}
    for r in fetch_all("SELECT Nombre, Telefono, Empresa, Email, Cargo, Notas, Direccion FROM dbo.WhatsappAgenda ORDER BY Nombre"):
        if r["Telefono"] in ya:
            continue
        a = agenda.setdefault(r["Nombre"], {"nombre": r["Nombre"], "telefonos": [], "empresa": r["Empresa"],
                                            "email": r["Email"], "cargo": r["Cargo"], "notas": r["Notas"],
                                            "direccion": r["Direccion"]})
        if r["Telefono"] not in a["telefonos"]:
            a["telefonos"].append(r["Telefono"])
    pendientes = []
    for a in agenda.values():
        descartados = set.intersection(*(no_con.get(t, set()) for t in a["telefonos"]))
        a["candidatos"] = [detalle(c) for c in _candidatos(a["nombre"], contactos, a["empresa"], a["email"])
                           if c["idContacto"] not in descartados]
        pendientes.append(a)
    # Primero los que tienen propuesta firme, después por cuántos datos de trabajo traen.
    pendientes.sort(key=lambda p: (not any(c["fuerte"] for c in p["candidatos"]), not p["candidatos"],
                                   not (p["empresa"] or p["email"]), p["nombre"].lower()))
    return {
        "pendientes": pendientes,
        "vinculados": [{"idContactoTelefono": v["IdContactoTelefono"], "idContacto": v["IdContacto"],
                        "razonSocial": v["RazonSocial"], "tipo": v["Tipo"], "telefono": v["Telefono"],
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
    """Quita el vínculo y lo recuerda, para que no se vuelva a proponer ni a vincular solo."""
    execute_write_transaction([
        ("""INSERT INTO dbo.ContactoTelefonosDescartes (Telefono, IdContacto)
            SELECT Telefono, IdContacto FROM dbo.ContactoTelefonos WHERE IdContactoTelefono = ?""",
         (id_contacto_telefono,)),
        ("DELETE FROM dbo.ContactoTelefonos WHERE IdContactoTelefono = ?", (id_contacto_telefono,)),
    ])


def no_vincular(telefonos: list[str]) -> int:
    """Estos teléfonos no se vinculan con ningún contacto (ej. personales)."""
    ops = [("""INSERT INTO dbo.ContactoTelefonosDescartes (Telefono, IdContacto)
               SELECT ?, NULL WHERE NOT EXISTS
               (SELECT 1 FROM dbo.ContactoTelefonosDescartes WHERE Telefono = ? AND IdContacto IS NULL)""", (t, t))
           for t in {re.sub(r"\D", "", x) for x in telefonos} if t]
    if ops:
        execute_write_transaction(ops)
    return len(ops)


def vincular_seguros() -> int:
    """Vincula solo, sin preguntar, cuando no hay duda:
    - un único contacto contiene todas las palabras (2 o más) del nombre de la agenda, o
    - un único contacto coincide por empresa o mail de forma firme y ningún otro se le parece."""
    vinculos = []
    for p in listado()["pendientes"]:
        exactos = [c for c in p["candidatos"] if c["exacto"]]
        if len(exactos) == 1:  # el nombre o la empresa es exactamente la razón social
            c = exactos[0]
            vinculos.append({"idContacto": c["idContacto"], "nombreAgenda": p["nombre"], "telefonos": p["telefonos"]})
            continue
        firmes = [c for c in p["candidatos"] if c["fuerte"]]
        if len(firmes) != 1:
            continue
        c = firmes[0]
        pa = palabras(p["nombre"])
        por_nombre = "nombre" in c["motivos"] and pa and pa <= palabras(c["razonSocial"])
        por_empresa_o_mail = ("empresa" in c["motivos"] or "mail" in c["motivos"]) and len(p["candidatos"]) == 1
        if por_nombre or por_empresa_o_mail:
            vinculos.append({"idContacto": c["idContacto"], "nombreAgenda": p["nombre"], "telefonos": p["telefonos"]})
    return vincular(vinculos) if vinculos else 0
