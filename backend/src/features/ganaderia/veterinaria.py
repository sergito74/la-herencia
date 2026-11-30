"""Trabajos veterinarios, animales observados y actas de vacunación (052 E2, US4).

- T071: `GanTrabajoVeterinario` (IATF / Tacto / Ecografía / Sangrado / RevisiónToros) con resultado agregado y la
  factura de Basterrechea (contacto 220) elegida de una lista tildable de facturas todavía no vinculadas; y
  `GanObservado` (caravana, CUIG, motivo, resultado, destino).
- T072: importación de actas de vacunación (`GanActaVacunacion` / `GanActaDetalle`) con el helper de importaciones
  (T048): vista previa sin escritura, confirmación y reintento con `reprocesado`. Control del acta contra la
  existencia teórica.

Regla de oro (FR-024): las escrituras que deciden van bajo el bloqueo `ganaderia_transaction("sanidad")`, tomado
antes de leer. Lenguaje de negocio en los errores, sin ids ni términos internos.
"""

from __future__ import annotations

import io
import json
import unicodedata
from datetime import date

IDCONTACTO_VETERINARIO = 220  # Miguel Basterrechea (spec §17)
TIPOS_TRABAJO = ("IATF", "Tacto", "Ecografía", "Sangrado", "RevisiónToros")
MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}


def _d(v) -> date:
    if isinstance(v, str):
        return date.fromisoformat(v[:10])
    return v.date() if hasattr(v, "hour") else v


# ----------------------------------------------------------------- T071: facturas del veterinario (lista tildable)

def facturas_veterinario() -> list[dict]:
    """Facturas de Basterrechea (contacto 220) todavía no vinculadas a un trabajo veterinario vigente.

    Devuelve lo que necesita la lista tildable: fecha, número, tipo de documento e importe. Nada interno."""
    from src.db.connection import fetch_all

    return fetch_all(
        "SELECT c.IdDeuda AS idCompra, c.Fecha AS fecha, c.[Tipo documento] AS tipoDocumento, "
        "c.[Nro Documento] AS numeroDocumento, vw.ImporteDocumento AS importe, c.Moneda AS moneda "
        "FROM dbo.Compras c LEFT JOIN dbo.vw_Compras_ImporteDocumento vw ON vw.IdDeuda = c.IdDeuda "
        "WHERE c.IdContacto = ? AND NOT EXISTS (SELECT 1 FROM dbo.GanTrabajoVeterinario t "
        "WHERE t.IdCompra = c.IdDeuda AND t.Anulado = 0) ORDER BY c.Fecha DESC, c.IdDeuda DESC",
        (IDCONTACTO_VETERINARIO,))


# ----------------------------------------------------------------- T071: trabajos veterinarios

def trabajos(incluir_anulados: bool = False) -> list[dict]:
    """Trabajos veterinarios con el nombre de la categoría y el número de la factura vinculada (si hay)."""
    from src.db.connection import fetch_all

    filas = fetch_all(
        "SELECT t.IdTrabajo AS idTrabajo, t.Fecha AS fecha, t.Tipo AS tipo, t.IdCategoria AS idCategoria, "
        "c.Nombre AS categoria, t.Cabezas AS cabezas, t.ResultadoPositivo AS resultadoPositivo, "
        "t.ResultadoNegativo AS resultadoNegativo, t.Detalle AS detalle, t.IdCompra AS idCompra, "
        "cp.[Nro Documento] AS numeroFactura, t.Anulado AS anulado, t.MotivoAnulacion AS motivoAnulacion "
        "FROM dbo.GanTrabajoVeterinario t "
        "LEFT JOIN dbo.GanCategoria c ON c.IdCategoria = t.IdCategoria "
        "LEFT JOIN dbo.Compras cp ON cp.IdDeuda = t.IdCompra "
        + ("" if incluir_anulados else "WHERE t.Anulado = 0 ") + "ORDER BY t.Fecha DESC, t.IdTrabajo DESC")
    for f in filas:
        f["fecha"] = _d(f["fecha"]).isoformat()
        f["anulado"] = bool(f["anulado"])
    return filas


