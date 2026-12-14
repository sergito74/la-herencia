"""Endpoints del estimador de costos de implantación (054). Contrato: specs/054-estimador-costos-cultivo/contracts/api-estimador.md"""

from __future__ import annotations

from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from src.db.connection import fetch_one
from src.features.estimador_costos import (avance, exportacion, foto as _foto, informe, informe_aseguradora, informe_pdf,
                                           plantillas, repository, vigencia)

router = APIRouter(prefix="/api/estimador-costos", tags=["Estimador de costos"])


async def _correr(fn, *args, **kwargs):
    try:
        return await run_in_threadpool(fn, *args, **kwargs)
    except vigencia.NoVigente as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except OverflowError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc.args[0] if exc.args else exc)) from exc


def _refs(texto: str | None) -> list[int] | None:
    if texto is None:
        return None
    return [int(x) for x in texto.split(",") if x.strip().isdigit()]


@router.get("/cultivos")
async def cultivos() -> list[dict]:
    def calc():
        return [c for c in plantillas.cultivos_con_plantilla() if vigencia.campanias_vigentes(c["idCultivo"])]
    return await run_in_threadpool(calc)


@router.get("/campanias")
async def campanias(idCultivo: int) -> list[dict]:
    return await run_in_threadpool(vigencia.campanias_vigentes, idCultivo)


@router.get("/avance")
async def get_avance(idCultivo: int, idCampania: int, fechaCorte: date | None = None) -> dict:
    corte = fechaCorte or date.today()
    if corte > date.today():
        raise HTTPException(status_code=422, detail="La fecha de corte no puede ser futura.")
    await _correr(vigencia.exigir, idCultivo, idCampania)
    return avance.publico(await _correr(avance.armar, idCultivo, idCampania, corte))


@router.get("/foto")
async def get_foto(idCultivo: int, idCampania: int, fechaCorte: date | None = None, referencias: str | None = None,
                   incluirCondicionales: bool = True) -> dict:
    return await _correr(_foto.calcular, idCultivo, idCampania, fechaCorte, _refs(referencias), incluirCondicionales)


@router.get("/resumen-campania")
async def resumen_campania(idCampania: int, fechaCorte: date | None = None) -> dict:
    def calc():
        from src.features.resultado_cultivo.formularios_access import campanias_de_cultivo
        filas = []
        for c in plantillas.cultivos_con_plantilla():
            if not any(x["idCampania"] == idCampania for x in campanias_de_cultivo(c["idCultivo"])):
                continue
            f = _foto.calcular(c["idCultivo"], idCampania, fechaCorte)
            if not f["superficie"]:
                continue
            filas.append({"idCultivo": c["idCultivo"], "cultivo": c["cultivo"], "asegurable": c["asegurable"],
                          "superficie": f["superficie"], "baseSuperficie": f["baseSuperficie"],
                          "total": f["total"], "totalHa": f["totalHa"]})
        return {"filas": filas, "total": round(sum(f["total"] for f in filas), 2),
                "totalAsegurable": round(sum(f["total"] for f in filas if f["asegurable"]), 2)}
    return await _correr(calc)


async def _foto_para_informe(idFoto, idCultivo, idCampania, fechaCorte, referencias, incluirCondicionales) -> dict:
    if idFoto:
        f = await run_in_threadpool(repository.obtener, idFoto)
        if not f:
            raise HTTPException(status_code=404, detail="Foto inexistente")
        return f
    if not idCultivo or not idCampania:
        raise HTTPException(status_code=422, detail="Indicar una foto guardada o cultivo y campaña.")
    return await _correr(_foto.calcular, idCultivo, idCampania, fechaCorte, _refs(referencias), incluirCondicionales)


@router.get("/informe")
async def get_informe(idFoto: int | None = None, idCultivo: int | None = None, idCampania: int | None = None,
                      fechaCorte: date | None = None, referencias: str | None = None,
                      incluirCondicionales: bool = True) -> dict:
    f = await _foto_para_informe(idFoto, idCultivo, idCampania, fechaCorte, referencias, incluirCondicionales)
    return informe.armar(f)


def _descarga(contenido: bytes, nombre: str, ext: str, media: str) -> Response:
    archivo = f"{nombre}.{ext}"
    ascii_ = archivo.encode("ascii", "ignore").decode().replace('"', "")
    return Response(content=contenido, media_type=media, headers={
        "Content-Disposition": f"attachment; filename=\"{ascii_}\"; filename*=UTF-8''{quote(archivo)}",
        # Siempre el cálculo del momento: el navegador no puede reusar una descarga anterior (14/12/2026).
        "Cache-Control": "no-store"})


@router.get("/informe.pdf")
async def get_informe_pdf(idFoto: int | None = None, idCultivo: int | None = None, idCampania: int | None = None,
                          fechaCorte: date | None = None, referencias: str | None = None,
                          incluirCondicionales: bool = True) -> Response:
    f = await _foto_para_informe(idFoto, idCultivo, idCampania, fechaCorte, referencias, incluirCondicionales)
    inf = informe.armar(f)
    return _descarga(await run_in_threadpool(informe_pdf.generar, inf), inf["nombreArchivo"], "pdf", "application/pdf")


