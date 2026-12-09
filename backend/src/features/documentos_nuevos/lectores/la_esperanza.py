"""Lee los datos fiscales de Facturas A de La Esperanza para revisión en Compras."""

from __future__ import annotations

import io
import re
import struct
from collections import defaultdict
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

import pdfplumber
from pdfminer.pdfparser import PDFSyntaxError

from src.db.connection import fetch_all
from src.features.compras import repository as compras
from src.features.documentos_nuevos.clasificador import GIAMIGLI
from src.features.documentos_nuevos.schemas import LineaPrecargaCompra, PrecargaCompra
from src.features.imputacion import reparto_plan

ID_CONTACTO = 562
CUIT = "30708885084"
NOMBRE = "Fideicomiso La Esperanza"
MAX_BYTES = 16 * 1024 * 1024
MOTIVO = "Abrir la factura en Compras para confirmar los datos antes de guardar"

_FECHA = r"(\d{2}/\d{2}/\d{4})"
_MONTO = r"(?:\d{1,3}(?:\.\d{3})+|\d+),\d{2}"
_NUMERO = re.compile(r"^Punto de Venta: *(\d{4,5}) +Comp\. Nro: *(\d{8}) *$", re.M)
_IVA = re.compile(rf"^IVA (\d+(?:[.,]\d+)?)%: *\$ *({_MONTO}) *$", re.M)
_LINEA = re.compile(
    rf"(?P<concepto>.+?) +(?P<cantidad>{_MONTO}) +unidades +(?P<precio>{_MONTO}) +"
    rf"(?P<bonificacion>{_MONTO}) +(?P<neto>{_MONTO}) +(?P<iva>\d+(?:[.,]\d+)?)% +(?P<bruto>{_MONTO})"
)
_SEGUIMIENTO = re.compile(r"servicio de seguimiento (?:de )?cultivos?", re.I)


def _monto(valor: str) -> Decimal:
    return Decimal(valor.replace(".", "").replace(",", "."))


def _real(valor: float) -> float:
    """Valor que queda guardado en una columna REAL de SQL Server."""
    return struct.unpack("f", struct.pack("f", valor))[0]


def _centavos(valor: Decimal) -> Decimal:
    return valor.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _importe_rotulado(texto: str, etiqueta: str) -> Decimal:
    coincidencias = re.findall(rf"^{etiqueta}: *\$ *({_MONTO}) *$", texto, re.M)
    if len(coincidencias) != 1:
        raise ValueError(etiqueta)
    return _monto(coincidencias[0])


def _fecha_rotulada(texto: str, etiqueta: str) -> date:
    coincidencias = re.findall(rf"{etiqueta}: *{_FECHA}", texto)
    if len(coincidencias) != 1:
        raise ValueError(etiqueta)
    return datetime.strptime(coincidencias[0], "%d/%m/%Y").date()


