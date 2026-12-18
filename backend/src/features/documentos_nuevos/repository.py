"""Persistencia de documentos nuevos y de la rutina en `WC` (043, data-model.md).

Solo SQL parametrizado. `DocumentosNuevos` es el único lugar de los avisos de
todos los módulos: un archivo (SHA-256) genera a lo sumo un aviso por módulo.
"""

from __future__ import annotations

from datetime import datetime

import pyodbc

from src.db.connection import execute_insert_returning_id, execute_write, fetch_all, fetch_one

LIMITE_MAXIMO = 100
MODULOS = ("compras", "impuestos", "ventas", "granos", "tesoreria", "cuentas_corrientes", "sin_clasificar", "pagos", "remitos")
PENDIENTE = "d.Estado IN ('cargado_solo', 'para_cargar') AND d.Revisado IS NULL"
# 052 T041: vista "ganaderia" (no es un módulo donde se guarde el aviso): liquidaciones de hacienda y compras de
# proveedores ganaderos (veterinario, laboratorio, vacunas...) = la mitad o más de sus renglones desde 2020 con centro
# de costos Ganadería. Regla por datos, sin lista de proveedores.
GANADERIA = ("(d.Modulo = 'ventas' OR (d.Modulo = 'compras' AND d.IdContacto IN ("
             "SELECT gc.IdContacto FROM dbo.Det_Compras gd JOIN dbo.Compras gc ON gc.IdDeuda = gd.IdCompra "
             "WHERE gc.Fecha >= '2020-01-01' GROUP BY gc.IdContacto "
             "HAVING 2 * SUM(CASE WHEN gd.IdCentroCostos = 2 THEN 1 ELSE 0 END) >= COUNT(*))))")


# --- Documentos nuevos -------------------------------------------------------

def existente(sha: str, modulo: str | None = None) -> dict | None:
    """Documento ya registrado con este archivo (en ese módulo, o en cualquiera)."""
    if modulo:
        return fetch_one("SELECT IdDocumentoNuevo AS id, Estado AS estado, Ruta AS ruta FROM dbo.DocumentosNuevos "
                         "WHERE Sha256 = ? AND Modulo = ?", (sha, modulo))
    return fetch_one("SELECT TOP 1 IdDocumentoNuevo AS id, Estado AS estado, Ruta AS ruta FROM dbo.DocumentosNuevos "
                     "WHERE Sha256 = ? ORDER BY IdDocumentoNuevo", (sha,))


def mismo_comprobante(id_contacto: int, numero: str, modulo: str) -> bool:
    """Ya hay aviso del mismo comprobante (emisor y número) aunque el PDF sea otro (original y duplicado)."""
    return fetch_one("SELECT TOP 1 1 AS x FROM dbo.DocumentosNuevos WHERE IdContacto = ? AND Numero = ? AND Modulo = ?",
                     (id_contacto, numero[:50], modulo)) is not None


def impuesto_existente(id_organismo: int | None, total, fecha) -> int | None:
    """Impuesto ya cargado a mano sin la boleta adjunta (patentes ARBA, 30/10/2026): mismo organismo e importe al centavo,
    pagado dentro de los 60 días del vencimiento de la boleta. Si hay más de uno, gana el de fecha más cercana."""
    if not (id_organismo and total and fecha):
        return None
    fila = fetch_one("SELECT TOP 1 IdImpuesto AS id FROM dbo.Impuestos WHERE IdOrganismo = ? AND ABS(Importe - ?) < 0.005 "
                     "AND ABS(DATEDIFF(day, Fecha, ?)) <= 60 ORDER BY ABS(DATEDIFF(day, Fecha, ?))",
                     (id_organismo, float(total), fecha, fecha))
    return fila["id"] if fila else None


def adjunto_procesado(entry_id: str, sha: str) -> bool:
    return fetch_one("SELECT TOP 1 1 AS x FROM dbo.DocumentosNuevos WHERE MailEntryId = ? AND Sha256 = ?",
                     (entry_id[:200], sha)) is not None


