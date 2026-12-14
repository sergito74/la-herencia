"""Revisión 14/12/2026 del informe para la aseguradora."""
from datetime import date

from src.features.estimador_costos import informe_aseguradora as ia
from src.features.ordenes.ejecucion_cultivo import sql_fecha_cultivo


def _foto(lotes, superficie):
    return {"cultivo": "Soja primera", "campania": "2026/2027", "totalHa": 373.06, "superficie": superficie,
            "avance": {"siembra": {"real": True}}, "lotes": lotes}


def test_prorrateo_cierra_con_la_superficie_sembrada():
    lotes = [{"lote": n, "superficie": s, "fechaSiembra": date(2026, 11, 30), "latitud": None, "longitud": None}
             for n, s in (("2A", 17.6), ("2B", 16.2), ("3B", 54.83))]
    a = ia.armar(_foto(lotes, 88.0))
    assert round(sum(l["superficie"] for l in a["lotes"]), 1) == 88.0


def test_fecha_por_cultivo_usa_alias_sin_tocar_dbo():
    sql = sql_fecha_cultivo("OT", "D")
    assert "dbo.OrdenesTrabajoEjecucionCultivo" in sql and "OT.IdOrdenTrabajo" in sql and "D.IdCultivo" in sql
