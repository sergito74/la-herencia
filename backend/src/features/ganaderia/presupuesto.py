"""053 Tablero de Sanidad · TB08: cantidades previstas, presupuesto estimado vs. real,
faltantes en ventana de 10 días y pedido manual iniciado por Sergio.

Reutiliza sin duplicar:
- Stock sanitario del 052 (`GanProductoSanitario`, `GanFrasco`, `GanAplicacionSanitaria`,
  `GanAplicacionDetalle`, `GanTrabajoVeterinario`, `Compras`, `Det_Compras`,
  `Remitos_Detalles`, `tblRemitoCompra`).
- Necesidades del 053 (`GanTarea`, `GanTareaNecesidad`, `GanTareaEvento`).
- Jornadas de TB05 (`GanJornada`, `GanJornadaTarea`, `GanJornadaEjecucion`).

Reglas de negocio:
- Cantidad prevista = dosis × cabezas cuando ambos datos están presentes; siempre con
  unidad explícita y detalle de cualquier dato pendiente.
- Precios de referencia solo con unidad compatible y moneda explícita (`ARS` / `USD`).
  Nunca se mezclan monedas ni se inventan conversiones de unidad o tipo de cambio.
- Comparación estimado vs. real por jornada, separando insumos y honorarios, y
  separando hacienda propia y de terceros, con total anual por moneda. Si falta
  evidencia del costo real, queda marcado como pendiente.
- Aviso de faltante al entrar en la ventana de 10 días (<= 10 días; a 11 días no avisa).
- La consulta, el cálculo y el aviso son 100 % de solo lectura: nunca crean compras ni
  envían comunicaciones.
- El pedido es una acción manual reservada a Administrador (Sergio): arma un borrador
  trazable sin crear compras ni enviar comunicaciones.
"""

from __future__ import annotations

import unicodedata
from collections import defaultdict
from datetime import date, datetime

from src.features.ganaderia import agenda, jornadas, periodos, sanidad, veterinaria

VENTANA_FALTANTE_DIAS = 10

_MONEDAS = {
    "ars": "ARS",
    "pesos": "ARS",
    "peso": "ARS",
    "$": "ARS",
    "usd": "USD",
    "dolares": "USD",
    "dolar": "USD",
    "u$s": "USD",
    "us$": "USD",
}

_PALABRAS_HONORARIO = (
    "honorario",
    "veterinario",
    "servicio",
    "visita",
    "consulta",
    "arancel",
    "tacto",
    "raspaje",
    "ecografia",
    "sangrado",
    "revisacion",
    "revision",
    "iatf",
)


def _norm(valor: str | None) -> str:
    if not valor:
        return ""
    descompuesto = unicodedata.normalize("NFKD", str(valor).strip().lower())
    return "".join(ch for ch in descompuesto if ch.isalnum() and not unicodedata.combining(ch))


def _normalizar_moneda(valor: str | None) -> str | None:
    if not valor:
        return None
    limpio = str(valor).strip().lower()
    if limpio in _MONEDAS:
        return _MONEDAS[limpio]
    norm = _norm(valor)
    return _MONEDAS.get(norm)


def _unidades_compatibles(u1: str | None, u2: str | None) -> bool:
    """TEC-022: ambas unidades deben estar declaradas y coincidir normalizadas (sin inventar equivalencias)."""
    n1, n2 = _norm(u1), _norm(u2)
    return bool(n1 and n2 and n1 == n2)


def _es_concepto_honorario(concepto: str, tipo_recorrido: str | None = None) -> bool:
    norm = _norm(concepto)
    if any(p in norm for p in _PALABRAS_HONORARIO):
        return True
    return False


def _es_unidad_por_cabeza(unidad: str | None) -> bool:
    return _norm(unidad) in ("cabeza", "cabezas", "cab")


def _d(v) -> date:
    return agenda._d(v)


def _tabla_existe(nombre: str) -> bool:
    from src.db.connection import fetch_one

    try:
        r = fetch_one("SELECT OBJECT_ID(?) AS oid", (f"dbo.{nombre}",))
        return bool(r and r.get("oid") is not None)
    except Exception:
        return False


# ---------------------------------------------------------------- lecturas de fuentes 052/053


def _necesidades_de_tareas(ids_tareas: list[int]) -> dict[int, list[dict]]:
    from src.db.connection import fetch_all

    if not ids_tareas:
        return {}
    unicos = sorted({int(i) for i in ids_tareas if i})
    if not unicos:
        return {}
    marcas = ",".join("?" for _ in unicos)
    filas = fetch_all(
        f"SELECT IdNecesidad AS idNecesidad, IdTarea AS idTarea, Concepto AS concepto, "
        f"CantidadEstimada AS cantidadEstimada, Unidad AS unidad, Nota AS nota "
        f"FROM dbo.GanTareaNecesidad WHERE IdTarea IN ({marcas}) ORDER BY IdNecesidad",
        tuple(unicos),
    )
    por_tarea: dict[int, list[dict]] = defaultdict(list)
    for f in filas:
        por_tarea[int(f["idTarea"])].append(f)
    return dict(por_tarea)


def _productos_sanitarios_por_nombre() -> tuple[dict[str, dict], dict[int, dict]]:
    """Mapa de productos sanitarios del 052 por nombre normalizado y por idProducto."""
    try:
        prods = sanidad.productos()
    except Exception:
        return {}, {}
    por_nombre: dict[str, dict] = {}
    por_id: dict[int, dict] = {}
    for p in prods:
        por_id[int(p["idProducto"])] = p
        clave = _norm(p.get("producto"))
        if clave and clave not in por_nombre:
            por_nombre[clave] = p
    return por_nombre, por_id


def _frascos_activos() -> list[dict]:
    try:
        return sanidad.frascos(incluir_anulados=False)
    except Exception:
        return []


def _stock_disponible_a_fecha(frascos_rows: list[dict], id_producto: int, fecha_corte: date) -> float:
    """TEC-020: suma solo el saldo positivo de frascos vigentes (vencimiento >= fecha_corte)."""
    total = 0.0
    for fr in frascos_rows:
        if int(fr["idProducto"]) != id_producto:
            continue
        disp = float(fr.get("dosisDisponibles") or 0)
        if disp <= 0:
            continue
        if _d(fr["vencimiento"]) >= fecha_corte:
            total += disp
    return round(total, 3)