def _leer_pagina(texto: str) -> PrecargaCompra | None:
    if not (
        re.search(r"^A\nFACTURA\nFIDEICOMISO LA ESPERANZA\nCOD\. 01 *$", texto, re.M)
        and re.search(rf"\bCUIT: *{CUIT} *$", texto, re.M)
        and re.search(rf"^CUIT: *{GIAMIGLI} +Apellido y Nombre / Razón Social:", texto, re.M)
        and re.search(r"^CAE N[°º]: *\d{14} *$", texto, re.M)
        and re.search(r"^Pág\. 1/1 *$", texto, re.M)
    ):
        return None
    if re.search(r"\b(?:USD|U\$S|D[ÓO]LARES|TIPO DE CAMBIO|MONEDA)\b", texto, re.I):
        return None

    numeros = _NUMERO.findall(texto)
    condicion = re.search(r"^Condición de venta: *(Contado|Cuenta Corriente) *$", texto, re.M)
    tabla = re.search(
        r"^Código Producto / Servicio [^\n]* Subtotal c/IVA\nIVA\n(.+?)\nImporte Otros Tributos:",
        texto, re.M | re.S,
    )
    if len(numeros) != 1 or not condicion or not tabla:
        return None
    tributos = re.findall(rf"^Importe Otros Tributos: *\$ *({_MONTO}) *$", texto, re.M)
    if not tributos or any(_monto(monto) for monto in tributos):
        return None

    lineas = []
    neto = Decimal(0)
    iva_por_alicuota = defaultdict(Decimal)
    for renglon in tabla[1].splitlines():
        datos = _LINEA.fullmatch(renglon.strip())
        if not datos or len(datos["concepto"]) > 50:
            return None
        cantidad, precio, bonificacion, subtotal, bruto = (
            _monto(datos[campo]) for campo in ("cantidad", "precio", "bonificacion", "neto", "bruto")
        )
        alicuota = Decimal(datos["iva"].replace(",", "."))
        if cantidad <= 0 or precio <= 0 or bonificacion or cantidad * precio != subtotal:
            return None
        iva = subtotal * alicuota / 100
        if _centavos(subtotal + iva) != bruto:
            return None
        neto += subtotal
        iva_por_alicuota[alicuota] += iva
        lineas.append(LineaPrecargaCompra(productoServicio=datos["concepto"], cantidad=float(cantidad),
                                         precioUnitario=float(precio), iva=float(alicuota)))
    ivas_rotulados = _IVA.findall(texto)
    iva_impreso = {Decimal(alicuota.replace(",", ".")): _monto(importe) for alicuota, importe in ivas_rotulados}
    if len(iva_impreso) != len(ivas_rotulados):
        return None
    if not lineas or any(_centavos(iva) != iva_impreso.get(alicuota) for alicuota, iva in iva_por_alicuota.items()):
        return None
    if any(iva and alicuota not in iva_por_alicuota for alicuota, iva in iva_impreso.items()):
        return None
    total = _importe_rotulado(texto, "Importe Total")
    if (
        neto != _importe_rotulado(texto, "Importe Neto Gravado")
        or total != neto + sum(iva_impreso.values())
        or total != _centavos(neto + sum(iva_por_alicuota.values()))
    ):
        return None

    punto, comprobante = numeros[0]
    return PrecargaCompra(
        idContacto=ID_CONTACTO, proveedorNombre=NOMBRE, numeroDocumento=f"{int(punto):05d}-{comprobante}",
        fecha=_fecha_rotulada(texto, "Fecha de Emisión"), condicionVenta=condicion[1],
        vencimientoPago=_fecha_rotulada(texto, r"Fecha de Vto\. para el pago"),
        lineas=lineas, total=float(total),
    )


def leer(pdf: bytes) -> PrecargaCompra | None:
    """Admite el original de una página y las copias idénticas que entrega ARCA."""
    if len(pdf) > MAX_BYTES or not pdf.startswith(b"%PDF-"):
        return None
    try:
        with pdfplumber.open(io.BytesIO(pdf)) as documento:
            if not 1 <= len(documento.pages) <= 3:
                return None
            facturas = [_leer_pagina(pagina.extract_text() or "") for pagina in documento.pages]
    except (ValueError, PDFSyntaxError, pdfplumber.utils.exceptions.PdfminerException):
        return None
    primera = facturas[0]
    return primera if all(factura == primera for factura in facturas) else None