def _validar_trabajo(datos: dict) -> dict:
    """Valida y normaliza el cuerpo de un trabajo veterinario (reglas de negocio)."""
    if datos.get("tipo") not in TIPOS_TRABAJO:
        raise ValueError(f"Elegí un tipo de trabajo válido: {', '.join(TIPOS_TRABAJO)}.")
    if not datos.get("fecha"):
        raise ValueError("Indicá la fecha del trabajo.")
    cabezas = int(datos.get("cabezas") or 0)
    if cabezas <= 0:
        raise ValueError("Las cabezas deben ser mayores a cero.")
    pos = datos.get("resultadoPositivo")
    neg = datos.get("resultadoNegativo")
    pos = int(pos) if pos not in (None, "") else None
    neg = int(neg) if neg not in (None, "") else None
    for v in (pos, neg):
        if v is not None and v < 0:
            raise ValueError("Los resultados no pueden ser negativos.")
    # Cada resultado por separado no puede superar las cabezas (un «positivo = 20» con 12 cabezas es un error aunque
    # el negativo venga vacío), y la suma tampoco (TEC: antes solo se controlaba la suma con ambos presentes).
    if pos is not None and pos > cabezas:
        raise ValueError("Los resultados positivos no pueden superar las cabezas trabajadas.")
    if neg is not None and neg > cabezas:
        raise ValueError("Los resultados negativos no pueden superar las cabezas trabajadas.")
    if pos is not None and neg is not None and pos + neg > cabezas:
        raise ValueError("Los resultados positivos y negativos no pueden superar las cabezas trabajadas.")
    return {"fecha": _d(datos["fecha"]), "tipo": datos["tipo"],
            "categoria": int(datos["categoria"]) if datos.get("categoria") else None, "cabezas": cabezas,
            "pos": pos, "neg": neg, "detalle": (datos.get("detalle") or "").strip() or None,
            "idCompra": int(datos["idCompra"]) if datos.get("idCompra") else None}


def crear_trabajo(datos: dict, usuario: str | None) -> int:
    """Alta de un trabajo veterinario (T071). La factura, si viene, debe ser de Basterrechea y estar libre."""
    from src.db.connection import execute_insert_returning_id, fetch_one, ganaderia_transaction

    d = _validar_trabajo(datos)
    with ganaderia_transaction("sanidad"):
        if d["idCompra"] is not None:
            compra = fetch_one("SELECT IdContacto AS idContacto FROM dbo.Compras WHERE IdDeuda = ?", (d["idCompra"],))
            if compra is None:
                raise ValueError("La factura elegida no existe.")
            if compra["idContacto"] != IDCONTACTO_VETERINARIO:
                raise ValueError("La factura elegida no es del veterinario.")
            ya = fetch_one("SELECT 1 x FROM dbo.GanTrabajoVeterinario WHERE IdCompra = ? AND Anulado = 0",
                           (d["idCompra"],))
            if ya is not None:
                raise ValueError("Esa factura ya está vinculada a otro trabajo. Elegí otra.")
        return execute_insert_returning_id(
            "INSERT INTO dbo.GanTrabajoVeterinario (Fecha, Tipo, IdCategoria, Cabezas, ResultadoPositivo, "
            "ResultadoNegativo, Detalle, IdCompra, Usuario) OUTPUT INSERTED.IdTrabajo "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (d["fecha"], d["tipo"], d["categoria"], d["cabezas"], d["pos"], d["neg"], d["detalle"],
             d["idCompra"], usuario))


def anular_trabajo(id_trabajo: int, motivo: str) -> dict:
    """Anula un trabajo veterinario (conserva el historial). Libera la factura para otro trabajo."""
    from src.db.connection import execute_write, fetch_one, ganaderia_transaction

    if not (motivo or "").strip():
        raise ValueError("Indicá el motivo de la anulación.")
    with ganaderia_transaction("sanidad"):
        t = fetch_one("SELECT Anulado AS anulado FROM dbo.GanTrabajoVeterinario WHERE IdTrabajo = ?", (id_trabajo,))
        if t is None:
            raise LookupError(f"El trabajo {id_trabajo} no existe.")
        if t["anulado"]:
            raise ValueError("El trabajo ya está anulado.")
        execute_write("UPDATE dbo.GanTrabajoVeterinario SET Anulado = 1, MotivoAnulacion = ? WHERE IdTrabajo = ?",
                      (motivo.strip(), id_trabajo))
    return {"idTrabajo": id_trabajo, "anulado": True}