def _precios_referencia_productos(ids_productos: list[int]) -> dict[int, dict]:
    """Último precio de referencia verificable por producto desde compras vinculadas a remitos (052/remitos).

    Solo toma compras con precio unitario >= 0 y moneda explícita. Conserva la unidad declarada
    en la línea de compra (o la unidad del remito cuando la cantidad coincide) para validar
    compatibilidad antes de valorizar.
    """
    from src.db.connection import fetch_all

    unicos = sorted({int(i) for i in ids_productos if i})
    if not unicos:
        return {}
    if not (_tabla_existe("tblRemitoCompra") and _tabla_existe("Remitos_Detalles")
            and _tabla_existe("Det_Compras") and _tabla_existe("Compras")):
        return {}

    marcas = ",".join("?" for _ in unicos)
    filas = fetch_all(
        f"""
        SELECT rd.IdFormulado AS idProducto,
               dc.[Precio Unitario] AS precioUnitario,
               COALESCE(NULLIF(LTRIM(RTRIM(dc.Unidad)), ''), NULLIF(LTRIM(RTRIM(rd.Unidad)), '')) AS unidad,
               cm.Moneda AS moneda,
               cm.Fecha AS fecha,
               cm.[Nro Documento] AS documento
        FROM dbo.tblRemitoCompra rc
        JOIN dbo.Remitos_Detalles rd ON rd.IdDetalleRemito = rc.IdDetalleRemito
        JOIN dbo.Det_Compras dc ON dc.IdDetalleCompra = rc.IdDetalleCompra
        JOIN dbo.Compras cm ON cm.IdDeuda = dc.IdCompra
        WHERE rd.IdFormulado IN ({marcas})
          AND dc.[Precio Unitario] IS NOT NULL
        ORDER BY cm.Fecha DESC, dc.IdDetalleCompra DESC
        """,
        tuple(unicos),
    )
    out: dict[int, dict] = {}
    for f in filas:
        pid = int(f["idProducto"])
        if pid in out:
            continue
        out[pid] = {
            "precioUnitario": float(f["precioUnitario"]),
            "unidad": (f.get("unidad") or "").strip() or None,
            "moneda": _normalizar_moneda(f.get("moneda")),
            "monedaOriginal": f.get("moneda"),
            "fecha": _d(f["fecha"]).isoformat() if f.get("fecha") else None,
            "fuente": f"Compra {f['documento']}" if f.get("documento") else "Última compra registrada",
        }
    return out


def _precios_referencia_honorarios(subtipos: list[str]) -> dict[str, dict]:
    """Último honorario verificable por tipo de trabajo veterinario con factura vinculada (052)."""
    from src.db.connection import fetch_all

    unicos = sorted({s.strip() for s in subtipos if s and s.strip()})
    if not unicos:
        return {}
    if not (_tabla_existe("GanTrabajoVeterinario") and _tabla_existe("Compras")):
        return {}

    tiene_vista = _tabla_existe("vw_Compras_ImporteDocumento")
    marcas = ",".join("?" for _ in unicos)
    if tiene_vista:
        sql = f"""
            SELECT t.Tipo AS tipo,
                   vw.ImporteDocumento AS importe,
                   c.Moneda AS moneda,
                   c.Fecha AS fecha,
                   c.[Nro Documento] AS documento,
                   t.Cabezas AS cabezas
            FROM dbo.GanTrabajoVeterinario t
            JOIN dbo.Compras c ON c.IdDeuda = t.IdCompra
            LEFT JOIN dbo.vw_Compras_ImporteDocumento vw ON vw.IdDeuda = c.IdDeuda
            WHERE t.Anulado = 0 AND t.IdCompra IS NOT NULL AND t.Tipo IN ({marcas})
            ORDER BY t.Fecha DESC, t.IdTrabajo DESC
        """
    else:
        sql = f"""
            SELECT t.Tipo AS tipo,
                   (SELECT SUM(ISNULL(dc.Cantidad, 0) * ISNULL(dc.[Precio Unitario], 0))
                    FROM dbo.Det_Compras dc WHERE dc.IdCompra = c.IdDeuda) AS importe,
                   c.Moneda AS moneda,
                   c.Fecha AS fecha,
                   c.[Nro Documento] AS documento,
                   t.Cabezas AS cabezas
            FROM dbo.GanTrabajoVeterinario t
            JOIN dbo.Compras c ON c.IdDeuda = t.IdCompra
            WHERE t.Anulado = 0 AND t.IdCompra IS NOT NULL AND t.Tipo IN ({marcas})
            ORDER BY t.Fecha DESC, t.IdTrabajo DESC
        """
    filas = fetch_all(sql, tuple(unicos))
    out: dict[str, dict] = {}
    for f in filas:
        tipo = f["tipo"]
        if tipo in out or f.get("importe") is None:
            continue
        out[tipo] = {
            "precioUnitario": float(f["importe"]),
            "unidad": "visita",
            "moneda": _normalizar_moneda(f.get("moneda")),
            "monedaOriginal": f.get("moneda"),
            "fecha": _d(f["fecha"]).isoformat() if f.get("fecha") else None,
            "fuente": f"Factura veterinario {f['documento']}" if f.get("documento") else "Último honorario facturado",
        }
    return out


