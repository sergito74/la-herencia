"""Vista previa de resúmenes de tarjeta. La escritura sigue en el alta habitual."""

import io
from collections import Counter
from decimal import Decimal

import pdfplumber
from pdfminer.pdfdocument import PDFEncryptionError
from pdfminer.pdfparser import PDFSyntaxError

from src.features.documentos_nuevos.lectores import resumen_tarjeta, visa_galicia  # noqa: F401 (tests)
from src.features.tarjetas_resumenes import repository
from src.features.tarjetas_resumenes.schemas import ResumenAltaRequest

# Columna de Tarjetas_Resumenes → campo del alta (IVA21 → iva21, no "iVA21": se perdía el IVA en silencio).
CAMPO_CARGO = {"ImpuestoSellos": "impuestoSellos", "MantCuenta": "mantCuenta", "RenovAnual": "renovAnual",
               "IVA21": "iva21", "PercepIVA21": "percepIVA21", "PercepIIBB": "percepIIBB"}


def previsualizar_pdf(contenido: bytes) -> ResumenAltaRequest:
    try:
        with pdfplumber.open(io.BytesIO(contenido)) as pdf:
            texto = "\n".join(pagina.extract_text() or "" for pagina in pdf.pages)
    except (PDFSyntaxError, PDFEncryptionError, ValueError) as exc:
        raise ValueError("No se pudo abrir el PDF del resumen.") from exc

    lector = resumen_tarjeta.lector_de(texto)
    if lector is None:
        raise ValueError("Por ahora se pueden leer automáticamente los PDF de Visa Galicia y Corporativa Nación de la empresa.")
    try:
        resumen = lector.leer(texto)
    except (KeyError, ValueError) as exc:
        raise ValueError("No se pudieron leer las fechas o los importes del resumen.") from exc
    if not resumen or not (resumen["lineas"] or any(resumen["cargos"].values())) or not resumen["totalPagar"]:
        raise ValueError("No se pudieron identificar los consumos y el total del resumen.")
    if lector.total_calculado(resumen) != resumen["totalPagar"]:
        raise ValueError("Los consumos y cargos leídos no coinciden con el total del PDF. Revisá el resumen.")

    lineas = []
    propuestas = []
    for consumo in resumen["lineas"]:
        contacto = lector.contacto_de(consumo["detalle"])
        fecha = consumo["fechaCompra"].date()
        importe = consumo["importe"]
        linea = dict(fechaCompra=fecha, detalle=consumo["detalle"], importe=importe, idContacto=contacto)
        lineas.append(linea)
        propuesta = None
        if contacto and importe > 0 and not consumo["cuota"]:
            documentos = repository.get_documentos_candidatos(0, contacto, fecha)
            exactos = [
                doc for doc in documentos
                if str(doc["fecha"])[:10] == fecha.isoformat()
                and doc.get("moneda") == "Pesos"
                and not doc.get("vinculosPrevios")
                and Decimal(str(doc["importePesos"])) == importe
                and Decimal(str(doc["saldoPendiente"])) == importe
                and doc.get("numeroDocumento")
            ]
            if len(exactos) == 1:
                propuesta = exactos[0]
        propuestas.append(propuesta)

    usos = Counter(doc["idCompra"] for doc in propuestas if doc)
    for linea, doc in zip(lineas, propuestas, strict=True):
        if doc and usos[doc["idCompra"]] == 1:
            linea["nroDocumento"] = doc["numeroDocumento"]

    return ResumenAltaRequest(
        idTarjeta=lector.ID_TARJETA,
        codigo=resumen["codigo"],
        fechaCierre=resumen["cierre"].date(),
        fechaVencimiento=resumen["vencimiento"].date(),
        lineas=lineas,
        **{CAMPO_CARGO[clave]: valor for clave, valor in resumen["cargos"].items()},
    )
