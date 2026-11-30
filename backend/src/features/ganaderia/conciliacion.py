"""Conciliación entre resultado ganadero y flujo neto del centro Ganadería (052 E2, FR-023, T078).

Método indirecto por ejercicio contable (abril–marzo), siguiendo research R15 y la revisión contable/financiera (07/10):
  Resultado ganadero (resultado operativo del ejercicio, con valuación confirmada si existe)
  − Diferencia de inventario (revierte la variación del stock de hacienda, sin caja)
  + Forraje propio y reservas consumidas (revierte costos de cultivos propios y silos consumidos, sin caja)
  + Amortización de pasturas (revierte cuotas anuales y bajas anticipadas de pasturas, sin caja)
  − Δ Créditos por ventas de hacienda y pastaje (cierre menos inicio)
  + Δ Deudas impagas con proveedores de Ganadería (cierre menos inicio, según pagos efectivos y NC vinculadas)
  = Flujo neto ganadero esperado

Se compara contra el flujo neto real del centro Ganadería (`flujo_caja`, reparto aproximado, T040).
La diferencia queda siempre visible y sin ajuste (`aproximado: True`), junto con los avisos estructurales.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from src.db.connection import fetch_all
from src.features.cotizaciones.dolar_gestion import sql_tc_pesos, tc_pesos_cache
from src.features.ganaderia import costos, fechas, periodos, resultado

CENTRO_GANADERIA = "Ganaderia"
_RUBROS_AMORTIZACION_PASTURA = frozenset({"Amortización pasturas", "Baja de pastura"})

# TEC-026: solo documentos propios de hacienda y pastaje generan o ajustan el crédito ganadero.
# Documentos ajenos (Venta Granos, Compras, Impuestos, Alquileres, etc.) nunca alteran el crédito ganadero.
_ORIGENES_DOC_GANADERIA = frozenset({"Venta Hacienda", "Pastaje", "Ret. Ventas Hacienda"})
_TIPOS_DOC_GANADERIA = frozenset({"VentaHacienda", "Venta Hacienda", "Pastaje"})
_ORIGEN_CONCILIACION_TESORERIA = "Conciliación Tesorería"
_MEDIO_DE_ORIGEN = {
    "Banco Nacion": "bna",
    "Galicia": "galicia",
    "Pagos efectivo": "efectivo",
    "Cobros Valores Recibidos": "valores-recibidos",
    "Pagos Valores Recibidos": "valores-recibidos",
    "Mercado Pago": "mercado-libre",
}


def _f(v) -> float:
    return float(v) if v is not None else 0.0


def _r(v: float) -> float:
    x = round(_f(v), 2)
    return 0.0 if x == 0 else x


def parsear_ejercicio(valor: str | int | None, hoy: date | None = None) -> int:
    """Acepta año de inicio ('2024' / 2024) o etiqueta ('2024/25', '2024/2025'); None = ejercicio actual."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return periodos.anio_inicio(hoy or date.today(), "ejercicio")
    if isinstance(valor, bool):
        raise ValueError("Ejercicio inválido")
    if isinstance(valor, int):
        anio = valor
    else:
        texto = valor.strip()
        if "/" in texto:
            partes = texto.split("/")
            if len(partes) != 2 or not partes[0].isdigit() or not partes[1].isdigit():
                raise ValueError("Ejercicio inválido")
            anio = int(partes[0])
            if partes[1] not in (str(anio + 1)[-2:], str(anio + 1)):
                raise ValueError("Ejercicio inválido")
        elif texto.isdigit():
            anio = int(texto)
        else:
            raise ValueError("Ejercicio inválido")
    if not 2000 <= anio <= 2100:
        raise ValueError("Ejercicio inválido")
    return anio


def desglosar_forrajes(items_forrajes: list[dict], anio: int, moneda: str = "ARS") -> dict[str, float]:
    """Función pura: separa los costos de `costos.forrajes` del ejercicio en amortización de pasturas y
    forraje propio / reservas consumidas. Excluye las ventas de cultivos ganaderos (`grupo == 'Ventas'`)."""
    clave = "usd" if moneda == "USD" else "pesos"
    forraje_y_reservas = 0.0
    amortizacion_pasturas = 0.0
    for fo in items_forrajes:
        if fo.get("periodo") != anio:
            continue
        if fo.get("grupo", "Alimentacion") == "Ventas":
            continue
        importe = _f(fo.get(clave))
        if fo.get("rubro") in _RUBROS_AMORTIZACION_PASTURA:
            amortizacion_pasturas += importe
        else:
            forraje_y_reservas += importe
    return {
        "forrajeYReservas": round(forraje_y_reservas, 2),
        "amortizacionPasturas": round(amortizacion_pasturas, 2),
    }