def _costos_reales_aplicaciones(ids_aplicaciones: list[int]) -> dict[int, dict]:
    """Costo real verificable de aplicaciones sanitarias (052) a partir de la factura del frasco."""
    from src.db.connection import fetch_all

    unicos = sorted({int(i) for i in ids_aplicaciones if i})
    if not unicos:
        return {}

    marcas = ",".join("?" for _ in unicos)
    filas = fetch_all(
        f"""
        SELECT a.IdAplicacion AS idAplicacion,
               a.IdFrasco AS idFrasco,
               f.IdProducto AS idProducto,
               f.IdRemitoDetalle AS idRemitoDetalle,
               p.UnidadDosis AS unidadDosis,
               d.Dueno AS dueno,
               d.DosisPropia AS dosisPropia,
               SUM(d.Dosis) AS dosis
        FROM dbo.GanAplicacionSanitaria a
        JOIN dbo.GanFrasco f ON f.IdFrasco = a.IdFrasco
        JOIN dbo.GanProductoSanitario p ON p.IdProducto = f.IdProducto
        JOIN dbo.GanAplicacionDetalle d ON d.IdAplicacion = a.IdAplicacion
        WHERE a.Anulado = 0 AND a.IdAplicacion IN ({marcas})
        GROUP BY a.IdAplicacion, a.IdFrasco, f.IdProducto, f.IdRemitoDetalle, p.UnidadDosis, d.Dueno, d.DosisPropia
        """,
        tuple(unicos),
    )
    if not filas:
        return {}

    remitos_ids = sorted({int(f["idRemitoDetalle"]) for f in filas if f.get("idRemitoDetalle")})
    precios_remito: dict[int, dict] = {}
    if remitos_ids and _tabla_existe("tblRemitoCompra") and _tabla_existe("Det_Compras") and _tabla_existe("Compras"):
        m_rem = ",".join("?" for _ in remitos_ids)
        precios_rows = fetch_all(
            f"""
            SELECT rc.IdDetalleRemito AS idRemitoDetalle,
                   dc.[Precio Unitario] AS precioUnitario,
                   COALESCE(NULLIF(LTRIM(RTRIM(dc.Unidad)), ''), NULLIF(LTRIM(RTRIM(rd.Unidad)), '')) AS unidad,
                   cm.Moneda AS moneda,
                   cm.[Nro Documento] AS documento
            FROM dbo.tblRemitoCompra rc
            JOIN dbo.Remitos_Detalles rd ON rd.IdDetalleRemito = rc.IdDetalleRemito
            JOIN dbo.Det_Compras dc ON dc.IdDetalleCompra = rc.IdDetalleCompra
            JOIN dbo.Compras cm ON cm.IdDeuda = dc.IdCompra
            WHERE rc.IdDetalleRemito IN ({m_rem}) AND dc.[Precio Unitario] IS NOT NULL
            ORDER BY cm.Fecha DESC, dc.IdDetalleCompra DESC
            """,
            tuple(remitos_ids),
        )
        for pr in precios_rows:
            rid = int(pr["idRemitoDetalle"])
            if rid not in precios_remito:
                precios_remito[rid] = {
                    "precioUnitario": float(pr["precioUnitario"]),
                    "unidad": (pr.get("unidad") or "").strip() or None,
                    "moneda": _normalizar_moneda(pr.get("moneda")),
                    "documento": pr.get("documento"),
                }

    out: dict[int, dict] = {}
    for f in filas:
        id_apl = int(f["idAplicacion"])
        rec = out.setdefault(id_apl, {
            "porMoneda": defaultdict(float),
            "pendientes": [],
            "dosisAplicadas": 0.0,
        })
        dosis = float(f["dosis"] or 0)
        rec["dosisAplicadas"] = round(rec["dosisAplicadas"] + dosis, 3)
        rid = f.get("idRemitoDetalle")
        if not rid or int(rid) not in precios_remito:
            rec["pendientes"].append("Aplicación sin factura de compra vinculada al frasco.")
            continue
        pr = precios_remito[int(rid)]
        if not pr["moneda"]:
            rec["pendientes"].append("Factura del insumo sin moneda identificada.")
            continue
        if not _unidades_compatibles(f.get("unidadDosis"), pr.get("unidad")):
            rec["pendientes"].append(
                f"Unidad incompatible entre dosis aplicada ({f.get('unidadDosis') or 'sin unidad'}) "
                f"y factura ({pr.get('unidad') or 'sin unidad'})."
            )
            continue
        rec["porMoneda"][pr["moneda"]] = round(rec["porMoneda"][pr["moneda"]] + dosis * pr["precioUnitario"], 2)

    for rec in out.values():
        rec["porMoneda"] = dict(rec["porMoneda"])
        rec["pendientes"] = list(dict.fromkeys(rec["pendientes"]))
    return out


def _costos_reales_trabajos(ids_trabajos: list[int]) -> dict[int, dict]:
    """Costo real verificable de trabajos veterinarios (honorarios con factura vinculada en 052)."""
    from src.db.connection import fetch_all

    unicos = sorted({int(i) for i in ids_trabajos if i})
    if not unicos:
        return {}
    if not _tabla_existe("GanTrabajoVeterinario"):
        return {}

    marcas = ",".join("?" for _ in unicos)
    tiene_compras = _tabla_existe("Compras")
    tiene_vista = tiene_compras and _tabla_existe("vw_Compras_ImporteDocumento")
    if tiene_vista:
        sql = f"""
            SELECT t.IdTrabajo AS idTrabajo, t.IdCompra AS idCompra,
                   vw.ImporteDocumento AS importe, c.Moneda AS moneda, c.[Nro Documento] AS documento
            FROM dbo.GanTrabajoVeterinario t
            LEFT JOIN dbo.Compras c ON c.IdDeuda = t.IdCompra
            LEFT JOIN dbo.vw_Compras_ImporteDocumento vw ON vw.IdDeuda = c.IdDeuda
            WHERE t.Anulado = 0 AND t.IdTrabajo IN ({marcas})
        """
    elif tiene_compras:
        sql = f"""
            SELECT t.IdTrabajo AS idTrabajo, t.IdCompra AS idCompra,
                   (SELECT SUM(ISNULL(dc.Cantidad, 0) * ISNULL(dc.[Precio Unitario], 0))
                    FROM dbo.Det_Compras dc WHERE dc.IdCompra = c.IdDeuda) AS importe,
                   c.Moneda AS moneda, c.[Nro Documento] AS documento
            FROM dbo.GanTrabajoVeterinario t
            LEFT JOIN dbo.Compras c ON c.IdDeuda = t.IdCompra
            WHERE t.Anulado = 0 AND t.IdTrabajo IN ({marcas})
        """
    else:
        sql = f"""
            SELECT t.IdTrabajo AS idTrabajo, t.IdCompra AS idCompra,
                   CAST(NULL AS decimal(16,2)) AS importe, CAST(NULL AS nvarchar(20)) AS moneda,
                   CAST(NULL AS nvarchar(40)) AS documento
            FROM dbo.GanTrabajoVeterinario t
            WHERE t.Anulado = 0 AND t.IdTrabajo IN ({marcas})
        """
    filas = fetch_all(sql, tuple(unicos))
    out: dict[int, dict] = {}
    for f in filas:
        tid = int(f["idTrabajo"])
        if f.get("idCompra") is None:
            out[tid] = {"porMoneda": {}, "pendientes": ["Trabajo veterinario sin factura de honorarios vinculada."]}
            continue
        moneda = _normalizar_moneda(f.get("moneda"))
        importe = f.get("importe")
        if importe is None:
            out[tid] = {"porMoneda": {}, "pendientes": ["Factura de honorarios sin importe verificable."]}
            continue
        if not moneda:
            out[tid] = {"porMoneda": {}, "pendientes": ["Factura de honorarios sin moneda identificada."]}
            continue
        out[tid] = {"porMoneda": {moneda: round(float(importe), 2)}, "pendientes": []}
    return out