# ----------------------------------------------------------------- T071: animales observados

def observados(incluir_anulados: bool = False) -> list[dict]:
    """Animales observados (apartados), con el trabajo que los originó si lo hay."""
    from src.db.connection import fetch_all

    filas = fetch_all(
        "SELECT o.IdObservado AS idObservado, o.Caravana AS caravana, o.Cuig AS cuig, o.Motivo AS motivo, "
        "o.Fecha AS fecha, o.Resultado AS resultado, o.Destino AS destino, o.IdTrabajo AS idTrabajo, "
        "o.Anulado AS anulado FROM dbo.GanObservado o "
        + ("" if incluir_anulados else "WHERE o.Anulado = 0 ") + "ORDER BY o.Fecha DESC, o.IdObservado DESC")
    for f in filas:
        f["fecha"] = _d(f["fecha"]).isoformat()
        f["anulado"] = bool(f["anulado"])
    return filas


def crear_observado(datos: dict, usuario: str | None) -> int:
    """Alta de un animal observado (T071)."""
    from src.db.connection import execute_insert_returning_id, ganaderia_transaction

    if not (datos.get("caravana") or "").strip():
        raise ValueError("Indicá la caravana del animal.")
    if not (datos.get("motivo") or "").strip():
        raise ValueError("Indicá el motivo de la observación.")
    if not datos.get("fecha"):
        raise ValueError("Indicá la fecha.")
    with ganaderia_transaction("sanidad"):
        return execute_insert_returning_id(
            "INSERT INTO dbo.GanObservado (Caravana, Cuig, Motivo, Fecha, Resultado, Destino, IdTrabajo, Usuario) "
            "OUTPUT INSERTED.IdObservado VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (datos["caravana"].strip(), (datos.get("cuig") or "").strip() or None, datos["motivo"].strip(),
             _d(datos["fecha"]), (datos.get("resultado") or "").strip() or None,
             (datos.get("destino") or "").strip() or None,
             int(datos["idTrabajo"]) if datos.get("idTrabajo") else None, usuario))


def anular_observado(id_observado: int, motivo: str) -> dict:
    from src.db.connection import execute_write, fetch_one, ganaderia_transaction

    if not (motivo or "").strip():
        raise ValueError("Indicá el motivo de la anulación.")
    with ganaderia_transaction("sanidad"):
        o = fetch_one("SELECT Anulado AS anulado FROM dbo.GanObservado WHERE IdObservado = ?", (id_observado,))
        if o is None:
            raise LookupError(f"El observado {id_observado} no existe.")
        if o["anulado"]:
            raise ValueError("Ya está anulado.")
        execute_write("UPDATE dbo.GanObservado SET Anulado = 1, MotivoAnulacion = ? WHERE IdObservado = ?",
                      (motivo.strip(), id_observado))
    return {"idObservado": id_observado, "anulado": True}


# ----------------------------------------------------------------- T072: actas de vacunación (importación)
#
# El acta de vacunación es un documento con una fecha, un establecimiento y un detalle por categoría (cabezas
# vacunadas). Se importa con el helper T048: huella SHA-256 del archivo (reintento → respuesta original), fundamento
# por fila y vista previa sin escritura. Las categorías se resuelven por nombre contra el catálogo (alias incluidos);
# la fila que no resuelve queda «incompleta» (no se inventa). El acta sirve además de control contra la existencia
# teórica (US5): se compara el detalle con el stock propio a la fecha del acta.
HOJA_ACTA_COLS = {"categoria", "cabezas"}