@router.get("/aseguradora.pdf")
async def get_aseguradora_pdf(idFoto: int | None = None, idCultivo: int | None = None, idCampania: int | None = None,
                              fechaCorte: date | None = None, referencias: str | None = None,
                              incluirCondicionales: bool = True) -> Response:
    """Versión para aseguradora: lotes a asegurar con coordenadas, suma asegurada por ha y cobertura."""
    f = await _foto_para_informe(idFoto, idCultivo, idCampania, fechaCorte, referencias, incluirCondicionales)
    nombre = informe_aseguradora.armar(f)["nombreArchivo"]
    return _descarga(await run_in_threadpool(informe_aseguradora.generar, f), nombre, "pdf", "application/pdf")


@router.get("/informe.xlsx")
async def get_informe_xlsx(idFoto: int | None = None, idCultivo: int | None = None, idCampania: int | None = None,
                           fechaCorte: date | None = None, referencias: str | None = None,
                           incluirCondicionales: bool = True) -> Response:
    f = await _foto_para_informe(idFoto, idCultivo, idCampania, fechaCorte, referencias, incluirCondicionales)
    inf = informe.armar(f)
    return _descarga(await run_in_threadpool(exportacion.generar, inf), inf["nombreArchivo"], "xlsx",
                     "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


class RenglonAjuste(BaseModel):
    codigo: str | None = None
    descripcion: str
    superficie: float
    dolaresHa: float | None = None
    suma: bool = True


class GuardarFoto(BaseModel):
    idCultivo: int
    idCampania: int
    fechaCorte: date | None = None
    referencias: list[int] | None = None
    incluirCondicionales: bool = True
    comentario: str | None = None
    pendientes: list[RenglonAjuste] | None = None  # bloque C ajustado por el usuario; None = el propuesto


def _aplicar_ajustes(f: dict, pendientes: list[RenglonAjuste]) -> dict:
    """Reemplaza el bloque C por lo que dejó el usuario (quitar/agregar/editar); lo cambiado queda 'manual'."""
    propuestos = {r.get("codigo") or r["descripcion"]: r for r in f["renglones"] if r["bloque"] == "C"}
    nuevos = []
    for p in pendientes:
        base = propuestos.get(p.codigo or p.descripcion)
        usd = round(p.dolaresHa * p.superficie, 2) if p.dolaresHa is not None else None
        manual = base is None or base.get("dolaresHa") != p.dolaresHa or base.get("superficie") != p.superficie
        r = dict(base) if base else {"bloque": "C", "rubro": p.descripcion, "momento": None, "editable": True,
                                     "origen": {"tipo": "manual", "texto": "Agregado a mano"}}
        r.update({"descripcion": p.descripcion, "superficie": p.superficie, "dolaresHa": p.dolaresHa, "dolares": usd,
                  "suma": p.suma, "manual": manual})
        if manual and base:
            r["origen"] = {"tipo": "manual", "texto": f"Editado a mano (propuesto: {base['origen']['texto']})"[:300]}
        nuevos.append(r)
    f["renglones"] = [r for r in f["renglones"] if r["bloque"] != "C"] + nuevos
    c = round(sum(r["dolares"] or 0 for r in nuevos if r.get("suma", True)), 2)
    sup = f["superficie"]
    f["bloques"]["C"] = {"dolares": c, "dolaresHa": round(c / sup, 2) if sup else None}
    f["total"] = round(sum(b["dolares"] for b in f["bloques"].values()), 2)
    f["totalHa"] = round(f["total"] / sup, 2) if sup else None
    return f


@router.post("/fotos", status_code=201)
async def post_foto(body: GuardarFoto, request: Request) -> dict:
    f = await _correr(_foto.calcular, body.idCultivo, body.idCampania, body.fechaCorte, body.referencias,
                      body.incluirCondicionales)
    if body.pendientes is not None:
        f = _aplicar_ajustes(f, body.pendientes)
    payload = getattr(request.state, "usuario", None) or {}
    usuario = None
    if payload.get("idUsuario"):
        fila = await run_in_threadpool(fetch_one, "SELECT NombreUsuario AS n FROM dbo.AuthUsuarios WHERE IdUsuario = ?",
                                       (payload["idUsuario"],))
        usuario = fila["n"] if fila else None
    return {"idFoto": await run_in_threadpool(repository.guardar, f, body.comentario, usuario), "total": f["total"]}


@router.get("/fotos")
async def get_fotos(idCultivo: int | None = None, idCampania: int | None = None) -> list[dict]:
    return await run_in_threadpool(repository.listar, idCultivo, idCampania)


@router.get("/fotos/{idFoto}")
async def get_foto_guardada(idFoto: int) -> dict:
    f = await run_in_threadpool(repository.obtener, idFoto)
    if not f:
        raise HTTPException(status_code=404, detail="Foto inexistente")
    return f


@router.delete("/fotos/{idFoto}", status_code=204)
async def delete_foto(idFoto: int) -> Response:
    if not await run_in_threadpool(repository.borrar, idFoto):
        raise HTTPException(status_code=404, detail="Foto inexistente")
    return Response(status_code=204)
