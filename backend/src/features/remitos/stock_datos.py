"""Arma el stock FIFO de cada producto desde la base (`WC`).

Entradas: renglones de remitos no anulados (con el costo de las facturas
vinculadas) y sobrantes de ajustes. Salidas: consumos de órdenes de trabajo
heredadas (`Ordenes_Detalles`, 153 órdenes migradas), consumos de órdenes de
trabajo nuevas (`Ordenes_Trabajo_Insumos`, 011-ordenes-trabajo — no reutiliza la
tabla heredada), bajas y faltantes de ajustes. Todo en la unidad base del
producto. Las vistas heredadas no se tocan; el cálculo se rehace siempre desde los
datos, así los costos provisorios se corrigen solos al vincular una factura.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime

from src.db.connection import fetch_all
from src.features.remitos import capas_factura
from src.features.remitos.costeo import costo_unitario_renglon
from src.features.remitos.stock_fifo import Capa, Salida, asignar_fifo


def _f(v) -> float:
    """`Cantidad` es `real` (float32) en varias tablas heredadas: redondeamos a 4
    decimales para que las comparaciones de cantidad (FIFO, vínculos) no queden
    a merced del error de precisión del tipo original."""
    return round(float(v), 4) if v is not None else 0.0


# Conversiones físicas universales entre presentaciones y unidad base, no ligadas
# a un producto puntual (a diferencia de `Producto_Equivalencias`, que sí lo está,
# por ejemplo un bidón de 20 litros de un producto concreto). Hoy sólo toneladas:
# los fertilizantes a veces llegan en TN y siempre se llevan en KGS.
# 17/11/2026: las facturas escriben la tonelada de varias formas ("TONELADA" en Guazzaroni 0037-00004338 contaba
# 1,5 t como 1,5 kg).
_CONVERSIONES_UNIVERSALES: dict[tuple[str, str], float] = {
    (t, "KGS"): 1000.0 for t in ("TN", "TON", "TONS", "TNS", "TONELADA", "TONELADAS", "T")
}


def fecha(v):
    """Fecha como `date`: el driver devuelve `datetime` para las columnas datetime y
    texto para las `date`, y el orden FIFO necesita compararlas."""
    if v is None:
        return None
    if isinstance(v, str):
        return date.fromisoformat(v[:10])
    if isinstance(v, datetime):
        return v.date()
    return v


def _filtro(alias: str, id_producto: int | None) -> tuple[str, tuple]:
    return (f" AND {alias} = ?", (id_producto,)) if id_producto is not None else ("", ())


def unidades_base() -> dict[int, str]:
    return {r["idProducto"]: r["unidad"] for r in fetch_all("SELECT IdProducto AS idProducto, UnidadBase AS unidad FROM dbo.Producto_Unidad")}


def equivalencias() -> dict[tuple[int, str], float]:
    return {
        (r["idProducto"], r["unidad"]): _f(r["factor"])
        for r in fetch_all("SELECT IdProducto AS idProducto, Unidad AS unidad, FactorABase AS factor FROM dbo.Producto_Equivalencias")
    }


def factor_a_base(id_producto: int, unidad: str | None, bases: dict, equiv: dict) -> tuple[float, bool]:
    """Factor para pasar `unidad` a la unidad base del producto y si falta la
    equivalencia (se asume 1 y se avisa)."""
    unidad = (unidad or "").strip().upper()
    raw_base = bases.get(id_producto)
    base = raw_base.strip().upper() if isinstance(raw_base, str) and raw_base.strip() else None
    if base is None or unidad == base or not unidad:
        return 1.0, False
    if (unidad, base) in _CONVERSIONES_UNIVERSALES:
        return _CONVERSIONES_UNIVERSALES[(unidad, base)], False
    if (id_producto, unidad) in equiv:
        return equiv[(id_producto, unidad)], False
    return 1.0, True


def costos_de_renglones(id_producto: int | None = None) -> dict[int, dict]:
    """Costo unitario (por unidad del remito) y estado de vinculación de cada renglón."""
    filtro, params = _filtro("rd.IdFormulado", id_producto)
    filas = fetch_all(
        f"""
        SELECT t.IdDetalleRemito AS idDetalle, t.IdDetalleCompra AS idDetalleCompra,
               t.CantidadRemitida AS cantidadRemitida, dc.Cantidad AS cantidadCompra,
               dc.[Precio Unitario] AS precioUnitario, cm.Moneda AS moneda, cm.[Tipo de Cambio] AS tipoDeCambio,
               dc.Unidad AS unidadCompra,
               SUM(t.CantidadRemitida) OVER (PARTITION BY t.IdDetalleCompra) AS sumaRemitidaLineaCompra
        FROM dbo.tblRemitoCompra t
        JOIN dbo.Remitos_Detalles rd ON rd.IdDetalleRemito = t.IdDetalleRemito
        JOIN dbo.Det_Compras dc ON dc.IdDetalleCompra = t.IdDetalleCompra
        JOIN dbo.Compras cm ON cm.IdDeuda = dc.IdCompra
        WHERE 1 = 1{filtro}
        """,
        params,
    )
    por_renglon: dict[int, list[dict]] = defaultdict(list)
    fletes = capas_factura.flete_por_renglon() if filas else {}
    for f in filas:
        precio = _f(f["precioUnitario"])
        flete = fletes.get(f["idDetalleCompra"])
        if flete and _f(f["cantidadCompra"]) > 0:
            # 050 R-06b: el flete de insumos (en pesos) se suma al precio del renglón, en la moneda del renglón.
            tc = _f(f["tipoDeCambio"]) if f["moneda"] == "Dolares" else 1.0
            if tc:
                precio += flete / _f(f["cantidadCompra"]) / tc
        f = {**f, "precioUnitario": precio}
        por_renglon[f["idDetalle"]].append(
            {
                "idDetalleCompra": f["idDetalleCompra"],
                "cantidadRemitida": _f(f["cantidadRemitida"]),
                "cantidadCompra": _f(f["cantidadCompra"]),
                "precioUnitario": _f(f["precioUnitario"]),
                "moneda": f["moneda"],
                "tipoDeCambio": _f(f["tipoDeCambio"]) or None,
                "sumaRemitidaLineaCompra": _f(f["sumaRemitidaLineaCompra"]),
                "unidadCompra": f.get("unidadCompra"),
            }
        )
    return por_renglon


EPS = 1e-9


def _familia_unidad(u) -> str | None:
    u = (u or "").strip().upper()
    for pref, fam in (("KG", "KG"), ("KIL", "KG"), ("LT", "L"), ("LIT", "L"), ("L", "L"), ("BOL", "BOL"), ("TON", "TON"), ("UN", "UN")):
        if u.startswith(pref):
            return fam
    return None


def _unidad_factura_a_remito(vinculos, unidad_remito, cantidad_remito, costo, estado, vinculada):
    """050 (16/11/2026): CantidadRemitida se guarda en la unidad de la factura. Si la factura está en otra unidad
    que el remito (toneladas o sin unidad contra kilos, bolsas contra kilos), el costo salía por unidad de la factura
    y se aplicaba a cada unidad del remito (NP 326: $ 1,16 M por kg; LT 725 2024: el costo por bolsa a cada kilo).
    Si todas las líneas de factura vinculadas están completas y en otra unidad, se reparte el total de la factura
    sobre la cantidad del remito."""
    if costo is None or not vinculos or cantidad_remito <= EPS or vinculada <= EPS:
        return costo, estado, vinculada
    fam_r = _familia_unidad(unidad_remito)
    # 21/11/2026: con factor fijo entre unidades (toneladas → kg) se convierte vínculo por vínculo, aunque el renglón
    # de factura esté repartido entre varios remitos (granel en camiones). Antes solo se convertía si cada renglón
    # estaba vinculado entero, y la urea/MAP repartida salía a $ 80.000 por kg.
    fijos = {("TON", "KG"): 1000.0}
    factores = [1.0 if _familia_unidad(v.get("unidadCompra")) in (None, fam_r) else fijos.get((_familia_unidad(v.get("unidadCompra")), fam_r))
                for v in vinculos]
    if fam_r and any(f not in (None, 1.0) for f in factores) and all(f is not None for f in factores):
        en_remito = sum(float(v["cantidadRemitida"] or 0) * f for v, f in zip(vinculos, factores))
        if en_remito > EPS:
            total = costo * vinculada
            completo = abs(en_remito - cantidad_remito) <= 0.02 * cantidad_remito
            return total / en_remito, "completo" if completo else "parcial", cantidad_remito if completo else en_remito
    if not all(_familia_unidad(v.get("unidadCompra")) != fam_r for v in vinculos):
        return costo, estado, vinculada
    if not all(abs(float(v["cantidadCompra"] or 0) - float(v["sumaRemitidaLineaCompra"] or 0)) <= 0.01 * max(float(v["cantidadCompra"] or 0), EPS)
               for v in vinculos):
        return costo, estado, vinculada
    ratio = cantidad_remito / vinculada
    if abs(ratio - 1) <= 0.02:
        return costo, estado, vinculada
    return costo / ratio, "completo", cantidad_remito


FUENTE_PROPIA = "Produccion propia (pizarra Rosario)"


def calcular_stock(id_producto: int | None = None, excluir_remito: int | None = None) -> dict[int, dict]:
    """Stock FIFO por producto: `{idProducto: {existencia, valor, capas, consumos, ...}}`."""
    bases, equiv = unidades_base(), equivalencias()
    vinculos = costos_de_renglones(id_producto)
    precios_proveedor = {int(f["id"]): {"precio": float(f["p"]), "tc": float(f["tc"]), "fuente": f["fuente"]} for f in fetch_all(
        "SELECT IdDetalleRemito AS id, PrecioUSD AS p, TipoCambio AS tc, Fuente AS fuente FROM dbo.RemitoValorProveedor")}
    filtro, params = _filtro("rd.IdFormulado", id_producto)
    if excluir_remito is not None:
        filtro += " AND rd.IdRemito <> ?"
        params = (*params, excluir_remito)
    entradas = fetch_all(
        f"""
        SELECT rd.IdDetalleRemito AS idDetalle, rd.IdRemito AS idRemito, r.Fecha AS fecha, r.NroRemito AS nroRemito,
               rd.IdFormulado AS idProducto, rd.Cantidad AS cantidad, rd.[Unidad Medida] AS unidad
        FROM dbo.Remitos_Detalles rd
        JOIN dbo.Remitos r ON r.IdRemito = rd.IdRemito
        LEFT JOIN dbo.Remitos_Extra e ON e.IdRemito = r.IdRemito
        WHERE ISNULL(e.Anulado, 0) = 0 AND rd.IdFormulado IS NOT NULL AND r.Fecha IS NOT NULL{filtro}
        ORDER BY r.Fecha, rd.IdDetalleRemito
        """,
        params,
    )
    capas: dict[int, list[Capa]] = defaultdict(list)
    meta: dict[str, dict] = {}
    flags: dict[int, dict] = defaultdict(lambda: {"sinUnidadBase": False, "equivalenciaPendiente": False})
    for e in entradas:
        prod = e["idProducto"]
        factor, falta = factor_a_base(prod, e["unidad"], bases, equiv)
        if prod not in bases:
            flags[prod]["sinUnidadBase"] = True
        if falta:
            flags[prod]["equivalenciaPendiente"] = True
        cantidad = _f(e["cantidad"])
        costo_remito, estado, vinculada = costo_unitario_renglon(vinculos.get(e["idDetalle"], []), cantidad)
        costo_remito, estado, vinculada = _unidad_factura_a_remito(vinculos.get(e["idDetalle"], []), e["unidad"], cantidad,
                                                                   costo_remito, estado, vinculada)
        if not vinculos.get(e["idDetalle"]) and e["idDetalle"] in precios_proveedor:
            # 17/11/2026: remito todavía sin factura: se valoriza con el precio del pedido que muestra el portal del
            # proveedor (US$ firme, confirmado con el pedido; Sergio 18/11). Al llegar la factura solo cambia el TC a pesos.
            pv = precios_proveedor[e["idDetalle"]]
            # 16/12/2026 (Sergio): semilla de cosecha propia (remito de Giamigli, sin factura) valorizada a la pizarra
            # Rosario del día de entrada: es su costo definitivo, no espera factura.
            estado_pv = "completo" if pv["fuente"] == FUENTE_PROPIA else "pedido"
            costo_remito, estado, vinculada = pv["precio"] * pv["tc"], estado_pv, cantidad
        capa_id = f"R{e['idDetalle']}"
        capas[prod].append(
            Capa(
                id=capa_id,
                fecha=fecha(e["fecha"]),
                cantidad=cantidad * factor,
                costo_unitario=(costo_remito / factor) if costo_remito is not None else None,
                orden=e["idDetalle"],
            )
        )
        meta[capa_id] = {"origen": "remito", "idRemito": e["idRemito"], "nroRemito": e["nroRemito"], "idDetalle": e["idDetalle"],
                         "estadoCosto": estado, "cantidadEntrada": cantidad * factor}

    # 050 R-03: renglón de factura en alcance sin remito → capa virtual a la fecha de la factura.
    renglones_fc = capas_factura.renglones_sin_remito(id_producto)
    fletes_fc = capas_factura.flete_por_renglon() if renglones_fc else {}
    for r in renglones_fc:
        prod = r["idProducto"]
        factor, falta = factor_a_base(prod, r["unidad"], bases, equiv)
        if falta:
            flags[prod]["equivalenciaPendiente"] = True
        capa_id = f"FC{r['idDetalleCompra']}"
        unitario = capas_factura.costo_unitario_factura(r, fletes_fc.get(r["idDetalleCompra"], 0.0))
        capas[prod].append(Capa(id=capa_id, fecha=fecha(r["fecha"]), cantidad=_f(r["cantidad"]) * factor,
                                costo_unitario=unitario / factor, orden=5 * 10**8 + r["idDetalleCompra"] % 10**8))
        meta[capa_id] = {"origen": "factura", "idCompra": r["idCompra"], "idDetalleCompra": r["idDetalleCompra"],
                         "nroDocumento": r["nroDocumento"], "estadoCosto": "completo", "cantidadEntrada": _f(r["cantidad"]) * factor}

    filtro_a, params_a = _filtro("a.IdProducto", id_producto)
    ajustes = fetch_all(
        f"""
        SELECT a.IdAjuste AS id, a.Fecha AS fecha, a.IdProducto AS idProducto, a.Cantidad AS cantidad,
               a.CostoUnitario AS costo, a.Motivo AS motivo
        FROM dbo.Stock_Ajustes a WHERE a.Anulado = 0{filtro_a} ORDER BY a.Fecha, a.IdAjuste
        """,
        params_a,
    )
    salidas: dict[int, list[Salida]] = defaultdict(list)
    salida_meta: dict[str, dict] = {}
    for a in ajustes:
        prod, cant = a["idProducto"], _f(a["cantidad"])
        if cant > 0:
            capa_id = f"A{a['id']}"
            capas[prod].append(Capa(id=capa_id, fecha=fecha(a["fecha"]), cantidad=cant, costo_unitario=_f(a["costo"]) if a["costo"] is not None else None, orden=10**9 + a["id"]))
            meta[capa_id] = {"origen": "sobrante", "idAjuste": a["id"], "motivo": a["motivo"], "estadoCosto": "manual" if a["costo"] is not None else "pendiente", "cantidadEntrada": cant}
        elif cant < 0:
            sid = f"F{a['id']}"
            salidas[prod].append(Salida(id=sid, fecha=fecha(a["fecha"]), cantidad=-cant, tipo="faltante", orden=a["id"]))
            salida_meta[sid] = {"tipo": "faltante", "idAjuste": a["id"], "fecha": fecha(a["fecha"]), "motivo": a["motivo"]}
    # Devolución al proveedor (renglón de remito con cantidad negativa, 050 16/11/2026): antes quedaba como una capa
    # negativa que el FIFO salteaba, así las capas anteriores conservaban mercadería ya devuelta y los consumos se
    # corrían de compra. Ahora descuenta la entrada positiva más reciente del producto hasta su fecha (lo devuelto es
    # lo último que llegó); si no alcanza, el resto sale como consumo "devolución" a su fecha.
    for prod, lista in capas.items():
        negativas = [c for c in lista if c.cantidad < 0 and meta.get(c.id, {}).get("origen") == "remito"]
        for neg in negativas:
            falta = -neg.cantidad
            previas = sorted((c for c in lista if c.cantidad > 0 and (c.fecha, c.orden) <= (neg.fecha, neg.orden)),
                             key=lambda c: (abs(c.cantidad - falta) <= 1e-6, c.fecha, c.orden), reverse=True)
            for c in previas:
                if falta <= 1e-9:
                    break
                toma = min(c.cantidad, falta)
                c.cantidad -= toma
                meta[c.id]["devuelto"] = meta[c.id].get("devuelto", 0.0) + toma
                falta -= toma
            lista.remove(neg)
            meta[neg.id]["devolucion"] = True
            if falta > 1e-9:
                sid = f"D{neg.id}"
                salidas[prod].append(Salida(id=sid, fecha=neg.fecha, cantidad=falta, tipo="devolucion", orden=neg.orden))
                salida_meta[sid] = {"tipo": "devolucion", "fecha": neg.fecha, "idRemito": meta[neg.id].get("idRemito"),
                                    "nroRemito": meta[neg.id].get("nroRemito")}
    # Un sobrante sin costo informado toma el de la capa anterior más cercana.
    for prod, lista in capas.items():
        lista.sort(key=lambda c: (c.fecha, c.orden))
        ultimo = None
        for c in lista:
            if c.costo_unitario is not None:
                ultimo = c.costo_unitario
            elif meta[c.id]["origen"] == "sobrante" and ultimo is not None:
                c.costo_unitario = ultimo
                meta[c.id]["estadoCosto"] = "heredado"

    # Las 153 órdenes heredadas ya fueron migradas a `Ordenes_Trabajo` (011-ordenes-trabajo,
    # `migrar_ordenes.py`, 2026-09-22): sin este `NOT EXISTS`, cada una contaría su consumo
    # dos veces (acá y en la consulta de abajo) porque la migración copia los datos, no
    # mueve/borra las filas heredadas. El marcador es el mismo que usa `migrar_ordenes.py`
    # para su propia idempotencia.
    # 17/11/2026: la marca sigue valiendo si después se le agregó una nota a la orden migrada (por ejemplo
    # "#143. 06/11/2026 ..."). Con la igualdad exacta la orden heredada volvía a contarse (DM 40R21, 4.600 kg dos veces).
    filtro_o, params_o = _filtro("od.IdFormulado", id_producto)
    for o in fetch_all(
        f"""
        SELECT od.IdDetalleOrden AS id, od.IdOrden AS idOrden, od.IdFormulado AS idProducto, od.[Total Aplicado] AS cantidad,
               COALESCE(o.[Fecha Ejecucion], o.[Fecha Pedido]) AS fecha
        FROM dbo.Ordenes_Detalles od JOIN dbo.Ordenes o ON o.IdOrden = od.IdOrden
        WHERE ISNULL(od.[Total Aplicado], 0) > 0{filtro_o}
          AND NOT EXISTS (
              SELECT 1 FROM dbo.Ordenes_Trabajo mt
              WHERE mt.Observaciones = 'Migrado de Orden heredada #' + CAST(o.IdOrden AS nvarchar(20))
                 OR mt.Observaciones LIKE 'Migrado de Orden heredada #' + CAST(o.IdOrden AS nvarchar(20)) + '.%'
                 OR mt.Observaciones LIKE 'Migrado de Orden heredada #' + CAST(o.IdOrden AS nvarchar(20)) + ' %'
          )
        """,
        params_o,
    ):
        if o["fecha"] is None:
            continue
        sid = f"O{o['id']}"
        salidas[o["idProducto"]].append(Salida(id=sid, fecha=fecha(o["fecha"]), cantidad=_f(o["cantidad"]), tipo="orden", orden=o["id"]))
        salida_meta[sid] = {"tipo": "orden", "idOrden": o["idOrden"], "fecha": fecha(o["fecha"])}

    # El consumo de cada renglón incluye sus ajustes por recuento físico (recuento.py):
    # la diferencia contada se reparte entre las órdenes del período, así su costo
    # llega a los lotes/cultivos por las mismas proporciones de la distribución.
    # Órdenes de Trabajo nuevas (011-ordenes-trabajo): no se escriben en la tabla
    # heredada `Ordenes_Detalles`, así que su consumo se lee de `Ordenes_Trabajo_Insumos`.
    # `CantidadTotal` ya viene neta de devoluciones (FR-004/FR-009: una devolución
    # reingresa stock como capa, no como ajuste de salida).
    filtro_ot, params_ot = _filtro("oti.IdProducto", id_producto)
    for o in fetch_all(
        f"""
        SELECT oti.IdOrdenInsumo AS id, oti.IdOrdenTrabajo AS idOrden, oti.IdProducto AS idProducto,
               oti.CantidadTotal + ISNULL(aj.Ajuste, 0) AS cantidad, ISNULL(aj.Ajuste, 0) AS ajusteRecuento,
               COALESCE(ot.FechaEjecucion, ot.FechaPedido) AS fecha
        FROM dbo.Ordenes_Trabajo_Insumos oti JOIN dbo.Ordenes_Trabajo ot ON ot.IdOrdenTrabajo = oti.IdOrdenTrabajo
        LEFT JOIN (
            SELECT ar.IdOrdenInsumo, SUM(ar.Cantidad) AS Ajuste
            FROM dbo.Ordenes_Trabajo_AjustesRecuento ar
            JOIN dbo.Stock_Recuentos_Detalle rd ON rd.IdRecuentoDetalle = ar.IdRecuentoDetalle
            JOIN dbo.Stock_Recuentos r ON r.IdRecuento = rd.IdRecuento
            WHERE r.Anulado = 0
            GROUP BY ar.IdOrdenInsumo
        ) aj ON aj.IdOrdenInsumo = oti.IdOrdenInsumo
        WHERE ot.Estado <> 'Anulada' AND oti.CantidadTotal + ISNULL(aj.Ajuste, 0) > 0{filtro_ot}
        """,
        params_ot,
    ):
        if o["fecha"] is None:
            continue
        sid = f"OT{o['id']}"
        salidas[o["idProducto"]].append(Salida(id=sid, fecha=fecha(o["fecha"]), cantidad=_f(o["cantidad"]), tipo="ordenTrabajo", orden=o["id"]))
        salida_meta[sid] = {"tipo": "ordenTrabajo", "idOrdenTrabajo": o["idOrden"], "fecha": fecha(o["fecha"]),
                            "ajusteRecuento": _f(o["ajusteRecuento"])}

    filtro_b, params_b = _filtro("d.IdProducto", id_producto)
    for b in fetch_all(
        f"""
        SELECT d.IdBajaDetalle AS id, b.IdBaja AS idBaja, d.IdProducto AS idProducto, d.Cantidad AS cantidad, b.Fecha AS fecha,
               b.Motivo AS motivo, b.IdRubro AS idRubro, b.IdCentro AS idCentro, d.IdDetalleRemito AS idDetalleRemito
        FROM dbo.Stock_Bajas_Detalle d JOIN dbo.Stock_Bajas b ON b.IdBaja = d.IdBaja
        WHERE b.Anulada = 0{filtro_b}
        """,
        params_b,
    ):
        sid = f"B{b['id']}"
        salidas[b["idProducto"]].append(Salida(id=sid, fecha=fecha(b["fecha"]), cantidad=_f(b["cantidad"]), tipo="baja", orden=b["id"],
                                                  capa=f"R{b['idDetalleRemito']}" if b["idDetalleRemito"] else None))
        salida_meta[sid] = {"tipo": "baja", "idBaja": b["idBaja"], "idBajaDetalle": b["id"], "fecha": fecha(b["fecha"]), "motivo": b["motivo"],
                            "idRubro": b["idRubro"], "idCentro": b["idCentro"]}

    resultado: dict[int, dict] = {}
    for prod in set(capas) | set(salidas):
        r = asignar_fifo(capas.get(prod, []), salidas.get(prod, []))
        r["capas"] = [
            {"id": c.id, "fecha": c.fecha, "cantidad": c.cantidad, "restante": r["restantes"][c.id], "costoUnitario": c.costo_unitario, **meta[c.id]}
            for c in sorted(capas.get(prod, []), key=lambda c: (c.fecha, c.orden))
        ]
        r["salidaMeta"] = {sid: salida_meta[sid] for sid in r["consumos"]}
        r["flags"] = dict(flags[prod])
        r["unidadBase"] = bases.get(prod)
        resultado[prod] = r
    return resultado
