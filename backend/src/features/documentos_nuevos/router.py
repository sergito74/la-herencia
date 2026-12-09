"""`/api/documentos-nuevos` (043, contracts/api.md).

Lectura: cualquier usuario con sesión (los de solo lectura ven los avisos).
Escritura (revisado, módulo): solo Administrador. Todo en palabras de negocio.
"""

from __future__ import annotations

import hashlib
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from src.features.boveda import repository as boveda_repository
from src.features.boveda.router import exigir_admin, iso, usuario_actual
from src.features.descarga_peajes.portales import COMPRAS
from src.features.documentos_nuevos import repository
from src.features.documentos_nuevos.lectores import la_esperanza
from src.features.documentos_nuevos.schemas import CambioModulo, Descarte, EstadoRutina, Item, Lista, PrecargaCompra, Resumen

router = APIRouter(prefix="/api/documentos-nuevos", tags=["documentos-nuevos"])

TIPOS = {
    "recibos_sueldo": "Recibos de sueldo", "resumen_sueldos": "Resumen de sueldos",
    "factura": "Factura", "nota_credito": "Nota de crédito", "nota_debito": "Nota de débito", "boleta": "Boleta",
    "retencion": "Certificado de retención", "liquidacion": "Liquidación", "recibo": "Recibo",
    "resumen_banco": "Resumen de banco", "resumen_tarjeta": "Resumen de tarjeta",
    "resumen_proveedor": "Resumen de cuenta", "contrato": "Contrato", "remito": "Remito", "otro": "Comprobante",
}


def _fecha_hora(valor) -> str:
    v = iso(valor) or ""
    return f"{v[8:10]}/{v[5:7]}/{v[0:4]} {v[11:16]}".strip() if len(v) >= 10 else ""


def _enlace(d: dict) -> str | None:
    if d["modulo"] == "pagos":
        return f"/finanzas/ordenes-pago?recibo={d['idDocumentoNuevo']}"
    if d["tipo"] in ("recibos_sueldo", "resumen_sueldos"):
        return "/personal/remuneraciones"
    if d["modulo"] == "compras" and d["idRegistro"]:
        return f"/compras/{d['idRegistro']}/editar"
    if d["modulo"] == "impuestos" and d["idRegistro"]:
        return f"/finanzas/impuestos/{d['idRegistro']}"
    if d["modulo"] == "cuentas_corrientes" and d["idContacto"]:
        return f"/finanzas/cuentas-corrientes?idContacto={d['idContacto']}"
    if d["modulo"] == "remitos" and d["idRegistro"]:
        return f"/produccion/remitos/{d['idRegistro']}"
    if d["modulo"] == "tesoreria":
        return "/finanzas/tesoreria"
    if d["modulo"] == "granos" and d["tipo"] == "retencion":
        # 24/11/2026: el certificado de IVA va aparte de la venta: se revisa en su solapa, no en la venta.
        return "/finanzas/impuestos?tab=retenciones-iva-granos"
    if d["modulo"] == "granos" and d["idRegistro"]:
        return f"/ventas/granos/{d['idRegistro']}/editar"
    if d["modulo"] == "ventas" and d["idRegistro"]:
        return f"/ventas/hacienda/{d['idRegistro']}/editar"
    return None