def _ejecuciones_de_jornadas(ids_jornadas: list[int]) -> dict[int, list[dict]]:
    from src.db.connection import fetch_all

    unicos = sorted({int(i) for i in ids_jornadas if i})
    if not unicos or not _tabla_existe("GanJornadaEjecucion"):
        return {}
    marcas = ",".join("?" for _ in unicos)
    filas = fetch_all(
        f"SELECT IdEjecucion AS idEjecucion, IdJornada AS idJornada, IdTarea AS idTarea, "
        f"FechaEjecucion AS fechaEjecucion, CabezasEjecutadas AS cabezasEjecutadas, "
        f"IdTrabajo AS idTrabajo, IdAplicacion AS idAplicacion "
        f"FROM dbo.GanJornadaEjecucion WHERE Anulado = 0 AND IdJornada IN ({marcas})",
        tuple(unicos),
    )
    por_j: dict[int, list[dict]] = defaultdict(list)
    for f in filas:
        por_j[int(f["idJornada"])].append(f)
    return dict(por_j)


# ---------------------------------------------------------------- lógica pura de cálculo TB08


def calcular_item_presupuesto(
    *,
    concepto: str,
    tipo_item: str,
    cabezas: int | None,
    dosis_por_cabeza: float | None,
    unidad: str | None,
    cantidad_manual: float | None = None,
    precio_ref: dict | None = None,
    stock_disponible: float | None = None,
    unidad_stock: str | None = None,
    alcance: str = "propia",
    id_producto: int | None = None,
    id_necesidad: int | None = None,
    id_tarea: int | None = None,
) -> dict:
    """Calcula cantidad prevista (= dosis × cabezas), costo estimado y faltante de un renglón."""
    pendientes: list[str] = []
    unidad_limpia = (unidad or "").strip() or None

    cantidad_prevista: float | None = None
    formula: str | None = None

    if tipo_item == "insumo":
        if dosis_por_cabeza is not None and float(dosis_por_cabeza) > 0 and cabezas is not None and int(cabezas) > 0:
            dpc = float(dosis_por_cabeza)
            cab = int(cabezas)
            cantidad_prevista = round(dpc * cab, 3)
            formula = f"{dpc:g} {unidad_limpia or 'u.'} × {cab} cab."
        else:
            if dosis_por_cabeza is None or float(dosis_por_cabeza) <= 0:
                pendientes.append("Falta dosis por cabeza.")
            if cabezas is None or int(cabezas) <= 0:
                pendientes.append("Faltan cabezas previstas.")
            if cantidad_manual is not None and float(cantidad_manual) > 0:
                cantidad_prevista = round(float(cantidad_manual), 3)
                formula = "Cantidad estimada manual"
    else:
        # Honorario / servicio
        if dosis_por_cabeza is not None and float(dosis_por_cabeza) > 0 and cabezas is not None and int(cabezas) > 0:
            cantidad_prevista = round(float(dosis_por_cabeza) * int(cabezas), 3)
            formula = f"{float(dosis_por_cabeza):g} {unidad_limpia or 'u.'} × {int(cabezas)} cab."
        elif cantidad_manual is not None and float(cantidad_manual) > 0:
            cantidad_prevista = round(float(cantidad_manual), 3)
        elif _es_unidad_por_cabeza(unidad_limpia) and cabezas is not None and int(cabezas) > 0:
            cantidad_prevista = float(int(cabezas))
            formula = f"{int(cabezas)} cab."
        else:
            pendientes.append("Falta cantidad prevista del servicio.")

    if not unidad_limpia:
        pendientes.append("Falta unidad de medida.")

    # Presupuesto estimado (solo con precio de referencia, unidad compatible y moneda explícita)
    costo_estimado: float | None = None
    moneda: str | None = None
    precio_usado: float | None = None
    fuente_precio: str | None = None

    if precio_ref is None or precio_ref.get("precioUnitario") is None:
        pendientes.append("Falta precio de referencia.")
    else:
        mon = _normalizar_moneda(precio_ref.get("moneda"))
        u_ref = (precio_ref.get("unidad") or "").strip() or None
        if not mon:
            pendientes.append("Falta moneda identificada en el precio de referencia.")
        elif not u_ref or not unidad_limpia:
            pendientes.append("Falta unidad para validar compatibilidad del precio de referencia.")
        elif not _unidades_compatibles(unidad_limpia, u_ref):
            pendientes.append(
                f"Unidad incompatible para valorizar ({unidad_limpia} vs. precio en {u_ref})."
            )
        elif cantidad_prevista is not None:
            precio_usado = float(precio_ref["precioUnitario"])
            moneda = mon
            costo_estimado = round(cantidad_prevista * precio_usado, 2)
            fuente_precio = precio_ref.get("fuente")

    # Stock y faltante (aplica solo a insumos de hacienda propia con producto identificado)
    stock_disp_out: float | None = None
    faltante: float | None = None
    if tipo_item == "insumo" and id_producto is not None:
        if alcance == "terceros":
            stock_disp_out = None
            faltante = 0.0
        else:
            if stock_disponible is not None:
                if unidad_stock and unidad_limpia and not _unidades_compatibles(unidad_limpia, unidad_stock):
                    pendientes.append(
                        f"Unidad incompatible para comparar stock ({unidad_limpia} vs. stock en {unidad_stock})."
                    )
                else:
                    stock_disp_out = round(float(stock_disponible), 3)
                    if cantidad_prevista is not None:
                        faltante = round(max(0.0, cantidad_prevista - stock_disp_out), 3)

    return {
        "idNecesidad": id_necesidad,
        "idTarea": id_tarea,
        "idProducto": id_producto,
        "tipo": tipo_item,
        "concepto": concepto,
        "cabezas": cabezas,
        "dosisPorCabeza": float(dosis_por_cabeza) if dosis_por_cabeza is not None else None,
        "cantidadPrevista": cantidad_prevista,
        "unidad": unidad_limpia,
        "formula": formula,
        "precioReferencia": precio_usado,
        "moneda": moneda,
        "fuentePrecio": fuente_precio,
        "costoEstimado": costo_estimado,
        "esEstimado": True,
        "stockDisponible": stock_disp_out,
        "faltante": faltante,
        "datosPendientes": list(dict.fromkeys(pendientes)),
    }


