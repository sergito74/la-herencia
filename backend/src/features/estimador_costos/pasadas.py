"""Costo de cada etapa en las campañas de referencia (054, US2, research R4/R5)."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor

from src.features.estimador_costos import avance, datos

_TTL = 900  # s: las campañas de referencia están cerradas; 15 min evita recalcular en cada consulta
_cache: dict[tuple[int, int], tuple[float, dict]] = {}

N_REFERENCIAS = 3


def campanias_referencia(id_cultivo: int, id_campania: int) -> list[dict]:
    """Las 3 campañas anteriores del cultivo con superficie sembrada (se excluyen las no sembradas)."""
    from src.features.resultado_cultivo.formularios_access import campanias_de_cultivo
    from src.features.resultado_cultivo.superficies import superficies
    todas = campanias_de_cultivo(id_cultivo)
    actual = next((c["campania"] for c in todas if c["idCampania"] == id_campania), None)
    out = []
    for c in todas:
        if c["idCampania"] == id_campania or (actual and c["campania"] >= actual) or "/" not in c["campania"]:
            continue
        if float(superficies(id_cultivo, c["idCampania"]).get("sembrada") or 0) > 0:
            out.append(c)
        if len(out) == N_REFERENCIAS:
            break
    return out


def costos_por_etapa(id_cultivo: int, id_campania: int) -> dict:
    """{codigo: {usdHa productos, ocurrio}} de una campaña cerrada, con la misma asignación que el avance.
    La labor histórica no se usa: se valúa a la tarifa vigente."""
    av = avance.armar(id_cultivo, id_campania, None)
    sup = av["superficie"] or 0
    out = {"campania": av["campania"], "superficie": sup, "etapas": {}}
    for e in av["etapas"]:
        ids = set(e["_ordenes"])
        prod = sum(float(l.get("montoDolares") or 0) for l in av["_lineas"]
                   if l.get("idOrdenTrabajo") in ids and not datos.es_labor(l.get("rubroNombre")))
        ocurrio = e["haHechas"] > 0
        out["etapas"][e["codigo"]] = {"ocurrio": ocurrio, "usdHa": round(prod / sup, 2) if sup and ocurrio else None}
    return out


def costos_referencias(id_cultivo: int, refs: list[dict]) -> list[dict]:
    """Costos por etapa de varias campañas, en paralelo y con caché de 15 minutos."""
    ahora = time.time()

    def uno(r):
        k = (id_cultivo, r["idCampania"])
        hit = _cache.get(k)
        if hit and ahora - hit[0] < _TTL:
            return hit[1]
        v = costos_por_etapa(id_cultivo, r["idCampania"])
        _cache[k] = (time.time(), v)
        return v
    with ThreadPoolExecutor(max_workers=max(1, len(refs))) as ex:
        return list(ex.map(uno, refs))
