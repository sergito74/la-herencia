"""Certificados de retención recibidos (Ganancias, IVA, IIBB) que los clientes le practican a Giamigli.

17/12/2026 (Sergio): el usuario los carga desde el sistema. Flujo:
1. `leer(ruta)`: lee el PDF del certificado, reconoce agente (cliente), número, fecha, importe y el comprobante que
   la origina; busca el contacto por CUIT y sus documentos de venta pendientes, y sugiere el que corresponde.
2. `registrar(datos)`: graba la retención en [Retenciones Ventas Hacienda] (retenciones recibidas en ventas) y la
   aplica a los documentos elegidos como un cobro (AplicacionesPago, origen 'ret-ventas-hacienda'). Todo en una
   transacción. Una diferencia de hasta 1 centavo contra el saldo del documento es redondeo (Sergio, 17/12/2026).
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from src.db.connection import execute_write_transaction, fetch_all, fetch_one
from src.features.descarga_peajes.lectores import texto_pdf

CUIT_GIAMIGLI = "30712114602"
REDONDEO = 0.011  # 1 centavo
ORIGEN = "ret-ventas-hacienda"


class DatoInvalido(ValueError):
    pass


def _importe(v: str) -> float:
    v = v.strip().replace("$", "").strip()
    if re.search(r",\d{1,2}$", v):
        return float(v.replace(".", "").replace(",", "."))
    return float(v.replace(",", ""))


def _fecha(v: str) -> str | None:
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(v.strip(), fmt).date().isoformat()
        except ValueError:
            pass
    meses = {m: i for i, m in enumerate(["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                          "septiembre", "octubre", "noviembre", "diciembre"], 1)}
    m = re.match(r"(\d{1,2}) de (\w+) de (\d{4})", v.strip(), re.I)
    if m and m.group(2).lower() in meses:
        return f"{m.group(3)}-{meses[m.group(2).lower()]:02d}-{int(m.group(1)):02d}"
    return None


def _buscar(patrones: list[str], texto: str) -> str | None:
    for p in patrones:
        m = re.search(p, texto, re.I | re.M)
        if m:
            return m.group(1).strip()
    return None


def interpretar(texto: str) -> dict:
    """Reconoce los formatos de certificado en uso (SICORE del cliente, Cargill/RETIVA, RG 738)."""
    numero = _buscar([r"Certificado N[°ºo]?\s*:?\s*([\d-]+)", r"Certificado Nro\.?\s*([\d-]+)", r"^\s*Nro:\s*(\d[\d -]*\d)",
                      r"N.\s*de certificado:\s*\n.*?(\d{4}-\d{8})"], texto)
    numero = re.sub(r"\s+", "", numero) if numero else None
    fecha = _buscar([r"^\s*Fecha\s*:\s*(\d{1,2}/\d{1,2}/\d{4})", r"Fecha del Comprobante:\s*(\d{1,2}/\d{1,2}/\d{4})",
                     r"(\d{1,2} de \w+ de \d{4})", r",\s*(\d{2}\.\d{2}\.\d{4})\s*$"], texto)
    importe = _buscar([r"Monto de la Retenci.n\s*:?\s*\$?\s*([\d.,]+)", r"Importe Retenido:?\s*\$?\s*([\d.,]+)",
                       r"Neto imponible[^\n]*\n\s*\$\s*([\d.,]+)", r"^TOTAL[^\n]*\n\s*[\d.,]+\s+([\d.,]+)\s+ARS", r"^TOTAL\s+[\d.,]+\s+[\d.,]+\s+([\d.,]+)"], texto)
    base = _buscar([r"Monto del Comprobante que origina la Retenci.n\s*:?\s*\$?\s*([\d.,]+)", r"Base Imponible:?\s*\$?\s*([\d.,]+)",
                    r"Neto imponible\s*\$?\s*([\d.,]+)", r"^TOTAL[^\n]*\n\s*([\d.,]+)\s+[\d.,]+\s+ARS", r"^TOTAL\s+[\d.,]+\s+([\d.,]+)\s+[\d.,]+"], texto)
    origen = _buscar([r"origina la Retenci.n\s*:.*?Nro\.?\s*\n?\s*([\d-]+)", r"Nro de comprobante origen:\s*(\d+)",
                      r"Orden de Pago\s*(\d+)", r"^[A-Z]-(\d{4}-\d{8})\s"], texto.replace("\r", ""))
    if origen is None:
        m = re.search(r"origina la Retenci.n\s*:[^\n]*\n\s*([\d]{4,5}-\d{8})", texto, re.I)
        origen = m.group(1) if m else None
    cuits = [re.sub(r"[- ]", "", c) for c in re.findall(r"\b(\d{2}-?\d{8}-? ?\d)\b", texto)]
    agente = next((c for c in cuits if c != CUIT_GIAMIGLI), None)
    iibb = re.search(r"RETENCI.N (DE |IMPUESTO SOBRE )?(LOS )?INGRESOS BRUTOS", texto, re.I)
    gan = re.search(r"RETENCI.N (DEL? )?IMPUESTO A LAS GANANCIAS", texto, re.I)
    if gan and (not iibb or gan.start() < iibb.start()):
        documento = "Cert. Retencion Ganancias"  # un PDF puede traer varios certificados: manda el primero
    elif iibb:
        documento = "Cert. Retencion IIBB"
    elif re.search(r"ganancias|SICORE|Ret\.? Gan|R\.?G\.? ?(830|738)", texto, re.I) and not re.search(r"RET\s*IVA|RETIVA|Impuesto al Valor", texto, re.I):
        documento = "Cert. Retencion Ganancias"
    elif re.search(r"IVA|SISA", texto):
        documento = "Cert. Retencion IVA"
    elif re.search(r"Ingresos Brutos|IIBB|ARBA", texto, re.I):
        documento = "Cert. Retencion IIBB"
    else:
        documento = "Cert. Retencion Ganancias"
    if not numero or not importe or _importe(importe) <= 0:
        raise DatoInvalido("No se reconoce el certificado: completá los datos a mano.")
    return {"numero": numero, "fecha": _fecha(fecha) if fecha else None, "importe": round(_importe(importe), 2),
            "base": round(_importe(base), 2) if base else None, "comprobanteOrigen": origen, "cuitAgente": agente,
            "documento": documento,
            "certificadosEnPdf": max(1, len(re.findall(r"N.\s*de certificado:|Certificado N[°ºo]?\s*:|Certificado Nro", texto, re.I)))}


def _digitos(v: str | None) -> str:
    return re.sub(r"\D", "", v or "")


def _contacto_por_cuit(cuit: str | None) -> dict | None:
    if not cuit:
        return None
    return fetch_one("SELECT TOP 1 IdContacto idContacto, [Razon Social] razonSocial FROM dbo.Contactos "
                     "WHERE REPLACE(REPLACE([CUIT/CUIL],'-',''),' ','')=? ORDER BY IdContacto", (cuit,))


def pendientes(id_contacto: int) -> list[dict]:
    from src.features.aplicaciones_pago.documentos import documentos_pendientes

    return documentos_pendientes(id_contacto, "venta")


def _sugerir(docs: list[dict], origen: str | None, importe: float) -> list[dict]:
    """El documento cuyo número termina igual que el comprobante del certificado (punto de venta + número)."""
    def partes(v: str | None) -> tuple[int | None, int] | None:
        x = _digitos(v)
        if not x:
            return None
        return (int(x[:-8]) if len(x) > 8 else None, int(x[-8:]))

    o = partes(origen)
    if o is None:
        return []
    for d in docs:
        n = partes(d["numeroDocumento"])
        if n and n[1] == o[1] and (o[0] is None or n[0] is None or n[0] == o[0]):
            # Hasta 1 centavo por encima del saldo es redondeo: se aplica el certificado entero.
            return [{**d, "importeAplicar": round(min(importe, d["saldoPendiente"] + 0.01), 2)}]
    return []


def leer(ruta: str) -> dict:
    archivo = Path(ruta.strip().strip('"'))
    if archivo.suffix.lower() != ".pdf" or not archivo.is_file():
        raise DatoInvalido("Elegí un PDF existente del certificado.")
    datos = interpretar(texto_pdf(archivo.read_bytes()))
    contacto = _contacto_por_cuit(datos["cuitAgente"])
    if contacto is None:
        # Cliente sin CUIT en Contactos: si el certificado ya se cargó, se toma el cliente de esa carga.
        previo = fetch_one("SELECT TOP 1 r.IdContacto idContacto, c.[Razon Social] razonSocial FROM dbo.[Retenciones Ventas Hacienda] r "
                           "JOIN dbo.Contactos c ON c.IdContacto = r.IdContacto WHERE r.[Nro Documento] = ?", (datos["numero"],))
        contacto = dict(previo) if previo else None
    docs = pendientes(contacto["idContacto"]) if contacto else []
    duplicado = None
    if contacto:
        duplicado = fetch_one("SELECT Id id FROM dbo.[Retenciones Ventas Hacienda] WHERE IdContacto=? AND [Nro Documento]=?",
                              (contacto["idContacto"], datos["numero"]))
    return {**datos, "imagen": str(archivo), "idContacto": contacto["idContacto"] if contacto else None,
            "contacto": contacto["razonSocial"] if contacto else None, "pendientes": docs,
            "sugeridas": _sugerir(docs, datos["comprobanteOrigen"], datos["importe"]),
            "yaCargado": bool(duplicado),
            "ventaGranos": _venta_granos(datos) or _arrendamiento(datos, contacto["idContacto"] if contacto else None)}


def _arrendamiento(datos: dict, id_contacto: int | None) -> dict | None:
    """La retención de Ganancias de un arrendamiento ya está en el cobro de alquiler («Retención Ganancias»)."""
    if not id_contacto or datos["documento"] != "Cert. Retencion Ganancias":
        return None
    fila = fetch_one("SELECT TOP 1 IdAlquiler idVenta, CONVERT(char(10), Fecha, 103) coe, [Retencion Ganancias] retenido "
                     "FROM dbo.Alquileres WHERE IdContacto = ? AND ABS(ISNULL([Retencion Ganancias],0) - ?) < 0.005",
                     (id_contacto, datos["importe"]))
    return {"idVenta": fila["idVenta"], "coe": fila["coe"], "campo": "Retención Ganancias", "retenido": float(fila["retenido"]),
            "tipo": "arrendamiento"} if fila else None


def _venta_granos(datos: dict) -> dict | None:
    """Las retenciones de una liquidación de granos (IIBB en «Otras retenciones») ya están en la venta: no se cargan aparte."""
    if datos["documento"] == "Cert. Retencion IVA" or not datos.get("comprobanteOrigen"):
        return None
    fila = fetch_one("SELECT IdVenta idVenta, [Nro documento] coe, ISNULL([Ret IG],0) ganancias, "
                     "ISNULL([Otra Retenciones],0)+ISNULL([IIBB (1%)],0) iibb "
                     "FROM dbo.[Venta Granos] WHERE [Nro documento] = ?", (_digitos(datos["comprobanteOrigen"]),))
    if not fila:
        return None
    ganancias = datos["documento"] == "Cert. Retencion Ganancias"
    return {"idVenta": fila["idVenta"], "coe": fila["coe"], "campo": "Ret. Ganancias" if ganancias else "Otras retenciones", "tipo": "granos",
            "retenido": float(fila["ganancias"] if ganancias else fila["iibb"])}


def registrar(d: dict, usuario: str | None) -> dict:
    if d.get("documento") == "Cert. Retencion IVA":
        raise DatoInvalido("Las retenciones de IVA de granos se cargan en «Retenciones IVA granos».")
    importe = round(float(d["importe"]), 2)
    if importe <= 0:
        raise DatoInvalido("El importe de la retención tiene que ser mayor que cero.")
    if not d.get("idContacto") or not d.get("numero") or not d.get("fecha"):
        raise DatoInvalido("Faltan el cliente, el número o la fecha del certificado.")
    if fetch_one("SELECT 1 x FROM dbo.[Retenciones Ventas Hacienda] WHERE IdContacto=? AND [Nro Documento]=?", (d["idContacto"], d["numero"])):
        raise DatoInvalido(f"El certificado {d['numero']} de este cliente ya está cargado.")
    aplicaciones = [a for a in d.get("aplicaciones", []) if round(float(a["importe"]), 2) > 0]
    total = round(sum(float(a["importe"]) for a in aplicaciones), 2)
    if total - importe > 0.005:
        raise DatoInvalido("Lo aplicado supera el importe del certificado.")
    saldos = {(x["tipoDocumento"], x["idDocumento"]): x["saldoPendiente"] for x in pendientes(d["idContacto"])}
    for a in aplicaciones:
        saldo = saldos.get((a["tipoDocumento"], a["idDocumento"]))
        if saldo is None:
            raise DatoInvalido(f"El documento {a['tipoDocumento']} {a['idDocumento']} no tiene saldo pendiente con este cliente.")
        if float(a["importe"]) - saldo > REDONDEO:
            raise DatoInvalido(f"Se aplican {a['importe']:.2f} y el documento tiene un saldo de {saldo:.2f}.")
    if d.get("comprobanteOrigen") and _venta_granos({"documento": d.get("documento"), "comprobanteOrigen": d["comprobanteOrigen"]}):
        raise DatoInvalido("Esta retención es de una liquidación de granos: ya está en la venta, no se carga aparte.")
    if _arrendamiento({"documento": d.get("documento"), "importe": importe}, d["idContacto"]):
        raise DatoInvalido("Esta retención ya está registrada en el arrendamiento del cliente, no se carga aparte.")
    quien = usuario or "sistema"
    stmts: list = [(
        "INSERT INTO dbo.[Retenciones Ventas Hacienda] (Id,Fecha,IdContacto,Documento,[Nro Documento],Importe,Imagen) "
        "OUTPUT INSERTED.Id SELECT ISNULL(MAX(Id),0)+1,?,?,?,?,?,? FROM dbo.[Retenciones Ventas Hacienda] WITH (UPDLOCK,HOLDLOCK)",
        (d["fecha"], d["idContacto"], d.get("documento") or "Cert. Retencion Ganancias", d["numero"], importe, d.get("imagen")))]
    for a in aplicaciones:
        stmts.append(lambda res, a=a: (
            "INSERT INTO dbo.AplicacionesPago (OrigenMovimiento,IdMovimientoOrigen,TipoDocumento,IdDocumentoAplicado,ImporteAplicado,Usuario,Origen) "
            "VALUES (?,?,?,?,?,?,'manual')", (ORIGEN, res[0], a["tipoDocumento"], a["idDocumento"], round(float(a["importe"]), 2), quien)))
    res = execute_write_transaction(stmts)
    return {"idRetencion": res[0], "aplicado": total, "sinAplicar": round(importe - total, 2)}
