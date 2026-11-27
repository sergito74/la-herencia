"""Forrajes: pastura por lote con baja anticipada y venta de cultivos ganaderos (052 FR-004/005, T019).

Reglas de la spec (Sergio, 25/11/2026):
- La implantación de pastura se amortiza en N años (GanForrajeRegla, 4) **por lote**. Empieza en el primer
  pastoreo: no hay fechas reales de pastoreo, así que el inicio es el año de la campaña de implantación más
  `DesfaseEjercicios` de la regla (parámetro). El costo de la campaña se reparte entre sus lotes por superficie.
- **Baja anticipada:** si dentro de la vida útil el lote tiene un cultivo agrícola (no ganadero, sembrado), las cuotas
  pendientes se cargan en ese año como "Baja de pastura".
- **Cultivo ganadero vendido** (liquidación de granos o semilla): la venta es ingreso de Ganadería ("Venta de forraje
  o grano"), en el mismo período que su costo. El cultivo no pasa a Agricultura. El destino propio (silo, consumo)
  no genera ingreso: ya entra como reserva o forraje.
Sin lotes en el plan, la pastura se amortiza por campaña como antes (sin baja anticipada).
"""

from __future__ import annotations

from collections import defaultdict

from src.db.connection import fetch_all
from src.features.ganaderia import periodos

ID_PASTURA = 7


def _f(v) -> float:
    return float(v) if v is not None else 0.0


def cuotas_pastura(pesos: float, usd: float, a0: int, anios: int, desfase: int,
                   lotes_ha: dict[int, float], primer_agricola: dict[int, int | None],
                   cultivo: str, campania: str) -> list[dict]:
    """Cuotas anuales de una campaña de pastura. Invariante: Σ cuotas + bajas = costo de la campaña."""
    n = max(int(anios), 1)
    inicio = a0 + int(desfase)
    base = {"cultivo": cultivo, "campania": campania}
    total_ha = sum(h for h in lotes_ha.values() if h and h > 0)
    if total_ha <= 0:
        return [{**base, "periodo": inicio + k, "rubro": "Amortización pasturas", "pesos": pesos / n, "usd": usd / n,
                 "detalle": f"Cuota {k + 1} de {n}", "idLote": None} for k in range(n)]
    out = []
    for lote, ha in sorted(lotes_ha.items()):
        if not ha or ha <= 0:
            continue
        p, u = pesos * ha / total_ha, usd * ha / total_ha
        rota = primer_agricola.get(lote)
        for k in range(n):
            anio = inicio + k
            if rota is not None and a0 < rota <= anio:
                resto = n - k
                out.append({**base, "periodo": rota, "rubro": "Baja de pastura", "pesos": p * resto / n,
                            "usd": u * resto / n, "idLote": lote,
                            "detalle": f"Lote {lote}: {resto} cuota(s) pendiente(s) por cultivo agrícola"})
                break
            out.append({**base, "periodo": anio, "rubro": "Amortización pasturas", "pesos": p / n, "usd": u / n,
                        "idLote": lote, "detalle": f"Lote {lote} ({ha:g} ha): cuota {k + 1} de {n}"})
    return out


def lotes_de_pastura(id_campania: int) -> dict[int, float]:
    """Lotes sembrados con pastura en la campaña, con su superficie."""
    filas = fetch_all(
        "SELECT p.IdLote AS lote, MAX(l.Superficie) AS ha FROM dbo.PlanAgricola p "
        "JOIN dbo.Lotes l ON l.IdLote = p.IdLote "
        "WHERE p.IdCultivo = ? AND p.IdCampaña = ? AND p.NoSembrado = 0 GROUP BY p.IdLote",
        (ID_PASTURA, id_campania))
    return {int(r["lote"]): _f(r["ha"]) for r in filas}