def saldo_creditos_ganaderia_al(
    filas: list[dict],
    fecha_corte: date,
    moneda: str = "ARS",
    *,
    aplicaciones_mov: dict[tuple[str, int], dict[str, float]] | None = None,
    aplicaciones_conc: dict[int, dict[str, float]] | None = None,
    desde_exclusivo: date | None = None,
) -> dict:
    """Función pura (TEC-026): crédito ganadero al cierre de `fecha_corte` (inclusive) para una cuenta.

    Reglas:
    - Solo entran documentos de hacienda y pastaje (`Venta Hacienda`, `Pastaje`, `Ret. Ventas Hacienda`).
    - Los movimientos de cobro/tesorería solo entran en la proporción con aplicación demostrable a esos
      documentos (`AplicacionesPago` o `ConciliacionesTesoreria`); los movimientos ajenos (p. ej.
      `Venta Granos` o cobros aplicados a granos) no alteran el crédito ganadero.
    - Los cobros sin vínculo demostrable (`neto < 0` con remanente sin aplicar) nunca se adivinan:
      quedan fuera del saldo y se contabilizan en `sinVinculo` para informarlos como limitación visible
      (filtrados a `(desde_exclusivo, fecha_corte]` cuando se indica `desde_exclusivo`).
    """
    saldo = 0.0
    sin_vinculo_n = 0
    sin_vinculo_imp = 0.0
    prev_saldo_usd = 0.0

    for f in filas:
        dia = fechas.normalizar_fecha(f.get("fecha"))
        saldo_usd_actual = f.get("saldoDolares")
        neto_ars = _f(f.get("creditoPesos")) - _f(f.get("deudaPesos"))
        if f.get("creditoDolares") is not None or f.get("deudaDolares") is not None:
            neto_usd: float | None = _f(f.get("creditoDolares")) - _f(f.get("deudaDolares"))
        elif saldo_usd_actual is not None:
            neto_usd = _f(saldo_usd_actual) - prev_saldo_usd
        else:
            neto_usd = None
        if saldo_usd_actual is not None:
            prev_saldo_usd = _f(saldo_usd_actual)

        if dia is None or dia > fecha_corte:
            continue

        origen = f.get("origenTipo")
        id_origen = f.get("idOrigen")
        if moneda == "USD":
            if neto_usd is not None:
                neto = neto_usd
            elif abs(neto_ars) >= 0.005:
                tc = tc_pesos_cache(dia)
                neto = (neto_ars / tc) if tc else 0.0
            else:
                neto = 0.0
        else:
            neto = neto_ars

        if origen in _ORIGENES_DOC_GANADERIA:
            saldo += neto
            continue

        if origen == _ORIGEN_CONCILIACION_TESORERIA and id_origen is not None:
            ap = (aplicaciones_conc or {}).get(int(id_origen))
        elif origen in _MEDIO_DE_ORIGEN and id_origen is not None:
            ap = (aplicaciones_mov or {}).get((_MEDIO_DE_ORIGEN[origen], int(id_origen)))
        else:
            # Documento ajeno a Ganadería (Venta Granos, Compras, Impuestos, Alquileres, etc.): excluido.
            continue

        monto_abs_ars = abs(neto_ars)
        if monto_abs_ars < 0.005:
            continue

        ap_gan = max(_f((ap or {}).get("ganaderia")), 0.0)
        ap_otros = max(_f((ap or {}).get("otros")), 0.0)
        if ap_gan > 0.005:
            fraccion_gan = min(ap_gan / monto_abs_ars, 1.0)
            saldo += neto * fraccion_gan

        # Cobros sin aplicación demostrable (movimientos que reducirían créditos: neto_ars < 0): no se adivinan.
        if neto_ars < -0.005 and (desde_exclusivo is None or dia > desde_exclusivo):
            sin_aplicar_ars = max(monto_abs_ars - ap_gan - ap_otros, 0.0)
            if sin_aplicar_ars > 0.01:
                sin_vinculo_n += 1
                fraccion_sin = min(sin_aplicar_ars / monto_abs_ars, 1.0)
                sin_vinculo_imp += abs(neto) * fraccion_sin

    return {
        "saldo": _r(saldo),
        "sinVinculo": {"cantidad": sin_vinculo_n, "importe": _r(sin_vinculo_imp)},
    }


def saldo_deudas_impagas_al(
    compras_filas: list[dict],
    cuotas_por_compra: dict[int, list[dict]],
    fecha_corte: date,
    moneda: str = "ARS",
    *,
    pagos_por_compra: dict[int, list[dict]] | None = None,
    ncs_por_compra: dict[int, list[dict]] | None = None,
) -> dict:
    """Función pura (TEC-027, Sergio 30/11/2026): deuda real impaga con proveedores de Ganadería a `fecha_corte`.

    Reglas:
    - Incluye toda compra imputada a Ganadería emitida en fecha <= `fecha_corte`, estén o no vencidas sus cuotas.
    - Descuenta únicamente pagos aplicados con fecha efectiva <= `fecha_corte` y notas de crédito verificables
      vinculadas con fecha <= `fecha_corte` (jamás usa la fecha de vencimiento como fecha de pago).
    - Conserva moneda (`ARS`/`USD`) y proporcionalidad por centro: la fracción impaga del comprobante
      `max(0, 1 - (pagos + NC) / totalDocArs)` se aplica sobre la porción imputada a Ganadería (`pesos` o `usd`).
    - Conserva `[Vencimiento Compras]` exclusivamente para el desglose (`vencido`, `aVencer`, `sinVencimiento`),
      imputando lo cancelado en orden cronológico de vencimiento.
    """
    clave = "usd" if moneda == "USD" else "pesos"
    pagos_map = pagos_por_compra or {}
    ncs_map = ncs_por_compra or {}

    # Notas de crédito ya aplicadas contra su factura vinculada: no se descuentan dos veces si además figuran en filas.
    ids_nc_aplicadas: set[int] = set()
    for lista_nc in ncs_map.values():
        for nc in lista_nc:
            if nc.get("idCompraNc") is not None:
                ids_nc_aplicadas.add(int(nc["idCompraNc"]))

    # Agrupar por comprobante (una factura puede tener varios renglones imputados a Ganadería).
    agrupadas: dict[int, dict] = {}
    for fila in compras_filas:
        emision = fechas.normalizar_fecha(fila.get("fecha"))
        if emision is None or emision > fecha_corte:
            continue
        id_compra = int(fila["idCompra"])
        rec = agrupadas.get(id_compra)
        if rec is None:
            rec = {
                "fecha": emision,
                "pesos": 0.0,
                "usd": 0.0,
                "totalDocArs": _f(fila.get("totalDocArs")),
            }
            agrupadas[id_compra] = rec
        rec["pesos"] += _f(fila.get("pesos"))
        rec["usd"] += _f(fila.get("usd"))
        if rec["totalDocArs"] <= 0 and _f(fila.get("totalDocArs")) > 0:
            rec["totalDocArs"] = _f(fila.get("totalDocArs"))

    total = 0.0
    vencido = 0.0
    a_vencer = 0.0
    sin_vencimiento = 0.0

    for id_compra, comp in agrupadas.items():
        gan_ars = comp["pesos"]
        gan_mon = comp[clave]
        if abs(gan_ars) < 0.005 and abs(gan_mon) < 0.0001:
            continue
        if id_compra in ids_nc_aplicadas and gan_ars < 0:
            continue

        total_doc = comp["totalDocArs"] if comp["totalDocArs"] > 0 else abs(gan_ars)
        pagos_ars = sum(
            abs(_f(p.get("importeArs")))
            for p in pagos_map.get(id_compra, ())
            if (dp := fechas.normalizar_fecha(p.get("fecha"))) is not None and dp <= fecha_corte
        )
        ncs_ars = sum(
            abs(_f(nc.get("importeArs")))
            for nc in ncs_map.get(id_compra, ())
            if (dnc := fechas.normalizar_fecha(nc.get("fecha"))) is not None and dnc <= fecha_corte
        )
        cancelado_ars = pagos_ars + ncs_ars
        fraccion_impaga = max(0.0, min(1.0, 1.0 - (cancelado_ars / total_doc))) if total_doc > 0 else 0.0
        impago_mon = gan_mon * fraccion_impaga
        if abs(impago_mon) < 1e-9:
            continue
        total += impago_mon

        # Desglose por vencimiento (solo informativo: nunca decide si la cuota está paga).
        cuotas = cuotas_por_compra.get(id_compra) or []
        validas = sorted(
            (
                (fv, q.get("importe"))
                for q in cuotas
                if (fv := fechas.normalizar_fecha(q.get("fechaVto"))) is not None
            ),
            key=lambda x: x[0],
        )
        if not validas:
            sin_vencimiento += impago_mon
            continue

        if all(imp is not None for _, imp in validas):
            pesos_q = [abs(_f(imp)) for _, imp in validas]
            suma_q = sum(pesos_q)
        else:
            pesos_q = []
            suma_q = 0.0
        if suma_q > 0:
            montos_q = [total_doc * (p / suma_q) for p in pesos_q]
        else:
            montos_q = [total_doc / len(validas)] * len(validas)

        rem_cancelado = min(cancelado_ars, total_doc)
        for (fv, _), monto_q in zip(validas, montos_q):
            cubierto = min(rem_cancelado, monto_q)
            rem_cancelado -= cubierto
            impago_q = monto_q - cubierto
            if impago_q <= 1e-9:
                continue
            parte_mon = gan_mon * (impago_q / total_doc)
            if fv <= fecha_corte:
                vencido += parte_mon
            else:
                a_vencer += parte_mon

    return {
        "saldo": _r(total),
        "desglose": {
            "vencido": _r(vencido),
            "aVencer": _r(a_vencer),
            "sinVencimiento": _r(sin_vencimiento),
        },
    }


