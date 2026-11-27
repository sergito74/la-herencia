"""Valuación estimada del stock de hacienda propia a una fecha (052 FR-008 / FR-020, etapa 1).

Valor neto de realización estimado = Σ cabezas × kg × precio $/kg de la categoría × (1 − % gastos de venta).
- Precio $/kg de la categoría = INMAG (Mercado Agroganadero, Cañuelas) del día × coeficiente de la categoría.
- Coeficiente = mediana, en nuestras propias ventas desde 2016 con kg reales, de ($/kg de la venta ÷ INMAG del día).
  Una categoría con menos de MIN_VENTAS ventas toma el de la categoría de la que evoluciona (mismo sexo, orden menor
  más cercano) o, si no hay, la siguiente con datos; sin ninguna, 1.
- Reglas de Sergio por categoría (GanValuacionRegla): toro usado = 500 kg de novillo (coeficiente 1).
- % gastos de venta = comercialización ÷ ventas brutas del ejercicio (sin ventas, el de todos los ejercicios).
Es "estimada" hasta que Sergio confirme la valuación de cierre (etapa 2).
"""

from __future__ import annotations

import bisect
import statistics
import time
from collections import defaultdict
from datetime import date, datetime

MIN_VENTAS = 5
_cache: dict = {}


def _inmag_serie():
    from src.db.connection import fetch_all

    c = _cache.get("inmag")
    if c and time.time() - c[0] < 3600:
        return c[1]
    filas = fetch_all("SELECT Fecha f, Indice i FROM dbo.IndiceINMAG WHERE Indice > 0 ORDER BY Fecha")
    serie = ([str(r["f"])[:10] for r in filas], [float(r["i"]) for r in filas])
    _cache["inmag"] = (time.time(), serie)
    return serie


def inmag(fecha) -> float | None:
    fs, vs = _inmag_serie()
    k = bisect.bisect_right(fs, str(fecha)[:10]) - 1
    return vs[k] if k >= 0 else None


def coeficientes_desde_ventas(ratios: dict[int, list[float]], cats: dict) -> dict[int, float]:
    """Función pura. ratios: {categoría: [$/kg ÷ INMAG]}; cats: {id: {sexo, orden}}."""
    base = {c: statistics.median(v) for c, v in ratios.items() if len(v) >= MIN_VENTAS}
    out = {}
    for i, c in cats.items():
        if i in base:
            out[i] = base[i]
            continue
        mismos = sorted((j for j in base if cats[j]["sexo"] == c["sexo"]),
                        key=lambda j: (cats[j]["orden"] > c["orden"], abs(cats[j]["orden"] - c["orden"])))
        out[i] = base[mismos[0]] if mismos else 1.0
    return out


def coeficientes() -> dict[int, float]:
    from src.db.connection import fetch_all
    from src.features.ganaderia import categorias, stock

    c = _cache.get("coef")
    if c and time.time() - c[0] < 3600:
        return c[1]
    ct = stock.categoria_de_tipo_hacienda()
    ratios = defaultdict(list)
    for r in fetch_all(
            "SELECT v.Fecha f, d.IdTipoProducto t, d.Cantidad c, d.[Unidad de medida] u, d.[Peso Total] p, "
            "ISNULL(d.[Precio unitario (A)],0) + ISNULL(d.[Precio unitario (B)],0) pr "
            "FROM dbo.[Det_Ventas Hacienda] d JOIN dbo.[Venta Hacienda] v ON v.IdVenta = d.IdVenta "
            "JOIN dbo.[Tipo Documento] td ON td.IdTipoDocumento = v.IdTipoDocumento "
            "WHERE td.[Tipo Documento] NOT LIKE 'Nota de%' AND v.Fecha >= '2016-01-01'"):
        x = categorias.cabezas_y_kg(r["c"], r["u"], r["p"], None)
        cat = ct.get(r["t"])
        if not cat or not x["esHacienda"] or x["kgEstimado"] or not x["kg"] or x["kg"] <= 0:
            continue
        imp, i = float(r["c"] or 0) * float(r["pr"] or 0), inmag(r["f"])
        if imp > 0 and i:
            ratios[cat].append(imp / x["kg"] / i)
    cats = {r["i"]: r for r in fetch_all("SELECT IdCategoria i, Sexo sexo, Orden orden FROM dbo.GanCategoria")}
    out = coeficientes_desde_ventas(ratios, cats)
    _cache["coef"] = (time.time(), out)
    return out


