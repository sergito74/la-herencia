"""Conector de Sancor Seguros, Autogestión (042, T045).

Ingresa por el login de Grupo Sancor (usuario → Continuar → clave → Continuar)
y usa la API de la propia página: pólizas vigentes (`MyPolicies/PostCardsList`),
movimientos de cada póliza (`PolicyPayment/GetCertificateMovementsDetails`) y
descarga de la factura (`DocumentationDownload/PostDownloadDocument`, devuelve
el PDF en base64). No usa "Pagar ahora", débito automático, póliza electrónica,
denuncias ni adjuntar documentación. Relevamiento:
specs/042-boveda-portales/relevamientos/sancor.md.
"""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from src.features.boveda.conectores import (
    Credencial, DatosCompra, CredencialesRechazadas, DocumentoPortal, EstadoCuentaPortal, MovimientoCuenta, PortalCambio,
    RequiereIntervencion, registrar,
)
from src.features.descarga_peajes import lectores
from src.features.boveda.conectores.espera import cargada, ir

INGRESO = "https://www.sancorseguros.com.ar/autogestion/ingresar"
APP = "https://autogestion.sancorseguros.com.ar"
ID_CONTACTO = 171  # Sancor Seguros Giamigli (Vida Colectivo 618733, Vida Obligatorio)
# Sancor Seguros Irma (10/11/2026): Accidentes Personales, Salud y Vida Colectivo de Irma; las pagan los socios.
ID_CONTACTO_IRMA = 5685
RUBRO = 2047893446  # Seguros Laborales
CENTRO_COSTO = 3  # Adm. General
_FACTURA = re.compile(r"([ABC]) FACTURA N\S*:\s*(\d{5})\s*-\s*(\d{8})")
_FECHA_FACTURA = re.compile(r"Sancor Cooperativa de Seguros Limitada\s+(\d{2})/(\d{2})/(\d{4})")
# Las dos filas de importes del pie de la factura, en el orden de sus títulos.
_FILA1 = re.compile(r"Impuestos y Tasas\s*\n\s*([\d.,]+) ([\d.,]+) ([\d.,]+) ([\d.,]+) ([\d.,]+) ([\d.,]+)")
_FILA2 = re.compile(r"Aum\. de Capital\s*\n\s*([\d.,]+) ([\d.,]+) ([\d.,]+) ([\d.,]+) ([\d.,]+) ([\d.,]+)")
_TOTAL = re.compile(r"Total \$\s*([\d.,]+)")
# Renglón de detalle de la factura: Ramo/Producto Póliza Referencia Endoso Vigencia.
_ENDOSO_FACTURA = re.compile(r"\d{3,4}/\d+ \d+ (\d+) (\d+) \d{2}/\d{2}/\d{4} \d{2}/\d{2}/\d{4}")
_ENDOSO_POLIZA = re.compile(r"Nro\. de endoso:\s*(\d+)")
_NUMERO = re.compile(r"FACTURA N\S*\s*:\s*(\d{5})\s*-\s*(\d{8})")
# Un PDF de mail o Dropbox trae una factura por póliza (Sergio carga una compra por cada una, 15/09/2026).
_INICIO = re.compile(r"(?=ORIGINAL\s*\n\s*[ABC] FACTURA N)")
_POLIZA = re.compile(r"Vigencia\s*\n\s*(\d+)/\d+\s+(\d+)")
RAMOS = {"600": "Acc. personales", "2500": "Salud", "1730": "Vida colectivo"}


def contacto_del_pdf(texto: str) -> int:
    """Cuenta de Sancor de un PDF de mail/Dropbox: si trae Accidentes Personales (ramo 600) o Salud (2500) es el
    recibo de Irma (sus 3 pólizas vienen juntas); si no, Giamigli (Vida Colectivo 618733 / Vida Obligatorio)."""
    ramos = {m.group(1) for m in _POLIZA.finditer(texto)}
    if ramos & {"600", "2500"} or re.search(r"Acc\S*\s*personales|Accidentes Personales|\bSalud\b", texto, re.I):
        return ID_CONTACTO_IRMA
    return ID_CONTACTO


def facturas_del_pdf(texto: str) -> list[str]:
    """Texto de cada factura de un PDF (una por póliza); el PDF del portal trae una sola."""
    partes = [p for p in _INICIO.split(texto) if _FACTURA.search(p)]
    return partes or [texto]


@dataclass
class _Sesion:
    browser: object
    pagina: object = None


def _fecha(t: str | None) -> date | None:
    try:
        return datetime.fromisoformat(t[:19]).date() if t else None
    except ValueError:
        return None


def _inicio_ejercicio(d: date) -> date:
    return date(d.year if d.month >= 4 else d.year - 1, 4, 1)