def construir_conciliacion(
    *,
    anio: int,
    moneda: str,
    resultado_ganadero: float,
    diferencia_inventario: float,
    forraje_y_reservas: float,
    amortizacion_pasturas: float,
    creditos_inicio: float,
    creditos_cierre: float,
    deudas_inicio: float,
    deudas_cierre: float,
    flujo_centro: float,
    estado_valuacion: str = "estimada",
    avisos_extra: list[str] | None = None,
    desglose_deudas: dict | None = None,
) -> dict:
    """Función pura: arma el cuadro de conciliación resultado ↔ flujo sin ajustes ocultos (FR-023, R15).

    Invariante contable:
      flujoEsperado == round(sum(p["importe"] for p in partidas), 2)
      diferencia    == round(flujoEsperado - flujoCentro, 2)
    """
    desde, hasta = periodos.rango(anio, "ejercicio")
    origen_resultado = {
        "confirmada": "Resultado operativo del ejercicio (valuación al cierre confirmada)",
        "estimada": "Resultado operativo del ejercicio (valuación al cierre estimada)",
        "sin_stock": "Resultado operativo del ejercicio (sin variación de inventario)",
    }.get(estado_valuacion, "Resultado operativo del ejercicio")

    delta_creditos = _r(_f(creditos_cierre) - _f(creditos_inicio))
    delta_deudas = _r(_f(deudas_cierre) - _f(deudas_inicio))

    partidas = [
        {
            "concepto": "Resultado ganadero",
            "importe": _r(resultado_ganadero),
            "origen": origen_resultado,
        },
        {
            "concepto": "Diferencia de inventario",
            "importe": _r(-_f(diferencia_inventario)),
            "origen": ("Sin stock de hacienda valuado en el ejercicio"
                       if estado_valuacion == "sin_stock"
                       else "Partida sin caja: revierte la variación del stock de hacienda"),
        },
        {
            "concepto": "Forraje propio y reservas consumidas",
            "importe": _r(forraje_y_reservas),
            "origen": "Partida sin caja: forrajes propios y consumo de reservas imputados a costo",
        },
        {
            "concepto": "Amortización de pasturas",
            "importe": _r(amortizacion_pasturas),
            "origen": "Partida sin caja: cuotas de amortización y bajas anticipadas de pasturas",
        },
        {
            "concepto": "Variación de créditos (ventas y pastaje)",
            "importe": _r(-delta_creditos),
            "origen": "Documentos de ventas de hacienda y pastaje con sus cobros vinculados (cierre menos inicio)",
        },
        {
            "concepto": "Variación de deudas con proveedores de Ganadería",
            "importe": _r(delta_deudas),
            "origen": "Saldo impago de compras de Ganadería a cada corte según pagos aplicados y notas de crédito vinculadas (cierre menos inicio)",
        },
    ]

    flujo_esperado = _r(sum(p["importe"] for p in partidas))
    flujo_centro_red = _r(flujo_centro)
    diferencia = _r(flujo_esperado - flujo_centro_red)

    avisos = [
        "El flujo del centro Ganadería surge de un reparto aproximado de cobros y pagos; la diferencia se muestra sin ajuste.",
        "El resultado ganadero es neto de IVA, mientras que los cobros y pagos bancarios incluyen IVA y retenciones.",
    ]
    if estado_valuacion == "sin_stock":
        avisos.append("Sin stock de hacienda valuado en el ejercicio: el resultado no incluye variación de inventario.")
    elif estado_valuacion == "estimada":
        avisos.append("El cierre usa valuación estimada (todavía no confirmada).")
    if moneda == "USD":
        avisos.append("El resultado convierte a dólares con BNA comprador divisa del día hábil anterior y el flujo de caja usa BNA vendedor divisa del día.")
    if avisos_extra:
        for texto in avisos_extra:
            if texto and texto not in avisos:
                avisos.append(texto)

    salida = {
        "ejercicio": periodos.etiqueta(anio),
        "anio": anio,
        "desde": desde.isoformat(),
        "hasta": hasta.isoformat(),
        "moneda": moneda,
        "valuacion": estado_valuacion,
        "partidas": partidas,
        "flujoEsperado": flujo_esperado,
        "flujoCentro": flujo_centro_red,
        "diferencia": diferencia,
        "aproximado": True,
        "avisos": avisos,
    }
    if desglose_deudas is not None:
        salida["desgloseDeudas"] = desglose_deudas
    return salida


def _normalizar_tipo_doc(tipo: str | None) -> str | None:
    if tipo is None:
        return None
    limpio = str(tipo).strip()
    if limpio in ("Venta Hacienda", "VentaHacienda"):
        return "VentaHacienda"
    if limpio == "Pastaje":
        return "Pastaje"
    return limpio or None


