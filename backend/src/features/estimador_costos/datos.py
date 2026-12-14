"""Lecturas de WC para el estimador (054). Solo SELECT."""

from __future__ import annotations

from datetime import date, datetime

from src.db.connection import fetch_all

_LABOR_RUBROS = {"Fumigacion", "Siembra", "Fertilizacion", "Disqueado"}
_FAMILIA = {"Herbicida": "herbicida", "Fungicida": "fungicida", "Insecticida": "insecticida",
            "Acaricida": "insecticida", "Fertilizante": "fertilizante", "Semilla": "semilla"}


def dia(v) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def es_labor(rubro: str | None) -> bool:
    return rubro in _LABOR_RUBROS


def ordenes(id_cultivo: int, id_campania: int) -> list[dict]:
    """Órdenes de trabajo distribuidas al cultivo/campaña, agrupadas por orden.

    Superficie de la orden = suma por lote del máximo por insumo (no se suma insumo por insumo)."""
    from src.features.ordenes.ejecucion_cultivo import sql_fecha_cultivo

    # 14/12/2026: la ejecución es la de ESTE cultivo (055: una orden de varios cultivos se ejecuta de a uno; la 168
    # quedaba sin fecha y el informe para la aseguradora mostraba la fecha de pedido como fecha de siembra).
    fecha_cultivo = sql_fecha_cultivo("OT", "D")
    filas = fetch_all(
        f"SELECT OT.IdOrdenTrabajo AS id, OT.FechaPedido AS pedido, {fecha_cultivo} AS ejecucion, OT.Estado AS estado, "
        "OT.IdTipoLabor AS labor, TL.Labor AS laborNombre, OT.IdContratistaContacto AS contratista, "
        "I.IdProducto AS idProducto, P.Producto AS producto, P.TipoProducto AS tipo, P.IngredienteActivo AS activo, D.IdLote AS lote, "
        "D.Superficie AS sup, D.CantidadAsignada AS cant, I.Unidad AS unidad "
        "FROM dbo.Ordenes_Trabajo OT JOIN dbo.Ordenes_Trabajo_Insumos I ON I.IdOrdenTrabajo = OT.IdOrdenTrabajo "
        "JOIN dbo.Ordenes_Trabajo_Distrib D ON D.IdOrdenInsumo = I.IdOrdenInsumo "
        "LEFT JOIN dbo.vw_ProductosBase P ON P.IdProducto = I.IdProducto "
        "LEFT JOIN dbo.[Tipo Labores] TL ON TL.IdLabor = OT.IdTipoLabor "
        "WHERE D.IdCultivo = ? AND D.IdCampania = ? AND ISNULL(OT.Estado, '') <> 'Anulada'",
        (id_cultivo, id_campania))
    por: dict[int, dict] = {}
    for f in filas:
        o = por.setdefault(f["id"], {
            "id": f["id"], "pedido": dia(f["pedido"]), "ejecucion": dia(f["ejecucion"]), "estado": f["estado"],
            "labor": f["labor"], "laborNombre": f["laborNombre"], "contratista": f["contratista"],
            "lotes": {}, "familias": set(), "insumos": {}, "cantidades": {}, "tipos": {}, "unidades": {},
            "activos": set()})
        o["lotes"][f["lote"]] = max(o["lotes"].get(f["lote"], 0.0), float(f["sup"] or 0))
        if float(f["cant"] or 0) > 0:
            fam = _FAMILIA.get(f["tipo"] or "")
            if fam:
                o["familias"].add(fam)
            if f["producto"]:
                o["insumos"][f["idProducto"]] = f["producto"]
            o["cantidades"][f["idProducto"]] = o["cantidades"].get(f["idProducto"], 0.0) + float(f["cant"])
            o["tipos"][f["idProducto"]] = f["tipo"]
            o["unidades"][f["idProducto"]] = f["unidad"]
            if f["activo"]:
                o["activos"].add(" ".join(str(f["activo"]).upper().split()))
    for o in por.values():
        o["superficie"] = round(sum(o["lotes"].values()), 2)
    return sorted(por.values(), key=lambda o: (o["ejecucion"] or o["pedido"] or date.max, o["id"]))


