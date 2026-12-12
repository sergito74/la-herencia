"""056 T010: reglas de la propagación de pagos. Funciones puras: reciben los datos ya leídos y devuelven una decisión;
no leen ni escriben la base (las lecturas están en `eventos.py`).

Orden de las reglas (spec FR-006/007/018/019, research R3/R4):
1. Lo que no se propaga solo: pago ya imputado, contactos excluidos (consignatarios, pastaje, Complemento B, canjes,
   socios, aseguradoras con dos cuentas), período cerrado de la cuenta (≤ Corte de `RevisionFichas`).
2. Orden de pago: el medio que coincide al centavo (por número de valor si hay; si no, por importe) y una sola
   candidata. Imputa a las facturas de la orden con el reparto del neto de 046 (`reparto_neto`).
3. Proveedor con resumen propio: se propone, no se aplica (el resumen del proveedor manda).
4. Sin orden: facturas vencidas más viejas primero (`dbo.[Vencimiento Compras]`), solo si el pago cubre exacto lo
   que imputa; nunca recalcula imputaciones anteriores.
5. Moneda distinta entre pago y factura: se propone (ND/NC por diferencia de cambio), nunca se crea sola.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

CENTAVO = Decimal("0.01")

EXCLUSIONES = {
    "consignatario": "Consignatario: la liquidación se compensa entre cuentas, se imputa a mano",
    "pastaje": "Pastaje: se compensa entre cuentas, sin banco",
    "complemento-b": "Complemento B: efectivo cobrado, se imputa a mano",
    "canje": "Canje o liquidación de granos: sigue el contrato o el resumen del proveedor",
    "socio": "Cuenta de socio: no es deuda de la empresa, se revisa aparte",
    "aseguradora-multiple": "Aseguradora con más de una cuenta (empresa o socios): indicar a cuál corresponde",
}


def centavos(v) -> Decimal:
    return Decimal(str(v)).quantize(CENTAVO, ROUND_HALF_UP)


@dataclass
class Medio:
    id_medio: int
    id_orden: int
    importe: Decimal
    numero_valor: str | None = None
    acreditado: bool = False
    fecha_orden: date | None = None


@dataclass
class Factura:
    id_compra: int
    saldo: Decimal
    vencimiento: date | None
    fecha: date | None = None
    moneda: str = "Pesos"


@dataclass
class Contexto:
    importe: Decimal
    fecha: date
    moneda: str = "Pesos"
    numero_valor: str | None = None
    categoria: str | None = None            # clave de EXCLUSIONES, si el contacto es de esas cuentas
    corte: date | None = None               # Corte de RevisionFichas si la cuenta está cerrada
    resumen_propio: bool = False
    ya_imputado: bool = False
    medios: list[Medio] = field(default_factory=list)                  # medios impagos de órdenes del proveedor
    reparto_orden: dict[int, list[tuple[int, Decimal]]] = field(default_factory=dict)  # id_orden → (id_compra, importe)
    facturas: list[Factura] = field(default_factory=list)              # facturas con saldo del proveedor
    es_banco: bool = False                  # comisiones: el banco debita a principio de mes y factura a fin de mes
    deuda_cuenta: Decimal | None = None     # lo que la cuenta debe antes de este pago (vista de saldos)
    retenciones: list[Decimal] = field(default_factory=list)  # certificados del proveedor de fechas cercanas al pago


@dataclass
class Decision:
    accion: str                    # 'aplicar' | 'proponer' | 'pendiente' | 'nada' (no hay nada que hacer ni decidir)
    motivo: str | None = None
    imputaciones: list[tuple[int, Decimal]] = field(default_factory=list)
    id_orden: int | None = None
    id_medio: int | None = None
    otros_medios: list[tuple[int, int]] = field(default_factory=list)  # pago agrupado: (id_orden, id_medio) restantes


def _pendiente(motivo: str) -> Decision:
    return Decision("pendiente", motivo)


def en_periodo_cerrado(fecha: date | None, corte: date | None) -> bool:
    return bool(corte and fecha and fecha <= corte)


def elegir_medio(ctx: Contexto) -> Medio | str | None:
    """El medio impago que este movimiento paga; 'ambiguo' si hay más de uno; None si ninguno."""
    # una orden emitida después del débito no puede ser la que se pagó
    libres = [m for m in ctx.medios if not m.acreditado and not (m.fecha_orden and ctx.fecha and m.fecha_orden > ctx.fecha)]
    if ctx.numero_valor:
        por_numero = [m for m in libres if m.numero_valor and m.numero_valor == ctx.numero_valor]
        if por_numero:
            libres = por_numero
    candidatos = [m for m in libres if centavos(m.importe) == centavos(ctx.importe)]
    if len(candidatos) > 1:
        return "ambiguo"
    return candidatos[0] if candidatos else None


MAX_MEDIOS_AGRUPADOS = 4


def combinacion_unica(ctx: Contexto) -> list[Medio] | None:
    """Pago agrupado: un débito que paga varios medios impagos juntos. Solo si hay exactamente una combinación (de 2 a 4
    medios) que suma el importe al centavo; si hay más de una o ninguna, no se adivina."""
    from itertools import combinations

    libres = [m for m in ctx.medios if not m.acreditado and not (m.fecha_orden and ctx.fecha and m.fecha_orden > ctx.fecha)]
    objetivo = centavos(ctx.importe)
    halladas = [list(c) for n in range(2, min(MAX_MEDIOS_AGRUPADOS, len(libres)) + 1)
                for c in combinations(libres, n) if sum(centavos(m.importe) for m in c) == objetivo]
    return halladas[0] if len(halladas) == 1 else None


# Solo para avisar (nunca para aplicar): un débito tan cerca de un medio de orden es casi seguro ese pago, con el
# importe de la orden mal cargado por centavos; se muestra la diferencia en vez de imputarlo a otras facturas.
AVISO_CERCANO = Decimal("10.00")


def medio_cercano(ctx: Contexto) -> Medio | None:
    cerca = [m for m in ctx.medios if not m.acreditado
             and Decimal(0) < abs(centavos(m.importe) - centavos(ctx.importe)) <= AVISO_CERCANO]
    return cerca[0] if len(cerca) == 1 else None


def imputar_vencidas(importe: Decimal, facturas: list[Factura]) -> list[tuple[int, Decimal]] | None:
    """Vencidas más viejas primero; None si el pago supera la deuda (anticipo: no se adivina)."""
    restante = centavos(importe)
    orden = sorted(facturas, key=lambda f: (f.vencimiento or f.fecha or date.max, f.id_compra))
    out = []
    for f in orden:
        if restante <= 0:
            break
        parte = min(centavos(f.saldo), restante)
        if parte > 0:
            out.append((f.id_compra, parte))
            restante -= parte
    return out if restante == 0 else None


DIAS_FACTURA_POSTERIOR = 31  # solo bancos: debitan la comisión a principio de mes y la facturan a fin de mes
MESES_FACTURA_VIEJA = 12     # sin orden de pago, un pago contra una factura de más de un año antes no se adivina


def decidir(ctx: Contexto) -> Decision:
    # un pago no cancela facturas emitidas mucho después (ej. débito de 2024 contra la factura del banco de 2026)
    # un pago no cancela facturas emitidas después (sería un anticipo), salvo la comisión mensual del banco
    if ctx.fecha:
        limite = ctx.fecha + timedelta(days=DIAS_FACTURA_POSTERIOR if ctx.es_banco else 0)
        ctx.facturas = [f for f in ctx.facturas if not (f.fecha and f.fecha > limite)]
    if ctx.ya_imputado:
        if ctx.categoria or en_periodo_cerrado(ctx.fecha, ctx.corte):
            return Decision("nada", "El pago ya está imputado a facturas")
        # la cuenta corriente ya está bien: solo falta enlazar el pago con su orden (sin imputar de nuevo)
        medio = elegir_medio(ctx)
        if isinstance(medio, Medio):
            return Decision("aplicar", None, [], medio.id_orden, medio.id_medio)
        grupo = combinacion_unica(ctx) if medio is None else None
        if grupo:
            return Decision("aplicar", None, [], grupo[0].id_orden, grupo[0].id_medio,
                            [(m.id_orden, m.id_medio) for m in grupo[1:]])
        return Decision("nada", "El pago ya está imputado a facturas")
    if ctx.categoria:
        return Decision("nada", EXCLUSIONES.get(ctx.categoria, "Cuenta excluida de la imputación automática"))
    if en_periodo_cerrado(ctx.fecha, ctx.corte):
        return _pendiente("La cuenta está cerrada a esa fecha: confirmar antes de modificarla")

    if ctx.resumen_propio:  # el resumen o portal del proveedor manda, haya orden de pago o no
        return Decision("proponer", "El proveedor tiene resumen propio: imputar según su resumen",
                        imputar_vencidas(ctx.importe, ctx.facturas) or [])
    medio = elegir_medio(ctx)
    if medio == "ambiguo":
        return _pendiente("Hay más de una orden de pago posible por ese importe: indicar cuál se pagó")
    grupo = [medio] if isinstance(medio, Medio) else (combinacion_unica(ctx) if medio is None else None)
    if grupo:
        imputaciones = [i for m in grupo for i in _parte_del_medio(ctx.reparto_orden.get(m.id_orden, []), ctx, m)]
        dolares = {f.id_compra for f in ctx.facturas if f.moneda != ctx.moneda}
        if any(c in dolares for c, _ in imputaciones):
            return Decision("proponer", "La orden paga facturas en otra moneda: revisar la diferencia de cambio (ND/NC)",
                            imputaciones)
        return Decision("aplicar", None, imputaciones, grupo[0].id_orden, grupo[0].id_medio,
                        [(m.id_orden, m.id_medio) for m in grupo[1:]])
    cercano = medio_cercano(ctx)
    if cercano:
        dif = centavos(ctx.importe) - centavos(cercano.importe)
        return _pendiente(f"Difiere en ${dif:+.2f} de una orden de pago del proveedor: confirmar cuál es (no se cuadra)")

    if not ctx.facturas:  # nada que imputar: el pago ya figura en la cuenta (ej. AFIP, que se imputa en Impuestos)
        return Decision("nada", "El proveedor no tiene facturas pendientes")
    if any(f.moneda != ctx.moneda for f in ctx.facturas):
        return Decision("proponer", "Facturas en otra moneda: revisar la diferencia de cambio (ND/NC)",
                        imputar_vencidas(ctx.importe, [f for f in ctx.facturas if f.moneda == ctx.moneda]) or [])
    con_retencion = factura_con_retencion(ctx)
    if con_retencion:  # pago neto de retención: la factura que cierra al centavo con el certificado
        return Decision("proponer", "El pago más la retención del certificado cancela la factura: confirmar",
                        [(con_retencion.id_compra, centavos(ctx.importe))])
    imputaciones = imputar_vencidas(ctx.importe, ctx.facturas)
    if imputaciones is None:
        return _pendiente("El pago supera la deuda pendiente: puede ser un anticipo, imputar a mano")
    pendiente_facturas = sum((f.saldo for f in ctx.facturas), Decimal(0))
    if ctx.deuda_cuenta is not None and pendiente_facturas > ctx.deuda_cuenta + Decimal("1"):
        # la cuenta debe menos que sus facturas abiertas: hay notas de crédito o pagos sin imputar
        return Decision("proponer", "La cuenta tiene notas de crédito o pagos sin imputar: imputar según el resumen",
                        imputaciones)
    usadas = {i for i, _ in imputaciones}
    if any(en_periodo_cerrado(f.vencimiento or f.fecha, ctx.corte) for f in ctx.facturas if f.id_compra in usadas):
        return _pendiente("Toca facturas del período cerrado de la cuenta: confirmar")
    viejas = ctx.fecha - timedelta(days=365 * MESES_FACTURA_VIEJA // 12)
    if any(f.fecha and f.fecha < viejas for f in ctx.facturas if f.id_compra in usadas):
        return Decision("proponer", "El pago iría a una factura de más de un año antes: confirmar cuál paga", imputaciones)
    saldos = {f.id_compra: centavos(f.saldo) for f in ctx.facturas}
    parcial = any(centavos(x) != saldos.get(c) for c, x in imputaciones)
    if parcial and not ctx.es_banco:  # cierre al centavo: un pago parcial sin documento que lo explique no se adivina
        return Decision("proponer", "El pago no coincide con el saldo de las facturas: confirmar la imputación", imputaciones)
    return Decision("aplicar", None, imputaciones)


def factura_con_retencion(ctx: Contexto) -> Factura | None:
    """Única factura cuyo saldo es exactamente el pago más una retención cercana (solo si el pago solo no la cierra)."""
    if not ctx.retenciones or any(centavos(f.saldo) == centavos(ctx.importe) for f in ctx.facturas):
        return None
    cand = [f for f in ctx.facturas if f.moneda == ctx.moneda
            and any(centavos(f.saldo) == centavos(ctx.importe) + centavos(r) for r in ctx.retenciones)]
    return cand[0] if len(cand) == 1 else None


def _parte_del_medio(reparto: list[tuple[int, Decimal]], ctx: Contexto, medio: Medio) -> list[tuple[int, Decimal]]:
    """Del reparto del neto de la orden, la porción que cubre este medio: las facturas de la orden en su orden de carga,
    descontando lo que ya cubrieron los medios acreditados antes (los medios se acreditan en cualquier orden)."""
    ya = sum((centavos(m.importe) for m in ctx.medios if m.id_orden == medio.id_orden and m.acreditado), Decimal(0))
    restante, out = centavos(medio.importe), []
    for id_compra, importe in reparto:
        importe = centavos(importe)
        consumido = min(importe, ya)
        ya -= consumido
        libre = importe - consumido
        parte = min(libre, restante)
        if parte > 0:
            out.append((id_compra, parte))
            restante -= parte
    return out