def _cargar_aplicaciones_cobros(
    cuentas: dict[int, dict],
    corte_cierre: date,
) -> tuple[dict[tuple[str, int], dict[str, float]], dict[int, dict[str, float]]]:
    """Lee vínculos reales de `AplicacionesPago` y `ConciliacionesTesoreria` solo si existen movimientos
    de cobro/tesorería hasta `corte_cierre` en las cuentas analizadas (TEC-026)."""
    movs_por_medio: dict[str, set[int]] = defaultdict(set)
    ids_conc: set[int] = set()
    for cuenta in cuentas.values():
        for f in cuenta.get("filas") or []:
            dia = fechas.normalizar_fecha(f.get("fecha"))
            if dia is None or dia > corte_cierre:
                continue
            origen = f.get("origenTipo")
            id_origen = f.get("idOrigen")
            if id_origen is None:
                continue
            if origen == _ORIGEN_CONCILIACION_TESORERIA:
                ids_conc.add(int(id_origen))
            elif origen in _MEDIO_DE_ORIGEN:
                movs_por_medio[_MEDIO_DE_ORIGEN[origen]].add(int(id_origen))

    if not movs_por_medio and not ids_conc:
        return {}, {}

    ap_mov: dict[tuple[str, int], dict[str, float]] = defaultdict(lambda: {"ganaderia": 0.0, "otros": 0.0})
    ap_conc: dict[int, dict[str, float]] = defaultdict(lambda: {"ganaderia": 0.0, "otros": 0.0})
    pares_vistos: set[tuple[str, int, str, int]] = set()

    for medio, ids_set in sorted(movs_por_medio.items()):
        ids_lista = sorted(ids_set)
        for i in range(0, len(ids_lista), 900):
            lote = ids_lista[i:i + 900]
            marcas = ",".join("?" for _ in lote)
            filas_ap = fetch_all(
                f"SELECT OrigenMovimiento AS origen, IdMovimientoOrigen AS idMovimiento, "
                f"TipoDocumento AS tipoDocumento, IdDocumentoAplicado AS idDocumento, ImporteAplicado AS importe "
                f"FROM dbo.AplicacionesPago "
                f"WHERE Anulada = 0 AND OrigenMovimiento = ? AND IdMovimientoOrigen IN ({marcas})",
                (medio, *lote),
            )
            for r in filas_ap:
                tipo = _normalizar_tipo_doc(r.get("tipoDocumento"))
                id_doc = r.get("idDocumento")
                if not tipo or id_doc is None:
                    continue
                clave_mov = (str(r["origen"]).strip().lower(), int(r["idMovimiento"]))
                pares_vistos.add((clave_mov[0], clave_mov[1], tipo, int(id_doc)))
                bucket = "ganaderia" if tipo in _TIPOS_DOC_GANADERIA else "otros"
                ap_mov[clave_mov][bucket] += abs(_f(r.get("importe")))

    if ids_conc:
        ids_lista = sorted(ids_conc)
        for i in range(0, len(ids_lista), 900):
            lote = ids_lista[i:i + 900]
            marcas = ",".join("?" for _ in lote)
            filas_ct = fetch_all(
                f"SELECT IdConciliacion AS idConciliacion, TipoOrigenDocumento AS tipoDocumento, "
                f"IdOrigenDocumento AS idDocumento, Importe AS importe "
                f"FROM dbo.ConciliacionesTesoreria WHERE IdConciliacion IN ({marcas})",
                tuple(lote),
            )
            for r in filas_ct:
                tipo = _normalizar_tipo_doc(r.get("tipoDocumento"))
                id_doc = r.get("idDocumento")
                if not tipo or id_doc is None:
                    continue
                bucket = "ganaderia" if tipo in _TIPOS_DOC_GANADERIA else "otros"
                ap_conc[int(r["idConciliacion"])][bucket] += abs(_f(r.get("importe")))

    for medio, ids_set in sorted(movs_por_medio.items()):
        ids_lista = sorted(ids_set)
        for i in range(0, len(ids_lista), 900):
            lote = ids_lista[i:i + 900]
            marcas = ",".join("?" for _ in lote)
            filas_ct = fetch_all(
                f"SELECT IdConciliacion AS idConciliacion, Medio AS medio, IdMovimiento AS idMovimiento, "
                f"TipoOrigenDocumento AS tipoDocumento, IdOrigenDocumento AS idDocumento, Importe AS importe "
                f"FROM dbo.ConciliacionesTesoreria "
                f"WHERE Medio = ? AND IdMovimiento IN ({marcas}) "
                f"AND TipoOrigenDocumento IS NOT NULL AND IdOrigenDocumento IS NOT NULL",
                (medio, *lote),
            )
            for r in filas_ct:
                if int(r["idConciliacion"]) in ids_conc:
                    continue  # ya representado como fila propia 'Conciliación Tesorería' en la cuenta
                tipo = _normalizar_tipo_doc(r.get("tipoDocumento"))
                id_doc = r.get("idDocumento")
                if not tipo or id_doc is None:
                    continue
                clave_mov = (str(r["medio"]).strip().lower(), int(r["idMovimiento"]))
                par = (clave_mov[0], clave_mov[1], tipo, int(id_doc))
                if par in pares_vistos:
                    continue  # ya contado desde AplicacionesPago (sin doble conteo)
                pares_vistos.add(par)
                bucket = "ganaderia" if tipo in _TIPOS_DOC_GANADERIA else "otros"
                ap_mov[clave_mov][bucket] += abs(_f(r.get("importe")))

    return dict(ap_mov), dict(ap_conc)


def _creditos_ganaderia_detalle(corte_inicio: date, corte_cierre: date, moneda: str) -> dict:
    """Saldos ganaderos a cobrar (inicio y cierre) y conteo de cobros sin vínculo del ejercicio (TEC-026)."""
    from src.features.auditoria_cuentas import bimonetaria

    consignatarios = fetch_all(
        "SELECT DISTINCT IdConsignatario AS id FROM dbo.[Venta Hacienda] WHERE IdConsignatario IS NOT NULL"
    )
    pastaje = fetch_all(
        "SELECT DISTINCT IdContactoCliente AS id FROM dbo.ContratosPastaje "
        "WHERE Estado <> 'anulado' AND IdContactoCliente IS NOT NULL"
    )
    ids = sorted({int(r["id"]) for r in consignatarios + pastaje if r.get("id") is not None})
    if not ids:
        return {"inicio": 0.0, "cierre": 0.0, "sinVinculo": {"cantidad": 0, "importe": 0.0}}
    cuentas = bimonetaria.cargar_cuentas(ids)
    ap_mov, ap_conc = _cargar_aplicaciones_cobros(cuentas, corte_cierre)

    inicio = 0.0
    cierre = 0.0
    sin_n = 0
    sin_imp = 0.0
    for c in cuentas.values():
        filas = c.get("filas") or []
        res_ini = saldo_creditos_ganaderia_al(
            filas, corte_inicio, moneda, aplicaciones_mov=ap_mov, aplicaciones_conc=ap_conc
        )
        res_fin = saldo_creditos_ganaderia_al(
            filas, corte_cierre, moneda, aplicaciones_mov=ap_mov, aplicaciones_conc=ap_conc,
            desde_exclusivo=corte_inicio,
        )
        inicio += res_ini["saldo"]
        cierre += res_fin["saldo"]
        sin_n += res_fin["sinVinculo"]["cantidad"]
        sin_imp += res_fin["sinVinculo"]["importe"]

    return {
        "inicio": _r(inicio),
        "cierre": _r(cierre),
        "sinVinculo": {"cantidad": sin_n, "importe": _r(sin_imp)},
    }


