"""056: lecturas que arman el contexto de cada evento para `reglas.py`, y los eventos que llaman los módulos.

`al_conciliar_renglon` es lo que llama Tesorería después de conciliar un renglón con un proveedor (US1): decide con
`reglas.decidir` y registra con `propagacion.registrar` dentro de la misma transacción.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from src.db.connection import fetch_all, fetch_one
from src.features.integracion_pagos import propagacion, reglas

# Cuentas que no se imputan solas (FR-018). Consignatarios: [Tipo Contacto]='Consignatario' más Ferias del Centro.
SOCIOS = {5670, 390, 549}            # Sergio (socio), Lucy, Condominio LSC: cuentas de socio, no deuda
CONSIGNATARIOS_EXTRA = {39}          # Ferias del Centro (tipo Multiple)
# Proveedores con resumen propio: el resumen del proveedor manda (memoria feedback_resumen_proveedor_manda).
DIAS_RETENCION = 10                  # certificado de retención emitido junto con el pago
RESUMEN_PROPIO = {226, 258, 61, 217}  # Bayá Casal, Cargill, Lartirigoyen, FEDEA


def resumen_propio() -> set[int]:
    """Proveedores cuyo resumen manda: los fijos más los que tienen estado de cuenta bajado de su portal (Sancor,
    Cooperativa, Jáuregui…). Ahí no se imputa por vencimiento: se propone y se confirma contra el portal."""
    return RESUMEN_PROPIO | {r["c"] for r in fetch_all(
        "SELECT DISTINCT IdContacto AS c FROM dbo.Portales_EstadoCuenta WHERE IdContacto IS NOT NULL")}


def _dia(v) -> date | None:
    if isinstance(v, str):
        return date.fromisoformat(v[:10]) if v else None
    return v.date() if hasattr(v, "date") else v


def fecha_movimiento(medio: str, id_movimiento: int) -> date | None:
    from src.features.aplicaciones_pago.sugerencia import _contacto_fecha_importe

    _, fecha, _ = _contacto_fecha_importe(medio, id_movimiento)
    return _dia(fecha)


def categoria(id_contacto: int) -> str | None:
    if id_contacto in SOCIOS:
        return "socio"
    if id_contacto in CONSIGNATARIOS_EXTRA:
        return "consignatario"
    if fetch_one("SELECT 1 AS x FROM dbo.ContratosPastaje WHERE IdContactoCliente=?", (id_contacto,)):
        return "pastaje"
    c = fetch_one("SELECT [Tipo Contacto] AS tipo FROM dbo.Contactos WHERE IdContacto=?", (id_contacto,))
    return "consignatario" if c and c["tipo"] == "Consignatario" else None


def corte(id_contacto: int) -> date | None:
    f = fetch_one("SELECT Corte AS corte FROM dbo.RevisionFichas WHERE IdContacto=? AND Estado IN "
                  "('cerrada','cerrada-con-excepcion')", (id_contacto,))
    return _dia(f["corte"]) if f and f["corte"] else None


def medios_impagos(id_contacto: int) -> tuple[list[reglas.Medio], dict[int, list[tuple[int, Decimal]]]]:
    """Medios de las órdenes emitidas del proveedor (con su marca de acreditado) y el reparto del neto de cada orden."""
    from src.features.ordenes_pago import repository as ordenes

    filas = fetch_all(
        "SELECT m.IdMedio AS idMedio, m.IdOrdenPago AS idOrden, m.Importe AS importe, m.NumeroValor AS numero, o.Fecha AS fechaOrden, "
        "CASE WHEN EXISTS (SELECT 1 FROM dbo.OrdenesPago_MediosMovimientos x WHERE x.IdMedio=m.IdMedio) THEN 1 ELSE 0 END AS acreditado "
        "FROM dbo.OrdenesPago_Medios m JOIN dbo.OrdenesPago o ON o.IdOrdenPago=m.IdOrdenPago "
        "WHERE o.IdContacto=? AND o.Estado='Emitida' ORDER BY m.IdOrdenPago, m.IdMedio", (id_contacto,))
    medios = [reglas.Medio(f["idMedio"], f["idOrden"], reglas.centavos(f["importe"]), f["numero"], bool(f["acreditado"]),
                           _dia(f["fechaOrden"]))
              for f in filas]
    repartos = {}
    for id_orden in {m.id_orden for m in medios}:
        repartos[id_orden] = [(p["idCompra"], reglas.centavos(p["importe"]))
                              for p in ordenes.reparto_neto(ordenes.obtener(id_orden))]
    return medios, repartos


def facturas_pendientes(id_contacto: int) -> list[reglas.Factura]:
    from src.features.aplicaciones_pago.documentos import documentos_pendientes

    docs = [d for d in documentos_pendientes(id_contacto, "compra") if d["tipoDocumento"] == "CompraDeuda"]
    if not docs:
        return []
    ids = [d["idDocumento"] for d in docs]
    marcas = ",".join("?" * len(ids))
    venc = {r["id"]: _dia(r["v"]) for r in fetch_all(
        f"SELECT IdCompra AS id, MIN([Fecha de vencimiento]) AS v FROM dbo.[Vencimiento Compras] WHERE IdCompra IN ({marcas}) "
        "GROUP BY IdCompra", tuple(ids))}
    compras = {r["id"]: r for r in fetch_all(
        f"SELECT IdDeuda AS id, Moneda AS m, CanjeGrano AS canje FROM dbo.Compras WHERE IdDeuda IN ({marcas})", tuple(ids))}
    moneda = {i: r["m"] for i, r in compras.items()}
    docs = [d for d in docs if not (compras.get(d["idDocumento"]) or {}).get("canje")]  # se pagan con granos, no en plata
    return [reglas.Factura(d["idDocumento"], reglas.centavos(d["saldoPendiente"]), venc.get(d["idDocumento"]) or _dia(d["fecha"]),
                           _dia(d["fecha"]), "Dolares" if moneda.get(d["idDocumento"]) == "Dolares" else "Pesos")
            for d in docs]


def contexto_renglon(medio: str, id_movimiento: int, numero_valor: str | None = None) -> tuple[reglas.Contexto, int | None]:
    from src.features.aplicaciones_pago import repository as aplicaciones
    from src.features.aplicaciones_pago.sugerencia import _contacto_fecha_importe

    id_contacto, fecha, importe = _contacto_fecha_importe(medio, id_movimiento)
    id_contacto = id_contacto or None  # 0 = reconocido sin proveedor (ej. impuesto Ley 25.413)
    if numero_valor is None:  # eCheq: el número sale del comprobante del banco ya cruzado con este débito
        numero_valor = numero_echeq(medio, id_movimiento)
    conc = fetch_all("SELECT IdContacto AS c, SUM(Importe) AS i FROM dbo.ConciliacionesTesoreria WHERE Medio=? AND "
                     "IdMovimiento=? AND IdContacto IS NOT NULL GROUP BY IdContacto", (medio, id_movimiento))
    if len(conc) > 1:
        return reglas.Contexto(Decimal(0), _dia(fecha) or date.today(), categoria="varios"), None
    if conc:  # el proveedor y el importe salen de la conciliación del renglón
        id_contacto = conc[0]["c"]
        importe = -abs(conc[0]["i"]) if importe is None or importe < 0 else abs(conc[0]["i"])
    if id_contacto is None or importe is None:
        return reglas.Contexto(Decimal(0), _dia(fecha) or date.today()), None
    ctx = reglas.Contexto(reglas.centavos(abs(importe)), _dia(fecha), numero_valor=numero_valor)
    if importe >= 0:  # ingreso: cobranzas quedan para la etapa 2
        ctx.categoria = "cobranza"
        return ctx, id_contacto
    ctx.ya_imputado = bool(aplicaciones.aplicaciones_vigentes_de_movimiento(medio, id_movimiento)) or bool(fetch_one(
        "SELECT 1 AS x FROM dbo.ConciliacionesTesoreria WHERE Medio=? AND IdMovimiento=? AND IdOrigenDocumento IS NOT NULL",
        (medio, id_movimiento)))
    ctx.categoria = categoria(id_contacto)
    ctx.corte = corte(id_contacto)
    ctx.resumen_propio = id_contacto in resumen_propio()
    ctx.es_banco = bool(fetch_one("SELECT 1 AS x FROM dbo.Contactos WHERE IdContacto=? AND [Razon Social] LIKE 'Banco %'",
                                  (id_contacto,)))
    saldo = fetch_one("SELECT SUM(Deuda) - SUM(Credito) AS s FROM dbo.vw_MovimientosCuenta_Base WHERE IdContacto=?",
                      (id_contacto,))
    if saldo and saldo["s"] is not None:  # el pago ya figura en la cuenta: la deuda previa es saldo + pago
        ctx.deuda_cuenta = reglas.centavos(saldo["s"]) + ctx.importe
    if not ctx.categoria:
        ctx.medios, ctx.reparto_orden = medios_impagos(id_contacto)
        if not ctx.ya_imputado:
            ctx.facturas = facturas_pendientes(id_contacto)
            ctx.retenciones = [reglas.centavos(r["i"]) for r in fetch_all(
                "SELECT Importe AS i FROM dbo.Retenciones WHERE IdContacto=? AND ABS(DATEDIFF(day, Fecha, ?)) <= ?",
                (id_contacto, ctx.fecha, DIAS_RETENCION))]
    return ctx, id_contacto


def al_conciliar_renglon(medio: str, id_movimiento: int, usuario: str, *, numero_valor: str | None = None,
                         simular: bool = False) -> dict:
    ctx, id_contacto = contexto_renglon(medio, id_movimiento, numero_valor)
    if ctx.categoria == "varios":
        decision = reglas.Decision("nada", "El renglón está repartido entre varios proveedores")
    elif id_contacto is None:
        decision = reglas.Decision("nada", "El renglón no tiene proveedor asignado")
    else:
        decision = reglas.decidir(ctx)
    origen = propagacion.Origen("conciliar-renglon", medio, id_movimiento, ctx.fecha, id_contacto)
    return propagacion.registrar(origen, decision, usuario, simular=simular)


def al_desconciliar_renglon(medio: str, id_movimiento: int, usuario: str) -> list[dict]:
    """Deshace en cascada lo que propagó ese renglón (P3-A); frena si tocaría algo cambiado después o cerrado."""
    props = fetch_all("SELECT IdPropagacion AS id FROM dbo.IntegracionPropagaciones WHERE MedioOrigen=? AND "
                      "IdMovimientoOrigen=? AND Estado='Aplicada'", (medio, id_movimiento))
    return [propagacion.deshacer(p["id"], usuario) for p in props]


def propagar_conciliacion(medio: str, id_movimiento: int, usuario: str) -> dict | None:
    """Gancho de Tesorería (T016): nunca hace fallar la conciliación; un rechazo de negocio queda pendiente con su motivo."""
    from src.db.connection import integracion_pagos_transaction
    from src.features.vinculos.validacion import ExcesoVinculo

    if medio not in ("galicia", "bna", "mercado-libre"):
        return None
    with integracion_pagos_transaction():
        try:
            return al_conciliar_renglon(medio, id_movimiento, usuario)
        except (ExcesoVinculo, ValueError) as e:
            origen = propagacion.Origen("conciliar-renglon", medio, id_movimiento)
            return propagacion.registrar(origen, reglas.Decision("pendiente", str(e)[:400]), usuario)


DIAS_ECHEQ = 3  # tolerancia entre el vencimiento del eCheq en la orden y la fecha de pago del comprobante


def numero_echeq(medio: str, id_movimiento: int) -> str | None:
    r = fetch_one("SELECT TOP 1 NumeroCheque AS n FROM dbo.PagosEmitidosComprobantes WHERE Tipo='echeq' AND Medio=? "
                  "AND IdMovimiento=?", (medio, id_movimiento))
    return r["n"] if r else None


def medio_del_echeq(id_contacto: int, numero: str | None, importe, fecha_pago, tipo_medio: str = "Cheque") -> dict | None:
    """El medio cheque impago de una orden emitida que corresponde a ese eCheq: por número; si la orden no lo tiene,
    por importe exacto y vencimiento (±3 días), y solo si hay uno."""
    base = ("SELECT m.IdMedio AS idMedio, m.NumeroValor AS numero FROM dbo.OrdenesPago_Medios m JOIN dbo.OrdenesPago o "
            "ON o.IdOrdenPago=m.IdOrdenPago WHERE o.Estado='Emitida' AND o.IdContacto=? AND m.Medio=? AND NOT EXISTS "
            "(SELECT 1 FROM dbo.OrdenesPago_MediosMovimientos x WHERE x.IdMedio=m.IdMedio) ")
    por_numero = fetch_all(base + "AND m.NumeroValor=?", (id_contacto, tipo_medio, numero)) if numero else []
    if por_numero:
        return por_numero[0] if len(por_numero) == 1 else None
    cands = fetch_all(base + "AND ISNULL(m.NumeroValor,'')='' AND m.Importe=? AND ABS(DATEDIFF(day, "
                      "COALESCE(m.Fecha, o.FechaPago, o.Fecha), ?)) <= ?", (id_contacto, tipo_medio, importe, fecha_pago, DIAS_ECHEQ))
    return cands[0] if len(cands) == 1 else None


def echeq_acreditado(id_comprobante: int, usuario: str = "sistema") -> dict | None:
    """056 US3: el eCheq (o la transferencia) de una orden apareció debitado en el extracto (el comprobante del banco ya se cruzó con el
    débito). Guarda el número en el medio de la orden y concilia el débito con el proveedor; la propagación de US1
    imputa las facturas de la orden y la deja pagada. Si algo no cierra, no se hace nada (se concilia a mano)."""
    from src.db.connection import execute_write
    from src.features.conciliacion_tesoreria import repository as tesoreria

    c = fetch_one("SELECT Tipo AS tipo, NumeroCheque AS numero, Importe AS importe, FechaPago AS fechaPago, IdContacto AS "
                  "contacto, Medio AS medio, IdMovimiento AS mov FROM dbo.PagosEmitidosComprobantes WHERE IdComprobante=?",
                  (id_comprobante,))
    if not c or c["tipo"] not in ("echeq", "transferencia") or not (c["contacto"] and c["mov"]):
        return None
    if c["tipo"] == "echeq" and not c["numero"]:
        return None
    tipo_medio = "Cheque" if c["tipo"] == "echeq" else "Transferencia"
    medio = medio_del_echeq(c["contacto"], c["numero"], c["importe"], c["fechaPago"], tipo_medio)
    if not medio:
        return None
    from src.db.connection import integracion_pagos_transaction

    with integracion_pagos_transaction():
        if fetch_one("SELECT 1 AS x FROM dbo.ConciliacionesTesoreria WHERE Medio=? AND IdMovimiento=?", (c["medio"], c["mov"])):
            return None  # ya conciliado a mano: la propagación de esa conciliación se ocupa
        _, _, importe = _contacto_fecha_importe_mov(c["medio"], c["mov"])
        if importe is None:
            return None
        if c["numero"] and not medio["numero"]:
            execute_write("UPDATE dbo.OrdenesPago_Medios SET NumeroValor=? WHERE IdMedio=?", (c["numero"], medio["idMedio"]))
        tesoreria.aplicar_conciliacion(c["medio"], c["mov"], c["contacto"], abs(float(importe)), usuario)
    return {"idMovimiento": c["mov"], "idMedio": medio["idMedio"]}


def _contacto_fecha_importe_mov(medio: str, id_movimiento: int):
    from src.features.aplicaciones_pago.sugerencia import _contacto_fecha_importe

    return _contacto_fecha_importe(medio, id_movimiento)