def reglas() -> dict[int, dict]:
    from src.db.connection import fetch_all

    return {r["c"]: r for r in fetch_all("SELECT IdCategoria c, KgValuacion kg, CoefFijo coef, Motivo motivo "
                                        "FROM dbo.GanValuacionRegla")}


def valuar(filas_stock: list[dict], indice: float, coef: dict, regla: dict, pct_gastos: float) -> dict:
    """Función pura. filas_stock: [{idCategoria, categoria, cabezas, kg, ev}] (kg de la existencia)."""
    items, total, kg_tot, ev_tot = [], 0.0, 0.0, 0.0
    for f in filas_stock:
        if f["cabezas"] <= 0:
            continue
        rg = regla.get(f["idCategoria"]) or {}
        kg_cab = float(rg["kg"]) if rg.get("kg") else (f["kg"] / f["cabezas"] if f["cabezas"] else 0)
        k = float(rg["coef"]) if rg.get("coef") else coef.get(f["idCategoria"], 1.0)
        precio = indice * k
        valor = f["cabezas"] * kg_cab * precio * (1 - pct_gastos)
        items.append({"categoria": f["categoria"], "cabezas": f["cabezas"], "kgCabeza": round(kg_cab, 1),
                      "precioKg": round(precio, 2), "coeficiente": round(k, 3), "valor": round(valor, 2),
                      "regla": rg.get("motivo")})
        total += valor
        kg_tot += f["kg"]
        ev_tot += f.get("ev") or 0
    return {"valor": round(total, 2), "kg": round(kg_tot, 1), "ev": round(ev_tot, 1), "items": items}


def valuacion_movimiento(m: dict, pct_gastos: float) -> dict | None:
    """Valúa las cabezas de un movimiento (traslado) igual que el inventario: kg de categoría × INMAG × coeficiente."""
    from src.features.ganaderia import stock

    i = inmag(m["fecha"])
    c = stock._catalogos()[0].get(m["categoria"])
    if not i or not c:
        return None
    kg = float(m["kg"]) if m.get("kg") else int(m["cabezas"]) * float(c["peso"] or 0)
    fila = {"idCategoria": m["categoria"], "categoria": c["nombre"], "cabezas": int(m["cabezas"]), "kg": kg}
    r = valuar([fila], i, coeficientes(), reglas(), pct_gastos)
    return {**r["items"][0], "kg": r["kg"]} if r["items"] else None


def valuacion(fecha: date, establecimiento: int | None, pct_gastos: float) -> dict | None:
    """None si no hay recuento base a esa fecha (stock desconocido)."""
    from src.features.ganaderia import stock

    st = stock.stock(fecha, establecimiento, "propia")
    if not st["bases"]:
        return None
    i = inmag(fecha)
    if not i:
        return None
    r = valuar(st["categorias"], i, coeficientes(), reglas(), pct_gastos)
    return {**r, "fecha": fecha.isoformat(), "inmag": i, "pctGastos": round(pct_gastos, 4)}


# ======================================================================================================
# Etapa 2 · valuación confirmada al cierre (US3, FR-008, T055/T056). Research R12.
# ======================================================================================================

def huella_stock(filas: list[dict]) -> str:
    """Hash de cabezas por categoría: si cambia entre la vista previa y la confirmación, se pide reconfirmar."""
    import hashlib
    import json

    base = sorted((int(f["idCategoria"]), int(f["cabezas"])) for f in filas if int(f["cabezas"]) > 0)
    return hashlib.sha256(json.dumps(base).encode()).hexdigest()


def agrupar_stock(categorias: list[dict]) -> list[dict]:
    """Stock propio por categoría (suma los campos); el kg es estimado si alguna parte lo es."""
    acc: dict[int, dict] = {}
    for f in categorias:
        a = acc.setdefault(f["idCategoria"], {"idCategoria": f["idCategoria"], "categoria": f["categoria"],
                                              "orden": f.get("orden", 0), "cabezas": 0, "kg": 0.0, "kgEstimado": False})
        a["cabezas"] += int(f["cabezas"])
        a["kg"] += float(f["kg"] or 0)
        a["kgEstimado"] = a["kgEstimado"] or bool(f.get("kgEstimado"))
    return sorted((a for a in acc.values() if a["cabezas"] > 0), key=lambda a: a["orden"])