def primer_agricola_por_lote(lotes: list[int], a0: int, ganaderos: set[int]) -> dict[int, int | None]:
    """Año del primer cultivo agrícola sembrado en cada lote después de la implantación (a0)."""
    if not lotes:
        return {}
    marcas = ",".join("?" for _ in lotes)
    filas = fetch_all(
        f"SELECT p.IdLote AS lote, p.IdCultivo AS cultivo, ca.Campaña AS camp FROM dbo.PlanAgricola p "
        f"JOIN dbo.Campañas ca ON ca.IdCampaña = p.IdCampaña WHERE p.NoSembrado = 0 AND p.IdLote IN ({marcas})",
        tuple(lotes))
    out: dict[int, int | None] = {lote: None for lote in lotes}
    for r in filas:
        if int(r["cultivo"]) in ganaderos:
            continue
        anio = periodos.anio_campania_agricola(r["camp"])
        if anio is None or anio <= a0:
            continue
        lote = int(r["lote"])
        out[lote] = anio if out[lote] is None else min(out[lote], anio)
    return out


def ventas_cultivos_ganaderos() -> list[dict]:
    """Ventas (liquidaciones) de cultivos ganaderos por campaña: el Resultado de cultivos ya no las muestra."""
    from src.features.resultado_cultivo.resultado import cultivos_ganaderos

    ganaderos = cultivos_ganaderos()
    if not ganaderos:
        return []
    marcas = ",".join("?" for _ in ganaderos)
    filas = fetch_all(
        f"SELECT v.IdCultivo AS idCultivo, c.Cultivo AS cultivo, v.Campaña AS campania, "
        f"SUM(v.VentaPesos + ISNULL(v.BonifPesos, 0)) AS pesos, SUM(v.VentaDolares + ISNULL(v.BonifDolares, 0)) AS usd "
        f"FROM dbo.vw_ResultadosCultivo_Ventas v JOIN dbo.Cultivos c ON c.IdCultivo = v.IdCultivo "
        f"WHERE v.IdCultivo IN ({marcas}) GROUP BY v.IdCultivo, c.Cultivo, v.Campaña",
        tuple(sorted(ganaderos)))
    return [r for r in filas if abs(_f(r["pesos"])) >= 0.005 or abs(_f(r["usd"])) >= 0.005]


def ingresos_por_periodo(ventas: list[dict], reglas: dict[int, dict]) -> list[dict]:
    """Ubica cada venta en el período de su costo (año de campaña + desfase de la regla del cultivo)."""
    out = []
    for v in ventas:
        a0 = periodos.anio_campania_agricola(v["campania"])
        if a0 is None:
            continue
        desfase = int((reglas.get(int(v["idCultivo"])) or {}).get("s") or 0)
        out.append({"periodo": a0 + desfase, "rubro": "Venta de forraje o grano", "cultivo": v["cultivo"],
                    "campania": v["campania"], "pesos": round(_f(v["pesos"]), 2), "usd": round(_f(v["usd"]), 2),
                    "detalle": "Liquidación de granos del cultivo ganadero"})
    return out


def cosechas_sin_destino() -> list[dict]:
    """Control: cosecha de un cultivo ganadero sin destino registrado (spec FR-004)."""
    filas = fetch_all(
        "SELECT d.IdDatoCosecha AS id, d.Fecha AS fecha, ca.Campaña AS campania, c.Cultivo AS cultivo, "
        "d.[Cantidad a Liquidar] AS kg FROM dbo.[Datos Cosecha] d "
        "JOIN dbo.Map_CultivoResultado m ON m.IdDestino = d.IdDestino AND m.EsGanaderia = 1 "
        "JOIN dbo.Cultivos c ON c.IdCultivo = m.IdCultivo JOIN dbo.Campañas ca ON ca.IdCampaña = d.IdCampaña "
        "WHERE LTRIM(RTRIM(ISNULL(d.Destino, ''))) = '' AND LTRIM(RTRIM(ISNULL(d.Comprador, ''))) = ''")
    return filas


def resumen_por_lote(cuotas: list[dict]) -> dict:
    """Para pruebas y detalle: Σ por lote (cuotas + baja)."""
    tot = defaultdict(float)
    for c in cuotas:
        tot[c.get("idLote")] += c["pesos"]
    return dict(tot)