def registrar_documento(d: dict) -> tuple[int, bool]:
    """Inserta el documento si no existe ya (Sha256, Modulo). Devuelve `(id, nuevo)`."""
    previo = existente(d["sha256"], d["modulo"])
    if previo:
        return previo["id"], False
    try:
        id_ = execute_insert_returning_id(
            "INSERT INTO dbo.DocumentosNuevos (IdRutinaCorrida, Origen, IdPortal, IdDocumentoPortal, MailEntryId, "
            "MailRemitente, MailAsunto, MailRecibido, Sha256, Ruta, Tipo, Modulo, IdContacto, Fecha, Numero, Total, "
            "Estado, Motivo, IdRegistro) OUTPUT INSERTED.IdDocumentoNuevo "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (d.get("idRutinaCorrida"), d["origen"], d.get("idPortal"), d.get("idDocumentoPortal"),
             (d.get("mailEntryId") or "")[:200] or None, (d.get("mailRemitente") or "")[:200] or None,
             (d.get("mailAsunto") or "")[:200] or None, d.get("mailRecibido"), d["sha256"], d["ruta"][:400],
             d["tipo"][:30], d["modulo"], d.get("idContacto"), d.get("fecha"), (d.get("numero") or "")[:50] or None,
             d.get("total"), d["estado"], (d.get("motivo") or "")[:300] or None, d.get("idRegistro")),
        )
    except pyodbc.IntegrityError:  # otra vía lo registró al mismo tiempo
        return existente(d["sha256"], d["modulo"])["id"], False
    return id_, True


def cerrar_ya_cargados() -> int:
    """24/11/2026: un aviso «para cargar» cuya compra/venta ya se cargó a mano (antes o después del aviso) queda vinculado
    a ese registro y sale de la lista sin intervención (antes seguía proponiendo cargarla). Busca por proveedor y número,
    o por el mismo PDF. Se corre al listar y al contar los avisos."""
    from src.features.boveda import repository as boveda
    from src.features.documentos_nuevos.lectores.la_esperanza import ID_CONTACTO as LA_ESPERANZA

    cerrados = 0
    for d in fetch_all(
            f"SELECT d.IdDocumentoNuevo AS id, d.Modulo AS m, d.IdContacto AS c, d.Numero AS n, d.Fecha AS f, "
            "d.Ruta AS r, d.Tipo AS tipo "
            f"FROM dbo.DocumentosNuevos d WHERE {PENDIENTE} AND d.Estado = 'para_cargar' AND d.IdRegistro IS NULL "
            "AND d.Modulo IN ('compras', 'granos', 'ventas', 'sin_clasificar', 'remitos')"):
        try:
            if d["m"] in ("compras", "sin_clasificar"):
                ruta = None if d["c"] == LA_ESPERANZA and d["tipo"] == "factura" else d["r"]
                reg = boveda.compra_existente(d["c"], d["n"], ruta) if (d["c"] and d["n"]) or ruta else None
            elif d["m"] == "remitos":  # 01/12/2026: remito de portal que alguien cargó a mano
                v = fetch_one("SELECT TOP 1 IdRemito AS id FROM dbo.Remitos WHERE IdProveedor = ? AND RIGHT(RTRIM(NroRemito), 8) = ?",
                              (d["c"], (d["n"] or "")[-8:])) if d["c"] and d["n"] else None
                reg = v["id"] if v else None
            elif d["m"] == "granos":
                v = boveda.venta_granos_existente(d["n"])
                reg = v["idVenta"] if v else None
            else:
                v = boveda.venta_hacienda_existente(d["n"], d["f"])
                reg = v["idVenta"] if v else None
        except Exception:
            reg = None
        if reg:
            cerrados += execute_write(
                "UPDATE dbo.DocumentosNuevos SET IdRegistro = ?, Estado = 'ya_estaba', Revisado = SYSDATETIME(), "
                "RevisadoPor = 'sistema', Motivo = 'Ya estaba cargado (cerrado por el sistema)' "
                "WHERE IdDocumentoNuevo = ? AND IdRegistro IS NULL", (reg, d["id"]))
    return cerrados


def ya_cargado(id_documento: int, usuario: str | None) -> int:
    """El usuario indica que el comprobante ya está cargado (el sistema no lo encontró solo): sale de la lista."""
    return execute_write(
        "UPDATE d SET Revisado = SYSDATETIME(), RevisadoPor = ?, Estado = 'ya_estaba', "
        "Motivo = 'Ya estaba cargado (indicado por el usuario)' FROM dbo.DocumentosNuevos d "
        f"WHERE d.IdDocumentoNuevo = ? AND {PENDIENTE}", ((usuario or "")[:60] or None, id_documento))