def armar_cierre(stock_cierre: list[dict], precios: dict[int, dict], pct_gastos: float, tc: float | None,
                 apertura: dict[int, dict] | None) -> dict:
    """Función pura. Valor neto de realización por categoría y apertura de la diferencia de inventario en US$.

    - Valor neto = cabezas x kg/cab x $/kg x (1 - % gastos de venta) (FR-008).
    - Con apertura {idCategoria: {kg, precioKgUSD}} (stock y precio neto del cierre anterior):
      producción = (kg cierre - kg apertura) x US$/kg cierre; tenencia = kg apertura x (US$/kg cierre - US$/kg apertura).
      Por construcción, producción + tenencia = valor cierre - valor apertura (US$, netos de gastos).
    """
    items, faltan = [], []
    neto_tot = bruto_tot = usd_tot = 0.0
    for f in stock_cierre:
        p = precios.get(f["idCategoria"])
        kg_cab = f["kg"] / f["cabezas"] if f["cabezas"] else 0.0
        if not p or not p.get("precioKg"):
            faltan.append(f["categoria"])
            items.append({**f, "kgCab": round(kg_cab, 1), "precioKg": None, "fuente": None, "valorBruto": None,
                          "valorNeto": None, "valorUSD": None, "idPrecio": None})
            continue
        bruto = f["cabezas"] * kg_cab * float(p["precioKg"])
        neto = bruto * (1 - pct_gastos)
        v_usd = neto / tc if tc else None
        items.append({**f, "kgCab": round(kg_cab, 1), "precioKg": float(p["precioKg"]), "idPrecio": p.get("idPrecio"),
                      "fuente": p.get("fuente"), "fechaDato": p.get("fechaDato"), "corregido": bool(p.get("corregido")),
                      "valorBruto": round(bruto, 2), "valorNeto": round(neto, 2),
                      "valorUSD": round(v_usd, 2) if v_usd is not None else None})
        bruto_tot += bruto
        neto_tot += neto
        usd_tot += v_usd or 0.0
    produccion = tenencia = None
    if apertura is not None and tc and not faltan:
        produccion = tenencia = 0.0
        cierre_por = {i["idCategoria"]: i for i in items}
        for c in {f["idCategoria"] for f in stock_cierre} | set(apertura):
            ci, ap = cierre_por.get(c), apertura.get(c) or {"kg": 0.0, "precioKgUSD": None}
            kg_c = float(ci["kg"]) if ci else 0.0
            p_c = (ci["precioKg"] * (1 - pct_gastos) / tc) if ci else None
            p_a = ap.get("precioKgUSD")
            if p_c is None:  # categoría que ya no está al cierre: su valor inicial sale como producción negativa
                produccion -= float(ap["kg"]) * (p_a or 0.0)
                continue
            if p_a is None:  # categoría nueva: sin precio de apertura, todo es producción
                produccion += kg_c * p_c
                continue
            produccion += (kg_c - float(ap["kg"])) * p_c
            tenencia += float(ap["kg"]) * (p_c - p_a)
        produccion, tenencia = round(produccion, 2), round(tenencia, 2)
    return {"categorias": items, "faltanPrecios": faltan, "pctGastosVenta": round(pct_gastos, 6), "tcBna": tc,
            "valorBruto": round(bruto_tot, 2), "valorNeto": round(neto_tot, 2), "valorUSD": round(usd_tot, 2),
            "produccionUSD": produccion, "tenenciaUSD": tenencia, "huellaStock": huella_stock(stock_cierre)}


def _precios_vigentes(ejercicio: int) -> dict[int, dict]:
    from src.db.connection import fetch_all

    filas = fetch_all(
        "SELECT p.IdPrecio AS idPrecio, p.IdCategoria AS idCategoria, p.PrecioKg AS precioKg, p.FechaDato AS fechaDato, "
        "p.CorregidoAMano AS corregido, ISNULL(f.Fuente, 'Manual') AS fuente FROM dbo.GanPrecioCierre p "
        "LEFT JOIN dbo.GanPrecioCierreFuente f ON f.IdFuente = p.IdFuente WHERE p.Ejercicio = ? AND p.Vigente = 1",
        (ejercicio,))
    return {f["idCategoria"]: f for f in filas}


