"""Remitos de Bayá Casal desde la bóveda (01/12/2026, pedido de Sergio).

En cada pasada por el portal (Insumos → mercadería remitida pendiente de facturar, solo lectura):
  1. Aprende qué producto del sistema es cada código de artículo del portal, cruzando los renglones con los remitos ya
     cargados (dbo.BayaArticuloProducto; gana el uso más reciente).
  2. Carga en Remitos cada remito que el sistema no tiene, si todos sus productos son conocidos. Si alguno no tiene
     antecedente, no se carga a medias: queda el aviso «para cargar a mano» con el detalle del portal.
  3. Valoriza provisoriamente cada renglón sin factura con el precio en US$ y el TC del portal
     (dbo.RemitoValorProveedor, que ya usan el stock y los costos). Al llegar la factura el renglón sale de la lista
     del portal y su precio provisorio se borra: manda la factura.
Cada remito cargado solo queda en «Nuevos para revisar» de Remitos (regla de revisión de cargas automáticas).
"""

from __future__ import annotations

import difflib
import hashlib
import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime

from src.db.connection import execute_write, execute_write_transaction, fetch_all

log = logging.getLogger(__name__)

BAYA = 226
PUNTO_VENTA_REMITO = "0043"
ESTABLECIMIENTO = 1
FUENTE = "Bayá Casal portal"
BASE = "https://extranet.ebayacasal.com.ar/"


@dataclass
class RenglonPortal:
    remito: str          # número sin punto de venta, 8 dígitos
    fecha: date | None
    articulo: str        # código de artículo de Bayá
    descripcion: str
    cantidad: float
    tc: float
    precio: float        # US$ por unidad

    @property
    def nro(self) -> str:
        return f"{PUNTO_VENTA_REMITO}-{self.remito}"


def _num(s: str) -> float:
    s = (s or "").replace("\xa0", "").strip()
    return float(s.replace(".", "").replace(",", ".")) if s else 0.0


def _fecha(s: str) -> date | None:
    try:
        return datetime.strptime((s or "").strip(), "%d/%m/%Y").date()
    except ValueError:
        return None


def _usd(v: float) -> str:
    entero, dec = f"{v:,.2f}".split(".")
    return f"us$ {entero.replace(',', '.')},{dec}"


def _precio(f: list[str]) -> float:
    """El portal muestra el precio unitario redondeado a 2 decimales; el total del renglón es exacto: precio = total / cantidad."""
    cantidad, total = _num(f[4]), _num(f[8])
    return total / cantidad if cantidad and total else _num(f[7])


def filas_a_renglones(filas: list[list[str]]) -> list[RenglonPortal]:
    """Pura: tabla «remitida pendiente de facturar» (remito, fecha, artículo, descripción, cantidad, pendiente, ref., precio US$
    … ) → renglones. Columnas: 0 remito, 1 fecha, 2 artículo, 3 descripción, 4 cantidad, 6 TC, 7 precio US$."""
    out = []
    for f in filas:
        if len(f) < 9 or not f[0].strip().isdigit():
            continue
        out.append(RenglonPortal(remito=f"{int(f[0]):08d}", fecha=_fecha(f[1]), articulo=f[2].strip(), descripcion=f[3].strip(),
                                 cantidad=_num(f[4]), tc=_num(f[6]), precio=_precio(f)))
    return out


def sin_pedidos(renglones: list[RenglonPortal], por_remitir: list[RenglonPortal]) -> list[RenglonPortal]:
    """Pura. 01/12/2026: lo que el portal también muestra como «pendiente de remitir» es un pedido todavía no entregado
    (su número no es de remito: el 17/11 se cargaron así 59111 y 61626, que después llegaron como 74258 y 73851).
    No entra al stock ni se carga hasta que figure solo como remitido."""
    pedidos = {r.remito for r in por_remitir}
    return [r for r in renglones if r.remito not in pedidos]


def leer_pendientes(pagina) -> list[RenglonPortal]:
    """Lee del portal (sesión ya iniciada) la mercadería remitida pendiente de facturar, sin los pedidos que todavía
    están pendientes de remitir. Solo consulta."""
    return sin_pedidos(filas_a_renglones(_tabla(pagina, "merpenfac")), filas_a_renglones(_tabla(pagina, "merpenrem")))