def resumen_pendientes() -> dict[str, int]:
    _cerrar_seguro()
    filas = fetch_all(f"SELECT d.Modulo AS modulo, COUNT(*) AS n FROM dbo.DocumentosNuevos d WHERE {PENDIENTE} "
                      "GROUP BY d.Modulo")
    out = {f["modulo"]: f["n"] for f in filas}
    out["ganaderia"] = fetch_one(f"SELECT COUNT(*) AS n FROM dbo.DocumentosNuevos d WHERE {GANADERIA} AND {PENDIENTE}")["n"]
    return out


_COLS = (
    "d.IdDocumentoNuevo AS idDocumentoNuevo, d.Origen AS origen, p.Nombre AS portal, d.MailRemitente AS mailRemitente, "
    "d.MailAsunto AS mailAsunto, d.MailRecibido AS mailRecibido, d.Creado AS creado, d.Tipo AS tipo, "
    "d.Modulo AS modulo, d.Estado AS estado, d.Motivo AS motivo, d.IdContacto AS idContacto, "
    "ct.[Razon Social] AS contacto, d.Fecha AS fecha, d.Numero AS numero, d.Total AS total, d.Ruta AS ruta, "
    "d.IdRegistro AS idRegistro"
)
_FROM = ("FROM dbo.DocumentosNuevos d LEFT JOIN dbo.Portales p ON p.IdPortal = d.IdPortal "
         "LEFT JOIN dbo.Contactos ct ON ct.IdContacto = d.IdContacto")


def _cerrar_seguro() -> None:
    try:
        cerrar_ya_cargados()
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Documentos nuevos: no se pudieron cerrar los ya cargados")


def listar_pendientes(modulo: str, limite: int = 50, desde: int = 0) -> tuple[list[dict], int]:
    _cerrar_seguro()
    limite = min(limite, LIMITE_MAXIMO)
    cond, par = (GANADERIA, ()) if modulo == "ganaderia" else ("d.Modulo = ?", (modulo,))
    total = fetch_one(f"SELECT COUNT(*) AS n FROM dbo.DocumentosNuevos d WHERE {cond} AND {PENDIENTE}", par)["n"]
    filas = fetch_all(
        f"SELECT {_COLS} {_FROM} WHERE {cond} AND {PENDIENTE} "
        "ORDER BY d.IdDocumentoNuevo OFFSET ? ROWS FETCH NEXT ? ROWS ONLY",
        (*par, desde, limite),
    )
    return filas, total


def obtener(id_documento: int) -> dict | None:
    return fetch_one(f"SELECT {_COLS} {_FROM} WHERE d.IdDocumentoNuevo = ?", (id_documento,))


def obtener_para_precargar(id_documento: int) -> dict | None:
    return fetch_one(
        "SELECT d.Modulo AS modulo, d.Tipo AS tipo, d.IdContacto AS idContacto, d.Ruta AS ruta, "
        "d.Sha256 AS sha256, d.Numero AS numero, d.Fecha AS fecha, d.Total AS total FROM dbo.DocumentosNuevos d "
        "WHERE d.IdDocumentoNuevo = ? AND d.Estado = 'para_cargar' AND d.Revisado IS NULL AND d.IdRegistro IS NULL",
        (id_documento,),
    )


def renglones_compras(ids: list[int]) -> list[dict]:
    if not ids:
        return []
    return fetch_all(
        "SELECT dc.IdCompra AS idCompra, dc.[Producto/Servicio] AS detalle, dc.Cantidad AS cantidad, "
        "dc.[Precio Unitario] AS precioUnitario, dc.IVA AS iva, r.Rubro AS rubro, cc.[Centro de costos] AS centroCosto "
        "FROM dbo.Det_Compras dc LEFT JOIN dbo.Rubros r ON r.IdRubro = dc.IdRubro "
        "LEFT JOIN dbo.[Centro de costos] cc ON cc.IdCentro = dc.IdCentroCostos "
        f"WHERE dc.IdCompra IN ({', '.join('?' for _ in ids)}) ORDER BY dc.IdDetalleCompra", tuple(ids))


def marcar_revisado(id_documento: int, usuario: str | None) -> int:
    return execute_write(
        "UPDATE d SET Revisado = SYSDATETIME(), RevisadoPor = ? FROM dbo.DocumentosNuevos d "
        f"WHERE d.IdDocumentoNuevo = ? AND {PENDIENTE}", ((usuario or "")[:60] or None, id_documento))