def _creditos_ganaderia(corte_inicio: date, corte_cierre: date, moneda: str) -> tuple[float, float]:
    """Saldos totales ganaderos a cobrar (inicio y cierre) de ventas de hacienda y pastaje (TEC-026)."""
    d = _creditos_ganaderia_detalle(corte_inicio, corte_cierre, moneda)
    return d["inicio"], d["cierre"]


def _total_doc_ars(gran_total, moneda: str | None, tc) -> float:
    total = abs(_f(gran_total))
    if moneda == "Dolares" and _f(tc) > 1:
        return round(total * _f(tc), 2)
    return round(total, 2)


def _compras_ganaderia(corte_cierre: date) -> tuple[list[dict], dict[int, list[dict]], dict[int, dict]]:
    """Compras imputadas a Ganadería (mismo universo FR-003 que `costos.compras`) emitidas hasta `corte_cierre`
    (sin filtrar por fecha de vencimiento: incluye vencidas impagas y compras sin cuotas, TEC-027)."""
    _, limite_exclusivo = fechas.rango_consulta(corte_cierre, corte_cierre)
    alcance = fetch_all(
        f"""
        SELECT c.Fecha AS fecha, c.IdDeuda AS idCompra, c.IdContacto AS idContacto,
               c.Moneda AS moneda, c.[Tipo de Cambio] AS tc, t.GranTotal AS granTotal,
               d.IdDetalleCompra AS idDetalle, p.Importe AS pesos,
               CASE WHEN c.Moneda='Dolares' THEN p.Importe / NULLIF(c.[Tipo de Cambio],0)
                    WHEN ISNULL(c.[Ajusta Tipo Cambio],0)=1 THEN 0
                    ELSE p.Importe / NULLIF({sql_tc_pesos('c.Fecha')},0) END AS usd
        FROM dbo.ImputacionPropuestas p
        JOIN dbo.TamizRenglones tz ON tz.IdDetalleCompra = p.IdDetalleCompra AND tz.Vigente = 1 AND tz.Destino = 'Ganaderia'
        JOIN dbo.Det_Compras d ON d.IdDetalleCompra = p.IdDetalleCompra
        JOIN dbo.Compras c ON c.IdDeuda = d.IdCompra
        LEFT JOIN dbo.vw_Cns_Total_Compra t ON t.IdDeuda = c.IdDeuda
        WHERE p.Origen = 'Directo' AND p.Estado = 'Aprobada' AND p.EsGanaderia = 1
          AND p.IdCorrida = (SELECT TOP 1 p2.IdCorrida FROM dbo.ImputacionPropuestas p2
                             WHERE p2.IdDetalleCompra = p.IdDetalleCompra AND p2.Origen = p.Origen AND p2.Estado <> 'Reemplazada'
                             ORDER BY p2.FechaCalculo DESC, p2.IdPropuesta DESC)
          AND c.Fecha < ?
        """,
        (limite_exclusivo,),
    )
    heredado = fetch_all(
        f"""
        SELECT c.Fecha AS fecha, c.IdDeuda AS idCompra, c.IdContacto AS idContacto,
               c.Moneda AS moneda, c.[Tipo de Cambio] AS tc, t.GranTotal AS granTotal,
               d.IdDetalleCompra AS idDetalle,
               {costos._PESOS} AS pesos, {costos._USD} AS usd,
               CASE WHEN EXISTS (SELECT 1 FROM dbo.Det_Compras x WHERE x.IdCompra = c.IdDeuda
                                 AND LOWER(x.[Producto/Servicio]) LIKE '%particular%' AND x.Cantidad * x.[Precio Unitario] < 0)
                    THEN 1 ELSE 0 END AS conParticular
        FROM dbo.Det_Compras d
        JOIN dbo.Compras c ON c.IdDeuda = d.IdCompra
        LEFT JOIN dbo.vw_Cns_Total_Compra t ON t.IdDeuda = c.IdDeuda
        WHERE d.IdCentroCostos = 2 AND NOT {costos._PARTICULAR}
          AND NOT EXISTS (SELECT 1 FROM dbo.TamizRenglones tz WHERE tz.IdDetalleCompra = d.IdDetalleCompra AND tz.Vigente = 1)
          AND NOT EXISTS (SELECT 1 FROM dbo.Map_CultivoResultado m WHERE m.IdDestino = d.IdDestino AND m.Activo = 1)
          AND c.Fecha < ?
        """,
        (limite_exclusivo,),
    )
    if any(h.get("conParticular") for h in heredado):
        from src.features.imputacion.progresivo import factor_particular

        for h in heredado:
            if h.get("conParticular"):
                fac = factor_particular(h["idDetalle"]) or 0.0
                h["pesos"], h["usd"] = _f(h["pesos"]) * fac, _f(h["usd"]) * fac
    for h in heredado:
        h.pop("conParticular", None)

    filas = alcance + heredado
    compras_meta: dict[int, dict] = {}
    for f in filas:
        idc = int(f["idCompra"])
        total_ars = _total_doc_ars(f.get("granTotal"), f.get("moneda"), f.get("tc"))
        f["totalDocArs"] = total_ars
        if idc not in compras_meta:
            compras_meta[idc] = {
                "idContacto": f.get("idContacto"),
                "moneda": f.get("moneda"),
                "tc": f.get("tc"),
                "totalDocArs": total_ars,
                "granTotal": _f(f.get("granTotal")),
            }

    ids = sorted(compras_meta)
    cuotas: dict[int, list[dict]] = defaultdict(list)
    for i in range(0, len(ids), 900):
        lote = ids[i:i + 900]
        marcas = ",".join("?" for _ in lote)
        for v in fetch_all(
            f"SELECT IdCompra AS idCompra, [Fecha de vencimiento] AS fechaVto, Importe AS importe "
            f"FROM dbo.[Vencimiento Compras] WHERE IdCompra IN ({marcas}) ORDER BY [Fecha de vencimiento]",
            tuple(lote),
        ):
            cuotas[int(v["idCompra"])].append(v)
    return filas, dict(cuotas), compras_meta