def _norm(valor) -> str:
    """Normaliza un encabezado a alfanumérico sin tildes: «Categoría» y «Categoria» caen en «categoria».

    (TEC-024: el acta real trae el encabezado con tilde y antes se rechazaba porque `isalnum()` conserva la «í».)"""
    if valor is None:
        return ""
    descompuesto = unicodedata.normalize("NFKD", str(valor).strip().lower())
    return "".join(ch for ch in descompuesto if ch.isalnum() and not unicodedata.combining(ch))


def _entero(valor) -> int | None:
    from math import isfinite
    if isinstance(valor, bool) or valor in (None, ""):
        return None
    try:
        n = float(valor)
    except (TypeError, ValueError):
        try:
            return int(str(valor).strip())
        except (TypeError, ValueError):
            return None
    return int(n) if isfinite(n) else None


class ActaIncompatible(ValueError):
    """El Excel no tiene la estructura del acta (solapa con columnas Categoría y Cabezas): no se importa nada."""


def leer_acta(contenido: bytes) -> list[dict]:
    """Lee el detalle del acta (categoría + cabezas) a filas crudas, sin resolver ni escribir.

    Levanta `ActaIncompatible` si el archivo no es un Excel con una fila de encabezado que tenga las columnas
    Categoría y Cabezas: nunca devuelve «vacío» por un libro de otra estructura."""
    import openpyxl
    from openpyxl.utils.exceptions import InvalidFileException
    from zipfile import BadZipFile

    try:
        wb = openpyxl.load_workbook(io.BytesIO(contenido), read_only=True, data_only=True)
    except (BadZipFile, InvalidFileException) as exc:
        raise ActaIncompatible("El archivo no es un Excel válido (.xlsx) del acta de vacunación.") from exc
    try:
        for ws in wb.worksheets:
            cols: dict[str, int] | None = None
            filas: list[dict] = []
            for fila in ws.iter_rows(values_only=True):
                if fila is None:
                    continue
                if cols is None:
                    encabezado = {_norm(c): j for j, c in enumerate(fila) if _norm(c)}
                    if HOJA_ACTA_COLS <= set(encabezado):
                        cols = encabezado
                    continue
                if all(v is None for v in fila):
                    continue
                cat = fila[cols["categoria"]] if cols["categoria"] < len(fila) else None
                cab = fila[cols["cabezas"]] if cols["cabezas"] < len(fila) else None
                filas.append({"categoria": str(cat).strip() if cat is not None else None,
                              "cabezas": _entero(cab)})
            if cols is not None:
                return filas
        raise ActaIncompatible("El acta no tiene una solapa con las columnas Categoría y Cabezas.")
    finally:
        wb.close()


def _categorias_por_nombre() -> dict[str, int]:
    """Nombre de categoría (y alias de hacienda propia) → IdCategoria. Un nombre ambiguo queda sin asignación."""
    from src.features.ganaderia import sanidad

    return sanidad._categorias_por_nombre()


def _resolver_acta(crudas: list[dict]) -> list[dict]:
    cats = _categorias_por_nombre()
    out = []
    for c in crudas:
        idc = cats.get((c.get("categoria") or "").strip().lower()) if c.get("categoria") else None
        out.append({**c, "idCategoria": idc})
    return out


def _clave_acta(f: dict):
    """Identidad de una fila del acta: (IdCategoria) con cabezas > 0. Sin categoría resuelta o sin cabezas → None."""
    if not f.get("idCategoria") or not f.get("cabezas") or int(f["cabezas"]) <= 0:
        return None
    return f["idCategoria"]


TIPOS_ARCHIVO_ACTA = {"xlsx", "pdf", "jpeg"}


def _crudas_desde_renglones(renglones: list[dict]) -> list[dict]:
    """TEC-024: renglones de categoría/cabezas tipeados y verificados por la persona (acta en PDF o JPEG escaneado).

    El original escaneado casi nunca tiene texto extraíble, así que se conservan sus bytes como respaldo y las
    cabezas por categoría se cargan a mano. Misma forma de fila cruda que el lector de Excel."""
    crudas = []
    for r in renglones or []:
        cat = (r.get("categoria") or "").strip() or None
        crudas.append({"categoria": cat, "cabezas": _entero(r.get("cabezas"))})
    return crudas


