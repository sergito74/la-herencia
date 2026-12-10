"""Fotos guardadas del estimador (054, US3, FR-012). Una foto guardada no se recalcula."""

from __future__ import annotations

import json
from datetime import date, datetime

from src.db.connection import execute_write, execute_write_transaction, fetch_all, fetch_one


def _json_default(o):
    if isinstance(o, (date, datetime)):
        return o.isoformat()
    if isinstance(o, set):
        return sorted(o)
    raise TypeError(type(o))


def guardar(foto: dict, comentario: str | None, usuario: str | None) -> int:
    cot = foto.get("cotizacion") or {}
    refs = ",".join(str(r["idCampania"]) for r in foto.get("campaniasReferencia") or [])
    contenido = json.dumps(foto, default=_json_default, ensure_ascii=False)
    stmts = [(
        "INSERT INTO dbo.EstimadorCostoFoto (IdCultivo, IdCampania, FechaCorte, Superficie, BaseSuperficie, Cotizacion, "
        "FechaCotizacion, CampaniasReferencia, VersionPlantilla, IncluyeCondicionales, TotalDolares, Comentario, Usuario, "
        "Contenido) OUTPUT INSERTED.IdFoto VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (foto["idCultivo"], foto["idCampania"], str(foto["fechaCorte"])[:10], foto["superficie"], foto["baseSuperficie"],
         cot.get("valor"), str(cot["fecha"])[:10] if cot.get("fecha") else None, refs, foto.get("versionPlantilla"),
         1 if foto.get("incluirCondicionales", True) else 0, foto["total"], (comentario or "")[:500] or None,
         (usuario or "")[:100] or None, contenido))]
    for r in foto["renglones"]:
        stmts.append(lambda res, r=r: (
            "INSERT INTO dbo.EstimadorCostoFotoRenglon (IdFoto, Bloque, Rubro, Descripcion, Momento, Superficie, Dolares, "
            "OrigenTipo, OrigenTexto, Manual) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (res[0], r["bloque"], (r.get("rubro") or "")[:100], (r.get("descripcion") or "")[:300], r.get("momento"),
             r.get("superficie"), r.get("dolares"), (r["origen"]["tipo"] or "")[:12], (r["origen"]["texto"] or "")[:300],
             1 if r.get("manual") else 0)))
    return int(execute_write_transaction(stmts)[0])


def listar(id_cultivo: int | None = None, id_campania: int | None = None) -> list[dict]:
    filtros, params = [], []
    if id_cultivo:
        filtros.append("F.IdCultivo = ?")
        params.append(id_cultivo)
    if id_campania:
        filtros.append("F.IdCampania = ?")
        params.append(id_campania)
    where = ("WHERE " + " AND ".join(filtros)) if filtros else ""
    return fetch_all(
        "SELECT TOP 200 F.IdFoto AS idFoto, F.IdCultivo AS idCultivo, C.Cultivo AS cultivo, F.IdCampania AS idCampania, "
        "K.Campaña AS campania, F.FechaCorte AS fechaCorte, F.TotalDolares AS total, "
        "CASE WHEN F.Superficie > 0 THEN F.TotalDolares / F.Superficie END AS totalHa, F.Comentario AS comentario, "
        "F.Usuario AS usuario, F.FechaGuardado AS fechaGuardado FROM dbo.EstimadorCostoFoto F "
        "LEFT JOIN dbo.Cultivos C ON C.IdCultivo = F.IdCultivo LEFT JOIN dbo.Campañas K ON K.IdCampaña = F.IdCampania "
        f"{where} ORDER BY F.FechaGuardado DESC", tuple(params))


def obtener(id_foto: int) -> dict | None:
    r = fetch_one("SELECT Contenido, Comentario, Usuario, FechaGuardado FROM dbo.EstimadorCostoFoto WHERE IdFoto = ?",
                  (id_foto,))
    if not r or not r["Contenido"]:
        return None
    foto = json.loads(r["Contenido"])
    foto["fechaCorte"] = date.fromisoformat(foto["fechaCorte"][:10])
    foto["guardada"] = {"comentario": r["Comentario"], "usuario": r["Usuario"], "fecha": r["FechaGuardado"]}
    return foto


def borrar(id_foto: int) -> int:
    return execute_write("DELETE FROM dbo.EstimadorCostoFoto WHERE IdFoto = ?", (id_foto,))