def _fechas_movimientos_pagos(claves: set[tuple[str, int]]) -> dict[tuple[str, int], date]:
    """Fecha efectiva de cada movimiento vinculado a compras, por medio (TEC-027)."""
    por_medio: dict[str, list[int]] = defaultdict(list)
    for medio, id_mov in claves:
        por_medio[medio].append(id_mov)

    consultas = {
        "bna": ("SELECT IdMovimientoBNA AS id, [Fecha / Hora Mov#] AS fecha FROM dbo.[Movimientos BNA] WHERE IdMovimientoBNA IN ({m})",),
        "galicia": ("SELECT IdMovimiento AS id, Fecha AS fecha FROM dbo.[Movimientos Galicia] WHERE IdMovimiento IN ({m})",),
        "efectivo": ("SELECT IdPagoEfectivo AS id, Fecha AS fecha FROM dbo.vw_PagosEfectivoVigentes WHERE IdPagoEfectivo IN ({m})",),
        "valores-propios": ("SELECT IdValor AS id, [Fecha emision] AS fecha FROM dbo.[Valores propios] WHERE IdValor IN ({m})",),
        "valores-recibidos": ("SELECT IdValor AS id, [Fecha Emision] AS fecha FROM dbo.[Valores Recibidos] WHERE IdValor IN ({m})",),
        "tarjetas": ("SELECT IdLineaConsumo AS id, FechaCompra AS fecha FROM dbo.Tarjetas_Resumenes_Lineas WHERE IdLineaConsumo IN ({m})",),
    }

    fechas_map: dict[tuple[str, int], date] = {}
    for medio, ids_lista in por_medio.items():
        if medio not in consultas:
            continue
        sql_tpl = consultas[medio][0]
        ids_unicos = sorted(set(ids_lista))
        for i in range(0, len(ids_unicos), 900):
            lote = ids_unicos[i:i + 900]
            marcas = ",".join("?" for _ in lote)
            for r in fetch_all(sql_tpl.format(m=marcas), tuple(lote)):
                dia = fechas.normalizar_fecha(r.get("fecha"))
                if dia is not None:
                    fechas_map[(medio, int(r["id"]))] = dia
    return fechas_map


def _cargar_pagos_y_nc_compras(
    ids_compras: list[int],
    compras_meta: dict[int, dict],
) -> tuple[dict[int, list[dict]], dict[int, list[dict]], int]:
    """Reutiliza vínculos existentes (`vinculos.fuente` y `CompraDocumentosRelacionados`) para obtener:
    - `pagos_por_compra`: pagos aplicados por fecha efectiva del movimiento (deduplicados).
    - `ncs_por_compra`: notas de crédito verificables vinculadas por `CompraDocumentosRelacionados`.
    - `vinculos_sin_fecha`: cantidad de vínculos cuyo movimiento no tiene fecha verificable (no se inventa).
    """
    if not ids_compras:
        return {}, {}, 0

    from src.features.vinculos import fuente as vinculos_fuente

    docs = [("CompraDeuda", i) for i in ids_compras]
    vinculos = vinculos_fuente.vinculos_de_documentos(docs)

    # Deduplicar (medio, idMovimiento, idDocumento) entre AplicacionesPago y ConciliacionesTesoreria.
    activos: dict[tuple[str, int, int], dict] = {}
    prioridad = {"tarjeta": 3, "valor-propio": 3, "aplicacion": 2, "tesoreria": 1}
    for v in vinculos:
        if not v.get("enDocumento") or v.get("redundante") or v.get("tipoDocumento") != "CompraDeuda":
            continue
        medio = str(v.get("origenMovimiento") or "").strip().lower()
        id_mov = v.get("idMovimiento")
        id_doc = v.get("idDocumento")
        if not medio or id_mov is None or id_doc is None:
            continue
        clave = (medio, int(id_mov), int(id_doc))
        prev = activos.get(clave)
        if prev is None or prioridad.get(v.get("via", ""), 0) > prioridad.get(prev.get("via", ""), 0):
            activos[clave] = v

    fechas_mov = _fechas_movimientos_pagos({(m, i) for m, i, _ in activos})
    pagos_por_compra: dict[int, list[dict]] = defaultdict(list)
    vinculos_sin_fecha = 0
    for (medio, id_mov, id_doc), v in activos.items():
        dia = fechas_mov.get((medio, id_mov))
        if dia is None:
            vinculos_sin_fecha += 1
            continue
        pagos_por_compra[id_doc].append({
            "fecha": dia,
            "importeArs": abs(_f(v.get("importeArs"))),
            "medio": medio,
            "idMovimiento": id_mov,
        })

    # Notas de crédito verificables vinculadas vía CompraDocumentosRelacionados.
    pares_rel: list[tuple[int, int]] = []
    try:
        for i in range(0, len(ids_compras), 900):
            lote = ids_compras[i:i + 900]
            marcas = ",".join("?" for _ in lote)
            for r in fetch_all(
                f"SELECT IdCompra AS a, IdCompraRelacionada AS b FROM dbo.CompraDocumentosRelacionados "
                f"WHERE IdCompra IN ({marcas}) OR IdCompraRelacionada IN ({marcas})",
                tuple(lote) + tuple(lote),
            ):
                pares_rel.append((int(r["a"]), int(r["b"])))
    except Exception:
        pares_rel = []

    ncs_por_compra: dict[int, list[dict]] = defaultdict(list)
    if pares_rel:
        ids_set = set(ids_compras)
        rel_por_compra: dict[int, set[int]] = defaultdict(set)
        todos_rel: set[int] = set()
        for a, b in pares_rel:
            if a in ids_set:
                rel_por_compra[a].add(b)
                todos_rel.add(b)
            if b in ids_set:
                rel_por_compra[b].add(a)
                todos_rel.add(a)

        docs_rel: dict[int, dict] = {}
        lista_rel = sorted(todos_rel)
        for i in range(0, len(lista_rel), 900):
            lote = lista_rel[i:i + 900]
            marcas = ",".join("?" for _ in lote)
            for r in fetch_all(
                f"SELECT c.IdDeuda AS id, c.Fecha AS fecha, c.Moneda AS moneda, c.[Tipo de Cambio] AS tc, "
                f"t.GranTotal AS granTotal FROM dbo.Compras c "
                f"JOIN dbo.vw_Cns_Total_Compra t ON t.IdDeuda = c.IdDeuda "
                f"WHERE c.IdDeuda IN ({marcas})",
                tuple(lote),
            ):
                docs_rel[int(r["id"])] = r

        # Mapear cada NC (GranTotal < 0) a las facturas positivas de Ganadería vinculadas (sin doble conteo).
        facturas_por_nc: dict[int, list[int]] = defaultdict(list)
        for id_comp, rels in rel_por_compra.items():
            if _f(compras_meta.get(id_comp, {}).get("granTotal")) < 0:
                continue
            for id_rel in rels:
                doc = docs_rel.get(id_rel)
                if doc is not None and _f(doc.get("granTotal")) < 0:
                    facturas_por_nc[id_rel].append(id_comp)

        for id_nc, facturas in facturas_por_nc.items():
            doc = docs_rel[id_nc]
            fecha_nc = fechas.normalizar_fecha(doc.get("fecha"))
            if fecha_nc is None:
                continue
            importe_nc = _total_doc_ars(doc.get("granTotal"), doc.get("moneda"), doc.get("tc"))
            if importe_nc <= 0:
                continue
            facturas_unicas = sorted(set(facturas))
            pesos_f = [max(_f(compras_meta.get(fid, {}).get("totalDocArs")), 0.0) for fid in facturas_unicas]
            suma_f = sum(pesos_f)
            for fid, peso_f in zip(facturas_unicas, pesos_f):
                share = (peso_f / suma_f) if suma_f > 0 else (1.0 / len(facturas_unicas))
                ncs_por_compra[fid].append({
                    "idCompraNc": id_nc,
                    "fecha": fecha_nc,
                    "importeArs": round(importe_nc * share, 2),
                })

    return dict(pagos_por_compra), dict(ncs_por_compra), vinculos_sin_fecha