def _tabla(pagina, seccion: str) -> list[list[str]]:
    from src.features.boveda.conectores.espera import cargada, ir

    ir(pagina, BASE + seccion + "/", timeout=90000)
    if pagina.locator("[name=desde]").count():
        # El filtro por fecha solo consulta; lo pendiente no depende de la fecha: se pide desde hace 5 años.
        with pagina.expect_navigation(wait_until="load", timeout=120000):
            pagina.evaluate("""([d, h]) => { const x = document.querySelector('[name=desde]'); x.value = d;
                const y = document.querySelector('[name=hasta]'); if (y) y.value = h; x.form.submit(); }""",
                            [f"{date.today().year - 5}-01-01", date.today().isoformat()])
        cargada(pagina, timeout=90000)
    return pagina.eval_on_selector_all(
        "table tbody tr", "e => e.map(r => [...r.querySelectorAll('td, th')].map(c => c.innerText.trim()))")


# ------------------------------------------------------------------ artículos del portal ↔ productos del sistema

def _detalles_baya() -> dict[str, list[dict]]:
    por_nro: dict[str, list[dict]] = defaultdict(list)
    for d in fetch_all(
            "SELECT r.NroRemito AS nro, r.Fecha AS fecha, rd.IdDetalleRemito AS id, rd.IdFormulado AS prod, rd.Cantidad AS q, "
            "rd.[Unidad Medida] AS unidad, p.Producto AS producto FROM dbo.Remitos r "
            "JOIN dbo.Remitos_Detalles rd ON rd.IdRemito = r.IdRemito "
            "LEFT JOIN dbo.vw_ProductosBase p ON p.IdProducto = rd.IdFormulado "
            "WHERE r.IdProveedor = ? AND rd.IdFormulado IS NOT NULL", (BAYA,)):
        por_nro[(d["nro"] or "").strip()[-8:]].append(d)
    return por_nro


def _parecido(a: str | None, b: str) -> float:
    return difflib.SequenceMatcher(None, (a or "").upper(), b.upper()).ratio()


def _unico(r: RenglonPortal, cands: list[dict]) -> dict | None:
    """El renglón cargado que corresponde al del portal: el único con esa cantidad o, si hay varios, el de nombre
    claramente más parecido (si no hay diferencia clara, no se aprende nada)."""
    if len(cands) <= 1:
        return cands[0] if cands else None
    orden = sorted(cands, key=lambda c: -_parecido(c["producto"], r.descripcion))
    return orden[0] if _parecido(orden[0]["producto"], r.descripcion) - _parecido(orden[1]["producto"], r.descripcion) >= 0.15 else None


def aprender(renglones: list[RenglonPortal]) -> int:
    """Cruza cada renglón del portal con el renglón del remito cargado (mismo número y misma cantidad, único) y guarda
    código → producto y unidad. Si un código aparece con productos distintos, gana el remito más reciente."""
    por_nro = _detalles_baya()
    mejor: dict[str, tuple] = {}
    for r in renglones:
        d = _unico(r, [d for d in por_nro.get(r.remito, []) if abs(float(d["q"] or 0) - r.cantidad) <= 0.01])
        if d is None:
            continue
        if r.articulo not in mejor or (d["fecha"] or datetime.min) >= (mejor[r.articulo][3] or datetime.min):
            mejor[r.articulo] = (d["prod"], (d["unidad"] or "").strip().upper(), r.descripcion[:200], d["fecha"])
    if not mejor:
        return 0
    stmts = []
    for cod, (prod, unidad, desc, fecha) in mejor.items():
        stmts.append((
            "UPDATE dbo.BayaArticuloProducto SET IdFormulado = ?, Unidad = ?, Descripcion = ?, FechaUso = ?, "
            "Actualizado = SYSDATETIME() WHERE CodigoArticulo = ? AND (FechaUso IS NULL OR ? >= FechaUso)",
            (prod, unidad, desc, fecha, cod, fecha)))
        stmts.append((
            "INSERT INTO dbo.BayaArticuloProducto (CodigoArticulo, Descripcion, IdFormulado, Unidad, FechaUso) "
            "SELECT ?, ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM dbo.BayaArticuloProducto WHERE CodigoArticulo = ?)",
            (cod, desc, prod, unidad, fecha, cod)))
    execute_write_transaction(stmts)
    return len(mejor)