def lineas_implantacion(id_cultivo: int, id_campania: int) -> list[dict]:
    """Líneas del cálculo único de costos (resultado_cultivo), solo implantación (R1)."""
    from src.features.resultado_cultivo import costos as _costos
    from src.features.resultado_cultivo.formularios_access import _es_implantacion
    return [l for l in _costos.lineas_clasificadas(id_cultivo, id_campania) if _es_implantacion(l)]


def fechas_compras(ids: set) -> dict[int, dict]:
    ids = [int(i) for i in ids if i]
    out: dict[int, dict] = {}
    for i in range(0, len(ids), 500):
        lote = ids[i:i + 500]
        q = ",".join("?" * len(lote))
        for r in fetch_all(
                f"SELECT C.IdDeuda AS id, C.Fecha AS fecha, C.[Nro Documento] AS nro, CT.[Razon Social] AS proveedor "
                f"FROM dbo.Compras C LEFT JOIN dbo.Contactos CT ON CT.IdContacto = C.IdContacto WHERE C.IdDeuda IN ({q})",
                tuple(lote)):
            out[r["id"]] = {"fecha": dia(r["fecha"]), "texto": f"{(r['proveedor'] or '').strip()} {r['nro'] or ''}".strip()}
    return out


def superficie_planificada(id_cultivo: int, id_campania: int) -> float:
    r = fetch_all(
        "SELECT SUM(L.Superficie) AS s FROM dbo.Lotes L JOIN (SELECT DISTINCT IdLote FROM dbo.PlanAgricola "
        "WHERE IdCultivo = ? AND IdCampaña = ? AND ISNULL(NoSembrado, 0) = 0) X ON X.IdLote = L.IdLote",
        (id_cultivo, id_campania))
    return float((r[0]["s"] if r else 0) or 0)


def ultimo_precio_usd(id_producto: int, hasta: date) -> dict | None:
    """Último precio en US$ de un producto (Det_Compras.IdFormulado), al TC de su comprobante (C1)."""
    r = fetch_all(
        "SELECT TOP 1 D.[Precio Unitario] AS precio, D.Unidad AS unidad, C.Moneda AS moneda, C.[Tipo de Cambio] AS tc, C.Fecha AS fecha, "
        "C.[Nro Documento] AS nro, CT.[Razon Social] AS proveedor FROM dbo.Det_Compras D "
        "JOIN dbo.Compras C ON C.IdDeuda = D.IdCompra LEFT JOIN dbo.Contactos CT ON CT.IdContacto = C.IdContacto "
        "WHERE D.IdFormulado = ? AND C.Fecha <= ? AND D.[Precio Unitario] > 0 AND ISNULL(C.[Ajusta Tipo Cambio], 0) = 0 "
        "ORDER BY C.Fecha DESC", (id_producto, hasta))
    if not r:
        return None
    x = r[0]
    usd = str(x["moneda"]).lower().startswith("d")
    tc = float(x["tc"] or 0)
    precio = float(x["precio"]) if usd else (float(x["precio"]) / tc if tc > 1 else None)
    if precio is None:
        return None
    return {"precioUsd": precio, "unidad": x["unidad"], "texto": f"{(x['proveedor'] or '').strip()} {x['nro']} {dia(x['fecha']):%d/%m/%Y}"}


_UNIDAD = {"LTS": "L", "LITROS": "L", "L": "L", "KGS": "KG", "KILOS": "KG", "KG": "KG", "TON": "T", "TN": "T", "T": "T",
           "UN": "U", "UNI": "U", "UNIDAD": "U", "UNIDADES": "U", "BOLSA": "BOLSA", "PACK": "PACK"}
RUBRO_DE_TIPO = {"Herbicida": "Herbicidas", "Fungicida": "Fungicidas", "Insecticida": "Insecticidas",
                 "Acaricida": "Insecticidas", "Fertilizante": "Fertilizantes", "Semilla": "Semillas",
                 "Coadyuvante": "Coadyuvantes"}


