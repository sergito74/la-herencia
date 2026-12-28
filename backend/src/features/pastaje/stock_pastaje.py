"""La bitácora de un contrato de pastaje se refleja en el stock ganadero (GanMovimiento) a nombre del dueño de la
hacienda (el cliente del contrato). Se rehace entera en cada cambio, como las ventas (stock.sincronizar_venta).

Ingreso → PastajeEntrada; egreso y faltante → PastajeSalida; muerte → Muerte. Nacimiento, destete y recuento no
mueven el stock desde acá: el recuento del campo los cuenta.
"""

from __future__ import annotations

import logging

from src.db.connection import execute_write_transaction, fetch_all

_log = logging.getLogger(__name__)
_TIPO = {"ingreso": "PastajeEntrada", "egreso": "PastajeSalida", "faltante": "PastajeSalida", "muerte": "Muerte"}


def sincronizar(id_contrato: int) -> int:
    from src.features.ganaderia.stock import categoria_de_tipo_hacienda

    c = fetch_all("SELECT IdContactoCliente cli, ISNULL(IdEstablecimiento, 1) est, Estado estado "
                  "FROM dbo.ContratosPastaje WHERE IdContratoPastaje = ?", (id_contrato,))[0]
    cat_de_tipo = categoria_de_tipo_hacienda()
    stmts: list = [("DELETE FROM dbo.GanMovimiento WHERE IdContratoPastaje = ? AND Fuente LIKE 'Pastaje%'", (id_contrato,))]
    movs = [] if c["estado"] == "anulado" else fetch_all(
        "SELECT IdMovimiento id, Fecha fecha, Tipo tipo, IdTipoHacienda th, Cabezas cab, IdDetalleVenta det "
        "FROM dbo.PastajeBitacora WHERE IdContratoPastaje = ? AND Estado = 'vigente'", (id_contrato,))
    n = 0
    for m in movs:
        tipo, cat = _TIPO.get(m["tipo"]), cat_de_tipo.get(m["th"])
        if not tipo or not cat:
            continue
        fuente = f"Pastaje {'traspaso' if m['det'] else m['tipo']} #{m['id']}"
        stmts.append(("INSERT INTO dbo.GanMovimiento (Fecha, Tipo, IdCategoria, Cabezas, IdContactoDueno, IdEstablecimiento, "
                      "IdContratoPastaje, Fuente, Motivo, CreadoPor) VALUES (?,?,?,?,?,?,?,?,?, 'pastaje')",
                      (m["fecha"], tipo, cat, m["cab"], c["cli"], c["est"], id_contrato, fuente,
                       "Faltante" if m["tipo"] == "faltante" else None)))
        n += 1
    execute_write_transaction(stmts)
    return n


def sincronizar_seguro(id_contrato: int) -> None:
    """El stock no impide guardar el pastaje; si falla, el control de Stock lo muestra."""
    try:
        sincronizar(id_contrato)
        from src.features.ganaderia import controles

        controles.invalidar()
    except Exception:
        _log.exception("No se pudo actualizar el stock de hacienda del contrato de pastaje %s", id_contrato)
