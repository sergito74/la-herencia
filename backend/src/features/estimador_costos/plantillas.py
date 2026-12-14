"""Plantillas teóricas de implantación por cultivo (054, FR-017/FR-020).

Fuente aprobada: specs/054-estimador-costos-cultivo/plantillas-teoricas.md (Sergio, 10/12/2026).
Cada cultivo es un JSON versionado en `plantillas/`; un cambio de práctica = versión nueva en Git.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

MOMENTOS = {"presiembra", "siembra", "post_emergente", "proteccion", "refertilizacion", "seguimiento", "otra_post"}
FAMILIAS = {"herbicida", "fungicida", "insecticida", "fertilizante", "semilla"}
_DIR = Path(__file__).parent / "plantillas"


class PlantillaInvalida(ValueError):
    pass


def validar(p: dict) -> dict:
    codigos = [e["codigo"] for e in p["etapas"]]
    if len(codigos) != len(set(codigos)):
        raise PlantillaInvalida(f"Códigos de etapa repetidos en {p.get('cultivo')}")
    for e in p["etapas"]:
        if e["momento"] not in MOMENTOS:
            raise PlantillaInvalida(f"Momento inválido en {e['codigo']}: {e['momento']}")
        if not set(e.get("familias") or []) <= FAMILIAS:
            raise PlantillaInvalida(f"Familia inválida en {e['codigo']}")
        v = e.get("ventana")
        if e["momento"] != "seguimiento":
            if not v or v["desdeDiasSiembra"] > v["hastaDiasSiembra"]:
                raise PlantillaInvalida(f"Ventana inválida en {e['codigo']}")
        if e["tipo"] not in ("obligatoria", "condicional"):
            raise PlantillaInvalida(f"Tipo inválido en {e['codigo']}")
        for prod in (e.get("sinAntecedentes") or {}).get("productos") or []:
            # Tratamiento de referencia para pasadas sin campañas anteriores (14/12/2026): dosis por ha y precio
            # (última compra del producto o precio de mercado declarado).
            if float(prod.get("dosisHa") or 0) <= 0 or not (prod.get("idProducto") or prod.get("precioUsd")):
                raise PlantillaInvalida(f"Producto de referencia incompleto en {e['codigo']}")
    return p


@lru_cache(maxsize=None)
def _todas() -> dict[int, dict]:
    out = {}
    for f in sorted(_DIR.glob("*.json")):
        p = validar(json.loads(f.read_text(encoding="utf-8")))
        out[int(p["idCultivo"])] = p
    return out


def cargar(id_cultivo: int) -> dict:
    p = _todas().get(int(id_cultivo))
    if not p:
        raise ValueError("El cultivo no tiene plantilla de implantación (fuera del estimador).")
    return p


def cultivos_con_plantilla() -> list[dict]:
    return [{"idCultivo": k, "cultivo": p["cultivo"], "asegurable": p.get("asegurable", True)}
            for k, p in sorted(_todas().items(), key=lambda kv: kv[1]["cultivo"])]
