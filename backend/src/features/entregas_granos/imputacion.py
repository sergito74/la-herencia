"""Campaña y cultivo de una entrega (058, research.md R3 y R1).

Campaña: la que informa el portal ('2026/2027' en Cargill, '26/27' en Guazzaroni, '2627' en Lartirigoyen). Si no la
informa, sale de la fecha con un corte por cultivo (revisión del especialista agrícola, 22/12/2026): la descarga es de
la campaña AAAA/AAAA+1 desde el mes de corte y de la AAAA-1/AAAA antes. Fina (trigo, cebada, avena): corte en
noviembre, así el trigo de enero sigue en la campaña que se cosechó en diciembre. Maíz y sorgo: corte en octubre, por
el maíz tardío cosechado en julio-septiembre. Soja y girasol: corte en julio.

Cultivo: el grano del portal se traduce al `NombreDatosCosecha` de `Map_CultivoResultado`, que da el `IdDestino` de
Datos Cosecha. La soja no dice si es de primera o de segunda: se propone primera (como se cargó en 2025/26) y se
corrige en la revisión.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date

from src.db.connection import fetch_all

# Desde qué campaña se traen entregas (decisión de Sergio, 22/12/2026).
ANIO_INICIO_ALCANCE = 2026

# Palabra clave del grano en el portal → NombreDatosCosecha. El orden importa (más específico primero).
_GRANOS = (
    ("SOJA", "Soja primera"),
    ("MAIZ", "Maiz"),
    ("GIRASOL", "Girasol"),
    ("TRIG", "Trigo"),
    ("CEBA", "Cebada"),
    ("SORG", "Sorgo"),
    ("AVEN", "Avena"),
)


@dataclass
class Imputacion:
    campania: str | None  # 'AAAA/AAAA'
    id_campania: int | None
    id_cultivo: int | None
    id_destino: int | None
    cultivo: str | None

    @property
    def sin_imputar(self) -> bool:
        return self.id_campania is None or self.id_destino is None


def _sin_acentos(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().upper()


# Mes desde el que una descarga ya es de la campaña que empieza ese año, por cultivo.
_MES_CORTE = {"Trigo": 11, "Cebada": 11, "Avena": 11, "Maiz": 10, "Sorgo": 10}


def normalizar_campania(texto: str | None, fecha: date | None = None, cultivo: str | None = None) -> str | None:
    """'2026/2027' | '26/27' | '2627' | '2026/27' → '2026/2027'. Sin texto, sale de la fecha."""
    t = re.sub(r"\s", "", texto or "")
    m = re.fullmatch(r"(\d{2}|\d{4})/?(\d{2}|\d{4})", t)
    if m:
        a = int(m.group(1))
        a = a + 2000 if a < 100 else a
        return f"{a}/{a + 1}"
    if fecha is None:
        return None
    a = fecha.year if fecha.month >= _MES_CORTE.get(cultivo or "", 7) else fecha.year - 1
    return f"{a}/{a + 1}"


def en_alcance(campania: str | None) -> bool:
    return bool(campania) and int(campania[:4]) >= ANIO_INICIO_ALCANCE


def cultivo_de_grano(grano: str | None) -> str | None:
    g = _sin_acentos(grano or "")
    for clave, cultivo in _GRANOS:
        if clave in g:
            return cultivo
    return None


def _catalogos() -> tuple[dict, dict]:
    campanias = {r["campania"]: r["id"] for r in fetch_all("SELECT IdCampaña AS id, Campaña AS campania FROM dbo.Campañas")}
    cultivos = {
        r["nombre"]: r for r in fetch_all(
            "SELECT IdCultivo AS idCultivo, IdDestino AS idDestino, NombreDatosCosecha AS nombre "
            "FROM dbo.Map_CultivoResultado WHERE Activo = 1 AND IdDestino IS NOT NULL")
    }
    return campanias, cultivos


def imputar(grano: str | None, campania_portal: str | None, fecha: date, catalogos: tuple[dict, dict] | None = None) -> Imputacion:
    campanias, cultivos = catalogos or _catalogos()
    nombre = cultivo_de_grano(grano)
    campania = normalizar_campania(campania_portal, fecha, nombre)
    c = cultivos.get(nombre) if nombre else None
    return Imputacion(
        campania=campania,
        id_campania=campanias.get(campania),
        id_cultivo=c["idCultivo"] if c else None,
        id_destino=c["idDestino"] if c else None,
        cultivo=nombre if c else None,
    )


def catalogos() -> tuple[dict, dict]:
    return _catalogos()
