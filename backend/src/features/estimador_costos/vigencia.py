"""054: el estimador es solo para cultivos en curso (10/12/2026, Sergio): campaña vigente o próxima y sin cosecha."""
from __future__ import annotations

from datetime import date

from src.db.connection import fetch_one


class NoVigente(Exception):
    """Cultivo cosechado o campaña terminada: no se estima."""


def _fin_ciclo(campania: str) -> date | None:
    if "/" not in str(campania):
        return None
    return date(int(str(campania)[:4]) + 1, 8, 31)


def cosechado(id_cultivo: int, id_campania: int) -> bool:
    from src.features.resultado_cultivo.resultado import cantidad_cosechada
    if (cantidad_cosechada(id_cultivo, id_campania) or 0) > 0:
        return True
    r = fetch_one("SELECT SuperficieCosechada AS s FROM dbo.ResultadoCultivo_Cierre WHERE IdCultivo = ? AND IdCampaña = ?",
                  (id_cultivo, id_campania))
    return bool(r and (r["s"] or 0) > 0)


def campanias_vigentes(id_cultivo: int, hoy: date | None = None) -> list[dict]:
    from src.features.resultado_cultivo.formularios_access import campanias_de_cultivo
    hoy = hoy or date.today()
    return [c for c in campanias_de_cultivo(id_cultivo)
            if (fin := _fin_ciclo(c["campania"])) and fin >= hoy and not cosechado(id_cultivo, c["idCampania"])]


def exigir(id_cultivo: int, id_campania: int) -> None:
    if not any(c["idCampania"] == id_campania for c in campanias_vigentes(id_cultivo)):
        raise NoVigente("El estimador es solo para cultivos en curso: esa campaña ya terminó o el cultivo ya se cosechó.")