def mapeo() -> dict[str, dict]:
    return {f["c"]: {"idProducto": f["p"], "unidad": f["u"]} for f in fetch_all(
        "SELECT CodigoArticulo AS c, IdFormulado AS p, Unidad AS u FROM dbo.BayaArticuloProducto")}


# ------------------------------------------------------------------ alta de remitos que faltan

def _registrar_aviso(nro: str, fecha: date | None, estado: str, motivo: str, id_remito: int | None, id_portal: int | None) -> None:
    from src.features.documentos_nuevos import avisos, repository as nuevos

    sha = hashlib.sha256(f"baya-remito-{nro}".encode()).hexdigest()
    try:
        _, nuevo = nuevos.registrar_documento({
            "idRutinaCorrida": avisos.corrida_actual(), "origen": "portal", "idPortal": id_portal,
            "sha256": sha, "ruta": "", "tipo": "remito",
            "modulo": "remitos", "idContacto": BAYA, "fecha": fecha, "numero": nro, "total": None, "estado": estado,
            "motivo": motivo, "idRegistro": id_remito,
        })
        if not nuevo and estado == "cargado_solo":
            # Quedó «para cargar a mano» en una pasada anterior y ahora se cargó solo: pasa a «para revisar».
            execute_write("UPDATE dbo.DocumentosNuevos SET Estado = 'cargado_solo', Motivo = ?, IdRegistro = ?, Revisado = NULL, "
                          "RevisadoPor = NULL WHERE Sha256 = ? AND Modulo = 'remitos' AND Estado = 'para_cargar'",
                          (motivo[:300], id_remito, sha))
    except Exception:
        log.exception("Remitos Bayá: no se pudo registrar el aviso del remito %s", nro)


def _lista(rs: list[RenglonPortal]) -> str:
    return "; ".join(f"{r.descripcion} ({f'{r.cantidad:g}'.replace('.', ',')})" for r in rs)


def cargar_faltantes(renglones: list[RenglonPortal], id_portal: int | None = None) -> dict:
    from src.features.remitos import repository as remitos

    cargados = {(f["n"] or "").strip()[-8:] for f in fetch_all(
        "SELECT NroRemito AS n FROM dbo.Remitos WHERE IdProveedor = ?", (BAYA,))}  # también los anulados: no se recrean
    por_remito: dict[str, list[RenglonPortal]] = defaultdict(list)
    for r in renglones:
        por_remito[r.remito].append(r)
    conocidos = mapeo()
    res = {"cargados": [], "paraCargar": []}
    for num, rs in sorted(por_remito.items()):
        if num in cargados:
            continue
        nro, fecha = rs[0].nro, rs[0].fecha
        faltan = [r for r in rs if r.articulo not in conocidos]
        if faltan or fecha is None:
            motivo = ("Productos sin antecedente en el sistema: " + _lista(faltan) if faltan else "El portal no informa la fecha")
            motivo += f". Remito completo en el portal: {_lista(rs)}"
            _registrar_aviso(nro, fecha, "para_cargar", motivo[:300], None, id_portal)
            res["paraCargar"].append(nro)
            continue
        datos = {
            "fecha": fecha, "idProveedor": BAYA, "nroRemito": nro, "idEstablecimiento": ESTABLECIMIENTO,
            "observaciones": "Cargado solo desde el portal de Bayá Casal (pendiente de facturar)",
            "renglones": [{"idProducto": conocidos[r.articulo]["idProducto"], "cantidad": r.cantidad,
                           "unidad": conocidos[r.articulo]["unidad"]} for r in rs],
        }
        try:
            id_remito = remitos.crear_remito(datos, confirmar=True)
        except Exception as e:  # noqa: BLE001 — el remito queda para cargar a mano con el motivo
            detalle = e.args[0] if e.args and isinstance(e.args[0], list) else [str(e)]
            _registrar_aviso(nro, fecha, "para_cargar", ("No se pudo cargar solo: " + " ".join(map(str, detalle)))[:300],
                             None, id_portal)
            res["paraCargar"].append(nro)
            continue
        total = sum(r.cantidad * r.precio for r in rs)
        _registrar_aviso(nro, fecha, "cargado_solo",
                         f"revisar productos y cantidades contra el remito; valorizado provisoriamente con el precio del "
                         f"portal ({_usd(total)}) hasta que llegue la factura", id_remito, id_portal)
        res["cargados"].append(nro)
    return res


# ------------------------------------------------------------------ valorización provisoria

