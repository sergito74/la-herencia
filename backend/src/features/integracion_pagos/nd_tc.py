"""056 T018 / FR-020: ND/NC por diferencia de cambio confirmada por Sergio.

Al confirmarla, la nota queda marcada "Ajusta Tipo Cambio" y relacionada con la(s) factura(s) que ajusta. Con eso el
motor de costos ya aplica la regla (Sergio 11/12/2026): la nota copia el reparto por cultivo, campaña y rubro de su
factura (`imputacion.motor.evaluar_nota_insumo`) y suma al costo en pesos; al costo en US$ no suma nada
(`resultado_cultivo.costos._USD_SQL`: los que ajustan el tipo de cambio valen 0 dólares).
"""

from __future__ import annotations

from src.db.connection import execute_write, fetch_all, fetch_one

TIPOS_NOTA = ("Nota de Débito", "Nota de Crédito")


def faltantes(id_nota: int) -> list[str]:
    """Lo que le falta a una nota para cumplir la regla; vacío si está bien."""
    n = fetch_one("SELECT [Tipo documento] AS tipo, ISNULL([Ajusta Tipo Cambio], 0) AS ajusta FROM dbo.Compras WHERE IdDeuda=?",
                  (id_nota,))
    if not n:
        return ["La nota no existe"]
    out = []
    if n["tipo"] not in TIPOS_NOTA:
        out.append("No es una nota de débito o crédito")
    if not n["ajusta"]:
        out.append("No está marcada como ajuste de tipo de cambio")
    if not facturas_relacionadas(id_nota):
        out.append("No está relacionada con la factura que ajusta: no puede seguir su reparto por cultivo")
    return out


def facturas_relacionadas(id_nota: int) -> list[int]:
    return [r["id"] for r in fetch_all(
        "SELECT x.id FROM (SELECT IdCompraRelacionada AS id FROM dbo.CompraDocumentosRelacionados WHERE IdCompra=? "
        "UNION SELECT IdCompra FROM dbo.CompraDocumentosRelacionados WHERE IdCompraRelacionada=?) x "
        "JOIN dbo.Compras c ON c.IdDeuda=x.id WHERE c.[Tipo documento]='Factura'", (id_nota, id_nota))]


def confirmar(id_nota: int, ids_facturas: list[int]) -> list[str]:
    """Marca la nota y la relaciona con sus facturas (del mismo proveedor). Devuelve lo que siga faltando."""
    if not ids_facturas:
        raise ValueError("Indicá la factura que ajusta la nota")
    nota = fetch_one("SELECT IdContacto AS c, [Tipo documento] AS tipo FROM dbo.Compras WHERE IdDeuda=?", (id_nota,))
    if not nota or nota["tipo"] not in TIPOS_NOTA:
        raise ValueError("El comprobante no es una nota de débito o crédito")
    marcas = ",".join("?" * len(ids_facturas))
    validas = {r["id"] for r in fetch_all(
        f"SELECT IdDeuda AS id FROM dbo.Compras WHERE IdDeuda IN ({marcas}) AND IdContacto=? AND [Tipo documento]='Factura'",
        (*ids_facturas, nota["c"]))}
    if validas != set(ids_facturas):
        raise ValueError("Las facturas tienen que ser del mismo proveedor que la nota")
    execute_write("UPDATE dbo.Compras SET [Ajusta Tipo Cambio]=1 WHERE IdDeuda=?", (id_nota,))
    ya = set(facturas_relacionadas(id_nota))
    for f in sorted(validas - ya):
        execute_write("INSERT INTO dbo.CompraDocumentosRelacionados (IdCompra, IdCompraRelacionada, CreatedAt) "
                      "VALUES (?, ?, SYSUTCDATETIME())", (id_nota, f))
    return faltantes(id_nota)