def _historial(desde: date, hasta: date) -> list[dict]:
    return fetch_all(
        """WITH ultimas AS (
            SELECT TOP (1) IdDeuda, Fecha FROM dbo.Compras
            WHERE IdContacto = ? AND [Tipo Documento] = 'Factura' AND Moneda = 'Pesos'
              AND Fecha >= ? AND Fecha < ?
            ORDER BY Fecha DESC, IdDeuda DESC
        )
        SELECT TOP (301) u.IdDeuda AS id, u.Fecha AS fecha, dc.[Producto/Servicio] AS concepto,
            dc.Cantidad AS cantidad, dc.Unidad AS unidad, dc.IdRubro AS idRubro,
            dc.IdCentroCostos AS idCentroCosto, dc.IdDestino AS idDestino, dc.IdCampaña AS idCampania,
            r.Rubro AS rubro, cc.[Centro de costos] AS centroCosto, d.Destino AS destino,
            dc.Campaña AS campaniaHistorica, cp.Campaña AS campania
        FROM ultimas u LEFT JOIN dbo.Det_Compras dc ON u.IdDeuda = dc.IdCompra
        LEFT JOIN dbo.Rubros r ON r.IdRubro = dc.IdRubro
        LEFT JOIN dbo.[Centro de costos] cc ON cc.IdCentro = dc.IdCentroCostos
        LEFT JOIN dbo.DestinoCompras d ON d.IdDestino = dc.IdDestino
        LEFT JOIN dbo.Campañas cp ON cp.IdCampaña = dc.IdCampaña
        ORDER BY u.Fecha DESC, u.IdDeuda DESC, dc.IdDetalleCompra""",
        (ID_CONTACTO, desde, hasta),
    )


def _patron_factura(filas: list[dict]) -> tuple | None:
    asesoramientos, seguimientos = [], []
    for fila in filas:
        if not all(fila[campo] for campo in ("rubro", "centroCosto", "destino", "campania")):
            return None
        if fila["campaniaHistorica"] != fila["campania"]:
            return None
        concepto = (fila["concepto"] or "").strip().casefold()
        unidad = (fila["unidad"] or "").strip().upper()
        superficie = Decimal(str(fila["cantidad"] or 0))
        # SQL Server guarda Cantidad como REAL. Aceptar el ruido binario de hectáreas con dos decimales.
        cantidad = _centavos(superficie)
        if cantidad <= 0 or abs(cantidad - superficie) > Decimal("0.00001"):
            return None
        clave = (fila["idRubro"], fila["idCentroCosto"], fila["idDestino"], fila["idCampania"])
        if concepto in ("honorarios administracion", "servicio de asesoramiento") and unidad in ("", "UNIDAD") and cantidad == 1:
            asesoramientos.append(clave)
        elif (concepto == "seguimiento cultivos" or _SEGUIMIENTO.fullmatch(concepto)) and unidad in ("", "HECTAREA", "HECTAREAS"):
            seguimientos.append((clave, cantidad))
        else:
            return None
    if len(asesoramientos) != 1 or not seguimientos or len({clave[2] for clave, _ in seguimientos}) != len(seguimientos):
        return None
    return asesoramientos[0], tuple(sorted(seguimientos))


# 09/12/2026 (Sergio): el reparto tiene que ser práctico. Se copia la última factura guardada del ciclo; la primera de
# una campaña nueva propone todos los lotes sembrados del plan agrícola, y lo que se corrija al guardarla se repite.
MES_INICIO_CICLO = 9  # la factura de septiembre ya es del ciclo agrícola que empieza ese año (2026 -> 2026/2027)
RUBRO_SEGUIMIENTO, RUBRO_HONORARIOS = 2047893499, 9
CENTRO_AGRICULTURA, CENTRO_GANADERIA, CENTRO_ADMINISTRACION = 1, 2, 3


def campanias_del_ciclo(fecha: date) -> tuple[str, str]:
    """Pura. Campaña de doble año del ciclo de la factura y la de año simple (pasturas y verdeos llevan el año de siembra)."""
    anio = fecha.year - int(fecha.month < MES_INICIO_CICLO)
    return f"{anio}/{anio + 1}", str(anio)


