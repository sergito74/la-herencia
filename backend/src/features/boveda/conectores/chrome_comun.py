"""Conectores de Allianz y Movistar Empresas, con Chrome común (042).

Los dos rechazan un Chrome abierto en modo automatizado (Allianz con la
verificación de Cloudflare, Movistar con "ERROR 777"). Por eso se abre Chrome
como un programa común, con un perfil propio por cuenta guardado solo en esta
computadora, y el sistema se conecta después. La ventana queda visible mientras
dura la corrida.

Allianz: usuario, clave y el código que llega por mail (leído de Outlook, solo
lectura); cierra el aviso "Allianz con vos" con Cancelar (nunca acepta) y baja
la FACTURA de los endosos recientes con la API del propio portal. Movistar:
usuario y clave; baja la última factura con "Descargar factura" del inicio.
Ninguno usa pagar, débito automático ni otros trámites.
"""

from __future__ import annotations

import base64
import io
import os
import re
import socket
import subprocess
import logging
import time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

_log = logging.getLogger(__name__)

from src.features.boveda.conectores import (
    Credencial, CredencialesRechazadas, DatosCompra, DocumentoPortal, PortalCambio, RequiereIntervencion, registrar,
)

# Perfiles de Chrome: solo en esta computadora (fuera del repositorio y de Dropbox). La carpeta de cada cuenta
# conserva el dispositivo reconocido, así el portal deja de pedir el código.
PERFILES = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "LaHerencia" / "boveda-perfiles"
# Solo las facturas recientes: las anteriores ya se cargaron a mano.
DIAS_ATRAS = 60


@dataclass
class _Sesion:
    proceso: subprocess.Popen
    pagina: object
    datos: dict = field(default_factory=dict)