def importar_acta(contenido: bytes, fecha, establecimiento: int, nombre: str | None, usuario: str | None,
                  confirmar: bool = False, *, renglones: list[dict] | None = None,
                  tipo_archivo: str | None = None) -> dict:
    """T072 (FR-026): importa un acta de vacunación con el helper de T048.

    - Vista previa (`confirmar=False`): resuelve las categorías y devuelve el estado por fila, sin escribir.
    - Confirmación: dentro de `ganaderia_transaction("sanidad")`; si el mismo archivo ya se importó (huella),
      devuelve la respuesta original con `reprocesado: true` (incluida la referencia `idActa`); si no, inserta la
      cabecera, el detalle resuelto y conserva los bytes originales como respaldo.

    El detalle sale del Excel (`renglones=None`) o, para un PDF/JPEG escaneado (TEC-024), de los `renglones`
    tipeados y verificados por la persona; en ambos casos se guarda el archivo original con el acta. El
    emparejamiento es contra una lista vacía (cada acta es un documento nuevo): las filas quedan «nueva» si la
    categoría resuelve con cabezas, o «incompleta» si no. La dedup real es por la huella del archivo completo.
    No se registra un acta sin ninguna fila válida."""
    from src.db.connection import execute_write_transaction, ganaderia_transaction
    from src.features.ganaderia import importaciones

    tipo_archivo = (tipo_archivo or ("xlsx" if renglones is None else "pdf")).lower()
    if tipo_archivo not in TIPOS_ARCHIVO_ACTA:
        raise ValueError("El acta debe ser un Excel (.xlsx), un PDF o una imagen JPEG.")
    hash_ = importaciones.huella(contenido)
    fecha = _d(fecha)
    crudas = _crudas_desde_renglones(renglones) if renglones is not None else leer_acta(contenido)
    filas = _resolver_acta(crudas)

    def armar():
        emparejadas = importaciones.emparejar(filas, [], _clave_acta)
        return emparejadas, {"fecha": fecha.isoformat(), "establecimiento": establecimiento,
                             "tipoArchivo": tipo_archivo,
                             "conteos": importaciones.conteos(emparejadas), "filas": emparejadas,
                             "reprocesado": False}

    if not confirmar:
        original = importaciones.buscar_original("Acta", hash_)
        if original:
            return original
        _, respuesta = armar()
        return respuesta

    with ganaderia_transaction("sanidad"):
        original = importaciones.buscar_original("Acta", hash_)
        if original:
            return original
        emparejadas, respuesta = armar()
        if not any(f["estado"] == "nueva" for f in emparejadas):
            raise ValueError("El acta no tiene ninguna categoría con cabezas para registrar. Revisá los renglones.")
        stmts: list = [importaciones.statement_registro("Acta", hash_, nombre, emparejadas, respuesta, usuario)]
        # La cabecera referencia a la importación (res[0]) y conserva los bytes originales; el detalle, a la cabecera (res[1]).
        stmts.append(lambda res: (
            "INSERT INTO dbo.GanActaVacunacion (Fecha, IdEstablecimiento, IdImportacion, Respaldo, TipoArchivo, "
            "Contenido, Usuario) OUTPUT INSERTED.IdActa VALUES (?, ?, ?, ?, ?, ?, ?)",
            (fecha, establecimiento, res[0], nombre, tipo_archivo, bytes(contenido), usuario)))
        for f in emparejadas:
            if f["estado"] == "nueva":
                stmts.append(lambda res, f=f: (
                    "INSERT INTO dbo.GanActaDetalle (IdActa, IdCategoria, Cabezas) VALUES (?, ?, ?)",
                    (res[1], f["idCategoria"], int(f["cabezas"]))))
        # TEC-024: dejar en la respuesta persistida el `idActa` recién creado, para que el reintento devuelva una
        # referencia idéntica (antes se guardaba la respuesta armada antes del INSERT, sin `idActa`).
        stmts.append(lambda res: (
            "UPDATE dbo.GanImportacion SET Respuesta = ? WHERE IdImportacion = ?",
            (json.dumps({**respuesta, "idImportacion": res[0], "idActa": res[1]}, ensure_ascii=False, default=str),
             res[0])))
        res = execute_write_transaction(stmts)
    return {**respuesta, "idImportacion": res[0], "idActa": res[1]}