def _pagos_sin_vinculo_proveedores(
    ids_contactos: list[int],
    corte_inicio: date,
    corte_cierre: date,
    moneda: str,
) -> dict:
    """Declara egresos bancarios del ejercicio a proveedores de Ganadería sin vínculo en AplicacionesPago ni
    ConciliacionesTesoreria (TEC-027: no se adivinan ni se imputan sin respaldo)."""
    if not ids_contactos:
        return {"cantidad": 0, "importe": 0.0}

    from src.features.flujo_caja.clasificacion import es_interno

    _, desde_inc = fechas.rango_consulta(corte_inicio, corte_inicio)
    _, hasta_exc = fechas.rango_consulta(corte_inicio, corte_cierre)

    egresos: list[dict] = []
    for i in range(0, len(ids_contactos), 900):
        lote = ids_contactos[i:i + 900]
        marcas = ",".join("?" for _ in lote)
        for r in fetch_all(
            f"SELECT IdMovimientoBNA AS id, [Fecha / Hora Mov#] AS fecha, Importe AS importe, Concepto AS concepto "
            f"FROM dbo.[Movimientos BNA] "
            f"WHERE IdContacto IN ({marcas}) AND Importe < 0 AND [Fecha / Hora Mov#] >= ? AND [Fecha / Hora Mov#] < ?",
            tuple(lote) + (desde_inc, hasta_exc),
        ):
            if not es_interno("BNA", r.get("concepto")):
                egresos.append({"medio": "bna", "id": int(r["id"]), "fecha": r["fecha"], "importe": abs(_f(r["importe"]))})
        for r in fetch_all(
            f"SELECT IdMovimiento AS id, Fecha AS fecha, ISNULL([Débitos], 0) AS debitos, "
            f"[Descripción] AS concepto, [Grupo de Conceptos] AS grupo "
            f"FROM dbo.[Movimientos Galicia] "
            f"WHERE IdContacto IN ({marcas}) AND ISNULL([Débitos], 0) > 0 AND Fecha >= ? AND Fecha < ?",
            tuple(lote) + (desde_inc, hasta_exc),
        ):
            if not es_interno("Galicia", r.get("concepto"), r.get("grupo")):
                egresos.append({"medio": "galicia", "id": int(r["id"]), "fecha": r["fecha"], "importe": abs(_f(r["debitos"]))})

    if not egresos:
        return {"cantidad": 0, "importe": 0.0}

    vinculados: set[tuple[str, int]] = set()
    por_medio: dict[str, list[int]] = defaultdict(list)
    for e in egresos:
        por_medio[e["medio"]].append(e["id"])

    for medio, ids_m in por_medio.items():
        ids_u = sorted(set(ids_m))
        for i in range(0, len(ids_u), 900):
            lote = ids_u[i:i + 900]
            marcas = ",".join("?" for _ in lote)
            for r in fetch_all(
                f"SELECT DISTINCT IdMovimientoOrigen AS id FROM dbo.AplicacionesPago "
                f"WHERE Anulada = 0 AND OrigenMovimiento = ? AND IdMovimientoOrigen IN ({marcas})",
                (medio, *lote),
            ):
                vinculados.add((medio, int(r["id"])))
            for r in fetch_all(
                f"SELECT DISTINCT IdMovimiento AS id FROM dbo.ConciliacionesTesoreria "
                f"WHERE Medio = ? AND IdMovimiento IN ({marcas}) AND TipoOrigenDocumento IS NOT NULL",
                (medio, *lote),
            ):
                vinculados.add((medio, int(r["id"])))

    sin_n = 0
    sin_imp = 0.0
    for e in egresos:
        if (e["medio"], e["id"]) in vinculados:
            continue
        sin_n += 1
        imp = e["importe"]
        if moneda == "USD":
            dia = fechas.normalizar_fecha(e["fecha"])
            tc = tc_pesos_cache(dia) if dia is not None else None
            imp = (imp / tc) if tc else 0.0
        sin_imp += imp
    return {"cantidad": sin_n, "importe": _r(sin_imp)}


def _deudas_proveedores_ganaderia_detalle(corte_inicio: date, corte_cierre: date, moneda: str) -> dict:
    """Saldos reales impagos de compras de Ganadería (inicio y cierre), con desglose por vencimiento y vínculos
    faltantes declarados (TEC-027)."""
    filas, cuotas, compras_meta = _compras_ganaderia(corte_cierre)
    ids_compras = sorted(compras_meta)
    pagos, ncs, vinculos_sin_fecha = _cargar_pagos_y_nc_compras(ids_compras, compras_meta)

    res_ini = saldo_deudas_impagas_al(
        filas, cuotas, corte_inicio, moneda, pagos_por_compra=pagos, ncs_por_compra=ncs
    )
    res_fin = saldo_deudas_impagas_al(
        filas, cuotas, corte_cierre, moneda, pagos_por_compra=pagos, ncs_por_compra=ncs
    )

    ids_contactos = sorted({int(m["idContacto"]) for m in compras_meta.values() if m.get("idContacto") is not None})
    sin_vinculo = _pagos_sin_vinculo_proveedores(ids_contactos, corte_inicio, corte_cierre, moneda)
    return {
        "inicio": res_ini["saldo"],
        "cierre": res_fin["saldo"],
        "desgloseInicio": res_ini["desglose"],
        "desgloseCierre": res_fin["desglose"],
        "sinVinculo": sin_vinculo,
        "vinculosSinFecha": vinculos_sin_fecha,
    }