def _item(d: dict, renglones: list[dict]) -> dict:
    if d["origen"] == "mail":
        origen = f"Mail de {d['mailRemitente'] or 'remitente desconocido'}"
        detalle = " · ".join(x for x in (d["mailAsunto"], f"Llegó el {_fecha_hora(d['mailRecibido'])}") if x)
    elif d["origen"] == "carpeta":
        origen = "Carpeta local"
        detalle = f"Detectado el {_fecha_hora(d['creado'])}"
    else:
        origen = f"Portal {d['portal']}" if d["portal"] else "Portal"
        detalle = f"Llegó el {_fecha_hora(d['creado'])}"
    item = {
        "idDocumentoNuevo": d["idDocumentoNuevo"], "origen": origen, "origenDetalle": detalle,
        "tipo": TIPOS.get(d["tipo"], d["tipo"].replace("_", " ").capitalize()), "modulo": d["modulo"],
        "estado": d["estado"], "motivo": d["motivo"], "contacto": ("Sueldos de Giamigli" if d["tipo"] in ("recibos_sueldo", "resumen_sueldos") else d["contacto"]), "idContacto": d["idContacto"],
        "fecha": (iso(d["fecha"]) or "")[:10] or None, "numero": d["numero"],
        "total": float(d["total"]) if d["total"] is not None else None,
        "archivo": Path(d["ruta"]).name if d["ruta"] else "", "ruta": d["ruta"] or None, "idRegistro": d["idRegistro"], "enlace": _enlace(d),
        "renglones": None,
    }
    if d["modulo"] == "compras" and d["idRegistro"]:
        item["renglones"] = [{
            "detalle": r["detalle"], "rubro": r["rubro"], "centroCosto": r["centroCosto"],
            "importe": round(float(r["cantidad"] or 1) * float(r["precioUnitario"] or 0), 2),
            "iva": float(r["iva"]) if r["iva"] is not None else None,
        } for r in renglones if r["idCompra"] == d["idRegistro"]]
    return item


@router.get("/resumen", response_model=Resumen)
def resumen() -> dict:
    n = repository.resumen_pendientes()
    datos = {"pagos": n.get("pagos", 0), "compras": n.get("compras", 0), "impuestos": n.get("impuestos", 0), "ventas": n.get("ventas", 0), "granos": n.get("granos", 0),
             "tesoreria": n.get("tesoreria", 0), "cuentasCorrientes": n.get("cuentas_corrientes", 0),
             "sinClasificar": n.get("sin_clasificar", 0), "remitos": n.get("remitos", 0)}
    datos["total"] = sum(datos.values())
    datos["ganaderia"] = n.get("ganaderia", 0)  # vista que se superpone con compras y ventas: no suma al total
    return datos


@router.get("/rutina", response_model=EstadoRutina, dependencies=[Depends(exigir_admin)])
def estado_rutina() -> dict:
    from src.features.documentos_nuevos import rutina

    def fmt(c):
        return {**c, "inicio": iso(c["inicio"]), "fin": iso(c["fin"])} if c else None

    prog = repository.programacion() or {}
    return {"proxima": iso(prog.get("proxima")), "activa": bool(prog.get("activa", True)),
            "ultima": fmt(repository.ultima_corrida()),
            "ultimaDocumentos": fmt(repository.ultima_corrida("documentos")),
            "ultimaPortales": fmt(repository.ultima_corrida("portales")),
            "pedidos": rutina.pedidos_pendientes()}


@router.post("/rutina/ejecutar", dependencies=[Depends(exigir_admin)])
def ejecutar_rutina(alcance: str = "todo") -> dict:
    """`alcance`: 'documentos' (mails + carpetas de Compras e Impuestos) o 'portales' (cuentas de la bóveda).
    Si la otra está corriendo, el pedido queda en cola y arranca al terminar."""
    from src.features.documentos_nuevos import rutina

    if alcance not in rutina.ALCANCES:
        raise HTTPException(status_code=422, detail="Alcance desconocido")
    actual = repository.ultima_corrida() or {}
    if actual.get("estado") == "en_curso" and actual.get("alcance") in (alcance, "todo"):
        raise HTTPException(status_code=409, detail="Esa búsqueda ya está corriendo")
    rutina.pedir(alcance)
    from src.features.boveda import planificador

    planificador.DESPERTAR.set()  # arranca ya, no en el próximo minuto
    return {"ok": True}


