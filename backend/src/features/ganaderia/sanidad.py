"""Sanidad ganadera (052 E2, US4): productos sanitarios, frascos y aplicaciones que descuentan stock.

- T064: CRUD de `GanProductoSanitario` (tipo, dosis por cabeza, unidad y carencia) y el control
  "producto sin carencia cargada".
- T065: alta de `GanFrasco`; las dosis disponibles se calculan (iniciales − aplicadas), no se guardan.
- T067: `registrar_aplicacion`, dentro de `ganaderia_transaction("sanidad")`: valida el frasco y su vencimiento,
  controla las dosis del frasco y el stock, crea la baja de stock (motivo "Aplicación sanitaria", rubro exacto
  "Sanidad animal", centro Ganadería) en la misma transacción, e inserta la cabecera y el detalle. Con hacienda
  de terceros no hay baja; una dosis propia aplicada a terceros queda como "recupero a facturar".
  TEC-017: si falta el rubro exacto "Sanidad animal" (o está duplicado), no se escribe nada y se avisa en
  lenguaje de negocio (ConfiguracionSanitariaInvalida).

Regla de oro: las escrituras que deciden van bajo el bloqueo de `ganaderia_transaction`, tomado antes de leer.
La baja de stock reutiliza `remitos/stock_repo.crear_baja` (misma conexión/transacción).
"""

from __future__ import annotations

import io
import math
from datetime import date, datetime, timedelta

IDCENTRO_GANADERIA = 2
TIPOS = ("vacuna", "antiparasitario", "antibiótico", "otro")
PERIODOS_CAMPANIA = ("otoño", "primavera")
MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}
# TEC-017 (Sergio, 28/11/2026): la baja de stock por aplicación sanitaria se imputa SIEMPRE al rubro exacto
# «Sanidad animal» y al centro Ganadería. Sin coincidencias parciales ni alternativa «Pérdidas». Si el rubro
# exacto falta o es ambiguo, es configuración inválida: se avisa en lenguaje de negocio y no se escribe nada
# (ni la aplicación ni la baja). La hacienda de terceros con producto del dueño no requiere rubro ni baja.
RUBRO_SANITARIO = "Sanidad animal"
# T069 (FR-025): umbrales de los avisos sanitarios. El contrato NO fija los días; son supuestos explícitos
# (no acordados con Sergio) y configurables por parámetro del endpoint, para no esconder un número inventado.
#   · «Por vencer»: el frasco vence dentro de DIAS_POR_VENCER días (y todavía tiene dosis sin usar).
#   · «Campaña próxima»: la campaña oficial empieza dentro de DIAS_CAMPANIA días.
DIAS_POR_VENCER = 30
DIAS_CAMPANIA = 30


class FrascoVencido(Exception):
    """El frasco está vencido y no se indicó el motivo (HTTP 422)."""


class ConfiguracionSanitariaInvalida(Exception):
    """Falta el rubro exacto «Sanidad animal» (o está duplicado): no se registra la aplicación ni la baja."""


class SinStockOConfirmar(Exception):
    """Faltan dosis en el frasco o el stock quedaría negativo, sin `confirmar` (HTTP 409)."""

    def __init__(self, faltantes: list[str]):
        super().__init__("Faltan dosis del frasco o existencia de stock")
        self.faltantes = faltantes


def _d(v) -> date:
    if isinstance(v, str):
        return date.fromisoformat(v[:10])
    return v.date() if hasattr(v, "hour") else v


# ----------------------------------------------------------------- T064: productos

def _tiene_catalogo_propio() -> bool:
    """Detecta si el DDL aditivo de catálogo sanitario propio está aplicado (degrada seguro)."""
    from src.db.connection import fetch_one

    try:
        r = fetch_one("SELECT OBJECT_ID('dbo.GanProductoSanitarioCatalogo') AS oid")
        return bool(r and r.get("oid") is not None)
    except Exception:
        return False


def productos() -> list[dict]:
    """Productos sanitarios con su nombre (catálogo sanitario propio o Compras) y carencia."""
    from src.db.connection import fetch_all

    if _tiene_catalogo_propio():
        filas = fetch_all(
            "SELECT p.IdProducto AS idProducto, p.Tipo AS tipo, p.DosisPorCabeza AS dosisPorCabeza, "
            "p.UnidadDosis AS unidadDosis, p.CarenciaDias AS carenciaDias, p.FuenteCarencia AS fuenteCarencia, "
            "COALESCE(c.Nombre, b.Producto) AS producto, c.ClaveSanitaria AS claveSanitaria, "
            "c.MarcaReferencia AS marcaReferencia, c.EstadoDefinicion AS estadoDefinicion, "
            "c.NotaClinica AS notaClinica, c.FuenteVerificable AS fuenteVerificable, "
            "c.AjustadoManual AS ajustadoManual "
            "FROM dbo.GanProductoSanitario p "
            "LEFT JOIN dbo.GanProductoSanitarioCatalogo c ON c.IdProducto = p.IdProducto AND c.Anulado = 0 "
            "LEFT JOIN dbo.vw_ProductosBase b ON b.IdProducto = p.IdProducto "
            "ORDER BY COALESCE(c.Nombre, b.Producto), p.IdProducto"
        )
        rubros_por_prod: dict[int, list[dict]] = {}
        try:
            for rv in fetch_all(
                "SELECT vr.IdProducto AS idProducto, vr.IdRubro AS idRubro, r.Rubro AS rubro, "
                "vr.EsPrincipal AS esPrincipal "
                "FROM dbo.GanProductoSanitarioRubro vr "
                "JOIN dbo.Rubros r ON r.IdRubro = vr.IdRubro "
                "WHERE vr.Anulado = 0 ORDER BY vr.EsPrincipal DESC, vr.IdRubro"
            ):
                rubros_por_prod.setdefault(int(rv["idProducto"]), []).append({
                    "idRubro": int(rv["idRubro"]),
                    "rubro": rv["rubro"],
                    "esPrincipal": bool(rv["esPrincipal"]),
                })
        except Exception:
            rubros_por_prod = {}
        for f in filas:
            f["sinCarencia"] = f["carenciaDias"] is None
            f["ajustadoManual"] = bool(f.get("ajustadoManual"))
            f["rubros"] = rubros_por_prod.get(int(f["idProducto"]), [])
        return filas

    filas = fetch_all(
        "SELECT p.IdProducto AS idProducto, p.Tipo AS tipo, p.DosisPorCabeza AS dosisPorCabeza, "
        "p.UnidadDosis AS unidadDosis, p.CarenciaDias AS carenciaDias, p.FuenteCarencia AS fuenteCarencia, "
        "b.Producto AS producto FROM dbo.GanProductoSanitario p "
        "LEFT JOIN dbo.vw_ProductosBase b ON b.IdProducto = p.IdProducto ORDER BY b.Producto")
    for f in filas:
        f["sinCarencia"] = f["carenciaDias"] is None
    return filas