def _deudas_proveedores_ganaderia(corte_inicio: date, corte_cierre: date, moneda: str) -> tuple[float, float]:
    """Saldos reales impagos de compras de Ganadería (inicio y cierre, TEC-027)."""
    d = _deudas_proveedores_ganaderia_detalle(corte_inicio, corte_cierre, moneda)
    return d["inicio"], d["cierre"]


def _flujo_centro_ganaderia(desde: date, hasta: date, moneda: str) -> tuple[float, list[str]]:
    """Flujo neto real del centro Ganadería en [desde, hasta] según `flujo_caja` (reparto aproximado, T040)."""
    from src.features.flujo_caja import repository as flujo_repo

    flujo = flujo_repo.flujo_por_rubro(desde, hasta, "anual", moneda, CENTRO_GANADERIA)
    neto = round(sum(_f(v) for v in (flujo.get("netoOperativoPorPeriodo") or {}).values()), 2)
    avisos = []
    if moneda == "USD" and flujo.get("sinTipoCambio"):
        avisos.append("Algunos movimientos del flujo de caja no tienen cotización del día y quedaron fuera de la suma en dólares.")
    return neto, avisos


def conciliacion_flujo(anio: int, moneda: str = "ARS") -> dict:
    """Arma la conciliación resultado ↔ flujo para el ejercicio contable `anio` (abril–marzo)."""
    if moneda not in ("ARS", "USD"):
        raise ValueError("Moneda inválida")
    desde, hasta = periodos.rango(anio, "ejercicio")
    corte_inicio = desde - timedelta(days=1)
    corte_cierre = hasta
    clave = "usd" if moneda == "USD" else "pesos"

    fcache = costos.forrajes(anio, anio, "ejercicio")
    datos = resultado.periodo(anio, "ejercicio", fcache, establecimiento=None)

    tot = defaultdict(float)
    for (g, _r), celda in datos["celdas"].items():
        tot[g] += _f(celda.get(clave))
    ventas_netas = tot["Ventas"] - tot["Comercializacion"]
    ingreso_neto = ventas_netas - tot["CompraHacienda"] + tot["Inventario"]
    margen_bruto = ingreso_neto + tot["Pastaje"] - tot["Directos"] - tot["Sanidad"] - tot["Alimentacion"]
    resultado_operativo = margen_bruto - tot["Estructura"]

    inv = datos.get("inventario")
    if not inv:
        estado_valuacion = "sin_stock"
    elif inv["cierre"].get("confirmada"):
        estado_valuacion = "confirmada"
    else:
        estado_valuacion = "estimada"

    desglose = desglosar_forrajes(fcache, anio, moneda)
    cred = _creditos_ganaderia_detalle(corte_inicio, corte_cierre, moneda)
    creditos_inicio, creditos_cierre = cred["inicio"], cred["cierre"]
    deud = _deudas_proveedores_ganaderia_detalle(corte_inicio, corte_cierre, moneda)
    deudas_inicio, deudas_cierre = deud["inicio"], deud["cierre"]
    flujo_centro, avisos_extra = _flujo_centro_ganaderia(desde, hasta, moneda)

    prefijo = "us$" if moneda == "USD" else "$"
    sin_v = cred.get("sinVinculo") or {"cantidad": 0, "importe": 0.0}
    if sin_v["cantidad"] > 0:
        monto_txt = f"{sin_v['importe']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        avisos_extra.append(
            f"Hay {sin_v['cantidad']} cobro(s) del ejercicio por {prefijo} {monto_txt} sin aplicación a comprobantes "
            f"en cuentas con ventas de hacienda o pastaje: no se atribuyeron a Ganadería para evitar estimaciones y "
            f"pueden explicar parte de la diferencia."
        )

    sin_v_pagos = deud.get("sinVinculo") or {"cantidad": 0, "importe": 0.0}
    if sin_v_pagos["cantidad"] > 0:
        monto_txt = f"{sin_v_pagos['importe']:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        avisos_extra.append(
            f"Hay {sin_v_pagos['cantidad']} pago(s) del ejercicio por {prefijo} {monto_txt} sin aplicación a "
            f"comprobantes en cuentas de proveedores de Ganadería: no se descontaron de la deuda para evitar "
            f"estimaciones y pueden explicar parte de la diferencia."
        )
    if deud.get("vinculosSinFecha", 0) > 0:
        avisos_extra.append(
            f"Hay {deud['vinculosSinFecha']} vínculo(s) de pago a proveedores sin fecha verificable de movimiento: "
            f"no se descontaron para evitar fechas estimadas."
        )

    tiene_personal = any(
        abs(_f(datos["celdas"].get(clave_celda, {}).get(clave))) >= 0.01
        for clave_celda in (("Directos", "Personal permanente"), ("Estructura", "Personal permanente (estructura)"))
    )
    if tiene_personal:
        avisos_extra.append(
            "El resultado incluye el reparto del personal permanente del campo; en el flujo de caja por centro esos haberes figuran en Personal."
        )

    desglose_deudas = None
    if deud.get("desgloseInicio") is not None or deud.get("desgloseCierre") is not None:
        desglose_deudas = {
            "inicio": deud.get("desgloseInicio") or {"vencido": 0.0, "aVencer": 0.0, "sinVencimiento": 0.0},
            "cierre": deud.get("desgloseCierre") or {"vencido": 0.0, "aVencer": 0.0, "sinVencimiento": 0.0},
        }

    return construir_conciliacion(
        anio=anio,
        moneda=moneda,
        resultado_ganadero=resultado_operativo,
        diferencia_inventario=tot["Inventario"],
        forraje_y_reservas=desglose["forrajeYReservas"],
        amortizacion_pasturas=desglose["amortizacionPasturas"],
        creditos_inicio=creditos_inicio,
        creditos_cierre=creditos_cierre,
        deudas_inicio=deudas_inicio,
        deudas_cierre=deudas_cierre,
        flujo_centro=flujo_centro,
        estado_valuacion=estado_valuacion,
        avisos_extra=avisos_extra,
        desglose_deudas=desglose_deudas,
    )
