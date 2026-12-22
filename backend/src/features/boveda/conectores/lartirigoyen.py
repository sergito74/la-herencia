"""Conector de Lartirigoyen, extranet de clientes (042; autorización de Sergio, solo lectura, 18/12/2026).

La extranet pide reCAPTCHA («No soy un robot») en cada ingreso, y no se elude: el sistema abre Chrome común con un perfil
propio de la cuenta (como Allianz y Movistar) y reusa la sesión que quedó abierta. Si la sesión venció, deja usuario y
clave completos en la ventana y espera unos minutos a que una persona tilde el captcha; si nadie lo hace, la corrida queda
«requiere intervención».

Con la sesión abierta usa la misma API que la pantalla (token de la sesión): `CuentaCorriente/getSaldosv2` (saldos),
`CuentaCorriente/get` (cuenta corriente) e `Impresiones/GetDocumentoLinkPDF` (PDF de cada comprobante). Solo consultas
(GET): nunca usa Cambiar Clave, Firma Electrónica, Programación de Retiro ni Informar Comprobante.

Las facturas no se cargan solas (insumos en dólares que se imputan por cultivo y campaña): quedan para cargar a mano,
con su PDF guardado y sin duplicar las que ya están en Compras.
"""

from __future__ import annotations

import base64
import time
from datetime import date, datetime
from decimal import Decimal

from src.features.boveda.conectores import (
    Credencial, EntregaPortal, EstadoCuentaPortal, MovimientoCuenta, PortalCambio, RequiereIntervencion, paso, registrar,
)
from src.features.boveda.conectores.chrome_comun import PERFILES, _ChromeComun, _abrir_chrome, _Sesion

EXTRANET = "https://extranet.lartirigoyen.com.ar/"
API = EXTRANET + "extranet/api/"
ID_CONTACTO = 61
ESPERA_CAPTCHA_S = 300
# Tipo del comprobante en la cuenta corriente → tipo de documento de la bóveda (el resto: recibos, aplicaciones, etc.)
TIPOS = {"FC": "factura", "NC": "nota_credito", "ND": "nota_debito"}


def _fetch(p, ruta: str, binario: bool = False):
    """GET a la API con el token de la sesión abierta (lo mismo que hace la pantalla)."""
    r = p.evaluate(
        r"""async ([url, binario]) => {
            const t = localStorage.getItem('token') || '';
            const limpio = v => (v || '').replace(/^"|"$/g, '').trim();
            const h = {Authorization: 'Bearer ' + limpio(t).replace(/^Bearer\s+/, ''),
                       cliente: limpio(localStorage.getItem('clienteSelectedCod'))};
            const r = await fetch(url, {headers: h});
            if (!r.ok) return {status: r.status};
            if (!binario) return {status: r.status, json: await r.json()};
            const b = new Uint8Array(await r.arrayBuffer());
            let s = ''; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768));
            return {status: r.status, b64: btoa(s)};
        }""", [API + ruta, binario])
    if r.get("status") in (401, 403):
        raise RequiereIntervencion("Lartirigoyen cerró la sesión: hay que volver a entrar tildando «No soy un robot»")
    if r.get("status") != 200:
        raise PortalCambio(f"Lartirigoyen respondió {r.get('status')} al consultar {ruta.split('?')[0]}")
    return base64.b64decode(r["b64"]) if binario else r["json"]


def _fecha(v) -> date | None:
    return datetime.fromisoformat(v[:10]).date() if v else None


def _numero(comprobante: str) -> tuple[str, str] | None:
    """'FC 0149 00012612' → ('FC', '0149-00012612')."""
    partes = (comprobante or "").split()
    if len(partes) != 3:
        return None
    return partes[0], f"{partes[1]}-{partes[2]}"