def descartar(id_documento: int, motivo: str, usuario: str | None) -> int:
    """No es un comprobante a cargar (ej. ficha de cta cte tomada por NC, 03/11/2026): sale de la lista con el motivo
    escrito por el usuario. Solo si no tiene registro cargado."""
    return execute_write(
        "UPDATE d SET Revisado = SYSDATETIME(), RevisadoPor = ?, Motivo = ? FROM dbo.DocumentosNuevos d "
        f"WHERE d.IdDocumentoNuevo = ? AND d.IdRegistro IS NULL AND {PENDIENTE}",
        ((usuario or "")[:60] or None, ("Descartado: " + motivo.strip())[:250], id_documento))


def cambiar_modulo(id_documento: int, modulo: str, usuario: str | None) -> int:
    """Mueve el aviso a otro módulo dejando constancia del anterior, quién y cuándo. No mueve si ese archivo
    ya tiene aviso en el módulo destino."""
    return execute_write(
        "UPDATE d SET ModuloAnterior = d.Modulo, Modulo = ?, ModuloCambiado = SYSDATETIME(), ModuloCambiadoPor = ? "
        f"FROM dbo.DocumentosNuevos d WHERE d.IdDocumentoNuevo = ? AND d.Modulo <> ? AND {PENDIENTE} "
        "AND NOT EXISTS (SELECT 1 FROM dbo.DocumentosNuevos o WHERE o.Sha256 = d.Sha256 AND o.Modulo = ?)",
        (modulo, (usuario or "")[:60] or None, id_documento, modulo, modulo))


def vincular_registro(id_documento: int, id_registro: int) -> int:
    """Un `para_cargar` cargado después a mano recibe su registro y sigue esperando la revisión."""
    return execute_write("UPDATE dbo.DocumentosNuevos SET IdRegistro = ? WHERE IdDocumentoNuevo = ?",
                         (id_registro, id_documento))


# --- Rutina ------------------------------------------------------------------

def abrir_corrida(origen: str = "programada", alcance: str = "todo") -> int | None:
    """Nueva corrida `en_curso`, o `None` si ya hay otra (índice único filtrado)."""
    try:
        return execute_insert_returning_id(
            "INSERT INTO dbo.Rutina_Corridas (Origen, Estado, Alcance) OUTPUT INSERTED.IdRutinaCorrida "
            "VALUES (?, 'en_curso', ?)", (origen, alcance))
    except pyodbc.IntegrityError:
        return None


def cerrar_corrida(id_corrida: int, estado: str, r: dict, mensaje: str | None) -> None:
    execute_write(
        "UPDATE dbo.Rutina_Corridas SET Fin = SYSDATETIME(), Estado = ?, CuentasCorridas = ?, CuentasConProblemas = ?, "
        "MailsLeidos = ?, DocumentosNuevos = ?, CargadosSolos = ?, ParaCargarAMano = ?, Mensaje = ? "
        "WHERE IdRutinaCorrida = ?",
        (estado, r.get("cuentasCorridas", 0), r.get("cuentasConProblemas", 0), r.get("mailsLeidos", 0),
         r.get("documentosNuevos", 0), r.get("cargadosSolos", 0), r.get("paraCargarAMano", 0),
         (mensaje or "")[:400] or None, id_corrida))


def marcar_incompletas() -> int:
    """Al arrancar el backend, una corrida que quedó `en_curso` se cortó: pasa a `incompleta`."""
    return execute_write("UPDATE dbo.Rutina_Corridas SET Estado = 'incompleta', Fin = SYSDATETIME(), "
                         "Mensaje = N'Se cortó: el sistema se cerró durante la corrida' WHERE Estado = 'en_curso'")


def ultima_corrida(alcance: str | None = None) -> dict | None:
    """La última corrida; con `alcance` ('documentos' o 'portales'), la última que hizo esa parte ('todo' incluye
    las dos)."""
    filtro, params = ("WHERE Alcance IN (?, 'todo') ", (alcance,)) if alcance else ("", ())
    return fetch_one(
        "SELECT TOP 1 Inicio AS inicio, Fin AS fin, Estado AS estado, Alcance AS alcance, "
        "CuentasCorridas AS cuentasCorridas, "
        "CuentasConProblemas AS cuentasConProblemas, MailsLeidos AS mailsLeidos, DocumentosNuevos AS documentosNuevos, "
        "CargadosSolos AS cargadosSolos, ParaCargarAMano AS paraCargarAMano, Mensaje AS mensaje "
        f"FROM dbo.Rutina_Corridas {filtro}ORDER BY IdRutinaCorrida DESC", params)