def factor_unidad(unidad_compra: str | None, unidad_orden: str | None) -> float | None:
    """Factor para pasar el precio de la unidad de compra a la de la orden; None si no se puede saber."""
    a = _UNIDAD.get((unidad_compra or "").strip().upper())
    b = _UNIDAD.get((unidad_orden or "").strip().upper())
    if not a or not b:
        return None
    if a == b:
        return 1.0
    if (a, b) == ("T", "KG"):
        return 1 / 1000
    if (a, b) == ("KG", "T"):
        return 1000.0
    return None


def lotes_cultivo(id_cultivo: int, id_campania: int, ordenes: list[dict], siembra) -> list[dict]:
    """Lotes del cultivo para la versión para aseguradora: los de la orden de siembra (ha de la orden), si no los
    del plan agrícola; con coordenadas de dbo.LotesCoordenadas (cargadas desde los planos de seguros)."""
    sup: dict[int, float] = {}
    fecha: dict[int, object] = {}
    for o in ordenes:
        if o["labor"] == 3:
            for l, ha in o["lotes"].items():
                sup[l] = sup.get(l, 0.0) + float(ha or 0)
                fecha[l] = o["ejecucion"] or siembra
    if not sup:
        for r in fetch_all("SELECT L.IdLote AS id, L.Superficie AS s FROM dbo.PlanAgricola P JOIN dbo.Lotes L "
                           "ON L.IdLote = P.IdLote WHERE P.IdCultivo = ? AND P.IdCampaña = ? AND ISNULL(P.NoSembrado, 0) = 0",
                           (id_cultivo, id_campania)):
            sup[r["id"]] = float(r["s"] or 0)
    if not sup:
        return []
    marcas = ",".join("?" * len(sup))
    info = {r["id"]: r for r in fetch_all(
        f"SELECT L.IdLote AS id, L.[Numero Lote] AS lote, C.Latitud AS lat, C.Longitud AS lon FROM dbo.Lotes L "
        f"LEFT JOIN dbo.LotesCoordenadas C ON C.IdLote = L.IdLote WHERE L.IdLote IN ({marcas})", tuple(sup))}
    return [{"lote": info[i]["lote"], "superficie": round(sup[i], 2), "fechaSiembra": fecha.get(i) or siembra,
             "latitud": float(info[i]["lat"]) if info[i]["lat"] is not None else None,
             "longitud": float(info[i]["lon"]) if info[i]["lon"] is not None else None}
            for i in sorted(sup, key=lambda x: info[x]["lote"])]


# Control por productos de las etapas de presiembra (Sergio, 10/12/2026). Se busca el principio activo del producto.
ACTIVOS_RESIDUALES = ("ATRAZINA", "METOLACLOR", "ACETOCLOR", "SULFENTRAZON", "METSULFURON", "FLUMIOXAZIN", "DICLOSULAM",
                      "IMAZETAPIR", "IMAZAPIC", "CLORIMURON", "ISOXAFLUTOL", "PICLORAM", "PENDIMETALIN", "TRIFLURALINA",
                      "FLUROCLORIDONA", "PROSULFOCARB", "TOPRAMEZONE", "MESOTRIONE", "AMICARBAZONE", "SAFLUFENACIL",
                      "HALOSULFURON", "CLOMAZONE", "DIURON", "METRIBUZIN", "TERBUTILAZINA")
ACTIVOS_QUEMANTES = ("GLIFOSATO", "GLUFOSINATO", "PARAQUAT", "DIQUAT", "2,4-D", "2,4 D", "DICAMBA", "SAFLUFENACIL",
                     "CARFENTRAZONE", "FLUROXIPIR", "HALOXIFOP", "CLETODIM", "TRICLOPIR", "BENTAZON")

ACTIVOS_GRAMINICIDAS = ("CLETODIM", "HALOXIFOP", "QUIZALOFOP", "FLUAZIFOP", "PROPAQUIZAFOP", "SETOXIDIM")


def activos_de_control(activos: set[str], control: str) -> list[str]:
    lista = {"residual": ACTIVOS_RESIDUALES, "graminicida": ACTIVOS_GRAMINICIDAS}.get(control, ACTIVOS_QUEMANTES)
    return sorted({a for a in activos for x in lista if x in a})
