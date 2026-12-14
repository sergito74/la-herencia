from fastapi import APIRouter, Header, HTTPException, Request

from src.features.sistema import apagado

# /api/sesion/* no pide login (lo usa el lanzador); por eso el apagado del lanzador exige la clave local.
router_lanzador = APIRouter(prefix="/api/sesion", tags=["sistema"])
router = APIRouter(prefix="/api/sistema", tags=["sistema"])


@router_lanzador.post("/apagar", status_code=202)
def apagar_desde_lanzador(x_clave_apagado: str | None = Header(default=None)) -> dict:
    if not apagado.clave_valida(x_clave_apagado):
        raise HTTPException(status_code=403, detail="No autorizado")
    apagado.apagar()
    return {"cerrando": True}


@router.post("/apagar", status_code=202)
def apagar_desde_pantalla(request: Request) -> dict:
    if ((getattr(request.state, "usuario", None) or {}).get("rol")) != "Administrador":
        raise HTTPException(status_code=403, detail="Solo el administrador puede cerrar el sistema")
    apagado.apagar()
    return {"cerrando": True}
