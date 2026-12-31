"""Agenda del teléfono (.vcf exportado por la app Contactos) → nombres para los números de WhatsApp (31/12/2026).

El .vcf se deja en la carpeta de WhatsApp de Drive; se importa a dbo.WhatsappAgenda cuando hay uno más nuevo.
El cruce es por los últimos 8 dígitos: así coincide «+54 9 2314 41-1234», «02314 15411234» y el 5492314411234 de WhatsApp.
"""
from __future__ import annotations

import quopri
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from src.db.connection import execute_write_transaction, fetch_all, fetch_one
from src.features.whatsapp.descifrado import CARPETA


def vcf_mas_nuevo() -> Path | None:
    candidatos = [p for p in CARPETA.glob("*.vcf") if p.is_file()] if CARPETA.exists() else []
    return max(candidatos, key=lambda p: p.stat().st_mtime) if candidatos else None


def _desplegar(texto: str) -> list[str]:
    """Une las líneas partidas: las que empiezan con espacio (vCard 3.0) y las de quoted-printable que terminan en '='."""
    lineas: list[str] = []
    for linea in texto.splitlines():
        if lineas and linea[:1] in (" ", "\t"):
            lineas[-1] += linea[1:]
        elif lineas and lineas[-1].endswith("=") and "QUOTED-PRINTABLE" in lineas[-1].split(":", 1)[0].upper():
            lineas[-1] = lineas[-1][:-1] + linea
        else:
            lineas.append(linea)
    return lineas


def _valor(linea: str) -> str:
    cab, _, val = linea.partition(":")
    if "QUOTED-PRINTABLE" in cab.upper():
        crudo = quopri.decodestring(val.encode("ascii", "ignore"))
        try:
            val = crudo.decode("utf-8")
        except UnicodeDecodeError:
            val = crudo.decode("latin-1")
    return val.replace("\\,", ",").replace("\\;", ";").strip()


CARACTERISTICA_LOCAL = "2314"  # Bolívar: para los celulares agendados sin característica (15 + número)


def normalizar(digitos: str) -> str:
    if re.match(r"0?8[01]0", digitos):  # 0800 / 0810: número de servicio, queda como está
        return digitos.lstrip("0")
    """Número argentino al formato de WhatsApp (549 + característica + número, sin 0 ni 15). Los extranjeros quedan igual."""
    t = digitos.lstrip("0") if not digitos.startswith("00") else digitos[2:]
    if digitos.startswith("00") and not t.startswith("54"):
        return t
    if t.startswith("54"):
        t = t[2:].lstrip("0")  # «+54 0 2314…»: el 0 de la característica sobra
        t = t[1:] if t.startswith("9") else t
    if len(t) == 12:  # característica (2 a 4 dígitos) + 15 + número
        for i in (2, 3, 4):
            if t[i:i + 2] == "15":
                t = t[:i] + t[i + 2:]
                break
    elif len(t) == 8 and t.startswith("15"):  # 15 + número de 6, sin característica: Bolívar
        t = CARACTERISTICA_LOCAL + t[2:]
    elif len(t) == 10 and t.startswith("15"):  # 15 + número de 8, sin característica: Buenos Aires (11)
        t = "11" + t[2:]
    return f"549{t}" if len(t) == 10 else t