def _armar_resumen_unidad(
    *,
    id_jornada: int | None,
    id_tarea: int | None,
    titulo: str,
    actividad: str,
    alcance: str,
    dueno: str | None,
    fecha_programada: str | None,
    cerrada: bool,
    cabezas_previstas: int | None,
    items: list[dict],
    real_insumos_moneda: dict[str, float],
    real_honorarios_moneda: dict[str, float],
    real_pendientes: list[str],
    hoy: date,
) -> dict:
    """Consolida estimado vs. real y ventana de 10 días para una jornada o tarea suelta."""
    est_por_moneda: dict[str, float] = defaultdict(float)
    est_insumos_moneda: dict[str, float] = defaultdict(float)
    est_honorarios_moneda: dict[str, float] = defaultdict(float)
    datos_pendientes: list[str] = []

    for it in items:
        datos_pendientes.extend(it["datosPendientes"])
        if it["costoEstimado"] is not None and it["moneda"]:
            m = it["moneda"]
            est_por_moneda[m] = round(est_por_moneda[m] + it["costoEstimado"], 2)
            if it["tipo"] == "honorario":
                est_honorarios_moneda[m] = round(est_honorarios_moneda[m] + it["costoEstimado"], 2)
            else:
                est_insumos_moneda[m] = round(est_insumos_moneda[m] + it["costoEstimado"], 2)

    real_por_moneda: dict[str, float] = defaultdict(float)
    for m, v in real_insumos_moneda.items():
        real_por_moneda[m] = round(real_por_moneda[m] + v, 2)
    for m, v in real_honorarios_moneda.items():
        real_por_moneda[m] = round(real_por_moneda[m] + v, 2)

    if not real_por_moneda:
        estado_real = "pendiente"
        if not real_pendientes:
            real_pendientes = ["Sin evidencia de costo real registrada todavía."]
    elif real_pendientes:
        estado_real = "parcial"
    else:
        estado_real = "verificado"

    monedas = sorted(set(est_por_moneda) | set(real_por_moneda))
    comparacion = []
    for m in monedas:
        est = est_por_moneda.get(m)
        real = real_por_moneda.get(m)
        comparacion.append({
            "moneda": m,
            "estimado": est,
            "real": real,
            "diferencia": round(real - est, 2) if est is not None and real is not None else None,
            "insumosEstimado": est_insumos_moneda.get(m),
            "honorariosEstimado": est_honorarios_moneda.get(m),
            "insumosReal": real_insumos_moneda.get(m),
            "honorariosReal": real_honorarios_moneda.get(m),
        })

    dias_hasta: int | None = None
    en_ventana_10 = False
    if fecha_programada:
        dias_hasta = (_d(fecha_programada) - hoy).days
        en_ventana_10 = (not cerrada) and (dias_hasta <= VENTANA_FALTANTE_DIAS)

    faltantes_items = [
        {
            "idJornada": id_jornada,
            "idTarea": it["idTarea"] or id_tarea,
            "idProducto": it["idProducto"],
            "concepto": it["concepto"],
            "cantidadPrevista": it["cantidadPrevista"],
            "stockDisponible": it["stockDisponible"],
            "faltante": it["faltante"],
            "unidad": it["unidad"],
            "precioReferencia": it["precioReferencia"],
            "moneda": it["moneda"],
            "subtotalFaltanteEstimado": (
                round(it["faltante"] * it["precioReferencia"], 2)
                if it["faltante"] is not None and it["precioReferencia"] is not None
                else None
            ),
            "diasHasta": dias_hasta,
            "enVentanaAviso": en_ventana_10,
            "tituloJornada": titulo,
            "actividad": actividad,
            "fechaProgramada": fecha_programada,
        }
        for it in items
        if it["faltante"] is not None and it["faltante"] > 0 and alcance == "propia"
    ]

    return {
        "idJornada": id_jornada,
        "idTarea": id_tarea,
        "titulo": titulo,
        "actividad": actividad,
        "alcance": alcance,
        "dueno": dueno,
        "fechaProgramada": fecha_programada,
        "diasHasta": dias_hasta,
        "enVentana10Dias": en_ventana_10,
        "cabezasPrevistas": cabezas_previstas,
        "items": items,
        "estimadoPorMoneda": dict(est_por_moneda),
        "realPorMoneda": dict(real_por_moneda),
        "estadoCostoReal": estado_real,
        "motivosCostoRealPendiente": list(dict.fromkeys(real_pendientes)),
        "comparacionPorMoneda": comparacion,
        "faltantes": faltantes_items,
        "datosPendientes": list(dict.fromkeys(datos_pendientes)),
    }


def _acumular_anual(unidades: list[dict]) -> dict:
    """Total anual separado por moneda y por alcance (propia / terceros), sin mezclar monedas."""
    def _vacio():
        return defaultdict(lambda: {
            "estimado": 0.0,
            "real": 0.0,
            "insumosEstimado": 0.0,
            "honorariosEstimado": 0.0,
            "insumosReal": 0.0,
            "honorariosReal": 0.0,
        })

    propia = _vacio()
    terceros = _vacio()
    total = _vacio()
    monedas: set[str] = set()

    for u in unidades:
        destino = terceros if u["alcance"] == "terceros" else propia
        for comp in u["comparacionPorMoneda"]:
            m = comp["moneda"]
            monedas.add(m)
            for campo in ("estimado", "real", "insumosEstimado", "honorariosEstimado", "insumosReal", "honorariosReal"):
                val = comp.get(campo)
                if val is not None:
                    destino[m][campo] = round(destino[m][campo] + val, 2)
                    total[m][campo] = round(total[m][campo] + val, 2)

    return {
        "monedas": sorted(monedas),
        "propia": {m: dict(v) for m, v in sorted(propia.items())},
        "terceros": {m: dict(v) for m, v in sorted(terceros.items())},
        "totalGeneral": {m: dict(v) for m, v in sorted(total.items())},
        "jornadasConDatosPendientes": sum(1 for u in unidades if u["datosPendientes"]),
        "jornadasConCostoRealPendiente": sum(1 for u in unidades if u["estadoCostoReal"] != "verificado"),
    }


# ---------------------------------------------------------------- servicio principal de lectura


