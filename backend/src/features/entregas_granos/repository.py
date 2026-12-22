"""Grabación de entregas leídas de los portales (058, tasks T017).

Cada entrega de la campaña 2026/27 en adelante termina en un renglón de dbo.[Datos Cosecha] (lo que leen Resultado de
cultivo y Forrajes) y en su rastro de dbo.EntregasPortal (acopiador, CTG, datos del portal). Sin duplicar:
- la misma CTG del mismo acopiador ya leída no se vuelve a cargar; si el portal cambió los kilos, se actualizan y la
  entrega vuelve a la revisión;
- un renglón cargado a mano con la misma Cantidad a Liquidar, el mismo comprador y fecha a ±3 días es la misma entrega
  (Cargill registra el 13/05 lo que se cargó el 14/05): se vincula, no se agrega otro. Se compara la Cantidad a
  Liquidar y no la Descarga, que en varios renglones manuales de girasol 2025/26 está cruzada entre camiones;
- una entrega ya leída que el portal deja de mostrar se marca anulada y se borra su renglón (si lo generó el sistema).
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from decimal import Decimal

from src.db.connection import execute_write_transaction, fetch_all, fetch_one
from src.features.boveda.conectores import EntregaPortal
from src.features.entregas_granos import imputacion

COMPRADOR = {"cargill": "Cargill", "guazzaroni": "Guazzaroni", "lartirigoyen": "Lartirigoyen", "baya_casal": "Bayacasal"}
TOLERANCIA_DIAS = 3


def _f(v) -> float | None:
    return None if v is None else float(v)


def _existente(acopiador: str, ctg: str) -> dict | None:
    return fetch_one(
        "SELECT IdEntregaPortal AS id, IdDatoCosecha AS idDatoCosecha, KgNeto AS kgNeto, KgDescarga AS kgDescarga, "
        "KgBruto AS kgBruto, Estado AS estado, Vinculada AS vinculada FROM dbo.EntregasPortal WHERE Acopiador = ? AND CTG = ?",
        (acopiador, ctg))


def _manual_coincidente(acopiador: str, e: EntregaPortal) -> int | None:
    fila = fetch_one(
        "SELECT TOP 1 d.IdDatoCosecha AS id FROM dbo.[Datos Cosecha] d "
        "WHERE d.Comprador = ? AND d.[Cantidad a Liquidar] = ? AND d.Fecha BETWEEN ? AND ? "
        "AND NOT EXISTS (SELECT 1 FROM dbo.EntregasPortal p WHERE p.IdDatoCosecha = d.IdDatoCosecha) "
        "ORDER BY ABS(DATEDIFF(day, d.Fecha, ?)), d.IdDatoCosecha",
        (COMPRADOR[acopiador], float(e.kg_neto), e.fecha - timedelta(days=TOLERANCIA_DIAS),
         e.fecha + timedelta(days=TOLERANCIA_DIAS), e.fecha))
    return fila["id"] if fila else None


def _datos_portal(e: EntregaPortal) -> str:
    return json.dumps({**e.crudo, **({"_aRevisar": True} if e.a_revisar else {})}, ensure_ascii=False, default=str)


def _rastro_params(e: EntregaPortal, campania: str | None, id_corrida: int | None) -> tuple:
    return (e.acopiador, e.ctg, e.nro_carta_porte, e.fecha, campania, e.grano[:50], _f(e.kg_bruto), _f(e.kg_descarga),
            float(e.kg_neto), (e.planta or "")[:100] or None, _datos_portal(e), id_corrida)


_INSERT_RASTRO = (
    "INSERT INTO dbo.EntregasPortal (Acopiador, CTG, NroCartaPorte, Fecha, Campania, Grano, KgBruto, KgDescarga, KgNeto, "
    "Planta, DatosPortal, IdCorrida, IdDatoCosecha, Vinculada, Estado) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)")


def estado_inicial(e: EntregaPortal, imp: imputacion.Imputacion) -> str:
    """Los kilos del portal son el dato correcto (Sergio, 22/12/2026): la entrega queda confirmada sola salvo que haya
    algo que el portal no dice. A revisión van solo: soja (no distingue primera de segunda), sin campaña o cultivo, y
    sin neto con mermas informado."""
    dudosa = imp.sin_imputar or e.a_revisar or (imp.cultivo or "").startswith("Soja")
    return "nueva" if dudosa else "revisada"


def registrar_entregas(acopiador: str, entregas: list[EntregaPortal], desde: date, id_corrida: int | None = None,
                       catalogos=None) -> dict:
    """Graba las entregas de una lectura completa del portal desde `desde`. Devuelve el conteo para la corrida."""
    cat = catalogos or imputacion.catalogos()
    res = {"nuevas": 0, "vinculadas": 0, "actualizadas": 0, "existentes": 0, "fueraDeAlcance": 0, "anuladas": 0}
    vistas: set[str] = set()
    for e in entregas:
        imp = imputacion.imputar(e.grano, e.campania, e.fecha, cat)
        if not imputacion.en_alcance(imp.campania):
            res["fueraDeAlcance"] += 1
            continue
        vistas.add(e.ctg)
        previa = _existente(acopiador, e.ctg)
        if previa:
            quitada = previa["estado"] == "quitada"  # Sergio la sacó en la revisión: no se vuelve a cargar
            if quitada or (Decimal(str(previa["kgNeto"])) == e.kg_neto and previa["estado"] != "anulada_portal"):
                res["existentes"] += 1
                continue
            _actualizar(previa, e, imp, estado_inicial(e, imp))
            res["actualizadas"] += 1
            continue
        id_manual = _manual_coincidente(acopiador, e)
        rastro = _rastro_params(e, imp.campania, id_corrida)
        if id_manual is not None:
            execute_write_transaction([(_INSERT_RASTRO, rastro + (id_manual, 1, estado_inicial(e, imp)))])
            res["vinculadas"] += 1
            continue
        execute_write_transaction([
            ("INSERT INTO dbo.[Datos Cosecha] (Fecha, Recibo, Bruto, Descarga, [Cantidad a Liquidar], Destino, Comprador, "
             "IdDestino, [IdCampaña]) OUTPUT INSERTED.IdDatoCosecha VALUES (?,?,?,?,?,?,?,?,?)",
             (e.fecha, None, _f(e.kg_bruto), _f(e.kg_descarga), float(e.kg_neto), (e.planta or COMPRADOR[acopiador])[:255],
              COMPRADOR[acopiador], imp.id_destino, imp.id_campania)),
            lambda r, est=estado_inicial(e, imp): (_INSERT_RASTRO, rastro + (r[0], 0, est)),
        ])
        res["nuevas"] += 1
    res["anuladas"] = _anular_ausentes(acopiador, desde, vistas)
    return res


def _actualizar(previa: dict, e: EntregaPortal, imp: imputacion.Imputacion, estado: str) -> None:
    """El acopiador corrigió los kilos (o volvió a mostrar una anulada): manda el portal. Si Sergio ya había revisado
    la imputación, se conserva; si no, rige el estado inicial."""
    if previa["estado"] == "revisada":
        estado = "revisada"
    pasos = [(
        "UPDATE dbo.EntregasPortal SET KgBruto = ?, KgDescarga = ?, KgNeto = ?, DatosPortal = ?, Estado = ? "
        "WHERE IdEntregaPortal = ?",
        (_f(e.kg_bruto), _f(e.kg_descarga), float(e.kg_neto), _datos_portal(e), estado, previa["id"]))]
    if previa["idDatoCosecha"] is not None and not previa["vinculada"]:
        pasos.append(("UPDATE dbo.[Datos Cosecha] SET Bruto = ?, Descarga = ?, [Cantidad a Liquidar] = ? WHERE IdDatoCosecha = ?",
                      (_f(e.kg_bruto), _f(e.kg_descarga), float(e.kg_neto), previa["idDatoCosecha"])))
    elif previa["idDatoCosecha"] is None:  # estaba anulada: vuelve a tener renglón
        pasos.append(lambda r: (
            "INSERT INTO dbo.[Datos Cosecha] (Fecha, Recibo, Bruto, Descarga, [Cantidad a Liquidar], Destino, Comprador, "
            "IdDestino, [IdCampaña]) OUTPUT INSERTED.IdDatoCosecha VALUES (?,?,?,?,?,?,?,?,?)",
            (e.fecha, None, _f(e.kg_bruto), _f(e.kg_descarga), float(e.kg_neto), (e.planta or COMPRADOR[e.acopiador])[:255],
             COMPRADOR[e.acopiador], imp.id_destino, imp.id_campania)))
        pasos.append(lambda r: ("UPDATE dbo.EntregasPortal SET IdDatoCosecha = ? WHERE IdEntregaPortal = ?", (r[-1], previa["id"])))
    execute_write_transaction(pasos)


def _anular_ausentes(acopiador: str, desde: date, vistas: set[str]) -> int:
    filas = fetch_all(
        "SELECT IdEntregaPortal AS id, CTG AS ctg, IdDatoCosecha AS idDatoCosecha, Vinculada AS vinculada "
        "FROM dbo.EntregasPortal WHERE Acopiador = ? AND Fecha >= ? AND Estado IN ('nueva', 'revisada')",
        (acopiador, desde))
    n = 0
    for f in filas:
        if f["ctg"] in vistas:
            continue
        # Si estaba vinculada a un renglón manual, el renglón es de Sergio: se conserva el vínculo y no se borra.
        pasos = [("UPDATE dbo.EntregasPortal SET Estado = 'anulada_portal', FechaRevision = NULL, "
                  "IdDatoCosecha = CASE WHEN Vinculada = 1 THEN IdDatoCosecha END WHERE IdEntregaPortal = ?", (f["id"],))]
        if f["idDatoCosecha"] is not None and not f["vinculada"]:
            pasos.insert(0, ("DELETE FROM dbo.[Datos Cosecha] WHERE IdDatoCosecha = ?", (f["idDatoCosecha"],)))
        execute_write_transaction(pasos)
        n += 1
    return n


# --- Revisión (US2, T021) ------------------------------------------------------------------------------------------

def listar_revision(estado: str | None = "nueva") -> list[dict]:
    filtro, params = ("WHERE p.Estado = ?", (estado,)) if estado else ("", ())
    filas = fetch_all(
        "SELECT p.IdEntregaPortal AS id, p.Acopiador AS acopiador, p.Fecha AS fecha, p.CTG AS ctg, "
        "p.NroCartaPorte AS nroCartaPorte, p.Grano AS grano, p.KgBruto AS kgBruto, p.KgDescarga AS kgDescarga, "
        "p.KgNeto AS kgNeto, p.Planta AS planta, p.Vinculada AS vinculada, p.Estado AS estado, "
        "CASE WHEN JSON_VALUE(p.DatosPortal, '$._aRevisar') = 'true' THEN 1 ELSE 0 END AS sinNetoConMermas, "
        "d.[IdCampaña] AS idCampania, c.Campaña AS campania, m.IdCultivo AS idCultivo, m.NombreDatosCosecha AS cultivo "
        "FROM dbo.EntregasPortal p "
        "LEFT JOIN dbo.[Datos Cosecha] d ON d.IdDatoCosecha = p.IdDatoCosecha "
        "LEFT JOIN dbo.Campañas c ON c.IdCampaña = d.[IdCampaña] "
        "LEFT JOIN dbo.Map_CultivoResultado m ON m.IdDestino = d.IdDestino "
        f"{filtro} ORDER BY p.Fecha DESC, p.Acopiador, p.CTG", params)
    for f in filas:
        f["sinImputar"] = f["idCampania"] is None or f["idCultivo"] is None
        f["vinculada"] = bool(f["vinculada"])
        f["sinNetoConMermas"] = bool(f["sinNetoConMermas"])
        for k in ("kgBruto", "kgDescarga", "kgNeto"):
            f[k] = _f(f[k])
    return filas


def opciones_imputacion() -> dict:
    return {
        "campanias": fetch_all("SELECT IdCampaña AS id, Campaña AS nombre FROM dbo.Campañas WHERE Campaña LIKE '[0-9][0-9][0-9][0-9]/[0-9][0-9][0-9][0-9]' "
                               "ORDER BY Campaña DESC"),
        # Campaña que se abre por defecto en Grano en acopio: la más nueva con entregas leídas de los portales.
        "campaniaActual": (fetch_one("SELECT TOP 1 c.IdCampaña AS id FROM dbo.EntregasPortal p JOIN dbo.Campañas c "
                                     "ON c.Campaña = p.Campania ORDER BY p.Campania DESC") or {}).get("id"),
        "cultivos": fetch_all("SELECT IdCultivo AS id, NombreDatosCosecha AS nombre FROM dbo.Map_CultivoResultado "
                              "WHERE Activo = 1 AND IdDestino IS NOT NULL ORDER BY NombreDatosCosecha"),
    }


def _entrega(id_entrega: int) -> dict | None:
    return fetch_one("SELECT IdEntregaPortal AS id, IdDatoCosecha AS idDatoCosecha, Vinculada AS vinculada, Estado AS estado "
                     "FROM dbo.EntregasPortal WHERE IdEntregaPortal = ?", (id_entrega,))


class EntregaNoEncontrada(LookupError):
    pass


class EntregaNoEditable(ValueError):
    pass


def _editable(id_entrega: int) -> dict:
    e = _entrega(id_entrega)
    if e is None:
        raise EntregaNoEncontrada("No existe esa entrega")
    if e["estado"] in ("quitada", "anulada_portal") or e["idDatoCosecha"] is None:
        raise EntregaNoEditable("Esa entrega ya no está en Datos Cosecha")
    return e


def cambiar_imputacion(id_entrega: int, id_campania: int | None, id_cultivo: int | None) -> None:
    e = _editable(id_entrega)
    sets, params = [], []
    if id_campania is not None:
        if not fetch_one("SELECT 1 AS x FROM dbo.Campañas WHERE IdCampaña = ?", (id_campania,)):
            raise EntregaNoEditable("Campaña inexistente")
        sets.append("[IdCampaña] = ?"); params.append(id_campania)
    if id_cultivo is not None:
        c = fetch_one("SELECT IdDestino AS d FROM dbo.Map_CultivoResultado WHERE IdCultivo = ? AND IdDestino IS NOT NULL", (id_cultivo,))
        if not c:
            raise EntregaNoEditable("Cultivo sin destino en Datos Cosecha")
        sets.append("IdDestino = ?"); params.append(c["d"])
    if not sets:
        return
    execute_write_transaction([
        (f"UPDATE dbo.[Datos Cosecha] SET {', '.join(sets)} WHERE IdDatoCosecha = ?", (*params, e["idDatoCosecha"])),
        ("UPDATE dbo.EntregasPortal SET Estado = 'revisada', FechaRevision = SYSDATETIME() WHERE IdEntregaPortal = ?", (id_entrega,)),
    ])


def confirmar(id_entrega: int) -> None:
    _editable(id_entrega)
    execute_write_transaction([("UPDATE dbo.EntregasPortal SET Estado = 'revisada', FechaRevision = SYSDATETIME() "
                                "WHERE IdEntregaPortal = ?", (id_entrega,))])


def quitar(id_entrega: int) -> None:
    """Saca la entrega de Datos Cosecha. Si estaba vinculada a un renglón cargado a mano, ese renglón queda (solo se
    deshace el vínculo). La CTG queda registrada como quitada: la próxima lectura no la vuelve a cargar."""
    e = _editable(id_entrega)
    pasos = [("UPDATE dbo.EntregasPortal SET Estado = 'quitada', IdDatoCosecha = NULL, FechaRevision = SYSDATETIME() "
              "WHERE IdEntregaPortal = ?", (id_entrega,))]
    if not e["vinculada"]:
        pasos.insert(0, ("DELETE FROM dbo.[Datos Cosecha] WHERE IdDatoCosecha = ?", (e["idDatoCosecha"],)))
    execute_write_transaction(pasos)
