"""Conector de Guazzaroni Greco S.A. (extranet "Siempre en Movimiento", plataforma Silohub), solo lectura.

Ingresa con usuario y clave en siempreenmovimiento.com.ar, entra a la empresa YPF Agro (cuenta 11013, Giamigli) y
usa la API de la propia página con el token de esa empresa: comprobantes (`archivosDeOperaciones/comprobantes`), PDF
de cada uno (`Comprobantes/descargar`), saldo (`saldoGlobalV2`) y comprobantes pendientes (`listadoConTotales`).
No usa pagos, cotizador, contratos, fijaciones ni configuración. Autorización de Sergio: solo lectura y descarga
(02/12/2026). Las facturas de insumos no se cargan solas: la imputación sale de las órdenes (se revisan a mano).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from src.features.boveda.conectores import (
    Credencial, CredencialesRechazadas, DocumentoPortal, EntregaPortal, EstadoCuentaPortal, MovimientoCuenta, PortalCambio, paso,
    registrar,
)
from src.features.boveda.conectores.espera import ir

WEB = "https://siempreenmovimiento.com.ar"
API = "https://api.silohub.ag/api/cuenta/DigitalCuentaCorriente-1.0-SNAPSHOT/api"
# 058: entregas de grano (solo consulta). Relevamiento: specs/058-entregas-granos-portales/relevamientos/guazzaroni.md.
API_ENTREGAS = "https://api.silohub.ag/api/entregasyventas/DigitalEntregasYVentas-1.0-SNAPSHOT/api"
EMPRESA = "YPF Agro"
CUENTA = "11013"
ID_CONTACTO = 604
# Recibos (RI) van a su carpeta aparte y las aplicaciones (XA/XD, CA/CD) son movimientos internos: no se bajan.
# LC = liquidación primaria de granos (30/12/2026): va a Ventas de granos con el lector de LPG; su número es el COE.
# IC (IVA por CBU de la misma liquidación) trae el mismo PDF: no se baja.
TIPOS = {"FC": "factura", "NC": "nota_credito", "ND": "nota_debito", "LC": "liquidacion"}
_COMPROBANTE = re.compile(r"^(FC|NC|ND|LC) (\d{4}) (\d{8})$")


@dataclass
class _Sesion:
    browser: object
    api: object = None
    token: str = ""


def _fecha(t: str | None) -> date | None:
    try:
        return datetime.strptime(t, "%d/%m/%Y").date() if t else None
    except ValueError:
        return None


def _dec(v) -> Decimal:
    return Decimal(str(v or 0)).quantize(Decimal("0.01"))


class ConectorGuazzaroni:
    codigo = "guazzaroni"
    nombre = "Guazzaroni Greco"
    tiene_estado_cuenta = True
    tiene_carga_compras = False
    mapeo_proveedores: dict = {}

    def ingresar(self, pw, credencial: Credencial) -> _Sesion:
        browser = pw.chromium.launch(channel="chrome", headless=True)
        try:
            p = browser.new_context(viewport={"width": 1600, "height": 1000}).new_page()
            ir(p, f"{WEB}/login", timeout=90000)
            p.wait_for_selector("#email", timeout=60000)
            p.fill("#email", credencial.usuario or "")
            p.fill("#password", credencial.clave.valor() if credencial.clave else "")
            with p.expect_response(lambda r: "/autentificacion/login" in r.url, timeout=60000) as resp:
                p.click("button:has-text('Ingresar')")
            if not (resp.value.ok and (resp.value.json() or {}).get("exito")):
                raise CredencialesRechazadas("Guazzaroni rechazó usuario o contraseña")
            paso(f"Entrando a {EMPRESA}…")
            logo = p.locator(f"img[alt='{EMPRESA}']")
            logo.wait_for(timeout=60000)
            cerrar = p.locator("ngb-modal-window button.btn-close")
            if cerrar.count():
                cerrar.first.click()
                p.wait_for_timeout(500)
            with p.expect_response(lambda r: "tokenParaTenant" in r.url, timeout=60000) as resp:
                logo.click()
            token = (resp.value.json() or {}).get("token") if resp.value.ok else None
            if not token:
                raise PortalCambio(f"Guazzaroni no dio acceso a {EMPRESA}")
            return _Sesion(browser=browser, api=p.context.request, token=token)
        except Exception:
            browser.close()
            raise

    def _headers(self, sesion: _Sesion) -> dict:
        return {"Authorization": f"Bearer {sesion.token}", "Content-Type": "application/json", "cuenta_erp": CUENTA}

    def _post(self, sesion: _Sesion, ruta: str, cuerpo: dict) -> dict:
        r = sesion.api.post(f"{API}/{ruta}", headers=self._headers(sesion), data=json.dumps(cuerpo), timeout=90000)
        datos = r.json() if r.ok else {}
        if not datos.get("exito"):
            raise PortalCambio(f"La extranet de Guazzaroni no respondió ({r.status})")
        return datos.get("datos") or {}

    def _get(self, sesion: _Sesion, ruta: str, params: dict | None = None):
        r = sesion.api.get(f"{API}/{ruta}", headers=self._headers(sesion), params=params, timeout=90000)
        if not r.ok:
            raise PortalCambio(f"La extranet de Guazzaroni no respondió ({r.status})")
        return r

    def listar_documentos(self, sesion: _Sesion) -> list[DocumentoPortal]:
        docs, pagina = [], 1
        while True:
            datos = self._post(sesion, "archivosDeOperaciones/comprobantes", {
                "cuenta": CUENTA, "fechaDesde": None, "fechaHasta": None, "paginado": True, "pagina": pagina,
                "cantPorPagina": 100, "origen": 0, "esAplicada": False, "comprobante": "", "contiene": "", "filtro": ""})
            listado = datos.get("listado") or []
            for c in listado:
                m = _COMPROBANTE.match((c.get("comprobante") or "").strip())
                if not m or not c.get("link"):
                    continue
                doc = DocumentoPortal(
                    clave=f"guazzaroni:{c['comprobante']}", fecha=_fecha(c.get("fecha")), tipo=TIPOS[m.group(1)],
                    proveedor="Guazzaroni", bajar=lambda: b"",
                    numero=f"{m.group(2)}{m.group(3)}" if m.group(1) == "LC" else f"{m.group(2)}-{m.group(3)}",
                    detalle=f"{c['comprobante']} {(c.get('concepto') or '').strip(' -')}"[:200], id_contacto=ID_CONTACTO)
                doc.bajar = self._bajador(sesion, c["link"], c["comprobante"])
                docs.append(doc)
            ultima = datos.get("numeroUltimaPagina") or 1
            if not listado or pagina >= ultima:
                return docs
            pagina += 1

    def _bajador(self, sesion: _Sesion, link: str, comprobante: str):
        def bajar() -> bytes:
            pdf = self._get(sesion, "Comprobantes/descargar", {"link": link, "comprobante": comprobante}).body()
            if not pdf.startswith(b"%PDF"):
                raise PortalCambio(f"Guazzaroni no entregó el comprobante {comprobante}")
            return pdf
        return bajar

    def estado_cuenta(self, sesion: _Sesion) -> list[EstadoCuentaPortal]:
        hoy = date.today()
        r = self._get(sesion, f"CuentaAplicadaCorriente/saldoGlobalV2/{CUENTA}", {"aVencerDias": 0}).json() or {}
        if not r.get("exito"):
            raise PortalCambio("La extranet de Guazzaroni no informó el saldo")
        s = r.get("datos") or {}
        # El portal da la deuda en negativo; acá positivo = le debemos a Guazzaroni.
        saldo = {"USD": -(_dec((s.get("saldosVencidos") or {}).get("saldoDolares"))
                          + _dec((s.get("saldosAVencer") or {}).get("saldoDolares"))),
                 "ARS": -(_dec((s.get("saldosVencidos") or {}).get("saldoPesos"))
                          + _dec((s.get("saldosAVencer") or {}).get("saldoPesos")))}
        movimientos = {"USD": [], "ARS": []}
        datos = self._post(sesion, "CuentaAplicadaCorriente/listadoConTotales", {
            "cuenta": CUENTA, "fechaDesde": None, "fechaHasta": None, "ordenado": False, "ordenamiento": 2,
            "paginado": True, "pagina": 1, "cantPorPagina": 500})
        for c in (datos.get("listadoPaginado") or {}).get("listado") or []:
            moneda = "USD" if c.get("moneda") == "D" else "ARS"
            pendiente = -_dec(c.get("saldoDolares") if moneda == "USD" else c.get("saldoPesos"))
            vence = _fecha(c.get("fechaVencimiento"))
            movimientos[moneda].append(MovimientoCuenta(
                fecha=_fecha(c.get("fechaCtaCte")), comprobante=c.get("comprobanteAfectado"),
                detalle=(f"{(c.get('concepto') or '').strip(' -')} pendiente"
                         + (f", vence {vence:%d/%m/%Y}" if vence else ""))[:200],
                debe=None if pendiente >= 0 else -pendiente, haber=pendiente if pendiente >= 0 else None, saldo=None))
        return [EstadoCuentaPortal(fecha_corte=hoy, moneda=m, saldo=saldo[m], completa=False, movimientos=movimientos[m])
                for m in ("USD", "ARS") if saldo[m] or movimientos[m]]

    def leer_comprobante(self, documento: DocumentoPortal, pdf: bytes):
        return None

    def leer_entregas(self, sesion: _Sesion, desde: date) -> list[EntregaPortal]:
        """Mis Entregas (`Entregas/listadoConTotales`), todas las campañas; se filtra por fecha acá."""
        salida, pagina = [], 1
        while True:
            r = sesion.api.post(f"{API_ENTREGAS}/Entregas/listadoConTotales", headers=self._headers(sesion), timeout=90000,
                                data=json.dumps({"cuenta": CUENTA, "fechaDesde": None, "fechaHasta": None, "especies": [],
                                                 "cosechas": [], "aplicado": None, "facturado": None, "paginado": True,
                                                 "pagina": pagina, "cantPorPagina": 100}))
            datos = r.json() if r.ok else {}
            if not datos.get("exito"):
                raise PortalCambio(f"La extranet de Guazzaroni no respondió las entregas ({r.status})")
            bloque = ((datos.get("datos") or {}).get("listado") or {})
            for x in bloque.get("listado") or []:
                e = entrega_guazzaroni(x)
                if e and e.fecha >= desde:
                    salida.append(e)
            if pagina >= (bloque.get("numeroUltimaPagina") or 1):
                return salida
            pagina += 1

    def cerrar(self, sesion: _Sesion) -> None:
        sesion.browser.close()


def entrega_guazzaroni(x: dict) -> EntregaPortal | None:
    """Renglón de Mis Entregas → entrega. `kilosBrutos` es lo descargado; `kilosNetos`, lo que se liquida.
    El portal no informa el peso bruto del camión."""
    ctg, fecha, neto = (x.get("numeroComprobanteExterno") or "").strip(), _fecha(x.get("fecha")), _dec(x.get("kilosNetos"))
    if not ctg or fecha is None or neto <= 0:
        return None
    planta = x.get("planta")
    return EntregaPortal(
        acopiador="guazzaroni", ctg=ctg, fecha=fecha, grano=(x.get("especieDescripcion") or x.get("especie") or "").strip(),
        kg_neto=neto.quantize(Decimal("1")), campania=(x.get("cosecha") or "").strip() or None,
        nro_carta_porte=(x.get("cartaPorte") or "").strip() or None, kg_bruto=None,
        kg_descarga=_dec(x.get("kilosBrutos")).quantize(Decimal("1")),
        planta=f"Guazzaroni planta {planta}" if planta is not None else "Guazzaroni", crudo=x)


registrar(ConectorGuazzaroni())