def resumen_presupuesto(
    ejercicio: int,
    modo: str = "calendario",
    alcance: str | None = None,
    hoy: date | None = None,
    *,
    id_establecimiento: int | None = None,
) -> dict:
    """Resumen de solo lectura de cantidades previstas, presupuesto estimado vs. real y faltantes.

    No escribe nada en base de datos, no crea compras y no envía comunicaciones.
    """
    if modo not in ("calendario", "ganadero"):
        raise ValueError("Elegí el modo del presupuesto: año calendario o ejercicio ganadero.")
    if not 1 <= ejercicio <= 9998:
        raise ValueError("Elegí un año válido para el presupuesto.")
    hoy = hoy or date.today()

    rango = (
        periodos.rango(ejercicio, "ejercicio")
        if modo == "ganadero"
        else (date(ejercicio, 1, 1), date(ejercicio, 12, 31))
    )

    datos_agenda = agenda.tareas(
        alcance=alcance, rango_programado=rango, id_establecimiento=id_establecimiento
    )
    jornadas_lista = [
        j for j in jornadas.listar_para_tablero(
            rango_programado=rango, alcance=alcance, id_establecimiento=id_establecimiento
        )
        if j.get("fechaTentativa") or j.get("ejercicio") == ejercicio
    ]
    tareas_en_rango = [
        t for t in datos_agenda["items"]
        if t.get("fechaProgramada") or t.get("ejercicio") == ejercicio
    ]
    tareas_por_id = {int(t["idTarea"]): t for t in tareas_en_rango}
    tareas_en_jornada = {int(t["idTarea"]) for j in jornadas_lista for t in j.get("tareas", [])}
    tareas_sueltas = [t for t in tareas_en_rango if int(t["idTarea"]) not in tareas_en_jornada]

    todos_ids_tareas = sorted(set(tareas_por_id.keys()) | tareas_en_jornada)
    necesidades_map = _necesidades_de_tareas(todos_ids_tareas)
    prods_nombre, prods_id = _productos_sanitarios_por_nombre()
    frascos_rows = _frascos_activos()

    # Identificar productos y subtipos veterinarios referenciados para consultar precios en bloque
    ids_productos_ref: set[int] = set()
    subtipos_ref: set[str] = set()
    for t_id, necs in necesidades_map.items():
        t_obj = tareas_por_id.get(t_id)
        if t_obj and t_obj.get("subtipoTrabajo"):
            subtipos_ref.add(t_obj["subtipoTrabajo"])
        for n in necs:
            p = prods_nombre.get(_norm(n.get("concepto")))
            if p:
                ids_productos_ref.add(int(p["idProducto"]))

    precios_prod = _precios_referencia_productos(list(ids_productos_ref))
    precios_hon = _precios_referencia_honorarios(list(subtipos_ref))

    # Recolectar ejecuciones reales (aplicaciones y trabajos) de jornadas y tareas sueltas
    ej_por_jornada = _ejecuciones_de_jornadas([int(j["idJornada"]) for j in jornadas_lista])
    ids_aplicaciones: set[int] = set()
    ids_trabajos: set[int] = set()
    for ejs in ej_por_jornada.values():
        for e in ejs:
            if e.get("idAplicacion"):
                ids_aplicaciones.add(int(e["idAplicacion"]))
            if e.get("idTrabajo"):
                ids_trabajos.add(int(e["idTrabajo"]))
    for t in datos_agenda["items"]:
        if t.get("idAplicacion"):
            ids_aplicaciones.add(int(t["idAplicacion"]))
        if t.get("idTrabajo"):
            ids_trabajos.add(int(t["idTrabajo"]))

    reales_apl = _costos_reales_aplicaciones(list(ids_aplicaciones))
    reales_trab = _costos_reales_trabajos(list(ids_trabajos))

    unidades_out: list[dict] = []

    def _evaluar_necesidades(lista_tareas: list[dict], fecha_ref: str | None, alcance_u: str, cab_default: int | None) -> list[dict]:
        fecha_corte = max(hoy, _d(fecha_ref)) if fecha_ref else hoy
        out_items: list[dict] = []
        for t_info in lista_tareas:
            tid = int(t_info["idTarea"])
            t_full = tareas_por_id.get(tid, {})
            cab = (
                t_info.get("cabezasPrevistas")
                if t_info.get("cabezasPrevistas") is not None
                else (cab_default if cab_default is not None else t_full.get("cabezas"))
            )
            tipo_rec = t_info.get("tipoRecorrido") or t_full.get("tipoRecorrido")
            subtipo = t_full.get("subtipoTrabajo")
            for n in necesidades_map.get(tid, []):
                concepto = n["concepto"]
                prod = prods_nombre.get(_norm(concepto))
                if prod is not None:
                    pid = int(prod["idProducto"])
                    disp = _stock_disponible_a_fecha(frascos_rows, pid, fecha_corte)
                    out_items.append(calcular_item_presupuesto(
                        concepto=concepto,
                        tipo_item="insumo",
                        cabezas=cab,
                        dosis_por_cabeza=prod.get("dosisPorCabeza"),
                        unidad=n.get("unidad") or prod.get("unidadDosis"),
                        cantidad_manual=n.get("cantidadEstimada"),
                        precio_ref=precios_prod.get(pid),
                        stock_disponible=disp,
                        unidad_stock=prod.get("unidadDosis"),
                        alcance=alcance_u,
                        id_producto=pid,
                        id_necesidad=n["idNecesidad"],
                        id_tarea=tid,
                    ))
                else:
                    es_hon = _es_concepto_honorario(concepto, tipo_rec)
                    p_ref = precios_hon.get(subtipo) if es_hon and subtipo else None
                    out_items.append(calcular_item_presupuesto(
                        concepto=concepto,
                        tipo_item="honorario" if es_hon else "insumo",
                        cabezas=cab,
                        dosis_por_cabeza=None,
                        unidad=n.get("unidad"),
                        cantidad_manual=n.get("cantidadEstimada"),
                        precio_ref=p_ref,
                        stock_disponible=None,
                        unidad_stock=None,
                        alcance=alcance_u,
                        id_producto=None,
                        id_necesidad=n["idNecesidad"],
                        id_tarea=tid,
                    ))
        return out_items

    # 1. Jornadas TB05
    for j in jornadas_lista:
        jid = int(j["idJornada"])
        tareas_j = j.get("tareas") or []
        cerrada = j["estadoJornada"] in ("ejecutada", "cerrada_con_acta")
        fecha_j = j.get("fechaTentativa")
        items = _evaluar_necesidades(tareas_j, fecha_j, j["alcance"], j.get("cabezasPrevistas"))

        real_ins: dict[str, float] = defaultdict(float)
        real_hon: dict[str, float] = defaultdict(float)
        real_pend: list[str] = []

        ejs = ej_por_jornada.get(jid, [])
        if not ejs and not cerrada:
            real_pend.append("Jornada aún no ejecutada.")
        else:
            for e in ejs:
                if e.get("idAplicacion"):
                    ra = reales_apl.get(int(e["idAplicacion"]))
                    if ra:
                        for m, v in ra["porMoneda"].items():
                            real_ins[m] = round(real_ins[m] + v, 2)
                        real_pend.extend(ra["pendientes"])
                if e.get("idTrabajo"):
                    rt = reales_trab.get(int(e["idTrabajo"]))
                    if rt:
                        for m, v in rt["porMoneda"].items():
                            real_hon[m] = round(real_hon[m] + v, 2)
                        real_pend.extend(rt["pendientes"])
            # También considerar enlaces directos en las tareas de la jornada si no hubo ejecución TB05 con enlace
            if not ejs:
                for tj in tareas_j:
                    tf = tareas_por_id.get(int(tj["idTarea"]), {})
                    if tf.get("idAplicacion") and int(tf["idAplicacion"]) in reales_apl:
                        ra = reales_apl[int(tf["idAplicacion"])]
                        for m, v in ra["porMoneda"].items():
                            real_ins[m] = round(real_ins[m] + v, 2)
                        real_pend.extend(ra["pendientes"])
                    if tf.get("idTrabajo") and int(tf["idTrabajo"]) in reales_trab:
                        rt = reales_trab[int(tf["idTrabajo"])]
                        for m, v in rt["porMoneda"].items():
                            real_hon[m] = round(real_hon[m] + v, 2)
                        real_pend.extend(rt["pendientes"])

        primera_t = tareas_j[0]["idTarea"] if tareas_j else j.get("idTareaCampania")
        unidades_out.append(_armar_resumen_unidad(
            id_jornada=jid,
            id_tarea=primera_t,
            titulo=j["titulo"],
            actividad=jornadas._etiqueta_actividad(j["actividad"]),
            alcance=j["alcance"],
            dueno=j.get("dueno"),
            fecha_programada=fecha_j,
            cerrada=cerrada,
            cabezas_previstas=j.get("cabezasPrevistas"),
            items=items,
            real_insumos_moneda=dict(real_ins),
            real_honorarios_moneda=dict(real_hon),
            real_pendientes=real_pend,
            hoy=hoy,
        ))

    # 2. Tareas sueltas (sin jornada)
    for t in tareas_sueltas:
        tid = int(t["idTarea"])
        cerrada = t["estado"] == "hecha"
        fecha_t = t.get("fechaProgramada")
        items = _evaluar_necesidades(
            [{"idTarea": tid, "cabezasPrevistas": t.get("cabezas"), "tipoRecorrido": t["tipoRecorrido"]}],
            fecha_t,
            t["alcance"],
            t.get("cabezas"),
        )
        real_ins = {}
        real_hon = {}
        real_pend = []
        if not cerrada and not t.get("idAplicacion") and not t.get("idTrabajo"):
            real_pend.append("Actividad aún no ejecutada.")
        else:
            if t.get("idAplicacion") and int(t["idAplicacion"]) in reales_apl:
                ra = reales_apl[int(t["idAplicacion"])]
                real_ins = dict(ra["porMoneda"])
                real_pend.extend(ra["pendientes"])
            if t.get("idTrabajo") and int(t["idTrabajo"]) in reales_trab:
                rt = reales_trab[int(t["idTrabajo"])]
                real_hon = dict(rt["porMoneda"])
                real_pend.extend(rt["pendientes"])

        act = t.get("subtipoTrabajo") or ("Destete" if t["tipoRecorrido"] == "destete" else t["titulo"])
        unidades_out.append(_armar_resumen_unidad(
            id_jornada=None,
            id_tarea=tid,
            titulo=t["titulo"],
            actividad=jornadas._etiqueta_actividad(act),
            alcance=t["alcance"],
            dueno=t.get("dueno"),
            fecha_programada=fecha_t,
            cerrada=cerrada,
            cabezas_previstas=t.get("cabezas"),
            items=items,
            real_insumos_moneda=real_ins,
            real_honorarios_moneda=real_hon,
            real_pendientes=real_pend,
            hoy=hoy,
        ))

    faltantes_ventana = [
        f for u in unidades_out for f in u["faltantes"] if f["enVentanaAviso"]
    ]
    faltantes_ventana.sort(key=lambda x: (x["diasHasta"] if x["diasHasta"] is not None else 999, x["concepto"]))

    return {
        "ejercicio": ejercicio,
        "modo": modo,
        "alcance": alcance,
        "hoy": hoy.isoformat(),
        "jornadas": unidades_out,
        "faltantesVentana10Dias": faltantes_ventana,
        "resumenAnual": _acumular_anual(unidades_out),
    }