@router.get("/", response_model=Lista)
def listar(modulo: str = Query(...), limite: int = Query(50, ge=1, le=100), desde: int = Query(0, ge=0)) -> dict:
    if modulo not in repository.MODULOS and modulo != "ganaderia":
        raise HTTPException(status_code=400, detail="Módulo inválido")
    filas, total = repository.listar_pendientes(modulo, limite, desde)
    renglones = repository.renglones_compras([d["idRegistro"] for d in filas if d["modulo"] == "compras" and d["idRegistro"]])
    return {"items": [_item(d, renglones) for d in filas], "total": total}


@router.get("/{id_documento}/prefill-compra", response_model=PrecargaCompra | None, dependencies=[Depends(exigir_admin)])
def precarga_compra(id_documento: int) -> PrecargaCompra | None:
    aviso = repository.obtener_para_precargar(id_documento)
    if not aviso:
        raise HTTPException(status_code=404, detail="El aviso no está pendiente de carga")
    if aviso["modulo"] != "compras" or aviso["tipo"] != "factura" or aviso["idContacto"] not in (None, la_esperanza.ID_CONTACTO):
        return None
    if not aviso["ruta"]:
        return None
    try:
        ruta = Path(aviso["ruta"]).resolve()
        if ruta.suffix.lower() != ".pdf" or not ruta.is_relative_to(COMPRAS.resolve()) or not ruta.is_file():
            return None
        with ruta.open("rb") as archivo:
            contenido = archivo.read(la_esperanza.MAX_BYTES + 1)
    except (OSError, RuntimeError, ValueError):
        return None
    if len(contenido) > la_esperanza.MAX_BYTES or hashlib.sha256(contenido).hexdigest() != aviso["sha256"]:
        return None
    factura = la_esperanza.leer(contenido)
    if factura is None:
        return None
    if aviso["numero"] and boveda_repository._clave_numero(aviso["numero"]) != boveda_repository._clave_numero(factura.numeroDocumento):
        return None
    if aviso["fecha"] and (iso(aviso["fecha"]) or "")[:10] != factura.fecha.isoformat():
        return None
    if aviso["total"] is not None and Decimal(str(aviso["total"])) != Decimal(str(factura.total)):
        return None
    if boveda_repository.compra_existente(factura.idContacto, factura.numeroDocumento, None):
        return None
    return la_esperanza.imputar(factura)


@router.post("/{id_documento}/revisado", dependencies=[Depends(exigir_admin)])
def marcar_revisado(id_documento: int, request: Request) -> dict:
    if not repository.marcar_revisado(id_documento, usuario_actual(request)):
        raise HTTPException(status_code=404, detail="No está pendiente de revisión")
    return {"ok": True}


@router.post("/{id_documento}/ya-cargado", dependencies=[Depends(exigir_admin)])
def ya_cargado(id_documento: int, request: Request) -> dict:
    """24/11/2026: el comprobante ya está cargado (el sistema no lo encontró solo)."""
    if not repository.ya_cargado(id_documento, usuario_actual(request)):
        raise HTTPException(status_code=404, detail="El aviso no existe o ya no está pendiente")
    return {"ok": True}


@router.post("/{id_documento}/descartar", dependencies=[Depends(exigir_admin)])
def descartar(id_documento: int, body: Descarte, request: Request) -> dict:
    if not repository.descartar(id_documento, body.motivo, usuario_actual(request)):
        raise HTTPException(status_code=409, detail="No se puede descartar: ya está cargado o ya no está pendiente")
    return {"ok": True}


@router.post("/{id_documento}/modulo", response_model=Item, dependencies=[Depends(exigir_admin)])
def cambiar_modulo(id_documento: int, body: CambioModulo, request: Request) -> dict:
    if not repository.cambiar_modulo(id_documento, body.modulo, usuario_actual(request)):
        raise HTTPException(status_code=409, detail="No se pudo mover: ya no está pendiente o ya figura en ese módulo")
    d = repository.obtener(id_documento)
    renglones = repository.renglones_compras([d["idRegistro"]]) if d["modulo"] == "compras" and d["idRegistro"] else []
    return _item(d, renglones)