def _abrir_chrome(pw, perfil: Path, url: str) -> _Sesion:
    """Abre Chrome como un programa común (sin modo automatizado) y se conecta a él."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    chrome = next((r for r in (
        Path(os.environ.get("PROGRAMFILES", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("PROGRAMFILES(X86)", "")) / "Google/Chrome/Application/chrome.exe",
        Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
    ) if r.is_file()), None)
    if not chrome:
        raise PortalCambio("Chrome no está instalado en esta computadora")
    perfil.mkdir(parents=True, exist_ok=True)
    proceso = subprocess.Popen([str(chrome), f"--user-data-dir={perfil}", f"--remote-debugging-port={puerto}",
                                "--remote-debugging-address=127.0.0.1", "--no-first-run",
                                "--no-default-browser-check", "--disable-extensions", url])
    try:
        for _ in range(30):
            try:
                ctx = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{puerto}").contexts[0]
                break
            except Exception:
                time.sleep(1)
        else:
            raise PortalCambio("No se pudo abrir Chrome")
        # 11/11/2026: una extensión del perfil (Acrobat) abrió su pestaña de novedades y se tomaba como la del portal.
        from urllib.parse import urlparse

        dominio = urlparse(url).hostname.split(".", 1)[-1]
        for _ in range(30):
            propias = [pg for pg in ctx.pages if dominio in (urlparse(pg.url).hostname or "")]
            if propias:
                for pg in ctx.pages:
                    if pg not in propias:
                        try:
                            pg.close()
                        except Exception:
                            pass
                return _Sesion(proceso=proceso, pagina=propias[0])
            time.sleep(1)
        if ctx.pages:  # redirección a otro dominio: se usa la última pestaña abierta con la dirección pedida
            pg = ctx.new_page()
            pg.goto(url, wait_until="load", timeout=90000)
            return _Sesion(proceso=proceso, pagina=pg)
        raise PortalCambio("No se pudo abrir Chrome")
    except Exception:
        proceso.terminate()
        raise


def _verificando(p) -> bool:
    """Verificación anti-robots (Cloudflare) en pantalla."""
    try:
        return "challenges.cloudflare.com" in p.content() or "just a moment" in p.title().lower()
    except Exception:
        return True  # página cambiando


def _esperar(p, condicion, segundos: int, motivo: str) -> None:
    for _ in range(segundos):
        if condicion():
            return
        p.wait_for_timeout(1000)
    from src.features.boveda.servicio import hay_internet

    if not hay_internet():  # 03/11/2026: un corte de internet se informaba como "el portal cambió"
        raise ConnectionError("net::ERR_INTERNET_DISCONNECTED")
    try:  # captura para diagnosticar (03/11/2026): sin ella solo quedaba "no respondió"
        carpeta = Path(__file__).resolve().parents[4] / "logs" / "capturas"
        carpeta.mkdir(parents=True, exist_ok=True)
        p.screenshot(path=str(carpeta / f"{time.strftime('%Y%m%d-%H%M%S')}-{re.sub(r'[^a-z]', '', motivo.lower())[:30]}.png"))
    except Exception:
        pass
    if _verificando(p):
        raise RequiereIntervencion("verificación anti-robots")
    raise PortalCambio(motivo)


def _fetch_json(p, url: str, intentos: int = 3):
    """`fetch` dentro de la página con reintentos: Allianz corta pedidos sueltos ("Failed to fetch")."""
    for i in range(intentos):
        try:
            return p.evaluate("u => fetch(u).then(r => r.json())", url)
        except Exception as e:
            if "Failed to fetch" not in str(e) or i == intentos - 1:
                raise
            p.wait_for_timeout(5000)


def _completar_ingreso(p, cred: Credencial) -> None:
    usuario = p.locator("input[name=username]").first
    usuario.wait_for(timeout=60000)
    # Se tipea como una persona (Movistar valida al escribir). Antes se vacía: el perfil puede traer los campos
    # completos y se escribiría dos veces.
    usuario.clear()
    usuario.press_sequentially(cred.usuario or "", delay=50)
    clave = p.locator("input[type=password]").first
    clave.clear()
    clave.press_sequentially(cred.clave.valor() if cred.clave else "", delay=50)
    boton = p.locator("#btn-enviar")
    if boton.count():
        boton.click()
        # Movistar a veces ignora el primer clic (la página todavía está terminando de cargar).
        p.wait_for_timeout(8000)
        try:
            if boton.count() and boton.is_visible() and boton.is_enabled():
                boton.click(timeout=5000)
        except Exception:
            pass  # el ingreso ya estaba en curso
    else:
        # 11/11/2026: Allianz valida reCAPTCHA al hacer clic en "Iniciar sesión"; con Enter respondía "inválidos".
        iniciar = p.get_by_role("button", name=re.compile("iniciar sesi", re.I))
        p.wait_for_timeout(1500)
        if iniciar.count():
            iniciar.first.click()
        else:
            clave.press("Enter")


def _fecha_emision(pdf: bytes) -> date | None:
    """Fecha de emisión impresa en la factura (en Allianz el endoso trae la fecha de vigencia)."""
    import pdfplumber

    try:
        with pdfplumber.open(io.BytesIO(pdf)) as d:
            m = re.search(r"Fecha (?:de )?[Ee]misi[oó]n:?\s*(\d{2}/\d{2}/\d{4})", d.pages[0].extract_text() or "")
        return datetime.strptime(m.group(1), "%d/%m/%Y").date() if m else None
    except Exception:
        return None


def _importe(t: str) -> Decimal:
    return Decimal(t.replace(".", "").replace(",", "."))


def _texto(pdf: bytes) -> str:
    import pdfplumber

    with pdfplumber.open(io.BytesIO(pdf)) as d:
        return "\n".join(p.extract_text() or "" for p in d.pages)


# Imputación igual a la de las facturas cargadas a mano.
CENTRO_COSTO = 3
DESTINO = 1
CAMPANIA = "No Aplica"


def _cabecera(id_contacto: int, fecha: date, numero: str, **importes) -> dict:
    from src.features.compras import repository as compras

    cabecera = {"idContacto": id_contacto, "fecha": fecha.isoformat(), "tipo": "A", "tipoDocumento": "Factura",
                "numeroDocumento": numero, "moneda": "Pesos", "tipoDeCambio": 1.0, "ajustaTipoCambio": False}
    for campo in compras.CAMPOS_IMPORTE_CABECERA:
        cabecera[campo] = float(importes.get(campo, 0))
    return cabecera


def _linea(descripcion: str, precio: Decimal, iva: float, id_rubro: int, unidad: str = "UNIDAD") -> dict:
    return {"productoServicio": descripcion[:50], "cantidad": 1.0, "precioUnitario": float(precio), "iva": iva,
            "unidad": unidad, "idCentroCosto": CENTRO_COSTO, "idDestino": DESTINO, "idRubro": id_rubro,
            "campaña": CAMPANIA, "ajusteFinanciero": False}


class _ChromeComun:
    tiene_estado_cuenta = False
    tiene_carga_compras = True
    mapeo_proveedores: dict = {}
    id_portal: int

    def estado_cuenta(self, sesion: _Sesion) -> list:
        return []

    def cerrar(self, sesion: _Sesion) -> None:
        if sesion.proceso.poll() is None:
            sesion.proceso.terminate()


# ---------------------------------------------------------------- Allianz

ALLIANZ = "https://www.miallianz.com.ar/priv"  # el login directo deja en la página pública
ALLIANZ_CONTACTO = 515
ALLIANZ_RUBRO = 2047893444


def _monto(texto: str, concepto: str) -> Decimal:
    m = re.search(concepto + r"[ .]*\.{3,}\s*([\d.]+,\d{2})", texto)
    return _importe(m.group(1)) if m else Decimal(0)


def _cancelar_aviso(p) -> bool:
    """Si el aviso de marketing está en pantalla, lo cierra con "Cancelar" (nunca acepta)."""
    try:
        return bool(p.evaluate("""() => {
            const b = [...document.querySelectorAll('.cdk-overlay-container button')]
                .find(b => b.innerText.trim() === 'Cancelar');
            if (b) b.click();
            return !!b;
        }"""))
    except Exception:
        return False


def _en_allianz_privado(url: str) -> bool:
    from urllib.parse import urlparse

    u = urlparse(url)
    return u.hostname in ("www.miallianz.com.ar", "miallianz.com.ar") and u.path.startswith("/priv")


class ConectorAllianz(_ChromeComun):
    codigo = "allianz"
    nombre = "Allianz"
    id_portal = 11

    # 20/11/2026: Allianz respondió "usuario o contraseña inválidos" con la clave correcta (Sergio entra bien con la
    # misma; la corrida siguiente entró sola). Valida con reCAPTCHA y a veces desconfía del ingreso: antes de marcar la
    # clave como rechazada (y frenar el portal) se reintenta con un Chrome nuevo, como haría una persona.
    INTENTOS = 3

    def ingresar(self, pw, credencial: Credencial) -> _Sesion:
        for intento in range(1, self.INTENTOS + 1):
            try:
                return self._ingresar_una_vez(pw, credencial)
            except (CredencialesRechazadas, PortalCambio) as e:
                if intento == self.INTENTOS:
                    raise
                _log.warning("Allianz: intento %s de ingreso fallido: %s", intento, e)
                time.sleep(30 * intento)
        raise AssertionError("inalcanzable")

    def _ingresar_una_vez(self, pw, credencial: Credencial) -> _Sesion:
        from src.features.boveda.mails import esperar_codigo

        s = _abrir_chrome(pw, PERFILES / str(self.id_portal), ALLIANZ)
        try:
            p = s.pagina
            pedido = datetime.now()
            # Se mira el dominio real: la URL del login trae "miallianz.com.ar/priv" en redirect_uri y se tomaba
            # como ingreso hecho (03/11/2026, "Failed to fetch" en auth.allianz.com.ar).
            adentro = lambda: _en_allianz_privado(p.url) and not _verificando(p)
            formulario = lambda: p.locator("input[type=password]").count() > 0 and not _verificando(p)
            _esperar(p, lambda: adentro() or formulario(), 120, "No apareció el ingreso de Allianz")
            # 11/11/2026: con la sesión vencida del perfil, la página privada aparece un instante y redirige al login:
            # solo cuenta como adentro si sigue ahí 8 segundos.
            for _ in range(8):
                if not adentro():
                    break
                p.wait_for_timeout(1000)
            if not adentro():
                _esperar(p, formulario, 60, "No apareció el ingreso de Allianz")
                _completar_ingreso(p, credencial)
                codigo = lambda: p.locator("input[name=code]").count() > 0
                rechazo = lambda: p.get_by_text("contraseña inválidos", exact=False).count() > 0
                _esperar(p, lambda: codigo() or rechazo() or "auth.allianz" not in p.url, 120, "Allianz no respondió al ingreso")
                if rechazo():  # 11/11/2026: antes quedaba como "el portal cambió"
                    raise CredencialesRechazadas("Allianz rechazó usuario o contraseña")
                if codigo():
                    from src.features.boveda import conectores as _c
                    _c.paso("Esperando el código de Allianz por mail…")
                    try:  # 04/11/2026: el código no llega por mail; no se espera más de 1 minuto
                        valor = esperar_codigo("noreply@allianz.com.ar", r"Tu código es (\d{6})", pedido,
                                               espera_segundos=60)
                        if not valor:
                            raise TimeoutError("sin código")
                    except Exception as e:
                        raise RequiereIntervencion("Allianz pidió un código por mail que no llegó; "
                                                   "ingresar una vez a mano desde esta computadora") from e
                    p.fill("input[name=code]", valor)
                    _c.paso("Código recibido, ingresando…")
                    p.locator("button[type=submit], #btnConfirm").first.click()
                _esperar(p, lambda: "auth.allianz" not in p.url, 120, "Allianz no completó el ingreso")
                if "/login" in p.url or p.locator("input[type=password]").count():
                    raise CredencialesRechazadas("Allianz rechazó usuario o contraseña")
                if not _en_allianz_privado(p.url):
                    p.goto(ALLIANZ, wait_until="load", timeout=90000)
            for _ in range(20):  # el aviso aparece varios segundos después de cargar la página
                if _cancelar_aviso(p):
                    break
                p.wait_for_timeout(1000)
            return s
        except Exception:
            self.cerrar(s)
            raise

    def listar_documentos(self, sesion: _Sesion) -> list[DocumentoPortal]:
        p = sesion.pagina
        # Mi Allianz a veces vuelve un instante a auth.allianz.com.ar para renovar la sesión: se espera a que la
        # página quede estable en el dominio privado antes de consultar (03/11/2026).
        estable = 0
        for _ in range(60):
            estable = estable + 1 if _en_allianz_privado(p.url) else 0
            if estable >= 3:
                break
            if estable == 0 and "auth.allianz" not in p.url:
                p.goto(ALLIANZ, wait_until="load", timeout=90000)
            p.wait_for_timeout(1000)
        p.wait_for_load_state("load", timeout=90000)
        usuario = _fetch_json(p, "/private/user")
        docu = usuario["result"]["user"]["details"]["identityDocuments"][0]
        nro_doc = docu["documentType"]["documentTypeCode"] + docu["documentNumber"]
        res = _fetch_json(p, f"/api/mi-allianz/private/policies?docNumber={nro_doc}&validity=S&pageLines=50&currentPage=1")
        desde = date.today() - timedelta(days=DIAS_ATRAS)
        docs = []
        for bloque in res.get("PolizaAseguradoOut") or []:
            for pol in bloque.get("polizas") or []:
                for e in pol.get("polizasEndosos") or []:
                    vigencia = datetime.strptime(e["fecha"][:10], "%Y-%m-%d").date()
                    if e.get("tieneFactura") != "S" or vigencia < desde:
                        continue
                    url = (f"/api/mi-allianz/private/pdf/parte?nroPoliza={e['poliza']}&endoso={e['endoso']}"
                           f"&partePoliza=FACTURA&item={pol.get('item') or 1}")
                    doc = DocumentoPortal(
                        clave=f"allianz:{e['poliza']}:{e['endoso']}", fecha=vigencia, tipo="factura",
                        proveedor="Allianz", bajar=lambda: b"",
                        numero=f"{e['poliza']} {e['endoso']}",  # clave del portal; la compra lleva el número impreso
                        moneda="ARS", id_contacto=ALLIANZ_CONTACTO,
                        detalle=f"Póliza {e['poliza']} endoso {e['endoso']} - {pol.get('detalleSecundario') or ''}",
                        extra={"seccion": pol.get("seccion")})
                    doc.bajar = self._bajador(p, url, doc)
                    # El frente de la póliza va en el mismo PDF que la factura (14/12/2026); en granizo además trae
                    # el cultivo y los lotes.
                    frente = url.replace("partePoliza=FACTURA", "partePoliza=FRENTE")
                    doc.extra["bajarFrente"] = lambda u=frente: _bajar_pdf(p, u)
                    docs.append(doc)
        return docs

    def leer_comprobante(self, documento: DocumentoPortal, pdf: bytes) -> DatosCompra | None:
        """Como se cargan a mano: Prima con IVA 21%, OSSEG, Tasa SSN y Contribución Vial sin IVA, percepción de
        IVA y sellos en la cabecera, y "Seguro particular" en negativo por el total (la TAOS es de uso
        particular: la factura queda en cero)."""
        t = _texto(pdf)
        m = re.search(r"FACTURA A:\s*(\d{4}-\d{8})", t)
        fecha = _fecha_emision(pdf)
        premio = _monto(t, "Premio")
        if not (m and fecha and premio):
            return None
        prima = _monto(t, "Prima")
        if documento.extra.get("seccion") == SECCION_GRANIZO:
            return self._leer_granizo(documento, t, m.group(1), fecha, prima, premio)
        sin_iva = [(c, _monto(t, patron)) for c, patron in
                   (("OSSEG", "OSSEG"), ("Tasa SSN", "Tasa SSN"), ("Contribucion Vial", "Contribuci[oó]n Vial"),
                    ("Recargo Financiero", "Recargo Financiero"), ("Impuestos Internos", "Impuestos Internos"))]
        percepcion_iva = _monto(t, r"I\.V\.A\. Percepci[oó]n \(\d+%\)")
        ingresos_brutos = _monto(t, r"II\.BB\. Percepci[oó]n \(seg[uú]n detalle\)")
        sellos = _monto(t, "Sellos")
        lineas = [_linea("Prima", prima, 21.0, ALLIANZ_RUBRO, "POLIZA")]
        lineas += [_linea(c, v, 0.0, ALLIANZ_RUBRO) for c, v in sin_iva if v]
        lineas.append(_linea("Seguro particular", -premio, 0.0, ALLIANZ_RUBRO))
        cabecera = _cabecera(ALLIANZ_CONTACTO, fecha, documento.numero, percepcionIva=percepcion_iva,
                             ingresosBrutos=ingresos_brutos, leyDeSellos=sellos)
        # El número es el de la factura impresa ("FACTURA A:0007-00150949"), no póliza y endoso (Sergio, 27/10/2026).
        cabecera["numeroDocumento"] = m.group(1)
        frente = documento.extra.get("frente")
        return DatosCompra(cabecera=cabecera, lineas=lineas, numero=m.group(1), total_impreso=Decimal(0),
                           adjuntos={"poliza": frente} if frente else {})

    @staticmethod
    def _leer_granizo(documento: DocumentoPortal, t: str, numero: str, fecha: date, prima: Decimal,
                      premio: Decimal) -> DatosCompra | None:
        """14/12/2026: póliza de granizo — costo del cultivo asegurado (Seguros Agrícolas, Agricultura). Prima y
        recargo financiero con IVA 21%; OSSEG y Tasa SSN sin IVA; percepción de IVA en la cabecera; el plan de pago
        impreso como vencimientos. Sin el frente de la póliza no se sabe el cultivo: queda para cargar a mano."""
        from src.db.connection import fetch_one

        frente = documento.extra.get("frente")
        datos = leer_frente_granizo(_texto(frente)) if frente else None
        if not datos:
            return None
        cultivo, campania = datos
        destino = fetch_one("SELECT IdDestino AS id FROM dbo.DestinoCompras WHERE UPPER(Destino) = ?", (cultivo.upper(),))
        if not destino:
            return None

        def linea(desc: str, precio: Decimal, iva: float) -> dict:
            return {**_linea(desc, precio, iva, ALLIANZ_RUBRO_AGRO), "idCentroCosto": CENTRO_AGRICULTURA,
                    "idDestino": destino["id"], "campaña": campania}

        poliza = documento.numero.split()[0] if documento.numero else ""
        lineas = [linea(f"Prima pol. {poliza}", prima, 21.0)]
        recargo = _monto(t, "Recargo Financiero")
        if recargo:
            lineas.append(linea("Recargo financiero", recargo, 21.0))
        lineas += [linea(c, v, 0.0) for c, v in (("OSSEG", _monto(t, "OSSEG")), ("Tasa SSN", _monto(t, "Tasa SSN")),
                                                  ("Contribucion Vial", _monto(t, r"Contribuci[oó]n Vial"))) if v]
        cabecera = _cabecera(ALLIANZ_CONTACTO, fecha, numero, percepcionIva=_monto(t, r"I\.V\.A\. Percepci[oó]n \(\d+%\)"),
                             ingresosBrutos=_monto(t, r"II\.BB\. Percepci[oó]n \(seg[uú]n detalle\)"),
                             leyDeSellos=_monto(t, "Sellos"))
        vtos = [{"fechaVencimiento": datetime.strptime(f, "%d/%m/%Y").date().isoformat(), "importe": float(_importe(i))}
                for f, i in re.findall(r"^\s*\d+\s+(\d{2}/\d{2}/\d{4})\s+([\d.]+,\d{2})\s*$", t, re.M)]
        return DatosCompra(cabecera=cabecera, lineas=lineas, numero=numero, total_impreso=premio,
                           vencimientos=vtos, adjuntos={"poliza": frente})

    @staticmethod
    def _bajador(p, url: str, doc: DocumentoPortal):
        def bajar() -> bytes:
            pdf = _bajar_pdf(p, url)
            doc.fecha = _fecha_emision(pdf) or doc.fecha
            if "bajarFrente" in doc.extra:
                try:
                    doc.extra["frente"] = doc.extra.pop("bajarFrente")()
                except PortalCambio:
                    pass  # sin frente la factura se guarda igual (granizo queda para cargar a mano)
            return pdf
        return bajar


def _bajar_pdf(p, url: str) -> bytes:
    b64 = p.evaluate("""u => fetch(u).then(r => r.ok ? r.arrayBuffer() : null).then(b => {
        if (!b) return null;
        let s = ''; const a = new Uint8Array(b);
        for (let i = 0; i < a.length; i += 32768) s += String.fromCharCode(...a.subarray(i, i + 32768));
        return btoa(s);
    })""", url)
    if not b64:
        raise PortalCambio("Allianz no entregó el PDF")
    return base64.b64decode(b64)


SECCION_GRANIZO = "008"
ALLIANZ_RUBRO_AGRO = 2047893474  # Seguros Agrícolas
CENTRO_AGRICULTURA = 1


def leer_frente_granizo(texto: str) -> tuple[str, str] | None:
    """Pura: cultivo ("GIRASOL") y campaña ("2026/2027") del frente de una póliza de granizo de Allianz. La campaña
    sale del fin de vigencia (abril de 2027 → 2026/2027)."""
    m = re.search(r"Cultivo\s+GR\s+([A-ZÁÉÍÓÚÑ ]+?)\s+Condiciones", texto)
    v = re.search(r"hasta las \d+ hs\. del \d{2}/\d{2}/(\d{4})", texto) or re.search(r"Fin de vigencia del item \d{2}/\d{2}/(\d{4})", texto)
    if not (m and v):
        return None
    fin = int(v.group(1))
    return m.group(1).strip(), f"{fin - 1}/{fin}"


# ---------------------------------------------------------------- Movistar

MOVISTAR_LOGIN = "https://idp.movistar.com.ar/convergencia/login_A.html"
MOVISTAR = "mimovistarempresas.movistar.com.ar"
MOVISTAR_CONTACTO = 71
MOVISTAR_RUBRO = 21


class ConectorMovistar(_ChromeComun):
    codigo = "movistar"
    nombre = "Movistar Empresas"
    id_portal = 19

    # 18/11/2026: el ingreso falló varias veces sin motivo real (la clave guardada era la correcta). Antes, si a los 60 s
    # seguía el formulario, se daba la clave por rechazada y la bóveda la marcaba. Ahora: hasta 3 intentos completos
    # (Chrome nuevo cada vez, con espera creciente), y "clave rechazada" solo si el portal lo dice con todas las letras.
    INTENTOS = 3
    RECHAZO = re.compile(r"(usuario|contrase[ñn]a|clave|datos)[^.]{0,40}(incorrect|inv[aá]lid|no coincid|err[oó]ne)"
                         r"|(incorrect|inv[aá]lid)[^.]{0,40}(usuario|contrase[ñn]a|clave)|bloquead", re.I)

    def ingresar(self, pw, credencial: Credencial) -> _Sesion:
        ultimo: Exception | None = None
        for intento in range(1, self.INTENTOS + 1):
            try:
                return self._ingresar_una_vez(pw, credencial)
            except CredencialesRechazadas:
                raise  # el portal lo dijo explícitamente: no insistir (podría bloquear el usuario)
            except (RequiereIntervencion, PortalCambio) as e:
                ultimo = e
                _log.warning("Movistar: intento %s de ingreso fallido: %s", intento, e)
                time.sleep(20 * intento)
        raise ultimo

    def _ingresar_una_vez(self, pw, credencial: Credencial) -> _Sesion:
        s = _abrir_chrome(pw, PERFILES / str(self.id_portal), MOVISTAR_LOGIN)
        try:
            p = s.pagina
            formulario = lambda: p.locator("input[type=password]").count() > 0
            _esperar(p, lambda: MOVISTAR in p.url or formulario(), 90, "No apareció el ingreso de Movistar")
            if MOVISTAR not in p.url:
                _completar_ingreso(p, credencial)
                reenviado = False
                for i in range(120):
                    if MOVISTAR in p.url:
                        break
                    try:
                        cuerpo = p.inner_text("body")
                    except Exception:
                        cuerpo = ""  # la página está cambiando
                    if re.search(r"ERROR\s*777", cuerpo):
                        raise RequiereIntervencion("Movistar rechazó el ingreso automático (ERROR 777)")
                    if self.RECHAZO.search(cuerpo):
                        raise CredencialesRechazadas("Movistar rechazó usuario o contraseña")
                    # Elección de "Movistar Empresas" después del ingreso, cuando el portal la pide.
                    opcion = p.get_by_text("Movistar Empresas", exact=True)
                    if opcion.count() and opcion.first.is_visible():
                        opcion.first.click()
                    # Si a los 40 s sigue el formulario sin mensaje, se vuelve a completar una vez (clic perdido).
                    if i == 40 and not reenviado and formulario():
                        reenviado = True
                        _completar_ingreso(p, credencial)
                    p.wait_for_timeout(1000)
                else:
                    _esperar(p, lambda: False, 0, "Movistar no completó el ingreso")  # deja captura y diagnostica
            return s
        except Exception:
            self.cerrar(s)
            raise

    def listar_documentos(self, sesion: _Sesion) -> list[DocumentoPortal]:
        """La última factura del inicio. El número recién se conoce al pedirla, así que se baja acá."""
        p = sesion.pagina
        boton = p.get_by_text("Descargar factura", exact=True).first
        boton.wait_for(timeout=60000)
        ids: list[str] = []
        p.on("request", lambda r: ids.extend(re.findall(r"factura-digital/pdf/.*[?&]id=FA-([\d-]+)", r.url)))
        with p.expect_download(timeout=60000) as espera:
            boton.evaluate("e => (e.closest('button,a') || e).click()")
        pdf = Path(espera.value.path()).read_bytes()
        if not ids:
            raise PortalCambio("No se encontró el número de la factura de Movistar")
        return [DocumentoPortal(clave=f"movistar:{ids[-1]}", fecha=_fecha_emision(pdf), tipo="factura",
                                proveedor="Movistar", bajar=lambda: pdf, numero=ids[-1], moneda="ARS",
                                id_contacto=MOVISTAR_CONTACTO, detalle=f"Factura {ids[-1]}")]

    def leer_comprobante(self, documento: DocumentoPortal, pdf: bytes) -> DatosCompra | None:
        """Como se cargan a mano: un renglón por línea ("Tel. movil <línea> - <período>") con su total sin
        impuestos e IVA 27%, y la percepción de IVA en la cabecera."""
        t = _texto(pdf)
        numero = re.search(r"Factura (\d{4}-\d{8})", t)
        fecha = _fecha_emision(pdf)
        total = re.search(r"Total a Pagar \$([\d.]+,\d{2})", t)
        periodo = re.search(r"PLANES Y SERVICIOS (\d{2})/(\d{2}) al (\d{2})/(\d{2})", t)
        if not (numero and fecha and total and periodo):
            return None
        d1, m1, d2, m2 = periodo.groups()
        anio_fin = fecha.year + (1 if int(m2) < int(m1) else 0)
        texto_periodo = f"{d1}/{m1} al {d2}/{m2}/{anio_fin}"
        lineas = [_linea(f"Tel. movil {linea} - {texto_periodo}", _importe(importe), 27.0, MOVISTAR_RUBRO)
                  for linea, importe in re.findall(
                      r"Anexo: Linea \((\d+)\).*?Total TELEFONIA MOVIL ([\d.]+,\d{2})", t, re.S)]
        if not lineas:  # formato desde 11/2026 (y Telecom desde 12/2026): sin anexo por línea
            lineas = [_linea(f"Tel. movil {linea} - {texto_periodo}", neto, 27.0, MOVISTAR_RUBRO)
                      for linea, neto in _movistar_netos_por_linea(t)]
        if not lineas:
            return None
        percepcion = re.search(r"Percepci[oó]n I\.V\.A\. [\d.]+,\d{2} [\d,]+ ([\d.]+,\d{2})", t)
        iibb = re.search(r"Percep\.IIBB .*? [\d.]+,\d{2} [\d,]+ ([\d.]+,\d{2})", t)
        cabecera = _cabecera(MOVISTAR_CONTACTO, fecha, numero.group(1),
                             percepcionIva=_importe(percepcion.group(1)) if percepcion else 0,
                             ingresosBrutos=_importe(iibb.group(1)) if iibb else 0)
        return DatosCompra(cabecera=cabecera, lineas=lineas, numero=numero.group(1),
                           total_impreso=_importe(total.group(1)))


def _movistar_netos_por_linea(t: str) -> list[tuple[str, Decimal]]:
    """Neto sin impuestos de cada línea, del formato sin anexo: la tabla "Numero de Línea / Plan Contratado" da el
    plan de cada línea y el detalle de cargos el importe del plan (por cantidad) menos su bonificación. Solo si la
    suma da el TELEFONIA MOVIL del período; si no, un renglón por el total (como se cargó a mano el 14/11/2026)."""
    total = re.search(r"^TELEFONIA MOVIL ([\d.]+,\d{2})$", t, re.M)
    if not total:
        return []
    neto_total = _importe(total.group(1))
    tabla = t[t.find("Plan Contratado"):t.find("Total Factura Actual")]
    lineas = re.findall(r"^(\d{10}) (.+?) [\d.]+,\d{2}$", tabla, re.M)
    detalle = t[t.find("PLANES Y SERVICIOS"):t.find("CONSUMOS VARIABLES")]
    por_plan: dict[str, Decimal] = {}
    plan = None
    for ln in detalle.splitlines():
        m = re.fullmatch(r"(.+?) (\d+)\. ([\d.]+,\d{2})\. ([\d.]+,\d{2})", ln.strip())
        if m:
            plan = m.group(1)
            por_plan[plan] = _importe(m.group(4)) / int(m.group(2))
            cantidad = int(m.group(2))
            continue
        b = re.fullmatch(r"Bonificacion .* \. ([\d.]+,\d{2}) -[\d.]+,\d{2}", ln.strip())
        if b and plan:
            por_plan[plan] -= _importe(b.group(1)) / cantidad
    netos = [(linea, por_plan[p]) for linea, p in lineas if p in por_plan]
    if netos and len(netos) == len(lineas) and abs(sum(n for _, n in netos) - neto_total) < Decimal("0.01"):
        return netos
    return [("varias", neto_total)]


registrar(ConectorAllianz())
registrar(ConectorMovistar())