def guardar_producto(id_producto: int, datos: dict, usuario: str | None) -> None:
    """Alta o edición (upsert por IdProducto) de un producto sanitario."""
    from src.db.connection import execute_write, fetch_one
    from src.features.remitos import catalogo

    if datos.get("tipo") not in TIPOS:
        raise ValueError(f"Tipo inválido. Opciones: {', '.join(TIPOS)}.")
    dosis = float(datos.get("dosisPorCabeza") or 0)
    if dosis <= 0:
        raise ValueError("La dosis por cabeza debe ser mayor a cero.")
    if not (datos.get("unidadDosis") or "").strip():
        raise ValueError("Indicá la unidad de la dosis (ml, cc, etc.).")
    es_propio = False
    if _tiene_catalogo_propio():
        prev_propio = fetch_one(
            "SELECT 1 AS x FROM dbo.GanProductoSanitarioCatalogo WHERE IdProducto = ? AND Anulado = 0",
            (id_producto,),
        )
        es_propio = prev_propio is not None
    if not es_propio and not catalogo.existe_producto(id_producto):
        raise ValueError(f"El producto {id_producto} no existe en el catálogo de Compras.")
    # R14: la carencia (días de retiro) se carga a mano desde el prospecto o el marbete, con la fuente anotada.
    # Si se informa un valor —incluido el cero, que afirma «sin período de retiro»— hay que decir de dónde sale
    # (no se acepta un dato de carne sin respaldo). Un valor negativo no es un período de retiro válido.
    carencia_cruda = datos.get("carenciaDias")
    informada = carencia_cruda is not None and str(carencia_cruda).strip() != ""
    carencia = int(carencia_cruda) if informada else None
    if carencia is not None and carencia < 0:
        raise ValueError("La carencia (período de retiro) no puede ser negativa.")
    fuente = (datos.get("fuenteCarencia") or "").strip() or None
    if carencia is not None and not fuente:
        raise ValueError("Indicá la fuente de la carencia (prospecto o marbete) cuando cargás los días de retiro.")
    unidad = datos["unidadDosis"].strip()
    filas = execute_write(
        "UPDATE dbo.GanProductoSanitario SET Tipo = ?, DosisPorCabeza = ?, UnidadDosis = ?, CarenciaDias = ?, "
        "FuenteCarencia = ? WHERE IdProducto = ?", (datos["tipo"], dosis, unidad, carencia, fuente, id_producto))
    if not filas:
        execute_write(
            "INSERT INTO dbo.GanProductoSanitario (IdProducto, Tipo, DosisPorCabeza, UnidadDosis, CarenciaDias, "
            "FuenteCarencia, Usuario) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (id_producto, datos["tipo"], dosis, unidad, carencia, fuente, usuario))
    if es_propio:
        execute_write(
            "UPDATE dbo.GanProductoSanitarioCatalogo SET AjustadoManual = 1 WHERE IdProducto = ? AND Anulado = 0",
            (id_producto,),
        )


def productos_sin_carencia() -> list[dict]:
    """Control "producto sin carencia cargada" (T064): la carencia es clave para el aviso de venta (T070)."""
    return [p for p in productos() if p["sinCarencia"]]


# ----------------------------------------------------------------- T065: frascos

def _dosis_aplicadas() -> dict[int, float]:
    """Dosis ya aplicadas por frasco (solo las que salieron de nuestro frasco), de aplicaciones no anuladas."""
    from src.db.connection import fetch_all

    filas = fetch_all(
        "SELECT a.IdFrasco AS idFrasco, ISNULL(SUM(d.Dosis), 0) AS dosis FROM dbo.GanAplicacionSanitaria a "
        "JOIN dbo.GanAplicacionDetalle d ON d.IdAplicacion = a.IdAplicacion "
        "WHERE a.Anulado = 0 AND d.DosisPropia = 1 GROUP BY a.IdFrasco")
    return {f["idFrasco"]: float(f["dosis"] or 0) for f in filas}


def frascos(incluir_anulados: bool = False) -> list[dict]:
    """Frascos con las dosis disponibles = iniciales − aplicadas (no se guardan: siempre se recalculan)."""
    from src.db.connection import fetch_all

    aplicadas = _dosis_aplicadas()
    if _tiene_catalogo_propio():
        filas = fetch_all(
            "SELECT f.IdFrasco AS idFrasco, f.IdProducto AS idProducto, f.Serie AS serie, f.NroSenasa AS nroSenasa, "
            "f.Vencimiento AS vencimiento, f.DosisIniciales AS dosisIniciales, f.IdRemitoDetalle AS idRemitoDetalle, "
            "f.Anulado AS anulado, COALESCE(c.Nombre, b.Producto) AS producto FROM dbo.GanFrasco f "
            "LEFT JOIN dbo.GanProductoSanitarioCatalogo c ON c.IdProducto = f.IdProducto AND c.Anulado = 0 "
            "LEFT JOIN dbo.vw_ProductosBase b ON b.IdProducto = f.IdProducto "
            + ("" if incluir_anulados else "WHERE f.Anulado = 0 ") + "ORDER BY f.Vencimiento")
    else:
        filas = fetch_all(
            "SELECT f.IdFrasco AS idFrasco, f.IdProducto AS idProducto, f.Serie AS serie, f.NroSenasa AS nroSenasa, "
            "f.Vencimiento AS vencimiento, f.DosisIniciales AS dosisIniciales, f.IdRemitoDetalle AS idRemitoDetalle, "
            "f.Anulado AS anulado, b.Producto AS producto FROM dbo.GanFrasco f "
            "LEFT JOIN dbo.vw_ProductosBase b ON b.IdProducto = f.IdProducto "
            + ("" if incluir_anulados else "WHERE f.Anulado = 0 ") + "ORDER BY f.Vencimiento")
    hoy = date.today()
    out = []
    for f in filas:
        disp = float(f["dosisIniciales"] or 0) - aplicadas.get(f["idFrasco"], 0.0)
        venc = _d(f["vencimiento"])
        out.append({**f, "vencimiento": venc.isoformat(), "dosisAplicadas": aplicadas.get(f["idFrasco"], 0.0),
                    "dosisDisponibles": round(disp, 3), "vencido": venc < hoy, "anulado": bool(f["anulado"])})
    return out


def crear_frasco(datos: dict, usuario: str | None) -> int:
    """Alta de un frasco (T065). `idRemitoDetalle` es opcional (origen en Compras)."""
    from src.db.connection import execute_insert_returning_id, fetch_one

    if not fetch_one("SELECT 1 x FROM dbo.GanProductoSanitario WHERE IdProducto = ?", (datos.get("idProducto"),)):
        raise ValueError("Elegí un producto sanitario válido (cargalo primero en Productos).")
    if not (datos.get("serie") or "").strip():
        raise ValueError("Indicá la serie del frasco.")
    if not datos.get("vencimiento"):
        raise ValueError("Indicá el vencimiento.")
    if float(datos.get("dosisIniciales") or 0) <= 0:
        raise ValueError("Las dosis iniciales deben ser mayores a cero.")
    return execute_insert_returning_id(
        "INSERT INTO dbo.GanFrasco (IdProducto, Serie, NroSenasa, Vencimiento, DosisIniciales, IdRemitoDetalle, Usuario) "
        "OUTPUT INSERTED.IdFrasco VALUES (?, ?, ?, ?, ?, ?, ?)",
        (datos["idProducto"], datos["serie"].strip(), (datos.get("nroSenasa") or "").strip() or None,
         _d(datos["vencimiento"]), float(datos["dosisIniciales"]), datos.get("idRemitoDetalle"), usuario))


# ----------------------------------------------------------------- T067: aplicaciones

def _rubro_baja_sanitaria() -> int:
    """Rubro exacto «Sanidad animal» para la baja de la aplicación (TEC-017).

    Debe existir una y solo una fila con ese nombre exacto en `dbo.Rubros`. Sin coincidencias parciales ni
    alternativa «Pérdidas». Si falta o hay más de una (ambiguo), es configuración inválida y se corta sin escribir.
    """
    from src.db.connection import fetch_all

    filas = fetch_all("SELECT IdRubro i FROM dbo.Rubros WHERE Rubro = ?", (RUBRO_SANITARIO,))
    if len(filas) != 1:
        raise ConfiguracionSanitariaInvalida(
            "No se puede descontar el producto sanitario del stock porque todavía no está configurado el rubro "
            "«Sanidad animal» en el sistema. Avisá para que lo dejen listo; la aplicación no se registró.")
    return filas[0]["i"]


def _lineas_detalle(detalle: list[dict], dosis_por_cabeza: float) -> list[dict]:
    """Normaliza el detalle y marca de qué frasco sale cada dosis.

    - Propia: siempre sale de nuestro frasco (DosisPropia).
    - Tercero: por defecto trae su propio producto (no toca el frasco ni el stock); si `dosisPropia` es True, usó
      nuestro producto y es un recupero a facturar.
    """
    out = []
    for i, ln in enumerate(detalle, start=1):
        if not ln.get("categoria"):
            raise ValueError(f"Renglón {i}: indicá la categoría.")
        if ln.get("dueno") not in ("propio", "tercero"):
            raise ValueError(f"Renglón {i}: el dueño debe ser «propio» o «tercero».")
        cabezas = int(ln.get("cabezas") or 0)
        if cabezas <= 0:
            raise ValueError(f"Renglón {i}: las cabezas deben ser mayores a cero.")
        propia = ln["dueno"] == "propio" or bool(ln.get("dosisPropia"))
        out.append({"categoria": int(ln["categoria"]), "dueno": ln["dueno"], "cabezas": cabezas,
                    "dosis": round(cabezas * dosis_por_cabeza, 3), "dosisPropia": propia,
                    "recupero": ln["dueno"] == "tercero" and propia})
    return out


def registrar_aplicacion(datos: dict, usuario: str | None, confirmar: bool = False) -> dict:
    """T067 (FR-024): registra una aplicación sanitaria y su baja de stock en una sola transacción.

    Invariante: Σ de las dosis propias = cantidad de la baja (en la unidad de dosis del producto)."""
    from src.db.connection import execute_write_transaction, fetch_one, ganaderia_transaction
    from src.features.remitos import stock_repo

    with ganaderia_transaction("sanidad"):
        frasco = fetch_one(
            "SELECT f.IdFrasco AS idFrasco, f.IdProducto AS idProducto, f.Vencimiento AS vencimiento, "
            "f.DosisIniciales AS dosisIniciales, p.DosisPorCabeza AS dosisPorCabeza, p.UnidadDosis AS unidadDosis, "
            "p.CarenciaDias AS carenciaDias, p.FuenteCarencia AS fuenteCarencia "
            "FROM dbo.GanFrasco f JOIN dbo.GanProductoSanitario p ON p.IdProducto = f.IdProducto "
            "WHERE f.IdFrasco = ? AND f.Anulado = 0", (datos.get("idFrasco"),))
        if not frasco:
            raise ValueError("Elegí un frasco válido.")
        venc = _d(frasco["vencimiento"])
        fecha = _d(datos["fecha"])
        if venc < fecha and not (datos.get("motivoVencido") or "").strip():
            raise FrascoVencido("El frasco está vencido: indicá el motivo para aplicarlo igual.")

        lineas = _lineas_detalle(datos.get("detalle") or [], float(frasco["dosisPorCabeza"] or 0))
        if not lineas:
            raise ValueError("Cargá al menos un renglón de aplicación.")
        dosis_frasco = round(sum(l["dosis"] for l in lineas if l["dosisPropia"]), 3)

        faltantes = []
        aplicadas = _dosis_aplicadas().get(frasco["idFrasco"], 0.0)
        disponibles = float(frasco["dosisIniciales"] or 0) - aplicadas
        if dosis_frasco - disponibles > 1e-6:
            faltantes.append(f"El frasco tiene {disponibles:g} dosis disponibles y se usan {dosis_frasco:g}.")

        id_baja = None
        if dosis_frasco > 0:
            rubro = _rubro_baja_sanitaria()
            baja = {"fecha": fecha, "motivo": stock_repo.MOTIVO_SANITARIO,
                    "detalle": f"Aplicación sanitaria (frasco {frasco['idFrasco']})", "idRubro": rubro,
                    "idCentro": IDCENTRO_GANADERIA,
                    "renglones": [{"idProducto": frasco["idProducto"], "cantidad": dosis_frasco,
                                   "unidad": frasco["unidadDosis"]}]}
            try:
                id_baja = stock_repo.crear_baja(baja, confirmar=confirmar, sanitario=True)
            except stock_repo.RequiereConfirmacion as exc:
                faltantes.extend(exc.args[0] if exc.args and isinstance(exc.args[0], list) else [str(exc)])

        if faltantes and not confirmar:
            raise SinStockOConfirmar(faltantes)

        stmts: list = [
            ("INSERT INTO dbo.GanAplicacionSanitaria (Fecha, IdEstablecimiento, IdFrasco, IdBaja, CarenciaDias, "
             "FuenteCarencia, MotivoVencido, Nota, Usuario) OUTPUT INSERTED.IdAplicacion VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
             (fecha, int(datos["establecimiento"]), frasco["idFrasco"], id_baja,
              frasco.get("carenciaDias"), frasco.get("fuenteCarencia"),
              (datos.get("motivoVencido") or "").strip() or None, (datos.get("nota") or "").strip() or None, usuario)),
        ]
        for ln in lineas:
            stmts.append(lambda res, ln=ln: (
                "INSERT INTO dbo.GanAplicacionDetalle (IdAplicacion, IdCategoria, Dueno, Cabezas, Dosis, DosisPropia) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (res[0], ln["categoria"], ln["dueno"], ln["cabezas"], ln["dosis"], 1 if ln["dosisPropia"] else 0)))
        res = execute_write_transaction(stmts)

    return {"idAplicacion": res[0], "dosis": dosis_frasco, "bajaStock": id_baja is not None,
            "recuperoAFacturar": any(l["recupero"] for l in lineas),
            "carenciaDias": frasco.get("carenciaDias"), "fuenteCarencia": frasco.get("fuenteCarencia")}


def aplicaciones(incluir_anuladas: bool = False, solo_sin_carencia: bool = False) -> list[dict]:
    """Lista las aplicaciones sanitarias con el plazo de retiro registrado al aplicar (TEC-030).

    Los registros históricos sin plazo verificable (`CarenciaDias IS NULL`) quedan marcados como
    `sinCarencia: True` para revisión administrativa; jamás se imputa el catálogo retroactivamente."""
    from src.db.connection import fetch_all

    filtros = []
    if not incluir_anuladas:
        filtros.append("a.Anulado = 0")
    if solo_sin_carencia:
        filtros.append("a.CarenciaDias IS NULL")
    where = f"WHERE {' AND '.join(filtros)} " if filtros else ""
    if _tiene_catalogo_propio():
        filas = fetch_all(
            "SELECT a.IdAplicacion AS idAplicacion, a.Fecha AS fecha, a.IdEstablecimiento AS establecimiento, "
            "a.IdFrasco AS idFrasco, f.IdProducto AS idProducto, COALESCE(c.Nombre, b.Producto) AS producto, "
            "a.CarenciaDias AS carenciaDias, a.FuenteCarencia AS fuenteCarencia, a.Nota AS nota, "
            "a.Anulado AS anulado, a.Usuario AS usuario "
            "FROM dbo.GanAplicacionSanitaria a "
            "JOIN dbo.GanFrasco f ON f.IdFrasco = a.IdFrasco "
            "LEFT JOIN dbo.GanProductoSanitarioCatalogo c ON c.IdProducto = f.IdProducto AND c.Anulado = 0 "
            "LEFT JOIN dbo.vw_ProductosBase b ON b.IdProducto = f.IdProducto "
            f"{where}ORDER BY a.Fecha DESC, a.IdAplicacion DESC")
    else:
        filas = fetch_all(
            "SELECT a.IdAplicacion AS idAplicacion, a.Fecha AS fecha, a.IdEstablecimiento AS establecimiento, "
            "a.IdFrasco AS idFrasco, f.IdProducto AS idProducto, b.Producto AS producto, "
            "a.CarenciaDias AS carenciaDias, a.FuenteCarencia AS fuenteCarencia, a.Nota AS nota, "
            "a.Anulado AS anulado, a.Usuario AS usuario "
            "FROM dbo.GanAplicacionSanitaria a "
            "JOIN dbo.GanFrasco f ON f.IdFrasco = a.IdFrasco "
            "LEFT JOIN dbo.vw_ProductosBase b ON b.IdProducto = f.IdProducto "
            f"{where}ORDER BY a.Fecha DESC, a.IdAplicacion DESC")
    out = []
    for f in filas:
        out.append({
            **f,
            "fecha": _d(f["fecha"]).isoformat(),
            "sinCarencia": f["carenciaDias"] is None,
            "anulado": bool(f["anulado"]),
        })
    return out


def aplicaciones_sin_carencia() -> list[dict]:
    """TEC-030: aplicaciones activas sin plazo de retiro verificable (dato incompleto histórico o producto sin carencia)."""
    return aplicaciones(incluir_anuladas=False, solo_sin_carencia=True)


def corregir_carencia_aplicacion(
    id_aplicacion: int,
    carencia_dias: int | None,
    fuente_carencia: str | None,
    motivo: str,
    usuario: str | None,
) -> dict:
    """TEC-030 (Sergio, 30/11/2026): corrección administrativa explícita del plazo de retiro de una aplicación.

    - Corre bajo `ganaderia_transaction("sanidad")` para mantener la serialización sanitaria con ventas/aplicaciones.
    - Exige días >= 0 (incluido 0 = sin retiro), fuente explícita y motivo obligatorio.
    - Registra historial inmutable en `GanAplicacionCarenciaHistorial` (valor anterior, valor nuevo, fuentes,
      motivo, actor y fecha) en la misma transacción."""
    from src.db.connection import execute_write_transaction, fetch_one, ganaderia_transaction

    if carencia_dias is None or isinstance(carencia_dias, bool):
        raise ValueError("Indicá los días de retiro (0 o más).")
    try:
        dias = int(carencia_dias)
    except (TypeError, ValueError) as exc:
        raise ValueError("Los días de retiro deben ser un número entero (0 o más).") from exc
    if dias < 0:
        raise ValueError("La carencia (período de retiro) no puede ser negativa.")
    fuente = (fuente_carencia or "").strip()
    if not fuente:
        raise ValueError("Indicá la fuente del plazo de retiro (prospecto, marbete o indicación veterinaria).")
    if len(fuente) > 200:
        raise ValueError("La fuente de la carencia es demasiado larga (máximo 200 caracteres).")
    motivo_limpio = (motivo or "").strip()
    if not motivo_limpio:
        raise ValueError("Indicá el motivo de la corrección del plazo de retiro.")
    if len(motivo_limpio) > 300:
        raise ValueError("El motivo de la corrección es demasiado largo (máximo 300 caracteres).")

    with ganaderia_transaction("sanidad"):
        apl = fetch_one(
            "SELECT IdAplicacion AS idAplicacion, CarenciaDias AS carenciaDias, "
            "FuenteCarencia AS fuenteCarencia, Anulado AS anulado "
            "FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion = ?", (id_aplicacion,))
        if apl is None:
            raise LookupError(f"La aplicación {id_aplicacion} no existe.")
        if apl["anulado"]:
            raise ValueError("No se puede corregir el plazo de retiro de una aplicación anulada.")

        fecha_corr = datetime.now().replace(microsecond=0)
        res = execute_write_transaction([
            ("UPDATE dbo.GanAplicacionSanitaria SET CarenciaDias = ?, FuenteCarencia = ? WHERE IdAplicacion = ?",
             (dias, fuente, id_aplicacion)),
            ("INSERT INTO dbo.GanAplicacionCarenciaHistorial (IdAplicacion, CarenciaDiasAnterior, "
             "FuenteCarenciaAnterior, CarenciaDiasNueva, FuenteCarenciaNueva, Motivo, Usuario, FechaCorreccion) "
             "OUTPUT INSERTED.IdHistorial VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
             (id_aplicacion, apl["carenciaDias"], apl["fuenteCarencia"], dias, fuente, motivo_limpio, usuario,
              fecha_corr)),
        ])

    return {
        "idAplicacion": id_aplicacion,
        "idHistorial": res[1],
        "carenciaDiasAnterior": apl["carenciaDias"],
        "fuenteCarenciaAnterior": apl["fuenteCarencia"],
        "carenciaDias": dias,
        "fuenteCarencia": fuente,
        "motivo": motivo_limpio,
        "usuario": usuario,
        "fechaCorreccion": fecha_corr.isoformat(),
    }


def historial_carencia_aplicacion(id_aplicacion: int) -> list[dict]:
    """TEC-030: trazabilidad completa de correcciones de plazo de retiro sobre una aplicación."""
    from src.db.connection import fetch_all

    filas = fetch_all(
        "SELECT IdHistorial AS idHistorial, IdAplicacion AS idAplicacion, "
        "CarenciaDiasAnterior AS carenciaDiasAnterior, FuenteCarenciaAnterior AS fuenteCarenciaAnterior, "
        "CarenciaDiasNueva AS carenciaDiasNueva, FuenteCarenciaNueva AS fuenteCarenciaNueva, "
        "Motivo AS motivo, Usuario AS usuario, FechaCorreccion AS fechaCorreccion "
        "FROM dbo.GanAplicacionCarenciaHistorial WHERE IdAplicacion = ? "
        "ORDER BY FechaCorreccion DESC, IdHistorial DESC", (id_aplicacion,))
    for f in filas:
        fc = f.get("fechaCorreccion")
        if hasattr(fc, "isoformat"):
            f["fechaCorreccion"] = fc.isoformat()
    return filas


def anular_aplicacion(id_aplicacion: int, motivo: str) -> dict:
    """T068 (FR-024): anula una aplicación sanitaria y su baja de stock en la misma transacción.

    - Conserva el historial: marca `Anulado = 1` con el motivo, no borra nada.
    - El saldo de dosis del frasco y el stock vuelven solos: ambos se recalculan ignorando lo anulado
      (`_dosis_aplicadas` y `calcular_stock` filtran `Anulado = 0` / `Anulada = 0`).
    - Hacienda de terceros sin dosis propia: la aplicación no tiene baja (`IdBaja` nulo), así que solo
      se marca la aplicación.
    - Reintento: una aplicación ya anulada se rechaza con un aviso (no vuelve a tocar el stock).
    - Fallo: todo va bajo el bloqueo de `ganaderia_transaction("sanidad")`; si una de las dos escrituras
      falla, se revierten las dos (ni la baja ni la aplicación quedan a medias).

    TEC-018: la baja se anula por la vía interna sanitaria (`anular_baja(..., sanitario=True)`), la única
    autorizada para el motivo reservado «Aplicación sanitaria»; el flujo ordinario de Stock queda bloqueado.
    Si la baja ya estaba anulada de antes (estado previo inconsistente), NO se repara el dato ni se vuelve a
    tocar el stock: solo se marca la aplicación y se informa en el resultado (`bajaYaAnulada`).
    """
    from src.db.connection import execute_write, fetch_one, ganaderia_transaction
    from src.features.remitos import stock_repo

    if not (motivo or "").strip():
        raise ValueError("Indicá el motivo de la anulación.")
    motivo = motivo.strip()
    # El mismo motivo se guarda en ambos registros (aplicación y baja de stock). La columna más corta es
    # Stock_Bajas.MotivoAnulacion (nvarchar(255)); si no entra ahí, tampoco en GanAplicacionSanitaria (300).
    if len(motivo) > 255:
        raise ValueError("El motivo de la anulación es demasiado largo (máximo 255 caracteres).")

    with ganaderia_transaction("sanidad"):
        apl = fetch_one(
            "SELECT IdAplicacion AS idAplicacion, IdBaja AS idBaja, Anulado AS anulado "
            "FROM dbo.GanAplicacionSanitaria WHERE IdAplicacion = ?", (id_aplicacion,))
        if apl is None:
            raise LookupError(f"La aplicación {id_aplicacion} no existe.")
        if apl["anulado"]:
            raise ValueError("La aplicación ya está anulada.")

        baja_anulada = False
        baja_ya_anulada = False
        if apl["idBaja"] is not None:
            baja = fetch_one("SELECT Anulada AS anulada FROM dbo.Stock_Bajas WHERE IdBaja = ?", (apl["idBaja"],))
            if baja is not None and baja["anulada"]:
                # Estado previo inconsistente (la baja ya estaba anulada por fuera): no se repara el dato,
                # el stock ya volvió con esa anulación. Solo se marca la aplicación y se informa el alcance.
                baja_ya_anulada = True
            else:
                # Reutiliza la misma conexión/transacción (bloqueo ya tomado): la baja se anula junto con la
                # aplicación, de forma atómica, y su stock descontado vuelve a estar disponible.
                stock_repo.anular_baja(apl["idBaja"], motivo, sanitario=True)
                baja_anulada = True
        execute_write(
            "UPDATE dbo.GanAplicacionSanitaria SET Anulado = 1, MotivoAnulacion = ? WHERE IdAplicacion = ?",
            (motivo, id_aplicacion))

    return {"idAplicacion": id_aplicacion, "bajaAnulada": baja_anulada, "bajaYaAnulada": baja_ya_anulada}


# ----------------------------------------------------------------- T066: plan sanitario y campañas oficiales

def plan(ejercicio: int) -> list[dict]:
    """Plan sanitario del ejercicio: por categoría, mes y producto, con la dosis y si es obligatoria.

    Devuelve los nombres (categoría y producto), nunca ids internos en pantalla."""
    from src.db.connection import fetch_all

    if _tiene_catalogo_propio():
        return fetch_all(
            "SELECT p.IdPlan AS idPlan, p.Ejercicio AS ejercicio, p.IdCategoria AS idCategoria, "
            "c.Nombre AS categoria, p.Mes AS mes, p.IdProducto AS idProducto, "
            "COALESCE(cat.Nombre, b.Producto) AS producto, "
            "p.DosisPorCabeza AS dosisPorCabeza, p.Obligatoria AS obligatoria FROM dbo.GanPlanSanitario p "
            "JOIN dbo.GanCategoria c ON c.IdCategoria = p.IdCategoria "
            "LEFT JOIN dbo.GanProductoSanitarioCatalogo cat ON cat.IdProducto = p.IdProducto AND cat.Anulado = 0 "
            "LEFT JOIN dbo.vw_ProductosBase b ON b.IdProducto = p.IdProducto "
            "WHERE p.Ejercicio = ? ORDER BY p.Mes, c.Nombre, COALESCE(cat.Nombre, b.Producto)", (ejercicio,))
    return fetch_all(
        "SELECT p.IdPlan AS idPlan, p.Ejercicio AS ejercicio, p.IdCategoria AS idCategoria, "
        "c.Nombre AS categoria, p.Mes AS mes, p.IdProducto AS idProducto, b.Producto AS producto, "
        "p.DosisPorCabeza AS dosisPorCabeza, p.Obligatoria AS obligatoria FROM dbo.GanPlanSanitario p "
        "JOIN dbo.GanCategoria c ON c.IdCategoria = p.IdCategoria "
        "LEFT JOIN dbo.vw_ProductosBase b ON b.IdProducto = p.IdProducto "
        "WHERE p.Ejercicio = ? ORDER BY p.Mes, c.Nombre, b.Producto", (ejercicio,))


def campanias(ejercicio: int) -> list[dict]:
    """Campañas oficiales del ejercicio (otoño / primavera), con las fechas cargadas del acta (no fijas)."""
    from src.db.connection import fetch_all

    filas = fetch_all(
        "SELECT IdCampaniaOficial AS idCampaniaOficial, Ejercicio AS ejercicio, Periodo AS periodo, "
        "Desde AS desde, Hasta AS hasta FROM dbo.GanCampaniaOficial WHERE Ejercicio = ? ORDER BY Desde",
        (ejercicio,))
    for f in filas:
        f["desde"] = _d(f["desde"]).isoformat()
        f["hasta"] = _d(f["hasta"]).isoformat()
    return filas


def _plan_claves(ejercicio: int) -> list[dict]:
    """Las claves del plan ya cargado para el emparejamiento. Además de la identidad (categoría, mes, producto)
    traen la dosis y la obligatoriedad vigentes, para detectar si una fila del archivo trae otros valores."""
    from src.db.connection import fetch_all

    return fetch_all("SELECT IdCategoria AS idCategoria, Mes AS mes, IdProducto AS idProducto, "
                     "DosisPorCabeza AS dosisPorCabeza, Obligatoria AS obligatoria "
                     "FROM dbo.GanPlanSanitario WHERE Ejercicio = ?", (ejercicio,))


def guardar_plan(ejercicio: int, datos: dict, usuario: str | None) -> dict:
    """Reemplaza el plan del ejercicio y sus campañas oficiales (PUT), en una sola transacción con bloqueo.

    - Cada renglón: categoría, mes (1-12), producto, dosis por cabeza (> 0) y si es obligatoria.
    - Campañas: una por período (otoño / primavera), con `desde` ≤ `hasta` (fechas del acta)."""
    from src.db.connection import execute_write_transaction, ganaderia_transaction

    renglones = []
    for i, r in enumerate(datos.get("renglones") or [], start=1):
        mes = int(r.get("mes") or 0)
        if not 1 <= mes <= 12:
            raise ValueError(f"Renglón {i}: el mes debe estar entre 1 y 12.")
        dosis = float(r.get("dosisPorCabeza") or 0)
        if dosis <= 0:
            raise ValueError(f"Renglón {i}: la dosis por cabeza debe ser mayor a cero.")
        if not r.get("idCategoria"):
            raise ValueError(f"Renglón {i}: indicá la categoría.")
        if not r.get("idProducto"):
            raise ValueError(f"Renglón {i}: indicá el producto sanitario.")
        renglones.append((int(r["idCategoria"]), mes, int(r["idProducto"]), dosis,
                          1 if r.get("obligatoria") else 0))

    camps = []
    for c in datos.get("campanias") or []:
        if c.get("periodo") not in PERIODOS_CAMPANIA:
            raise ValueError(f"El período debe ser «{'» o «'.join(PERIODOS_CAMPANIA)}».")
        desde, hasta = _d(c["desde"]), _d(c["hasta"])
        if desde > hasta:
            raise ValueError("La fecha de inicio de la campaña no puede ser posterior al final.")
        camps.append((c["periodo"], desde, hasta))

    with ganaderia_transaction("sanidad"):
        stmts: list = [
            ("DELETE FROM dbo.GanPlanSanitario WHERE Ejercicio = ?", (ejercicio,)),
            ("DELETE FROM dbo.GanCampaniaOficial WHERE Ejercicio = ?", (ejercicio,)),
        ]
        for idc, mes, idp, dosis, oblig in renglones:
            stmts.append(("INSERT INTO dbo.GanPlanSanitario (Ejercicio, IdCategoria, Mes, IdProducto, "
                          "DosisPorCabeza, Obligatoria, Usuario) VALUES (?, ?, ?, ?, ?, ?, ?)",
                          (ejercicio, idc, mes, idp, dosis, oblig, usuario)))
        for periodo, desde, hasta in camps:
            stmts.append(("INSERT INTO dbo.GanCampaniaOficial (Ejercicio, Periodo, Desde, Hasta) "
                          "VALUES (?, ?, ?, ?)", (ejercicio, periodo, desde, hasta)))
        execute_write_transaction(stmts)
    return {"ok": True, "renglones": len(renglones), "campanias": len(camps)}


# ----------------------------------------------------------------- T066: importación del Plan Sanitario Valorizado
#
# TEC-019 (Codex, 28/11/2026): el «Plan Sanitario Valorizado 2026» real NO es una planilla plana
# categoría/mes/producto/dosis/obligatoria. Son tres solapas relacionadas por el IdProducto *interno del libro*:
#   · PlanAplicacionSanitario → Producto, IdProducto, MesNum, Categoria, AplicacionesMes, Referencia (76 filas)
#   · DosisPorCategoria       → Producto, IdProducto, Categoria, DosisPorAnimal
#   · ProductosSanitarios     → IdProducto, Producto, NombreComercial, Unidad, PrincipioActivo, UsoSanitario,
#                               TipoConcepto, PrecioUSD
# Decisiones de lectura (sin datos reales; cotejadas por Codex contra el archivo, 75/76 filas cruzan):
#   · La dosis sale de cruzar (IdProducto del libro, Categoria) contra DosisPorCategoria. La fila que no cruza
#     queda sin dosis → «incompleta» (no se inventa).
#   · La frecuencia mensual (AplicacionesMes, 2 en algunas filas) se CONSERVA: la dosis mensual total que se
#     guarda en el campo existente `DosisPorCabeza` es DosisPorAnimal × AplicacionesMes (semántica documentada;
#     la dosis por animal y la frecuencia quedan a la vista en la fila cruda para el fundamento).
#   · TipoConcepto decide QUÉ se carga como dosis: solo «Producto» e «Insumo». «Servicio» y «Arancel» NO se
#     cargan (quedan «incompleta» con fundamento por fila).
#   · La columna Referencia NO prueba obligatoriedad: sin una regla acordada con Sergio, las filas importadas
#     quedan `Obligatoria = False`.
#   · El IdProducto del libro es INTERNO: solo sirve para cruzar solapas. Contra el catálogo real se resuelve
#     por nombre y solo si la coincidencia es inequívoca (lo hace `_resolver_plan`).
HOJA_PLAN = "planaplicacionsanitario"
HOJA_DOSIS = "dosisporcategoria"
HOJA_PRODUCTOS = "productossanitarios"
TIPOS_CARGABLES = ("producto", "insumo")


class PlanValorizadoIncompatible(ValueError):
    """El Excel no tiene la estructura del Plan Sanitario Valorizado (solapas/columnas): no se importa nada.

    Es `ValueError` para que el router lo devuelva como 422 sin tratamiento especial. Rechazar un libro
    incompatible es preferible a un «éxito» con 0 filas, que escondería el problema."""


def _mes(valor) -> int | None:
    """Mes como número 1-12 a partir de un número o del nombre del mes (es)."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        n = int(valor)
        return n if 1 <= n <= 12 else None
    if isinstance(valor, str):
        return MESES.get(valor.strip().lower())
    return None


def _norm(valor) -> str:
    """Encabezado/clave normalizado: minúsculas y solo alfanuméricos (ignora espacios, tildes y signos)."""
    if valor is None:
        return ""
    return "".join(ch for ch in str(valor).strip().lower() if ch.isalnum())


def _entero(valor) -> int | None:
    if isinstance(valor, bool) or valor in (None, ""):
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        try:
            return int(str(valor).strip())
        except (TypeError, ValueError):
            return None


def _numero(valor) -> float | None:
    """Número finito a partir del valor crudo. Descarta no numéricos y también inf/nan (que float() acepta):
    una dosis «infinita» o «no es un número» no es un dato con el que se pueda valorizar."""
    if isinstance(valor, bool) or valor in (None, ""):
        return None
    try:
        n = float(valor)
    except (TypeError, ValueError):
        return None
    return n if math.isfinite(n) else None


def _hoja(wb, clave: str):
    """La solapa cuyo nombre normalizado coincide con `clave` (o None)."""
    for nombre in wb.sheetnames:
        if _norm(nombre) == clave:
            return wb[nombre]
    return None


def _tabla(ws, requeridas: set[str]) -> list[dict] | None:
    """Filas de la solapa como dicts (encabezado normalizado → valor); busca la fila de títulos por `requeridas`.

    Devuelve None si no aparece una fila de encabezado con todas las columnas requeridas (estructura ajena)."""
    cols: dict[str, int] | None = None
    filas: list[dict] = []
    for fila in ws.iter_rows(values_only=True):
        if fila is None:
            continue
        if cols is None:
            encabezado = {_norm(c): j for j, c in enumerate(fila) if _norm(c)}
            if requeridas <= set(encabezado):
                cols = encabezado
            continue
        if all(v is None for v in fila):
            continue
        filas.append({nombre: (fila[j] if j < len(fila) else None) for nombre, j in cols.items()})
    return None if cols is None else filas


def leer_plan_valorizado(contenido: bytes) -> list[dict]:
    """Lee el Plan Sanitario Valorizado real (3 solapas, TEC-019) a filas crudas, sin resolver ni escribir.

    Cada fila trae: categoría y producto (nombres del libro), `idLibro` (id interno, solo para cruces), mes,
    `aplicacionesMes` (frecuencia), `dosisPorAnimal` (cruce con DosisPorCategoria), `dosisPorCabeza` (= dosis
    por animal × aplicaciones, la dosis mensual total), `tipoConcepto`, `cargable` (Producto/Insumo),
    `obligatoria` (siempre False: la Referencia no la prueba) y `referencia` (informativa).

    Levanta `PlanValorizadoIncompatible` si falta la solapa del plan o sus columnas: nunca devuelve «vacío» por
    un libro con otra estructura."""
    import openpyxl
    from openpyxl.utils.exceptions import InvalidFileException
    from zipfile import BadZipFile

    try:
        wb = openpyxl.load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException) as exc:
        # Bytes que no son un .xlsx (texto, PDF, zip roto): openpyxl levanta BadZipFile/InvalidFileException.
        # Es un error de negocio, no una falla interna: se traduce a PlanValorizadoIncompatible (ValueError → 422).
        raise PlanValorizadoIncompatible(
            "El archivo no es un Excel válido (.xlsx) del Plan Sanitario Valorizado.") from exc
    try:
        plan_ws = _hoja(wb, HOJA_PLAN)
        if plan_ws is None:
            raise PlanValorizadoIncompatible(
                "El archivo no parece el Plan Sanitario Valorizado: falta la solapa «PlanAplicacionSanitario».")
        plan_filas = _tabla(plan_ws, {"producto", "idproducto", "mesnum", "categoria"})
        if plan_filas is None:
            raise PlanValorizadoIncompatible(
                "La solapa «PlanAplicacionSanitario» no tiene las columnas esperadas "
                "(Producto, IdProducto, MesNum, Categoría).")

        # Cruces internos por IdProducto del libro (las solapas auxiliares son opcionales: si faltan, las filas
        # quedan sin dosis o sin tipo y por ende «incompleta», nunca con un dato inventado). La dosis por animal
        # solo se toma si es un número finito > 0: una dosis 0, negativa o no numérica no valoriza (queda sin dosis).
        dosis_por: dict[tuple[int, str], float] = {}
        dosis_ws = _hoja(wb, HOJA_DOSIS)
        if dosis_ws is not None:
            for f in (_tabla(dosis_ws, {"idproducto", "categoria", "dosisporanimal"}) or []):
                idp, cat, d = _entero(f.get("idproducto")), _norm(f.get("categoria")), _numero(f.get("dosisporanimal"))
                if idp is not None and cat and d is not None and d > 0:
                    dosis_por[(idp, cat)] = d

        tipo_por: dict[int, str] = {}
        unidad_por: dict[int, str | None] = {}
        prod_ws = _hoja(wb, HOJA_PRODUCTOS)
        if prod_ws is not None:
            for f in (_tabla(prod_ws, {"idproducto", "producto"}) or []):
                idp = _entero(f.get("idproducto"))
                if idp is not None:
                    tipo_por[idp] = _norm(f.get("tipoconcepto"))
                    unidad_por[idp] = str(f["unidad"]).strip() if f.get("unidad") is not None else None

        salida = []
        for f in plan_filas:
            categoria = str(f["categoria"]).strip() if f.get("categoria") is not None else None
            producto = str(f["producto"]).strip() if f.get("producto") is not None else None
            idlibro = _entero(f.get("idproducto"))
            # La frecuencia mensual NO se inventa: si falta o no es un entero ≥ 1, queda None y la fila no se
            # puede valorizar (la dosis mensual total exige una frecuencia real).
            aplic = _entero(f.get("aplicacionesmes"))
            if aplic is not None and aplic < 1:
                aplic = None
            tipo = tipo_por.get(idlibro, "")
            dosis_animal = dosis_por.get((idlibro, _norm(categoria))) if idlibro is not None else None
            dosis_mensual = (round(dosis_animal * aplic, 3)
                             if dosis_animal is not None and aplic is not None else None)
            salida.append({
                "categoria": categoria,
                "producto": producto,
                "idLibro": idlibro,
                "mes": _mes(f.get("mesnum")),
                "aplicacionesMes": aplic,
                "dosisPorAnimal": dosis_animal,
                "dosisPorCabeza": dosis_mensual,
                "unidad": unidad_por.get(idlibro),
                "tipoConcepto": tipo or None,
                "cargable": tipo in TIPOS_CARGABLES,
                "obligatoria": False,  # TEC-019: la Referencia no prueba obligatoriedad
                "referencia": str(f["referencia"]).strip() if f.get("referencia") is not None else None,
            })
        return salida
    finally:
        wb.close()


def _unicos_por_nombre(pares) -> dict[str, int]:
    """Mapa nombre→id solo cuando el nombre identifica a UN id. Si un nombre apunta a varios ids distintos
    (coincidencia múltiple), queda sin asignación: nunca se pisa el id en el dict ni se elige uno al azar."""
    ids: dict[str, set[int]] = {}
    for nombre, i in pares:
        if not nombre:
            continue
        clave = str(nombre).strip().lower()
        if not clave:
            continue
        ids.setdefault(clave, set()).add(i)
    return {clave: next(iter(v)) for clave, v in ids.items() if len(v) == 1}


def _categorias_por_nombre() -> dict[str, int]:
    """Nombre de categoría (y alias de hacienda propia) → IdCategoria, en minúsculas.

    Un nombre con más de una categoría posible queda sin asignación (ambiguo): no se adivina cuál es."""
    from src.db.connection import fetch_all

    m = _unicos_por_nombre((f["n"], f["i"]) for f in fetch_all("SELECT IdCategoria i, Nombre n FROM dbo.GanCategoria"))
    # Los alias solo completan los nombres que la tabla base no cubre; nunca sobrescriben una categoría ya resuelta.
    alias: dict[str, set[int]] = {}
    for a in fetch_all("SELECT Texto t, IdCategoria i FROM dbo.GanCategoriaAlias WHERE EsTerceros = 0"):
        if a["t"] and a["t"].strip():
            alias.setdefault(a["t"].strip().lower(), set()).add(a["i"])
    for clave, v in alias.items():
        if clave not in m and len(v) == 1:
            m[clave] = next(iter(v))
    return m


def _productos_sanitarios_por_nombre() -> dict[str, int]:
    """Nombre del producto (catálogo propio o Compras) → IdProducto, solo entre los ya cargados como productos sanitarios.

    Un nombre que coincide con más de un producto queda sin asignación: la fila del plan queda «incompleta»."""
    from src.db.connection import fetch_all

    if _tiene_catalogo_propio():
        filas = fetch_all(
            "SELECT p.IdProducto i, COALESCE(c.Nombre, b.Producto) n FROM dbo.GanProductoSanitario p "
            "LEFT JOIN dbo.GanProductoSanitarioCatalogo c ON c.IdProducto = p.IdProducto AND c.Anulado = 0 "
            "LEFT JOIN dbo.vw_ProductosBase b ON b.IdProducto = p.IdProducto")
    else:
        filas = fetch_all("SELECT p.IdProducto i, b.Producto n FROM dbo.GanProductoSanitario p "
                          "LEFT JOIN dbo.vw_ProductosBase b ON b.IdProducto = p.IdProducto")
    return _unicos_por_nombre((f["n"], f["i"]) for f in filas)


def _unidades_producto_sanitario() -> dict[int, str | None]:
    """Unidad de dosis cargada en el catálogo de productos sanitarios, por IdProducto (para TEC-022)."""
    from src.db.connection import fetch_all

    return {f["i"]: (f["u"] or None)
            for f in fetch_all("SELECT IdProducto i, UnidadDosis u FROM dbo.GanProductoSanitario")}


def _resolver_plan(crudas: list[dict], ejercicio: int) -> list[dict]:
    """Resuelve categorías y productos por nombre contra la base; las filas sin resolver quedan incompletas.

    Además trae la unidad de dosis del producto resuelto en el catálogo (`unidadCatalogo`), para comparar
    contra la unidad del libro (`unidad`) sin inventar equivalencias (TEC-022)."""
    cats = _categorias_por_nombre()
    prods = _productos_sanitarios_por_nombre()
    unidades = _unidades_producto_sanitario()
    out = []
    for c in crudas:
        idc = cats.get((c.get("categoria") or "").strip().lower()) if c.get("categoria") else None
        idp = prods.get((c.get("producto") or "").strip().lower()) if c.get("producto") else None
        out.append({**c, "ejercicio": ejercicio, "idCategoria": idc, "idProducto": idp,
                    "unidadCatalogo": unidades.get(idp) if idp is not None else None})
    return out


def _unidades_compatibles(f: dict) -> bool:
    """TEC-022: en una fila del archivo, la unidad del libro y la del producto en el catálogo deben estar
    declaradas en AMBOS orígenes y coincidir (normalizadas).

    No se inventa ninguna equivalencia (ml ≠ cc ≠ dosis): si difieren, la fila no se puede valorizar y queda
    «incompleta». Y una unidad SIN DECLARAR en cualquiera de los dos orígenes tampoco se puede valorizar (no se
    sabe en qué unidad está la dosis), así que también deja la fila «incompleta».

    La distinción es entre filas del archivo y claves del plan vigente: una fila del archivo SIEMPRE trae los
    campos `unidad`/`unidadCatalogo` (los agregan `leer_plan_valorizado` y `_resolver_plan`, aunque su valor sea
    None); las claves del plan vigente (`_plan_claves`) no los traen y siguen siendo válidas (pasan sin control:
    ya están cargadas y su dosis es > 0). Por eso solo se exige la unidad cuando la fila trae esos campos."""
    if "unidad" not in f and "unidadCatalogo" not in f:
        return True
    libro = _norm(f.get("unidad"))
    catalogo = _norm(f.get("unidadCatalogo"))
    if not libro or not catalogo:
        return False
    return libro == catalogo


def _clave_plan(f: dict):
    """Identidad del plan (unicidad de GanPlanSanitario): (IdCategoria, Mes, IdProducto), o None si no sirve.

    Identidad ≠ validez (TEC-019). Las filas del plan vigente (`_plan_claves`) ya están cargadas y siempre
    valen como clave: su dosis es > 0 y no se les exige `cargable` (la dosis/obligatoriedad que además traen
    sirve aparte, en `_emparejar_plan`, para detectar conflictos). Una fila del archivo, además de la identidad resuelta, tiene que ser
    cargable (TipoConcepto Producto/Insumo) y traer una dosis > 0; si no, la clave es None y queda «incompleta»
    (no se inserta). El default de `cargable`/ausencia de `dosisPorCabeza` deja pasar a las filas del plan."""
    if not (f.get("idCategoria") and f.get("mes") and f.get("idProducto")):
        return None
    if not f.get("cargable", True):
        return None
    if "dosisPorCabeza" in f and not f["dosisPorCabeza"]:
        return None
    if not _unidades_compatibles(f):  # TEC-022: unidad del libro y catálogo distintas o sin declarar → no valoriza
        return None
    return (f["idCategoria"], f["mes"], f["idProducto"])


def _motivo_incompleta(f: dict) -> str | None:
    """Fundamento concreto de por qué una fila del archivo no se puede cargar (para el detalle por fila)."""
    if not f.get("cargable", True):
        return f"«{f.get('tipoConcepto') or 'sin tipo'}»: no se carga como dosis (solo Producto e Insumo)"
    if not f.get("idCategoria"):
        return "La categoría del libro no coincide con el catálogo"
    if not f.get("idProducto"):
        return "El producto del libro no coincide (sin coincidencia inequívoca en el catálogo)"
    if not f.get("mes"):
        return "El mes del libro no es un mes válido"
    if not _unidades_compatibles(f):
        libro, catalogo = _norm(f.get("unidad")), _norm(f.get("unidadCatalogo"))
        if not libro and not catalogo:
            return ("Falta la unidad en el libro y en el producto del catálogo: no se puede valorizar sin saber "
                    "en qué unidad está la dosis")
        if not libro:
            return (f"Falta la unidad en el libro (el producto en el catálogo está en «{f.get('unidadCatalogo')}»): "
                    "no se puede valorizar sin saber en qué unidad está la dosis")
        if not catalogo:
            return (f"Falta la unidad del producto en el catálogo (el libro está en «{f.get('unidad')}»): "
                    "no se puede valorizar sin saber en qué unidad está la dosis")
        return (f"La unidad del libro «{f.get('unidad')}» no coincide con la del producto en el catálogo "
                f"«{f.get('unidadCatalogo')}»: no se puede valorizar sin inventar una equivalencia")
    if f.get("dosisPorAnimal") and not f.get("aplicacionesMes"):
        return "La frecuencia mensual (AplicacionesMes) falta o no es válida: no se puede valorizar la dosis"
    if not f.get("dosisPorCabeza"):
        return "Sin dosis por categoría en el libro: no se puede valorizar"
    return None


def _ajustar_repetidas(filas: list[dict]) -> list[dict]:
    """Controla las claves repetidas DENTRO del archivo, sin duplicar ni pisar el plan vigente.

    - Misma identidad (categoría/mes/producto) con dosis u obligatoriedad distinta → conflicto de valores: todas
      quedan «incompleta» (no se decide cuál vale; lo revisa una persona).
    - Misma identidad con los mismos datos → se carga una sola vez: las copias pasan a «existente».
    Las filas ya «existente» por estar en el plan arrastran sus copias a «existente», así nunca se intenta
    insertar una identidad ya cargada."""
    grupos: dict = {}
    for f in filas:
        k = _clave_plan(f)
        if k is not None:
            grupos.setdefault(k, []).append(f)
    for grupo in grupos.values():
        if len(grupo) < 2:
            continue
        valores = {(round(float(g["dosisPorCabeza"]), 3), bool(g.get("obligatoria"))) for g in grupo}
        if len(valores) > 1:
            for g in grupo:
                g["estado"] = "incompleta"
                g["fundamento"] = ("La misma categoría/mes/producto aparece con dosis distinta en el archivo: "
                                   "revisá cuál corresponde (no se cargó)")
        else:
            for g in grupo[1:]:
                g["estado"] = "existente"
                g["fundamento"] = "Repetida en el archivo con los mismos datos: se carga una sola vez"
    return filas


def _emparejar_plan(filas: list[dict], ejercicio: int) -> list[dict]:
    """Empareja (helper T048) y aplica los fundamentos y controles propios del plan (TEC-019).

    Si una fila cae sobre una identidad que YA existe en el plan pero con otra dosis u obligatoriedad, no se la
    toma como «ya cargada con los mismos datos»: se señala el conflicto y NO se reemplaza el valor vigente."""
    from src.features.ganaderia import importaciones

    claves = _plan_claves(ejercicio)
    # Valores vigentes por identidad, solo cuando el plan los trae (los tests sintéticos pueden dar solo la clave).
    vigentes: dict = {}
    for e in claves:
        k = _clave_plan(e)
        if k is not None and e.get("dosisPorCabeza") is not None:
            vigentes[k] = (round(float(e["dosisPorCabeza"]), 3), bool(e.get("obligatoria")))

    emparejadas = importaciones.emparejar(filas, claves, _clave_plan)
    for f in emparejadas:
        if f["estado"] == "incompleta":
            motivo = _motivo_incompleta(f)
            if motivo:
                f["fundamento"] = motivo
        elif f["estado"] == "existente":
            actual = vigentes.get(_clave_plan(f))
            if (actual is not None and f.get("dosisPorCabeza") is not None
                    and (round(float(f["dosisPorCabeza"]), 3), bool(f.get("obligatoria"))) != actual):
                f["estado"] = "incompleta"
                f["fundamento"] = ("Ya existe en el plan con otra dosis u obligatoriedad: revisá cuál "
                                   "corresponde (no se reemplazó el valor cargado)")
    return _ajustar_repetidas(emparejadas)


def importar_plan(ejercicio: int, contenido: bytes, nombre: str | None, usuario: str | None,
                  confirmar: bool = False) -> dict:
    """T066 (FR-026): importa el Plan Sanitario Valorizado con el helper de T048.

    - Vista previa (`confirmar=False`): empareja contra el plan ya cargado y devuelve los conteos y el estado
      por fila, sin escribir nada.
    - Confirmación: dentro de `ganaderia_transaction("sanidad")`; si el mismo archivo ya se importó para ESTE
      ejercicio (huella), devuelve la respuesta original completa (con las filas) y `reprocesado: true`; si no,
      inserta las filas nuevas (las que ya estaban se saltan) y registra la importación.

    La huella se calcula con el ejercicio incluido: así el mismo archivo importado en otro ejercicio no se
    confunde con éste (son importaciones independientes), pero reimportarlo en el mismo ejercicio sí se
    reconoce aunque lo renombren. Un libro con otra estructura se rechaza (`PlanValorizadoIncompatible`)."""
    from src.db.connection import execute_write_transaction, ganaderia_transaction
    from src.features.ganaderia import importaciones

    # La huella lleva el ejercicio adelante para no confundir el mismo archivo entre ejercicios (TEC-019).
    hash_ = importaciones.huella(f"{ejercicio}:".encode("utf-8") + contenido)
    filas = _resolver_plan(leer_plan_valorizado(contenido), ejercicio)

    if not confirmar:
        original = importaciones.buscar_original("Plan", hash_)
        if original:
            return original
        emparejadas = _emparejar_plan(filas, ejercicio)
        return {"ejercicio": ejercicio, "conteos": importaciones.conteos(emparejadas),
                "filas": emparejadas, "reprocesado": False}

    with ganaderia_transaction("sanidad"):
        original = importaciones.buscar_original("Plan", hash_)
        if original:
            return original
        emparejadas = _emparejar_plan(filas, ejercicio)
        # La respuesta guardada incluye las filas, para que el reproceso devuelva la respuesta original completa.
        respuesta = {"ejercicio": ejercicio, "conteos": importaciones.conteos(emparejadas),
                     "filas": emparejadas, "reprocesado": False}
        stmts: list = [importaciones.statement_registro("Plan", hash_, nombre, emparejadas, respuesta, usuario)]
        for f in emparejadas:
            if f["estado"] == "nueva":
                stmts.append(("INSERT INTO dbo.GanPlanSanitario (Ejercicio, IdCategoria, Mes, IdProducto, "
                              "DosisPorCabeza, Obligatoria, Usuario) VALUES (?, ?, ?, ?, ?, ?, ?)",
                              (ejercicio, f["idCategoria"], f["mes"], f["idProducto"], f["dosisPorCabeza"],
                               1 if f["obligatoria"] else 0, usuario)))
        res = execute_write_transaction(stmts)
    return {**respuesta, "idImportacion": res[0]}


# ----------------------------------------------------------------- T069: requerimiento de dosis y avisos
#
# FR-025. El requerimiento es "cuántas dosis hace falta tener": por cada renglón del plan, las cabezas propias de
# esa categoría × la dosis por cabeza, agrupado por producto; se le resta lo que ya hay en frascos NO vencidos.
# Nada de esto escribe: son lecturas puras sobre el plan, el stock de hacienda y los frascos. La campaña (período
# oficial) filtra por los meses que cubre su acta (no por fechas fijas) y, si el usuario no indica una, se toma la
# vigente al corte o la próxima a empezar (TEC-020); se derivan de `GanCampaniaOficial`, que ya carga el usuario.
# Los helpers puros (`_requerimiento`, `_avisos`) se prueban sin base.


def _meses_entre(desde: date, hasta: date) -> set[int]:
    """Meses (1-12) que cubre una campaña oficial, de `desde` a `hasta` inclusive, aunque cruce el fin de año."""
    meses: set[int] = set()
    y, m = desde.year, desde.month
    while (y, m) <= (hasta.year, hasta.month):
        meses.add(m)
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return meses


def _requerimiento(cabezas: dict[int, int], plan_rows: list[dict], disponibles: dict[int, float],
                   unidades: dict[int, str | None], meses: set[int] | None = None) -> list[dict]:
    """Función pura (FR-025): dosis necesarias por producto = Σ (cabezas de la categoría × dosis por cabeza),
    menos las dosis disponibles en frascos no vencidos. `meses` (si se pasa) acota al período de la campaña.

    - `cabezas`: {idCategoria: cabezas propias}. Una categoría sin stock cuenta 0 (no se omite el renglón del plan,
      para que se vea que su necesidad es 0 con el stock actual).
    - `disponibles`: {idProducto: dosis en frascos no vencidos}. `faltante` nunca es negativo (sobrante = 0 faltante).
    """
    grupos: dict[int, dict] = {}
    for r in plan_rows:
        if meses is not None and r.get("mes") not in meses:
            continue
        idp = r["idProducto"]
        cab = int(cabezas.get(r["idCategoria"], 0))
        dpc = float(r.get("dosisPorCabeza") or 0)
        dosis = round(cab * dpc, 3)
        g = grupos.setdefault(idp, {"idProducto": idp, "producto": r.get("producto"),
                                    "unidadDosis": unidades.get(idp), "dosisNecesarias": 0.0, "detalle": []})
        g["dosisNecesarias"] = round(g["dosisNecesarias"] + dosis, 3)
        g["detalle"].append({"idCategoria": r["idCategoria"], "categoria": r.get("categoria"), "mes": r.get("mes"),
                             "cabezas": cab, "dosisPorCabeza": dpc, "dosis": dosis,
                             "obligatoria": bool(r.get("obligatoria"))})
    renglones = []
    for g in grupos.values():
        disp = round(float(disponibles.get(g["idProducto"], 0.0)), 3)
        g["dosisDisponibles"] = disp
        g["faltante"] = round(max(0.0, g["dosisNecesarias"] - disp), 3)
        renglones.append(g)
    renglones.sort(key=lambda g: ((g["producto"] or "").lower(), g["idProducto"]))
    return renglones


def _campania_vigente_o_proxima(camps: list[dict], fecha: date) -> dict | None:
    """La campaña oficial a usar cuando el usuario no indica una (TEC-020): la vigente al corte (fecha dentro del
    acta) o, si ninguna lo está, la próxima a empezar. None si todas terminaron o no hay ninguna con fechas:
    en ese caso el requerimiento no se calcula y se avisa que falta configurar el período."""
    vigentes = [c for c in camps if _d(c["desde"]) <= fecha <= _d(c["hasta"])]
    if vigentes:
        return min(vigentes, key=lambda c: _d(c["desde"]))
    proximas = [c for c in camps if _d(c["desde"]) > fecha]
    if proximas:
        return min(proximas, key=lambda c: _d(c["desde"]))
    return None


def requerimiento(ejercicio: int, campania: str | None = None, fecha: date | None = None) -> dict:
    """GET sanidad/requerimiento (FR-025): dosis necesarias del ejercicio = stock × plan − dosis vigentes.

    `fecha` es el CORTE: la fecha a la que se cuenta el stock de hacienda y desde la que se mide la vigencia de
    los frascos (por defecto, hoy). `campania` es opcional: el nombre del período oficial (otoño / primavera).
    Si no se indica, se usa la campaña vigente al corte o la próxima a empezar (TEC-020); sin ninguna configurada
    con fechas, no se calcula nada y se devuelve un aviso para que carguen el período.

    Corrección TEC-020 del cómputo por frasco:
    - Solo cuenta un frasco si su vencimiento llega a cuando se lo va a necesitar: vencimiento ≥ max(corte, inicio
      de la campaña). Así se excluye lo que vence antes de abrir la campaña, en vez de usar «vencido hoy».
    - Suma solo el saldo POSITIVO de cada frasco. Un frasco con saldo negativo (sobreaplicado) conserva su
      trazabilidad pero no reduce el inventario utilizable de los demás."""
    from src.features.ganaderia import periodos, stock as stock_mod

    f = _d(fecha) if fecha else date.today()
    camps = campanias(ejercicio)
    if campania:
        camp = next((c for c in camps if c["periodo"] == campania), None)
        if camp is None:
            raise ValueError(f"No hay una campaña «{campania}» configurada para el ejercicio.")
    else:
        camp = _campania_vigente_o_proxima(camps, f)
        if camp is None:
            return {"ejercicio": periodos.etiqueta(ejercicio), "campania": None, "fecha": f.isoformat(),
                    "aviso": "No hay una campaña de sanidad configurada con fechas (vigente o próxima) para este "
                             "ejercicio. Cargá el período de la campaña para calcular el requerimiento.",
                    "renglones": []}

    inicio, fin = _d(camp["desde"]), _d(camp["hasta"])
    meses = _meses_entre(inicio, fin)
    # Un frasco debe seguir vigente cuando se lo necesite: no vencer antes de max(corte, inicio de la campaña).
    fecha_min_venc = max(f, inicio)

    st = stock_mod.stock(f, dueno="propia")
    cabezas: dict[int, int] = {}
    for c in st["categorias"]:
        cabezas[c["idCategoria"]] = cabezas.get(c["idCategoria"], 0) + int(c["cabezas"])

    unidades = {p["idProducto"]: p["unidadDosis"] for p in productos()}
    disponibles: dict[int, float] = {}
    for fr in frascos():
        if _d(fr["vencimiento"]) >= fecha_min_venc and fr["dosisDisponibles"] > 0:
            disponibles[fr["idProducto"]] = disponibles.get(fr["idProducto"], 0.0) + fr["dosisDisponibles"]

    out = {"ejercicio": periodos.etiqueta(ejercicio), "campania": camp["periodo"],
           "desde": inicio.isoformat(), "hasta": fin.isoformat(), "fecha": f.isoformat(),
           "renglones": _requerimiento(cabezas, plan(ejercicio), disponibles, unidades, meses)}
    if fin < f:
        # El período ya terminó: se pide revisar el registro, sin afirmar que la campaña no se cerró.
        out["aviso"] = (f"El período de la campaña de {camp['periodo']} terminó el {fin.isoformat()}. "
                        "Revisá el registro de aplicaciones de esa campaña.")
    return out


def _recuperos() -> list[dict]:
    """Dosis propias aplicadas a hacienda de terceros, de aplicaciones no anuladas: recupero a facturar (T067)."""
    from src.db.connection import fetch_all

    return fetch_all(
        "SELECT a.IdAplicacion AS idAplicacion, a.Fecha AS fecha, d.IdCategoria AS idCategoria, "
        "c.Nombre AS categoria, d.Cabezas AS cabezas, d.Dosis AS dosis FROM dbo.GanAplicacionSanitaria a "
        "JOIN dbo.GanAplicacionDetalle d ON d.IdAplicacion = a.IdAplicacion "
        "JOIN dbo.GanCategoria c ON c.IdCategoria = d.IdCategoria "
        "WHERE a.Anulado = 0 AND d.Dueno = 'tercero' AND d.DosisPropia = 1 ORDER BY a.Fecha DESC, a.IdAplicacion")


def _avisos(frascos_rows: list[dict], campanias_rows: list[dict], sin_carencia: list[dict],
            recuperos: list[dict], fecha: date, dias_por_vencer: int, dias_campania: int,
            aplicaciones_sin_carencia_rows: list[dict] = ()) -> list[dict]:
    """Función pura (FR-025): arma la lista de avisos sanitarios a una fecha, con los umbrales dados.

    - Frascos: vencido (con dosis sin usar) o por vencer dentro de `dias_por_vencer`. Un frasco sin dosis
      disponibles no genera aviso (ya no queda producto que aplicar).
    - Campañas oficiales: próxima (empieza dentro de `dias_campania`) o atrasada (ya terminó).
    - Productos sin carencia cargada (clave para el aviso de venta, T070) y recuperos a facturar."""
    out: list[dict] = []
    limite = fecha + timedelta(days=dias_por_vencer)
    for fr in frascos_rows:
        if (fr.get("dosisDisponibles") or 0) <= 0:
            continue
        venc = _d(fr["vencimiento"])
        nombre = fr.get("producto") or "producto sanitario"
        base = {"idFrasco": fr["idFrasco"], "producto": fr.get("producto"), "vencimiento": venc.isoformat(),
                "dosisDisponibles": fr["dosisDisponibles"]}
        if venc < fecha:
            out.append({**base, "tipo": "frasco_vencido",
                        "texto": f"Frasco de {nombre} vencido el {venc.isoformat()} con dosis sin usar"})
        elif venc <= limite:
            out.append({**base, "tipo": "frasco_por_vencer",
                        "texto": f"Frasco de {nombre} por vencer el {venc.isoformat()}"})
    for c in campanias_rows:
        desde, hasta = _d(c["desde"]), _d(c["hasta"])
        base = {"periodo": c["periodo"], "desde": desde.isoformat(), "hasta": hasta.isoformat()}
        if fecha < desde <= fecha + timedelta(days=dias_campania):
            out.append({**base, "tipo": "campania_proxima",
                        "texto": f"La campaña de {c['periodo']} empieza el {desde.isoformat()}"})
        elif hasta < fecha:
            out.append({**base, "tipo": "campania_atrasada",
                        "texto": f"El período de la campaña de {c['periodo']} terminó el {hasta.isoformat()}: "
                                 "revisá el registro de aplicaciones"})
    for p in sin_carencia:
        out.append({"tipo": "producto_sin_carencia", "idProducto": p["idProducto"], "producto": p.get("producto"),
                    "texto": f"El producto {p.get('producto') or ''} no tiene la carencia cargada".strip()})
    for r in recuperos:
        out.append({"tipo": "recupero_a_facturar", "idAplicacion": r["idAplicacion"],
                    "idCategoria": r["idCategoria"], "categoria": r.get("categoria"), "fecha": _d(r["fecha"]).isoformat(),
                    "cabezas": r["cabezas"], "dosis": float(r["dosis"] or 0),
                    "texto": f"Dosis propia aplicada a terceros ({r.get('categoria')}): recupero a facturar"})
    for a in aplicaciones_sin_carencia_rows:
        nombre = a.get("producto") or "producto sanitario"
        fecha_apl = _d(a["fecha"]).isoformat()
        out.append({"tipo": "aplicacion_sin_carencia", "idAplicacion": a["idAplicacion"],
                    "fecha": fecha_apl, "producto": a.get("producto"),
                    "texto": (f"La aplicación de {nombre} del {fecha_apl} no tiene plazo de retiro registrado "
                              "(dato incompleto): revisá y cargá el plazo con su fuente")})
    return out


def avisos(ejercicio: int | None = None, fecha: date | None = None,
           dias_por_vencer: int = DIAS_POR_VENCER, dias_campania: int = DIAS_CAMPANIA) -> dict:
    """GET sanidad/avisos (FR-025): frascos vencidos/por vencer, campaña oficial próxima/atrasada, productos sin
    carencia, aplicaciones sin carencia registrada (TEC-030) y recuperos a facturar."""
    from src.features.ganaderia import periodos

    f = _d(fecha) if fecha else date.today()
    ej = ejercicio if ejercicio is not None else periodos.anio_inicio(f)
    return {"fecha": f.isoformat(), "ejercicio": periodos.etiqueta(ej),
            "diasPorVencer": dias_por_vencer, "diasCampania": dias_campania,
            "avisos": _avisos(frascos(), campanias(ej), productos_sin_carencia(), _recuperos(), f,
                              dias_por_vencer, dias_campania, aplicaciones_sin_carencia())}