def _apertura(ejercicio: int) -> dict[int, dict] | None:
    """Stock y precio neto en US$/kg del cierre anterior confirmado (None si no hay)."""
    from src.db.connection import fetch_all

    filas = fetch_all(
        "SELECT d.IdCategoria AS c, d.Cabezas AS cab, d.KgCab AS kg, d.ValorUSD AS usd FROM dbo.GanValuacionCierreDetalle d "
        "JOIN dbo.GanValuacionCierre v ON v.IdValuacion = d.IdValuacion "
        "WHERE v.Ejercicio = ? AND v.Vigente = 1 AND v.Estado = 'Confirmada'", (ejercicio - 1,))
    if not filas:
        return None
    out = {}
    for f in filas:
        kg = float(f["cab"]) * float(f["kg"] or 0)
        out[f["c"]] = {"kg": kg, "precioKgUSD": (float(f["usd"]) / kg) if kg and f["usd"] is not None else None}
    return out


def fecha_cierre(ejercicio: int) -> date:
    from src.features.ganaderia import periodos

    return periodos.rango(ejercicio, "ejercicio")[1]


def borrador_cierre(ejercicio: int) -> dict:
    """T055: la valuación propuesta del cierre (sin grabar)."""
    from src.features.cotizaciones.dolar_gestion import tc_pesos
    from src.features.ganaderia import resultado, stock

    fecha = fecha_cierre(ejercicio)
    st = stock.stock(fecha, None, "propia")
    filas = agrupar_stock(st["categorias"])
    r = armar_cierre(filas, _precios_vigentes(ejercicio), resultado.pct_gastos(ejercicio), tc_pesos(fecha),
                     _apertura(ejercicio))
    avisos = []
    if not st["bases"]:
        avisos.append("No hay un recuento o acta de base para el stock al cierre.")
    if r["faltanPrecios"]:
        avisos.append("Falta el precio de: " + ", ".join(r["faltanPrecios"]) + ".")
    if r["produccionUSD"] is None:
        avisos.append("Sin cierre anterior confirmado: no se abre la diferencia en producción y tenencia.")
    return {**r, "ejercicio": ejercicio, "fechaCierre": fecha.isoformat(), "estado": "Borrador", "origen": "Calculada",
            "avisos": avisos}


class CierreDesactualizado(Exception):
    """Las cabezas cambiaron desde la vista previa (HTTP 409)."""

    def __init__(self, diferencias: list[dict]):
        super().__init__("Las cabezas cambiaron desde que se armó la valuación. Revisá y volvé a confirmar.")
        self.diferencias = diferencias


class YaConfirmada(Exception):
    """Ya hay una valuación confirmada vigente para el ejercicio (HTTP 409). Solo se reconfirma si quedó a reconfirmar."""


def confirmar_cierre(ejercicio: int, huella: str, usuario: str | None, borrador_fn=None) -> dict:
    """T056 (FR-024): relee, compara la huella, exige precio con fuente y graba Confirmada, todo con el bloqueo."""
    from src.db.connection import execute_write_transaction, ganaderia_transaction

    from src.db.connection import fetch_one

    with ganaderia_transaction("valuacion", ejercicio):
        vigente = fetch_one("SELECT Estado AS estado FROM dbo.GanValuacionCierre WHERE Ejercicio = ? AND Vigente = 1",
                            (ejercicio,))
        if vigente and vigente["estado"] == "Confirmada":
            raise YaConfirmada("La valuación de este cierre ya está confirmada.")
        b = (borrador_fn or borrador_cierre)(ejercicio)
        if b["huellaStock"] != huella:
            raise CierreDesactualizado([{"categoria": c["categoria"], "cabezas": c["cabezas"]} for c in b["categorias"]])
        if b["faltanPrecios"]:
            raise ValueError("Falta el precio con su fuente de: " + ", ".join(b["faltanPrecios"]) + ".")
        stmts: list = [
            ("UPDATE dbo.GanValuacionCierre SET Vigente = 0 WHERE Ejercicio = ? AND Vigente = 1", (ejercicio,)),
            ("INSERT INTO dbo.GanValuacionCierre (Ejercicio, FechaCierre, Estado, Origen, TcBna, PctGastosVenta, HuellaStock, "
             "ConfirmadoPor, FechaConfirmacion, Usuario) OUTPUT INSERTED.IdValuacion "
             "VALUES (?, ?, 'Confirmada', 'Calculada', ?, ?, ?, ?, SYSDATETIME(), ?)",
             (ejercicio, b["fechaCierre"], b["tcBna"], b["pctGastosVenta"], huella, usuario, usuario)),
        ]
        for c in b["categorias"]:
            stmts.append(lambda res, c=c: (
                "INSERT INTO dbo.GanValuacionCierreDetalle (IdValuacion, IdCategoria, Cabezas, KgCab, KgEstimado, IdPrecio, "
                "PrecioKg, ValorBruto, ValorNeto, ValorUSD) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (res[1], c["idCategoria"], c["cabezas"], c["kgCab"], c["kgEstimado"], c["idPrecio"], c["precioKg"],
                 c["valorBruto"], c["valorNeto"], c["valorUSD"])))
        res = execute_write_transaction(stmts)
    return {"idValuacion": res[1], "estado": "Confirmada", "categorias": len(b["categorias"]), "valorNeto": b["valorNeto"]}