def programacion() -> dict | None:
    fila = fetch_one("SELECT Horarios AS horarios, ProximaCorrida AS proxima, Activa AS activa "
                     "FROM dbo.Rutina_Programacion WHERE Id = 1")
    return {**fila, "proxima": _fecha_hora(fila["proxima"])} if fila else None


def fijar_proxima(proxima: datetime | None) -> None:
    execute_write("UPDATE dbo.Rutina_Programacion SET ProximaCorrida = ? WHERE Id = 1", (proxima,))


def marca_mails(almacen: str) -> datetime | None:
    fila = fetch_one("SELECT UltimoRecibido AS u FROM dbo.Rutina_MarcaMails WHERE Almacen = ?", (almacen[:200],))
    return _fecha_hora(fila["u"]) if fila else None


def _fecha_hora(valor) -> datetime | None:
    """`datetime2` llega del driver ODBC como texto ("2026-10-27 07:00:00.0000000")."""
    if valor is None or isinstance(valor, datetime):
        return valor
    return datetime.fromisoformat(str(valor).replace(" ", "T", 1).split(".")[0])


def fijar_marca_mails(almacen: str, ultimo: datetime) -> None:
    if not execute_write("UPDATE dbo.Rutina_MarcaMails SET UltimoRecibido = ? WHERE Almacen = ?", (ultimo, almacen[:200])):
        execute_write("INSERT INTO dbo.Rutina_MarcaMails (Almacen, UltimoRecibido) VALUES (?, ?)", (almacen[:200], ultimo))


def portales_sin_terminar(desde) -> list[int]:
    """18/12/2026: cuentas que una corrida cortada dejó sin sincronizar: su última sincronización es anterior a `desde`
    (el inicio de la corrida cortada) o también quedó a medias."""
    return [f["id"] for f in fetch_all(
        "SELECT p.IdPortal AS id FROM dbo.Portales p OUTER APPLY (SELECT TOP 1 x.Inicio, x.Estado FROM "
        "dbo.Portales_Corridas x WHERE x.IdPortal = p.IdPortal ORDER BY x.IdCorrida DESC) u "
        "WHERE u.Inicio IS NULL OR u.Inicio < ? OR u.Estado = 'incompleta'", (desde,))]


def portales_sincronizables() -> list[dict]:
    """Cuentas que la rutina corre: activas, con conector, autorización vigente y contraseña cargada."""
    return fetch_all(
        "SELECT p.IdPortal AS idPortal, p.Nombre AS nombre FROM dbo.Portales p "
        "JOIN dbo.Boveda_Credenciales c ON c.IdCredencial = p.IdCredencial "
        "WHERE p.Activo = 1 AND p.CodigoConector IS NOT NULL AND c.ClaveCifrada IS NOT NULL AND c.Rechazada = 0 "
        "AND EXISTS (SELECT 1 FROM dbo.Portales_Autorizaciones a WHERE a.IdPortal = p.IdPortal AND a.Revocada IS NULL) "
        "ORDER BY p.IdPortal")


def compra_por_total(id_contacto: int, total, fecha) -> int | None:
    """Única compra del proveedor ya registrada por la rutina con el mismo total (al centavo) en ±20 días."""
    filas = fetch_all(
        "SELECT DISTINCT c.IdDeuda AS id FROM dbo.Compras c JOIN dbo.DocumentosNuevos d ON d.IdRegistro = c.IdDeuda "
        "AND d.Modulo = 'compras' WHERE c.IdContacto = ? AND ABS(DATEDIFF(day, c.Fecha, ?)) <= 20 AND (d.Total = ? "
        # factura particular (total $0): el renglón que la anula lleva el total en negativo
        "OR EXISTS (SELECT 1 FROM dbo.Det_Compras x WHERE x.IdCompra = c.IdDeuda "
        "AND ROUND(x.Cantidad * x.[Precio Unitario], 2) = -?))",
        (id_contacto, fecha, float(total), float(total)))
    return filas[0]["id"] if len(filas) == 1 else None