class ConectorLartirigoyen(_ChromeComun):
    codigo = "lartirigoyen"
    nombre = "Lartirigoyen"
    tiene_estado_cuenta = True
    tiene_carga_compras = False

    def ingresar(self, pw, credencial: Credencial) -> _Sesion:
        s = _abrir_chrome(pw, PERFILES / "lartirigoyen", EXTRANET + "#/")
        p = s.pagina
        try:
            p.wait_for_timeout(6000)
            if p.locator("input[type=password]").count():
                paso("Lartirigoyen pide «No soy un robot»: se espera a que lo tilde una persona en la ventana abierta")
                p.locator("input[type=text]").first.fill(credencial.usuario or "")
                p.locator("input[type=password]").first.fill(credencial.clave.valor() if credencial.clave else "")
                limite = time.monotonic() + ESPERA_CAPTCHA_S
                while p.locator("input[type=password]").count():
                    if time.monotonic() > limite:
                        raise RequiereIntervencion(
                            "Lartirigoyen pide «No soy un robot» en cada ingreso: tildarlo en la ventana que abre la sincronización")
                    p.wait_for_timeout(2000)
                p.wait_for_timeout(4000)
            return s
        except Exception:
            s.proceso.terminate()
            raise

    def _cuenta(self, s: _Sesion) -> list[dict]:
        if "cuenta" not in s.datos:
            s.datos["cuenta"] = _fetch(s.pagina, "CuentaCorriente/get?FechaVtoDesde=undefined&FechaVtoHasta=undefined"
                                                 "&OrdenPorFechaCtaCte=undefined") or []
        return s.datos["cuenta"]

    def listar_documentos(self, s: _Sesion) -> list:
        from src.features.boveda.conectores import DocumentoPortal

        docs = []
        for f in self._cuenta(s):
            tn = _numero(f.get("comprobante"))
            if not tn or tn[0] not in TIPOS or not f.get("link"):
                continue
            tipo, numero = tn
            dolares = "dolar" in (f.get("condicionCV") or "").lower()
            importe = f.get("importeSDSigno") if dolares else f.get("importeSPSigno")
            link, max_id = f["link"], f.get("maxId")
            docs.append(DocumentoPortal(
                clave=f"lartirigoyen:{tipo}:{numero}", fecha=_fecha(f.get("fechaCtaCte")), tipo=TIPOS[tipo],
                proveedor="Lartirigoyen", numero=numero, moneda="USD" if dolares else "ARS",
                total=abs(Decimal(str(importe))) if importe else None, id_contacto=ID_CONTACTO,
                detalle=f"{f.get('comprobante')} {(f.get('concepto') or '').strip(' -')}",
                bajar=lambda link=link, max_id=max_id: self._pdf(s, link, max_id)))
        return docs

    @staticmethod
    def _pdf(s: _Sesion, link: str, max_id) -> bytes:
        from urllib.parse import quote

        pdf = _fetch(s.pagina, f"Impresiones/GetDocumentoLinkPDF?Link={quote(link, safe=';/')}&maxId={max_id}", binario=True)
        if not pdf.startswith(b"%PDF"):
            raise PortalCambio("Lartirigoyen no devolvió el PDF del comprobante")
        return pdf

    def estado_cuenta(self, s: _Sesion) -> list[EstadoCuentaPortal]:
        saldos = (_fetch(s.pagina, "CuentaCorriente/getSaldosv2") or {}).get("saldos") or []
        if not saldos:
            raise PortalCambio("Lartirigoyen no informó saldos")
        filas = self._cuenta(s)
        res = []
        # Lartirigoyen: negativo = a favor de Lartirigoyen. En la bóveda, positivo = deuda nuestra.
        for moneda, saldo, imp, acum in (("ARS", "saldoPesos", "importeSPSigno", "saldoAcumuladoSP"),
                                         ("USD", "saldoDolar", "importeSDSigno", "saldoAcumuladoSD")):
            movs = [MovimientoCuenta(fecha=_fecha(f.get("fechaCtaCte")), comprobante=f.get("comprobante"),
                                     detalle=(f.get("concepto") or "").strip(" -"),
                                     debe=Decimal(str(-f[imp])) if (f.get(imp) or 0) < 0 else None,
                                     haber=Decimal(str(f[imp])) if (f.get(imp) or 0) > 0 else None,
                                     saldo=-Decimal(str(f.get(acum) or 0)))
                    for f in filas if f.get(imp)]
            res.append(EstadoCuentaPortal(fecha_corte=date.today(), moneda=moneda,
                                          saldo=-Decimal(str(sum(x.get(saldo) or 0 for x in saldos))),
                                          completa=False, movimientos=movs))
        return res

    def leer_entregas(self, s: _Sesion, desde: date) -> list[EntregaPortal]:
        """Granos → Entregas y Ventas (`EntregasVentas/get`, 058). Al 22/12/2026 viene vacío desde 2018, así que el
        formato del renglón no está confirmado: si llega uno que no se entiende, se avisa en vez de saltearlo."""
        filas = _fetch(s.pagina, f"EntregasVentas/get?FechaDesde={desde:%m/%d/%Y}&FechaHasta={date.today():%m/%d/%Y}"
                                 "&Especie=null&Cosecha=null") or []
        if isinstance(filas, dict):
            filas = filas.get("items") or filas.get("entregas") or []
        salida = []
        for x in filas:
            e = entrega_lartirigoyen(x)
            if e is None:
                raise PortalCambio("Lartirigoyen informó entregas con un formato que el sistema todavía no lee")
            salida.append(e)
        return salida


def _campo(x: dict, *nombres):
    bajos = {k.lower(): v for k, v in x.items()}
    for n in nombres:
        if bajos.get(n.lower()) not in (None, ""):
            return bajos[n.lower()]
    return None


def entrega_lartirigoyen(x: dict) -> EntregaPortal | None:
    """Formato provisorio (nombres habituales de la extranet); la primera entrega real se revisa a mano."""
    ctg = str(_campo(x, "ctg", "numeroCtg", "nroCtg", "cartaPorteCtg") or "").strip()
    texto_fecha = str(_campo(x, "fecha", "fechaDescarga", "fechaEntrega") or "")
    try:
        fecha = datetime.fromisoformat(texto_fecha[:10]).date()
    except ValueError:
        try:
            fecha = datetime.strptime(texto_fecha[:10], "%d/%m/%Y").date()
        except ValueError:
            fecha = None
    neto = _campo(x, "kilosNetos", "netos", "kgNetos")  # nunca "aplicados": no es lo mismo que el neto a liquidar
    if not ctg or fecha is None or not neto:
        return None
    descarga = _campo(x, "kilosBrutos", "brutos", "kgBrutos")
    return EntregaPortal(
        acopiador="lartirigoyen", ctg=ctg, fecha=fecha,
        grano=str(_campo(x, "especieDescripcion", "especie", "producto") or "").strip(), kg_neto=Decimal(str(neto)),
        campania=str(_campo(x, "cosecha", "campania") or "") or None,
        nro_carta_porte=str(_campo(x, "cartaPorte", "nroCartaPorte", "cpe") or "") or None,
        kg_descarga=Decimal(str(descarga)) if descarga else None,
        planta=str(_campo(x, "planta", "destino", "lugarEntrega") or "Lartirigoyen"), crudo=x)


registrar(ConectorLartirigoyen())
