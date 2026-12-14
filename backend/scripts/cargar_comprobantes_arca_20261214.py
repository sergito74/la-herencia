"""14/12/2026 — Comprobantes de ARCA (Mis Comprobantes recibidos) que no estaban en Compras.

Pedido de Sergio: cargarlos con los datos de ARCA y marcarlos como pendientes de recibir el PDF
(`[Documento Original]` = PDF_PENDIENTE; cuando el PDF llega por mail, carpeta o portal se engancha solo,
ver boveda.repository.compra_existente). La póliza agrícola de Allianz 0007-00232743 se carga con su PDF del
portal (el lector de Allianz no la cierra porque la toma como la póliza particular de la Taos).
Los renglones copian la carga del mes anterior del mismo proveedor. Idempotente.

Uso (desde backend/): python -m scripts.cargar_comprobantes_arca_20261214
"""

from __future__ import annotations

from src.db.connection import execute_write, execute_write_transaction, fetch_all
from src.features.boveda.repository import PDF_PENDIENTE
from src.features.vinculos.backup import backup_verificado

R_BANCO, R_HONOR, R_REGALIAS, R_SEG_AGRO = 2047893509, 2047893459, 564800828, 2047893474
NO_APLICA = (20, "No Aplica")
C2627 = (32, "2026/2027")
PDF_ALLIANZ = r"C:\Users\Sergio\Dropbox\Giamigli de Bolivar SA\Compras\04 2026 - 03 2027\20261211_Allianz.pdf"

# (contacto, fecha, letra, tipo doc, número, percepción IVA, documento, vencimientos, renglones)
# renglón: (producto, precio, iva, rubro, centro, destino, campaña)
COMPROBANTES = [
    (518, "2026-11-30", "A", "Factura", "02003-00179884", 0, PDF_PENDIENTE, [],
     [("Gastos bancarios noviembre 2026 - Liq. A cod. 063", 95000.00, 21, R_BANCO, 3, 1, NO_APLICA)]),
    (115, "2026-12-10", "C", "Factura", "00003-00000897", 0, PDF_PENDIENTE, [],
     [("Honorarios Noviembre 2026", 1218797.00, 0, R_HONOR, 3, 1, NO_APLICA)]),
    (454, "2026-10-21", "A", "Nota de Crédito", "0004-00038910", 0, PDF_PENDIENTE, [],
     [("Nota de crédito ARPOV (operación exenta)", -19.03, 0, R_REGALIAS, 1, 1, NO_APLICA)]),
    (515, "2026-12-11", "A", "Factura", "0007-00232743", 81787.86, PDF_ALLIANZ, [("2027-04-30", 3410553.76)],
     [("Prima pol. 260080220570 (29/11/2026-30/04/2027)", 2478420.00, 21, R_SEG_AGRO, 1, 1, C2627),
      ("Recargo financiero", 247842.00, 21, R_SEG_AGRO, 1, 1, C2627),
      ("OSSEG", 13631.31, 0, R_SEG_AGRO, 1, 1, C2627),
      ("Tasa SSN", 16357.57, 0, R_SEG_AGRO, 1, 1, C2627)]),
]


def _cargar(c, fecha, letra, tipo, nro, piva, doc, vtos, renglones) -> int | None:
    if fetch_all("SELECT 1 AS x FROM dbo.Compras WHERE IdContacto = ? AND REPLACE([Nro Documento], ' ', '') = ?", (c, nro)):
        print("Ya estaba:", nro)
        return None
    stmts = [("INSERT INTO dbo.Compras (Fecha, IdContacto, Tipo, [Tipo documento], [Nro Documento], Moneda, [Tipo de Cambio], "
              "[Ingresos Brutos], PercepcionIVA, [Conceptos no gravados], Guias, Comision, Financiacion, [Gastos Varios], "
              "[Ley de Sellos], [Res gral 4169/96], [Ajusta Tipo Cambio], [Documento Original]) OUTPUT INSERTED.IdDeuda "
              "VALUES (?, ?, ?, ?, ?, 'Pesos', 1, 0, ?, 0, 0, 0, 0, 0, 0, 0, 0, ?)", (fecha, c, letra, tipo, nro, piva, doc))]
    for prod, precio, iva, rubro, cc, dest, (ica, ca) in renglones:
        stmts.append(lambda r, a=(prod, precio, iva, rubro, cc, dest, ica, ca): (
            "INSERT INTO dbo.Det_Compras (IdCompra, Cantidad, Unidad, [Producto/Servicio], IdFormulado, IdCentroCostos, "
            "IdDestino, IdRubro, IdCampaña, [Campaña], [Precio Unitario], IVA, [Ajuste financiero]) "
            "VALUES (?, 1, 'Unidades', ?, 0, ?, ?, ?, ?, ?, ?, ?, 0)",
            (r[0], a[0], a[4], a[5], a[3], a[6], a[7], a[1], a[2])))
    for fv, imp in vtos:
        stmts.append(lambda r, fv=fv, imp=imp: (
            "INSERT INTO dbo.[Vencimiento Compras] (IdCompra, [Fecha de vencimiento], Importe) VALUES (?, ?, ?)", (r[0], fv, imp)))
    id_compra = execute_write_transaction(stmts)[0]
    print("Cargada:", nro, id_compra)
    return id_compra


if __name__ == "__main__":
    print("Respaldo verificado:", backup_verificado("comprobantes-arca-20261214"))
    for comp in COMPROBANTES:
        id_compra = _cargar(*comp)
        if id_compra and comp[4] == "0007-00232743":  # el aviso del portal queda resuelto
            execute_write("UPDATE dbo.Portales_Documentos SET EstadoCarga = 'ya_cargado', IdCompra = ?, Motivo = NULL "
                          "WHERE Clave = 'allianz:260080220570:0'", (id_compra,))
            execute_write("UPDATE dbo.DocumentosNuevos SET Estado = 'ya_estaba', IdRegistro = ?, Revisado = SYSDATETIME(), "
                          "RevisadoPor = 'sistema', Motivo = 'Cargado con los datos del PDF' WHERE Numero = '0007-00232743' "
                          "AND IdContacto = 515", (id_compra,))
    # ARPOV no tenía CUIT: sin él, el cruce con ARCA no la reconoce.
    execute_write("UPDATE dbo.Contactos SET [CUIT/CUIL] = '33-64502265-9' WHERE IdContacto = 454 AND [CUIT/CUIL] IS NULL")
    for c in (518, 115, 454, 515):
        print(c, fetch_all("SELECT SUM(ISNULL(Credito,0)-ISNULL(Deuda,0)) AS s FROM dbo.vw_MovimientosCuenta_Saldo WHERE IdContacto = ?", (c,)))