def actas(incluir_anuladas: bool = False) -> list[dict]:
    """Actas registradas, con el tipo de archivo original y el total de cabezas (para la pantalla, T074)."""
    from src.db.connection import fetch_all

    filas = fetch_all(
        "SELECT a.IdActa AS idActa, a.Fecha AS fecha, a.IdEstablecimiento AS idEstablecimiento, "
        "a.Respaldo AS respaldo, a.TipoArchivo AS tipoArchivo, a.Anulado AS anulado, "
        "(SELECT COUNT(*) FROM dbo.GanActaDetalle d WHERE d.IdActa = a.IdActa) AS renglones, "
        "(SELECT ISNULL(SUM(d.Cabezas), 0) FROM dbo.GanActaDetalle d WHERE d.IdActa = a.IdActa) AS cabezas "
        "FROM dbo.GanActaVacunacion a "
        + ("" if incluir_anuladas else "WHERE a.Anulado = 0 ") + "ORDER BY a.Fecha DESC, a.IdActa DESC")
    for f in filas:
        f["fecha"] = _d(f["fecha"]).isoformat()
        f["anulado"] = bool(f["anulado"])
    return filas


def archivo_acta(id_acta: int) -> dict | None:
    """Bytes del archivo original del acta (PDF/JPEG/XLSX) para descargarlo (acceso admin, TEC-024)."""
    from src.db.connection import fetch_one

    fila = fetch_one(
        "SELECT TipoArchivo AS tipoArchivo, Respaldo AS respaldo, Contenido AS contenido "
        "FROM dbo.GanActaVacunacion WHERE IdActa = ?", (id_acta,))
    if fila is None or fila["contenido"] is None:
        return None
    return {"tipoArchivo": (fila["tipoArchivo"] or "xlsx"), "nombre": fila["respaldo"],
            "contenido": bytes(fila["contenido"])}


# ----------------------------------------------------------------- T072: control del acta contra la existencia teórica

def _diferencias_acta(detalle: list[dict], teorica: dict[int, int]) -> list[dict]:
    """Función pura: por categoría del acta, cabezas del acta vs existencia teórica propia; solo las que difieren."""
    out = []
    for d in detalle:
        idc = d["idCategoria"]
        acta = int(d["cabezas"] or 0)
        teo = int(teorica.get(idc, 0))
        if acta != teo:
            out.append({"idCategoria": idc, "categoria": d.get("categoria"), "cabezasActa": acta,
                        "cabezasTeorica": teo, "diferencia": acta - teo})
    return out


def actas_vs_teorica() -> list[dict]:
    """Control (US5): por cada acta vigente, compara su detalle con la existencia teórica propia a su fecha.

    Devuelve una fila por acta con diferencias, con el detalle por categoría. Es solo lectura."""
    from src.db.connection import fetch_all
    from src.features.ganaderia import stock as stock_mod

    actas = fetch_all(
        "SELECT IdActa AS idActa, Fecha AS fecha, IdEstablecimiento AS idEstablecimiento FROM dbo.GanActaVacunacion "
        "WHERE Anulado = 0 ORDER BY Fecha DESC")
    salida = []
    for a in actas:
        fecha = _d(a["fecha"])
        detalle = fetch_all(
            "SELECT d.IdCategoria AS idCategoria, c.Nombre AS categoria, d.Cabezas AS cabezas "
            "FROM dbo.GanActaDetalle d JOIN dbo.GanCategoria c ON c.IdCategoria = d.IdCategoria "
            "WHERE d.IdActa = ?", (a["idActa"],))
        st = stock_mod.stock(fecha, a["idEstablecimiento"], "propia")
        teorica: dict[int, int] = {}
        for c in st["categorias"]:
            teorica[c["idCategoria"]] = teorica.get(c["idCategoria"], 0) + int(c["cabezas"])
        difs = _diferencias_acta(detalle, teorica)
        if difs:
            salida.append({"idActa": a["idActa"], "fecha": fecha.isoformat(), "diferencias": difs})
    return salida