class ConectorSancor:
    tiene_estado_cuenta = True
    tiene_carga_compras = True
    mapeo_proveedores: dict = {}

    def __init__(self, codigo: str = "sancor", nombre: str = "Sancor Seguros", id_contacto: int = ID_CONTACTO):
        self.codigo = codigo
        self.nombre = nombre
        self.id_contacto = id_contacto

    def ingresar(self, pw, credencial: Credencial) -> _Sesion:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        try:
            p = browser.new_context().new_page()
            ir(p, INGRESO, timeout=90000)
            p.fill("input[name=username]", credencial.usuario or "")
            p.locator("button[type=submit][name=action]").first.click()
            cargada(p, timeout=90000)
            if p.locator("input[name=code], iframe[src*=captcha]").count():
                raise RequiereIntervencion("Sancor pidió una verificación adicional")
            p.fill("input[name=password]", credencial.clave.valor() if credencial.clave else "")
            p.locator("button[type=submit][name=action]").first.click()
            p.wait_for_load_state("load", timeout=90000)
            for _ in range(30):
                if p.url.startswith(APP):
                    # La pantalla de documentación deja lista la sesión de pólizas que usa la API.
                    # 03/11/2026: a veces PostCardsList no llega (o llega antes de escuchar): se reintenta una vez
                    # y, si igual no llega, se sigue; si la sesión no quedó lista, falla al pedir las pólizas.
                    for intento in (1, 2):
                        try:
                            with p.expect_response(lambda r: "PostCardsList" in r.url, timeout=60000):
                                p.goto(APP + "/DocumentationDownload", wait_until="load", timeout=90000)
                            break
                        except Exception as e:
                            if type(e).__name__ != "TimeoutError":
                                raise
                            p.wait_for_timeout(3000)
                    return _Sesion(browser=browser, pagina=p)
                if p.locator("input[name=password]").count() and "incorrect" in p.inner_text("body").lower():
                    raise CredencialesRechazadas("Sancor rechazó usuario o contraseña")
                p.wait_for_timeout(1000)
            raise PortalCambio("No se pudo completar el ingreso a Sancor")
        except Exception:
            browser.close()
            raise

    def _api(self, sesion: _Sesion, metodo: str, ruta: str, cuerpo: dict | None = None) -> dict:
        r = sesion.pagina.evaluate(
            """async ([metodo, url, cuerpo]) => {
                const r = await fetch(url, {method: metodo, credentials: 'include',
                    headers: {'Content-Type': 'application/json; charset=UTF-8', 'Accept': '*/*',
                        'X-Requested-With': 'XMLHttpRequest', 'Authorization': 'Bearer'},
                    body: cuerpo === null ? undefined : JSON.stringify(cuerpo)});
                return {status: r.status, texto: await r.text()};
            }""", [metodo, APP + ruta, cuerpo])
        if r["status"] != 200:
            raise PortalCambio(f"Sancor respondió {r['status']}")
        import json

        return json.loads(r["texto"]).get("data") or {}

    def _polizas(self, sesion: _Sesion) -> list[dict]:
        data = self._api(sesion, "POST", "/api/v1/MyPolicies/PostCardsList",
                         {"policy": {"client": {"bupId": 0}, "isVigent": True}})
        return data.get("policies") or []

    def _movimientos(self, sesion: _Sesion, pol: dict) -> list[dict]:
        data = self._api(sesion, "GET", f"/api/v1/PolicyPayment/GetCertificateMovementsDetails?certificateId={pol['certificateId']}")
        return data.get("certificateMovements") or []

    def listar_documentos(self, sesion: _Sesion) -> list[DocumentoPortal]:
        """Una factura por fecha de emisión y póliza (el PDF puede traer juntas las de varias pólizas: se leen todas)."""
        desde = _inicio_ejercicio(date.today())
        docs: dict[str, DocumentoPortal] = {}
        sesion.movimientos = {}
        for pol in self._polizas(sesion):
            cert = pol.get("policyCertificate") or {}
            ref, oficial = str(pol.get("referenceNumber") or cert.get("referenceNumber")), str(cert.get("officialNumber") or "")
            ramo = pol.get("branchName") or ""
            movs = self._movimientos(sesion, pol)
            poliza = self._poliza(sesion, pol, ref, oficial)
            sesion.movimientos[ref] = (ramo, movs)
            for m in movs:
                impreso = m.get("printDate")
                fecha = _fecha(impreso)
                # Una factura por fecha y póliza: dos pólizas impresas el mismo día traen PDFs distintos (Vida Obligatorio
                # 2741328 de Giamigli quedaba afuera por compartir fecha con Vida Colectivo, 30/10/2026).
                clave = f"{impreso[:10]}:{ref}"
                if not fecha or fecha < desde or clave in docs:
                    continue
                cuerpo = {"did_gss": "INVOICE", "core_id": pol.get("coreId") or 1,
                          "policy": {"numberRef": ref, "numberOf": oficial, "branchNumber": int(pol.get("branchCode") or 0),
                                     "date": impreso, "receipt": 0, "certificateNumber": str(pol.get("certificateNumber") or 0)}}
                doc = DocumentoPortal(clave=f"sancor:{clave}", fecha=fecha, tipo="factura", proveedor="SancorSeguros",
                                      bajar=lambda: b"", moneda="ARS", detalle=f"Facturas de pólizas {fecha:%m/%Y}",
                                      id_contacto=self.id_contacto)
                doc.bajar = self._bajador(sesion, cuerpo, doc)
                if poliza:
                    doc.extra["poliza"] = poliza
                docs[clave] = doc
        disponibles = []
        for doc in docs.values():
            # Las facturas viejas figuran en los movimientos pero el portal no tiene su PDF: se descartan
            # al listar (se bajan una sola vez acá y se guardan para no pedirlas de nuevo).
            try:
                pdf = doc.bajar()
            except PortalCambio:
                continue
            doc.bajar = lambda pdf=pdf: pdf
            disponibles.append(doc)
        return disponibles

    def _poliza(self, sesion: _Sesion, pol: dict, ref: str, oficial: str) -> tuple[str, str, bytes] | None:
        """Póliza vigente ("Póliza" de Descargar documentación): (referencia, endoso, PDF). Va unida al PDF de la
        factura de ese mismo endoso (la de la renovación), en un solo archivo (14/12/2026)."""
        try:
            data = self._api(sesion, "POST", "/api/v1/DocumentationDownload/GetAvailableDocuments",
                             {"CertificateId": pol.get("certificateId"), "CertificateNumber": int(pol.get("certificateNumber") or 0),
                              "PolicyNumber": ref, "CoreID": pol.get("coreId") or 1, "BranchId": int(pol.get("branchCode") or 0)})
            doc = next((d for d in data.get("availableDocuments") or []
                        if d.get("displayName") == "Póliza" and d.get("section") == "Póliza" and d.get("date")), None)
            if not doc:
                return None
            pdf = self._api(sesion, "POST", "/api/v1/DocumentationDownload/PostDownloadDocument",
                            {"did_gss": doc["did_gss"], "core_id": pol.get("coreId") or 1,
                             "policy": {"numberRef": ref, "numberOf": oficial, "branchNumber": int(pol.get("branchCode") or 0),
                                        "date": doc["date"], "receipt": 0, "certificateNumber": str(pol.get("certificateNumber") or 0)}})
            contenido = base64.b64decode(pdf["stream"]) if pdf.get("stream") else b""
            m = _ENDOSO_POLIZA.search(lectores.texto_pdf(contenido)) if contenido else None
            return (ref, m.group(1), contenido) if m else None
        except (PortalCambio, KeyError, ValueError):
            return None  # sin póliza la factura se carga igual

    def _bajador(self, sesion: _Sesion, cuerpo: dict, doc: DocumentoPortal):
        def bajar() -> bytes:
            data = self._api(sesion, "POST", "/api/v1/DocumentationDownload/PostDownloadDocument", cuerpo)
            if not data.get("stream"):
                raise PortalCambio("Sancor no devolvió la factura")
            pdf = base64.b64decode(data["stream"])
            # Número de la primera factura del PDF, para reconocer la compra ya cargada.
            texto = lectores.texto_pdf(pdf)
            m = _NUMERO.search(texto)
            if m:
                doc.numero = f"{m.group(1)}-{m.group(2)}"
                f = re.search(r"(\d{2}/\d{2}/\d{4})", texto[m.end():])
                if f:  # fecha de emisión impresa (el portal informa la de impresión del lote)
                    doc.fecha = datetime.strptime(f.group(1), "%d/%m/%Y").date()
            return pdf
        return bajar

    def estado_cuenta(self, sesion: _Sesion) -> list[EstadoCuentaPortal]:
        """Recibos pendientes de pago de cada póliza (lo que el portal muestra en "Pólizas a pagar")."""
        if not getattr(sesion, "movimientos", None):
            sesion.movimientos = {str(p.get("referenceNumber")): (p.get("branchName") or "", self._movimientos(sesion, p))
                                  for p in self._polizas(sesion)}
        hoy = date.today()
        movimientos, total = [], Decimal(0)
        for ref, (ramo, movs) in sesion.movimientos.items():
            for m in movs:
                prima = m.get("premium") or {}
                if prima.get("statusName") != "Pendiente" or not prima.get("amount"):
                    continue
                importe = Decimal(str(prima["amount"])).quantize(Decimal("0.01"))
                total += importe
                vence = _fecha(prima.get("expirationPayDate"))
                movimientos.append(MovimientoCuenta(
                    fecha=vence, comprobante=str(prima.get("number") or ""),
                    detalle=f"{ramo} póliza {ref}: recibo pendiente" + (f", vence {vence:%d/%m/%Y}" if vence else ""),
                    debe=None, haber=importe, saldo=None))
        return [EstadoCuentaPortal(fecha_corte=hoy, moneda="ARS", saldo=total, completa=False, movimientos=movimientos)]

    def leer_comprobante(self, documento: DocumentoPortal, pdf: bytes) -> DatosCompra | None:
        """Como las carga Sergio (00039-00206256, 27/10/2026): Prima exenta (IVA 0), Aumento Capital sin IVA,
        "Impuestos y Tasas" y "Percepción Tasa" en conceptos no gravados, percepciones y sellado en la cabecera.
        Si hay conceptos gravados van en un renglón con IVA 21%."""
        from src.features.boveda.conectores.chrome_comun import _cabecera, _texto

        partes = facturas_del_pdf(_texto(pdf))
        indice = int(documento.clave.rsplit("#", 1)[1]) if "#" in (documento.clave or "") else 0
        if indice >= len(partes):
            return None
        t = partes[indice]
        m, f, f1, f2, total = (r.search(t) for r in (_FACTURA, _FECHA_FACTURA, _FILA1, _FILA2, _TOTAL))
        if not (m and f and f1 and f2 and total):
            return None
        a = lambda x: Decimal(x.replace(".", "").replace(",", "."))
        gravados, no_gravados, exentos, iva, iva_no_cat, tasas = (a(f1.group(i)) for i in range(1, 7))
        perc_iva, perc_iibb, sellado, perc_tasa, _premio, aum_capital = (a(f2.group(i)) for i in range(1, 7))
        # Sancor redondea el IVA por su cuenta: hasta un centavo de diferencia (35.780,26 → 7.513,86, 16/10/2026).
        if iva_no_cat or (gravados and abs(gravados * Decimal("0.21") - iva) > Decimal("0.01")):
            return None
        numero = f"{m.group(2)}-{m.group(3)}"

        def linea(desc: str, precio: Decimal, alicuota: float) -> dict:
            return {"productoServicio": desc, "cantidad": 1.0, "precioUnitario": float(precio), "iva": alicuota,
                    "unidad": "UNIDAD", "idCentroCosto": CENTRO_COSTO, "idDestino": 1, "idRubro": RUBRO,
                    "campaña": "No Aplica", "ajusteFinanciero": False}

        if m.group(1) == "B":
            # Factura B (consumidor final): como las carga Sergio (00038-00157793), prima con el IVA incluido, IVA 0.
            pol = _POLIZA.search(t)
            desc = (f"{RAMOS.get(pol.group(1), 'Seguro ramo ' + pol.group(1))} pol. {pol.group(2)} - B IVA incluido"
                    if pol else "Prima - B IVA incluido")
            lineas = [linea(desc[:50], gravados + iva + exentos + no_gravados, 0.0)]
            if aum_capital:
                lineas.append(linea("Aumento de capital", aum_capital, 0.0))
        else:
            lineas = [linea("Prima", exentos + no_gravados, 0.0)] if exentos + no_gravados else []
            if gravados:
                lineas.append(linea("Prima", gravados, 21.0))
            if aum_capital:
                lineas.append(linea("Aumento Capital", aum_capital, 0.0))
        fecha = date(int(f.group(3)), int(f.group(2)), int(f.group(1)))
        cabecera = _cabecera(documento.id_contacto or self.id_contacto, fecha, numero, conceptosNoGravados=tasas + perc_tasa,
                             percepcionIva=perc_iva, ingresosBrutos=perc_iibb, leyDeSellos=sellado)
        cabecera["tipo"] = m.group(1)
        datos = DatosCompra(cabecera=cabecera, lineas=lineas, numero=numero, total_impreso=a(total.group(1)))
        poliza, endoso = documento.extra.get("poliza"), _ENDOSO_FACTURA.search(t)
        if poliza and endoso and (endoso.group(1), endoso.group(2)) == poliza[:2]:
            datos.adjuntos = {"poliza": poliza[2]}  # factura de la renovación: la póliza va en el mismo PDF
        return datos

    def cerrar(self, sesion: _Sesion) -> None:
        sesion.browser.close()


registrar(ConectorSancor("sancor", "Sancor Seguros Irma", ID_CONTACTO_IRMA))
registrar(ConectorSancor("sancor_giamigli", "Sancor Seguros Giamigli", ID_CONTACTO))