def _lotes_del_plan(fecha: date) -> list[dict]:
    doble, simple = campanias_del_ciclo(fecha)
    return fetch_all(
        f"""SELECT p.IdLote AS idLote, p.IdCultivo AS idCultivo, p.[IdCampaña] AS idCampania, l.Superficie AS superficie,
               m.IdDestino AS idDestino, d.Destino AS destino, ca.[Campaña] AS campania, m.EsGanaderia AS esGanaderia
        FROM dbo.PlanAgricola p
        JOIN dbo.Lotes l ON l.IdLote = p.IdLote JOIN dbo.[Campañas] ca ON ca.[IdCampaña] = p.[IdCampaña]
        LEFT JOIN dbo.Map_CultivoResultado m ON m.IdCultivo = p.IdCultivo AND m.IdDestino IS NOT NULL
        LEFT JOIN dbo.DestinoCompras d ON d.IdDestino = m.IdDestino
        WHERE l.[Numero Lote] <> 'PRUE' AND ca.[Campaña] IN (?, ?) AND ISNULL(p.NoSembrado, 0) = 0""",
        (doble, simple),
    )


def _catalogo() -> dict:
    rubros = {r["id"]: r["n"] for r in fetch_all(
        "SELECT IdRubro AS id, Rubro AS n FROM dbo.Rubros WHERE IdRubro IN (?, ?)", (RUBRO_SEGUIMIENTO, RUBRO_HONORARIOS))}
    centros = {r["id"]: r["n"] for r in fetch_all(
        "SELECT IdCentro AS id, [Centro de costos] AS n FROM dbo.[Centro de costos] WHERE IdCentro IN (?, ?, ?)",
        (CENTRO_AGRICULTURA, CENTRO_GANADERIA, CENTRO_ADMINISTRACION))}
    general = fetch_all("SELECT TOP 1 IdDestino AS id, Destino AS n FROM dbo.DestinoCompras WHERE Destino = 'General'")
    no_aplica = fetch_all("SELECT TOP 1 [IdCampaña] AS id, [Campaña] AS n FROM dbo.[Campañas] WHERE [Campaña] = 'No Aplica'")
    return {"rubros": rubros, "centros": centros, "general": general[0] if general else None,
            "noAplica": no_aplica[0] if no_aplica else None}


def _patron_desde_plan(fecha: date) -> tuple | None:
    """(clave asesoramiento, reparto, catálogos) con los lotes sembrados del plan del ciclo."""
    filas = _lotes_del_plan(fecha)
    if not filas:
        return None
    if any(not f["idDestino"] for f in filas):
        return None  # cultivo sin destino de compra: no se puede imputar
    cat = _catalogo()
    if len(cat["rubros"]) != 2 or len(cat["centros"]) != 3 or not cat["general"] or not cat["noAplica"]:
        return None
    hectareas = reparto_plan.superficies_de_lotes(
        [{**f, "superficie": float(_centavos(Decimal(str(f["superficie"] or 0))))} for f in filas])
    por_clave = {(f["idCultivo"], f["idCampania"]): f for f in filas}
    catalogos, reparto = {}, []
    asesor = (RUBRO_HONORARIOS, CENTRO_ADMINISTRACION, cat["general"]["id"], cat["noAplica"]["id"])
    catalogos[asesor] = {"rubro": cat["rubros"][RUBRO_HONORARIOS], "centroCosto": cat["centros"][CENTRO_ADMINISTRACION],
                         "destino": cat["general"]["n"], "campania": cat["noAplica"]["n"]}
    for (cultivo, campania), ha in sorted(hectareas.items()):
        f = por_clave[(cultivo, campania)]
        centro = CENTRO_GANADERIA if f["esGanaderia"] else CENTRO_AGRICULTURA
        clave = (RUBRO_SEGUIMIENTO, centro, f["idDestino"], campania)
        catalogos[clave] = {"rubro": cat["rubros"][RUBRO_SEGUIMIENTO], "centroCosto": cat["centros"][centro],
                            "destino": f["destino"], "campania": f["campania"]}
        reparto.append((clave, _centavos(Decimal(str(ha)))))
    if not reparto or len({clave[2] for clave, _ in reparto}) != len(reparto):
        return None
    doble, _ = campanias_del_ciclo(fecha)
    origen = (f"Reparto según el plan agrícola {doble}: corregí lo que no corresponda. "
              "Las próximas facturas repiten lo que guardes.")
    return asesor, tuple(reparto), catalogos, origen