def emparejar(renglones: list[RenglonPortal]) -> tuple[list[tuple], list[str]]:
    """Cada renglón del portal con su renglón de remito cargado: mismo remito, misma cantidad y, si hay varios, el producto
    que corresponde al código de artículo (o el nombre más parecido)."""
    por_nro, conocidos = _detalles_baya(), mapeo()
    asignados, avisos, usados = [], [], set()
    for r in renglones:
        cands = por_nro.get(r.remito)
        if not cands:
            avisos.append(f"Remito {r.nro} ({r.descripcion}, {r.cantidad:g}) no está cargado en el sistema")
            continue
        mismos = [c for c in cands if abs(float(c["q"] or 0) - r.cantidad) <= 0.01 and c["id"] not in usados]
        prod = conocidos.get(r.articulo, {}).get("idProducto")
        mismos.sort(key=lambda c: (c["prod"] != prod,
                                   -_parecido(c["producto"], r.descripcion)))
        if not mismos:
            avisos.append(f"Remito {r.nro}: no encontré el renglón de {r.descripcion} ({r.cantidad:g})")
            continue
        usados.add(mismos[0]["id"])
        asignados.append((mismos[0]["id"], r.descripcion[:200], r.cantidad, r.precio, r.tc))
    return asignados, avisos


def guardar_precios(asignados: list[tuple]) -> None:
    """Deja en dbo.RemitoValorProveedor exactamente lo pendiente de facturar: lo que ya no está en el portal (llegó la
    factura) se borra."""
    ids = [a[0] for a in asignados]
    stmts = [("DELETE FROM dbo.RemitoValorProveedor WHERE Fuente = ?" + (f" AND IdDetalleRemito NOT IN ({','.join('?' * len(ids))})" if ids else ""),
              (FUENTE, *ids))]
    for a in asignados:
        stmts.append(("UPDATE dbo.RemitoValorProveedor SET Articulo = ?, Cantidad = ?, PrecioUSD = ?, TipoCambio = ?, FechaConsulta = SYSDATETIME() "
                      "WHERE IdDetalleRemito = ?", (a[1], a[2], a[3], a[4], a[0])))
        stmts.append(("INSERT INTO dbo.RemitoValorProveedor (IdDetalleRemito, Fuente, Articulo, Cantidad, PrecioUSD, TipoCambio) "
                      "SELECT ?, ?, ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM dbo.RemitoValorProveedor WHERE IdDetalleRemito = ?)",
                      (a[0], FUENTE, a[1], a[2], a[3], a[4], a[0])))
    execute_write_transaction(stmts)


def sincronizar(renglones: list[RenglonPortal], id_portal: int | None = None) -> dict:
    """Aprende artículos, carga los remitos que faltan y valoriza lo pendiente de facturar."""
    aprendidos = aprender(renglones)
    cargas = cargar_faltantes(renglones, id_portal)
    asignados, avisos = emparejar(renglones)
    if renglones:  # una lista vacía por falla de lectura no borra los precios vigentes
        sql_prev = ("SELECT v.IdDetalleRemito AS id, v.PrecioUSD AS p, v.TipoCambio AS tc, rd.IdFormulado AS prod "
                    "FROM dbo.RemitoValorProveedor v JOIN dbo.Remitos_Detalles rd ON rd.IdDetalleRemito = v.IdDetalleRemito "
                    "WHERE v.Fuente = ?")
        antes = {f["id"]: (round(float(f["p"]), 4), round(float(f["tc"]), 4), f["prod"]) for f in fetch_all(sql_prev, (FUENTE,))}
        guardar_precios(asignados)
        despues = {f["id"]: (round(float(f["p"]), 4), round(float(f["tc"]), 4), f["prod"]) for f in fetch_all(sql_prev, (FUENTE,))}
        # Solo se recalculan los productos cuyo precio provisorio apareció, cambió o se fue (llegó la factura).
        cambiados = {v[2] for k, v in {**antes, **despues}.items() if antes.get(k) != despues.get(k)}
        if cambiados:
            from src.features.imputacion import progresivo

            progresivo.recalcular_seguro(progresivo.recalcular_productos, cambiados)
    return {"renglones": len(renglones), "articulosAprendidos": aprendidos, "remitosCargados": cargas["cargados"],
            "remitosParaCargar": cargas["paraCargar"], "valorizados": len(asignados), "avisos": avisos}