def avisos_faltantes_para_tablero(
    ejercicio: int,
    modo: str = "calendario",
    alcance: str | None = None,
    hoy: date | None = None,
    *,
    id_establecimiento: int | None = None,
) -> tuple[list[dict], dict]:
    """Devuelve `(avisos_faltantes, presupuesto_compacto)` para proyectar en `tablero.tablero()`.

    Solo lectura: nunca crea compras ni envía comunicaciones.
    """
    res = resumen_presupuesto(
        ejercicio, modo, alcance, hoy=hoy, id_establecimiento=id_establecimiento
    )
    avisos: list[dict] = []
    for f in res["faltantesVentana10Dias"]:
        unidad_txt = f" {f['unidad']}" if f.get("unidad") else ""
        dias = f["diasHasta"]
        if dias is None:
            cuando = "próximamente"
        elif dias < 0:
            cuando = f"atrasada {abs(dias)} días"
        elif dias == 0:
            cuando = "hoy"
        elif dias == 1:
            cuando = "mañana"
        else:
            cuando = f"en {dias} días"
        avisos.append({
            "tipo": "faltante-insumo",
            "texto": (
                f"Faltan {f['faltante']:g}{unidad_txt} de {f['concepto']} para «{f['tituloJornada']}» "
                f"({cuando}). Sergio puede generar el pedido manual."
            ),
            "destinatario": "Sergio",
            "requierePedidoManual": True,
            "idJornada": f["idJornada"],
            "idTarea": f["idTarea"],
            "idProducto": f["idProducto"],
            "concepto": f["concepto"],
            "faltante": f["faltante"],
            "unidad": f["unidad"],
            "diasHasta": dias,
        })

    compacto = {
        "resumenAnual": res["resumenAnual"],
        "cantidadFaltantesVentana": len(res["faltantesVentana10Dias"]),
        "jornadas": res["jornadas"],
    }
    return avisos, compacto