def valuacion_confirmada(fecha: date) -> dict | None:
    """T058: la valuación vigente confirmada (o a reconfirmar) con cierre en `fecha`, con la forma de `valuacion()`."""
    from src.db.connection import fetch_all

    filas = fetch_all(
        "SELECT v.IdValuacion AS id, v.Estado AS estado, v.Origen AS origen, v.PctGastosVenta AS pct, "
        "d.IdCategoria AS idCategoria, c.Nombre AS categoria, c.CoefEV AS coefEv, d.Cabezas AS cabezas, d.KgCab AS kgCab, "
        "d.PrecioKg AS precioKg, d.ValorNeto AS valorNeto FROM dbo.GanValuacionCierre v "
        "JOIN dbo.GanValuacionCierreDetalle d ON d.IdValuacion = v.IdValuacion "
        "JOIN dbo.GanCategoria c ON c.IdCategoria = d.IdCategoria "
        "WHERE v.Vigente = 1 AND v.Estado IN ('Confirmada', 'AReconfirmar') AND v.FechaCierre = ? ORDER BY c.Orden",
        (fecha,))
    if not filas:
        return None
    items = [{"categoria": f["categoria"], "cabezas": int(f["cabezas"]), "kgCabeza": float(f["kgCab"] or 0),
              "precioKg": float(f["precioKg"] or 0), "valor": float(f["valorNeto"]), "coeficiente": None, "regla": None}
             for f in filas]
    return {"valor": round(sum(i["valor"] for i in items), 2),
            "kg": round(sum(i["cabezas"] * i["kgCabeza"] for i in items), 1),
            "ev": round(sum(int(f["cabezas"]) * float(f["coefEv"] or 0) for f in filas), 1),
            "items": items, "fecha": fecha.isoformat(), "pctGastos": float(filas[0]["pct"] or 0),
            "confirmada": True, "estado": filas[0]["estado"], "origen": filas[0]["origen"]}


def revisar_reconfirmar(stock_fn=None) -> list[dict]:
    """T057: si el stock al cierre de una valuación confirmada cambió (movimientos con fecha <= cierre cargados
    después), la pasa a 'AReconfirmar' sin borrarla. Devuelve las valuaciones en ese estado."""
    from src.db.connection import execute_write, fetch_all
    from src.features.ganaderia import stock

    stock_fn = stock_fn or (lambda f: agrupar_stock(stock.stock(f, None, "propia")["categorias"]))
    afectadas = []
    for v in fetch_all("SELECT IdValuacion AS id, Ejercicio AS ejercicio, FechaCierre AS fecha, HuellaStock AS huella, "
                       "Estado AS estado FROM dbo.GanValuacionCierre WHERE Vigente = 1 "
                       "AND Estado IN ('Confirmada', 'AReconfirmar') AND Origen = 'Calculada'"):
        fecha = v["fecha"] if isinstance(v["fecha"], date) else date.fromisoformat(str(v["fecha"])[:10])
        if isinstance(fecha, datetime):
            fecha = fecha.date()
        cambio = huella_stock(stock_fn(fecha)) != v["huella"]
        if cambio and v["estado"] == "Confirmada":
            execute_write("UPDATE dbo.GanValuacionCierre SET Estado = 'AReconfirmar' WHERE IdValuacion = ? "
                          "AND Estado = 'Confirmada'", (v["id"],))
        if cambio:
            afectadas.append({**v, "estado": "AReconfirmar"})
    return afectadas
