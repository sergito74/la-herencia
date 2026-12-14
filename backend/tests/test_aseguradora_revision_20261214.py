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


def test_pasada_sin_antecedentes_usa_tratamiento_de_referencia(monkeypatch):
    from src.features.estimador_costos import datos, foto
    monkeypatch.setattr(datos, "ultimo_precio_usd", lambda pid, hasta: {"precioUsd": 13.67, "texto": "Baya"} if pid == 1 else None)
    et = {"sinAntecedentes": {"productos": [
        {"producto": "Clorantraniliprole", "dosisHa": 0.1, "unidad": "L", "precioUsd": 180.0},
        {"producto": "AZOXY PRO", "idProducto": 1, "dosisHa": 0.4, "unidad": "L"}]}}
    r = foto._referencia_sin_antecedentes(et, date(2026, 12, 14))
    assert round(r["usdHa"], 2) == 23.47