# ---------------------------------------------------------------- pedido manual de Sergio


def generar_pedido_manual(datos: dict, usuario: str | None) -> dict:
    """Genera un borrador de pedido manual iniciado por Sergio (FR-T10 / PA-08).

    - Reservado a Administrador (exigido en el router).
    - NO crea compras en `dbo.Compras` ni envía correos/mensajes externos.
    - Si se indica `idTarea` (o `idJornada` con tarea vinculada) y `registrarConstancia` es True,
      deja constancia auditada en `GanTareaEvento` (`Tipo = 'nota'`).
    """
    from src.db.connection import execute_write, fetch_one, ganaderia_transaction

    id_jornada = int(datos["idJornada"]) if datos.get("idJornada") else None
    id_tarea = int(datos["idTarea"]) if datos.get("idTarea") else None
    nota = (datos.get("nota") or "").strip() or None
    registrar_constancia = bool(datos.get("registrarConstancia", True))
    raw_items = datos.get("items") or []

    prods_nombre, prods_id = _productos_sanitarios_por_nombre()

    items_norm: list[dict] = []
    if raw_items:
        for it in raw_items:
            concepto = (it.get("concepto") or "").strip()
            if not concepto:
                raise ValueError("Cada renglón del pedido necesita el insumo o concepto.")
            cant = float(it.get("cantidad") or 0)
            if cant <= 0:
                raise ValueError(f"La cantidad pedida de «{concepto}» debe ser mayor a cero.")
            pid = int(it["idProducto"]) if it.get("idProducto") else None
            if pid is None:
                p = prods_nombre.get(_norm(concepto))
                pid = int(p["idProducto"]) if p else None
            unidad = (it.get("unidad") or "").strip() or (prods_id[pid]["unidadDosis"] if pid in prods_id else None)
            items_norm.append({
                "idProducto": pid,
                "concepto": concepto,
                "cantidad": round(cant, 3),
                "unidad": unidad,
            })
    elif id_jornada is not None or id_tarea is not None:
        # Calcular faltantes automáticamente desde la jornada/tarea indicada (sin escribir nada todavía)
        ejercicio = int(datos.get("ejercicio") or date.today().year)
        hoy = _d(datos["hoy"]) if datos.get("hoy") else date.today()
        res = resumen_presupuesto(ejercicio, "calendario", hoy=hoy)
        unidad = next(
            (u for u in res["jornadas"]
             if (id_jornada is not None and u["idJornada"] == id_jornada)
             or (id_jornada is None and id_tarea is not None and u["idTarea"] == id_tarea)),
            None,
        )
        if unidad is None:
            raise LookupError("No se encontró la jornada o actividad indicada para armar el pedido.")
        if id_tarea is None:
            id_tarea = unidad.get("idTarea")
        for f in unidad["faltantes"]:
            items_norm.append({
                "idProducto": f["idProducto"],
                "concepto": f["concepto"],
                "cantidad": f["faltante"],
                "unidad": f["unidad"],
            })

    if not items_norm:
        raise ValueError("No hay faltantes ni cantidades válidas para armar el pedido.")

    precios = _precios_referencia_productos([i["idProducto"] for i in items_norm if i["idProducto"]])
    totales_moneda: dict[str, float] = defaultdict(float)
    items_out: list[dict] = []
    lineas_texto: list[str] = []

    for it in items_norm:
        pr = precios.get(it["idProducto"]) if it["idProducto"] else None
        precio_u = None
        moneda = None
        subtotal = None
        if pr and pr.get("moneda") and _unidades_compatibles(it.get("unidad"), pr.get("unidad")):
            precio_u = float(pr["precioUnitario"])
            moneda = pr["moneda"]
            subtotal = round(it["cantidad"] * precio_u, 2)
            totales_moneda[moneda] = round(totales_moneda[moneda] + subtotal, 2)
        items_out.append({
            **it,
            "precioReferencia": precio_u,
            "moneda": moneda,
            "subtotalEstimado": subtotal,
        })
        u_txt = f" {it['unidad']}" if it.get("unidad") else ""
        lineas_texto.append(f"- {it['concepto']}: {it['cantidad']:g}{u_txt}")

    texto_resumen = "Pedido manual de insumos sanitarios:\n" + "\n".join(lineas_texto)
    if nota:
        texto_resumen += f"\nNota: {nota}"

    constancia_registrada = False
    if registrar_constancia and (id_tarea is not None or id_jornada is not None):
        with ganaderia_transaction("agenda"):
            tarea_destino = id_tarea
            if tarea_destino is None and id_jornada is not None and _tabla_existe("GanJornadaTarea"):
                row = fetch_one(
                    "SELECT TOP 1 IdTarea AS idTarea FROM dbo.GanJornadaTarea "
                    "WHERE IdJornada = ? AND Anulado = 0 ORDER BY Orden, IdJornadaTarea",
                    (id_jornada,),
                )
                if row:
                    tarea_destino = int(row["idTarea"])
            if tarea_destino is not None and _tabla_existe("GanTareaEvento"):
                resumen_corto = "; ".join(
                    f"{i['concepto']} ({i['cantidad']:g}{(' ' + i['unidad']) if i.get('unidad') else ''})"
                    for i in items_out
                )
                motivo_ev = f"Pedido manual preparado: {resumen_corto}"
                if nota:
                    motivo_ev = f"{motivo_ev} · {nota}"
                execute_write(
                    "INSERT INTO dbo.GanTareaEvento (IdTarea, Tipo, Motivo, Usuario) VALUES (?, N'nota', ?, ?)",
                    (tarea_destino, motivo_ev[:300], usuario),
                )
                constancia_registrada = True

    return {
        "estado": "borrador_manual",
        "generadoPor": usuario,
        "fechaGeneracion": datetime.now().replace(microsecond=0).isoformat(),
        "idJornada": id_jornada,
        "idTarea": id_tarea,
        "items": items_out,
        "totalesEstimadosPorMoneda": dict(totales_moneda),
        "textoResumen": texto_resumen,
        "nota": nota,
        "constanciaRegistrada": constancia_registrada,
        "creoCompra": False,
        "envioComunicacion": False,
    }