def leer_vcf(texto: str) -> list[dict]:
    """Un renglón por cada teléfono de cada tarjeta: nombre, teléfono (dígitos) y los
    datos de la tarjeta que ayudan a reconocer al contacto (empresa, mail, cargo, notas, dirección)."""
    salida: list[dict] = []
    t: dict = {}
    for linea in _desplegar(texto):
        clave = linea.split(":", 1)[0].split(";", 1)[0].upper()
        if "." in clave:  # «item1.EMAIL» (agrupado)
            clave = clave.split(".", 1)[1]
        if clave == "BEGIN":
            t = {"tels": []}
        elif clave == "FN":
            t["fn"] = _valor(linea)
        elif clave == "N":
            partes = [p for p in _valor(linea).split(";") if p]
            t["n"] = " ".join(reversed(partes[:2])) if partes else None
        elif clave == "ORG":
            t.setdefault("empresa", " ".join(p for p in _valor(linea).split(";") if p).strip() or None)
        elif clave == "EMAIL":
            t.setdefault("email", _valor(linea).strip().lower() or None)
        elif clave == "TITLE":
            t.setdefault("cargo", _valor(linea).strip() or None)
        elif clave == "NOTE":
            t.setdefault("notas", _valor(linea).replace("\\n", " ").strip() or None)
        elif clave == "ADR":
            t.setdefault("direccion", ", ".join(p.strip() for p in _valor(linea).split(";") if p.strip()) or None)
        elif clave == "TEL":
            digitos = normalizar(re.sub(r"\D", "", _valor(linea)))
            if len(digitos) >= 8:
                t.setdefault("tels", []).append(digitos)
        elif clave == "END":
            for k in ("empresa", "email", "cargo", "notas", "direccion"):
                v = t.get(k)
                if v and (v.strip().lower() in ("null", "none") or not re.search(r"[0-9A-Za-zÁÉÍÓÚáéíóúñÑ]", v)):
                    t[k] = None
            nom = (t.get("fn") or t.get("n") or t.get("empresa") or "").strip()
            for tel in dict.fromkeys(t.get("tels", [])):
                if nom:
                    salida.append({"nombre": nom[:200], "telefono": tel[:40],
                                   "empresa": (t.get("empresa") or None) and t["empresa"][:200],
                                   "email": (t.get("email") or None) and t["email"][:200],
                                   "cargo": (t.get("cargo") or None) and t["cargo"][:200],
                                   "notas": (t.get("notas") or None) and t["notas"][:500],
                                   "direccion": (t.get("direccion") or None) and t["direccion"][:300]})
    return salida


def importar(forzar: bool = False) -> dict | None:
    """Reemplaza la agenda si el .vcf de Drive es más nuevo que la última importación."""
    vcf = vcf_mas_nuevo()
    if vcf is None:
        return None
    fecha = datetime.fromtimestamp(vcf.stat().st_mtime)
    ultima = (fetch_one("SELECT MAX(FechaImportacion) AS f, MAX(Archivo) AS a FROM dbo.WhatsappAgenda") or {})
    previa = ultima.get("f")
    if isinstance(previa, str):
        previa = datetime.fromisoformat(previa.replace("Z", ""))
    if not forzar and previa and previa >= fecha.replace(microsecond=0) and ultima.get("a") == vcf.name:
        return {"archivo": vcf.name, "importados": None}
    filas = leer_vcf(vcf.read_text(encoding="utf-8", errors="replace"))
    stmts: list = [("DELETE FROM dbo.WhatsappAgenda", ())]
    stmts += [("INSERT INTO dbo.WhatsappAgenda (Nombre, Telefono, Ultimos8, Archivo, Empresa, Email, Cargo, Notas, Direccion)"
               " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
               (f["nombre"], f["telefono"], f["telefono"][-8:], vcf.name, f.get("empresa"), f.get("email"),
                f.get("cargo"), f.get("notas"), f.get("direccion"))) for f in filas]
    execute_write_transaction(stmts)
    _nombres.cache_clear()
    from src.features.whatsapp.telefonos import vincular_seguros
    return {"archivo": vcf.name, "importados": len(filas), "vinculados": vincular_seguros()}


@lru_cache(maxsize=1)
def _nombres() -> dict[str, str]:
    try:
        filas = fetch_all("SELECT Ultimos8 AS u, Nombre AS n FROM dbo.WhatsappAgenda ORDER BY IdAgenda")
    except Exception:  # noqa: BLE001 — sin tabla o sin base: sin nombres
        return {}
    salida: dict[str, str] = {}
    for f in filas:
        salida.setdefault(f["u"], f["n"])
    return salida


def nombre(numero: str | None) -> str | None:
    """Nombre de agenda para un número de WhatsApp (solo dígitos)."""
    if not numero or not numero.isdigit() or len(numero) < 8:
        return None
    return _nombres().get(numero[-8:])