def _patron_desde_historial(fecha: date) -> tuple | None:
    """Repite el reparto de la última factura guardada del mismo ciclo (incluye lo que se haya corregido a mano)."""
    historial = _historial(date(fecha.year - int(fecha.month < MES_INICIO_CICLO), MES_INICIO_CICLO, 1), fecha)
    if len(historial) > 300:
        return None
    por_compra = defaultdict(list)
    for fila in historial:
        por_compra[fila["id"]].append(fila)
    if len(por_compra) != 1:
        return None
    patrones = [_patron_factura(filas) for filas in por_compra.values()]
    if patrones[0] is None or any(patron != patrones[0] for patron in patrones):
        return None
    catalogos = {
        (fila["idRubro"], fila["idCentroCosto"], fila["idDestino"], fila["idCampania"]):
            {campo: fila[campo] for campo in ("rubro", "centroCosto", "destino", "campania")}
        for fila in historial
    }
    fecha_anterior = historial[0]["fecha"]
    return patrones[0][0], patrones[0][1], catalogos, f"Reparto copiado de la factura del {fecha_anterior:%d/%m/%Y}"


def imputar(factura: PrecargaCompra) -> PrecargaCompra | None:
    """Imputa el asesoramiento a Honorarios y reparte el seguimiento por hectárea entre los cultivos.

    Fuente del reparto: la última factura guardada del mismo ciclo; si es la primera del ciclo, el plan agrícola."""
    asesoramiento = [linea for linea in factura.lineas if linea.productoServicio.casefold() == "servicio de asesoramiento"]
    seguimiento = [linea for linea in factura.lineas if _SEGUIMIENTO.fullmatch(linea.productoServicio)]
    if len(factura.lineas) != 2 or len(asesoramiento) != 1 or len(seguimiento) != 1:
        return None
    if asesoramiento[0].cantidad != 1 or seguimiento[0].cantidad != 1:
        return None
    patron = _patron_desde_historial(factura.fecha) or _patron_desde_plan(factura.fecha)
    if patron is None:
        return None
    clave_asesor, reparto, catalogos, origen = patron
    validas = compras.campanias_validas_por_destino()
    usadas = [clave_asesor, *(clave for clave, _ in reparto)]
    if any(campania not in validas.get(destino, set()) for _, _, destino, campania in usadas):
        return None

    # Det_Compras guarda Cantidad en REAL: el precio por hectárea se calcula sobre las hectáreas tal como quedan guardadas,
    # así el neto guardado coincide al centavo con el de la factura aunque la superficie del plan no sea redonda.
    precio_por_ha = seguimiento[0].precioUnitario / sum(_real(float(hectareas)) for _, hectareas in reparto)
    lineas = [asesoramiento[0].model_copy(update=catalogos[clave_asesor])]
    lineas.extend(
        seguimiento[0].model_copy(update={
            **catalogos[clave], "unidad": "HECTAREAS",
            "cantidad": float(hectareas), "precioUnitario": precio_por_ha,
        })
        for clave, hectareas in reparto
    )
    # Control al centavo sobre lo que queda guardado (Cantidad e IVA en REAL, importe unitario en FLOAT(53)); el
    # formulario de Compras hace la misma cuenta cuando abre una factura leída.
    totales_fiscales = compras.calcular_totales([linea.model_dump() for linea in factura.lineas], {})
    datos = [{**linea.model_dump(), "cantidad": _real(linea.cantidad), "iva": _real(linea.iva)} for linea in lineas]
    totales_guardados = compras.calcular_totales(datos, {})
    for campo in ("subtotalNeto", "ivaCabecera", "importeTotal"):
        if _centavos(Decimal(str(totales_guardados[campo]))) != _centavos(Decimal(str(totales_fiscales[campo]))):
            return None
    return factura.model_copy(update={"lineas": lineas, "origenReparto": origen})
