"""052 T060: cierres históricos con valuación informada al Estudio Criado (Origen = InformadoEstudio).

Fuente: mails de Sergio leídos por COM de Outlook (solo lectura) el 27/11/2026. El único con **precios** informados es
el del 10/08/2023 ("RE: Valores Hacienda al 31/03/2023", con el adjunto "Precios Hacienda Marzo 2023.pdf"). El del
28/07/2021 ("RE: Hacienda al 31/03/2021") informa solo cabezas, sin precios: ese cierre queda "estimado".

Regla (Sergio, 27/11/2026): se toman los precios por cabeza informados, sin recalcularlos, y se descuenta el % de
gastos de venta del ejercicio como en cualquier cierre (FR-008), para que los períodos sean comparables.

Simula por defecto (solo lee). Con --aplicar graba en una transacción con el bloqueo del ejercicio; necesita las
tablas de la etapa 2 (scripts.ganaderia_tablas_e2_20261127 --aplicar, con backup) y no pisa un cierre confirmado.
Uso (desde backend/): python -m scripts.ganaderia_valuaciones_historicas_20261127 [--aplicar]
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

RESPALDO_2023 = ("Mail de Sergio a Franco (Estudio Criado) del 10/08/2023, \"RE: Valores Hacienda al 31/03/2023\", "
                 "adjunto \"Precios Hacienda Marzo 2023.pdf\"")

# (categoría del sistema, cabezas, kg/cab, precio por cabeza informado, de dónde sale)
INFORMADOS = {
    2022: [  # ejercicio 2022/23, cierre 31/03/2023
        ("Vacas", 260, 480, 139_200, "Cañuelas 290 $/kg × 480 kg"),
        ("Vaquillonas 1-2", 57, 330, 161_700, "Cañuelas 490 $/kg × 330 kg"),
        ("Terneras", 69, 190, 87_800, "ESyC terneras 190-200 kg"),
        ("Terneros", 59, 200, 101_000, "ESyC terneros 200-230 kg"),
        ("Toritos", 8, 367, 163_300, "MEJ Bueno 445 $/kg (367 kg, promedio publicado)"),
        ("Toros", 16, 500, 225_000, "500 kg de novillo de Cañuelas"),
    ],
}


def armar(ejercicio: int, ids: dict[str, int], pct_gastos: float, tc: float | None) -> dict:
    """Función pura: renglones netos de gastos de venta para un ejercicio informado."""
    renglones = []
    for cat, cab, kg, por_cabeza, origen in INFORMADOS[ejercicio]:
        if cat not in ids:
            raise ValueError(f"Categoría desconocida: {cat}")
        bruto = cab * por_cabeza
        neto = bruto * (1 - pct_gastos)
        renglones.append({"idCategoria": ids[cat], "categoria": cat, "cabezas": cab, "kgCab": kg,
                          "precioKg": round(por_cabeza / kg, 4), "valorBruto": round(bruto, 2),
                          "valorNeto": round(neto, 2), "valorUSD": round(neto / tc, 2) if tc else None, "origen": origen})
    return {"ejercicio": ejercicio, "pctGastosVenta": round(pct_gastos, 6), "tcBna": tc, "renglones": renglones,
            "valorBruto": round(sum(r["valorBruto"] for r in renglones), 2),
            "valorNeto": round(sum(r["valorNeto"] for r in renglones), 2)}


def grabar(v: dict, fecha_cierre, usuario: str) -> int:
    """Graba la valuación informada (con el bloqueo del ejercicio). No pisa un cierre ya confirmado."""
    from src.db.connection import execute_write_transaction, fetch_one, ganaderia_transaction

    with ganaderia_transaction("valuacion", v["ejercicio"]):
        vig = fetch_one("SELECT Estado AS e, Origen AS o FROM dbo.GanValuacionCierre WHERE Ejercicio = ? AND Vigente = 1",
                        (v["ejercicio"],))
        if vig and vig["e"] == "Confirmada":
            raise ValueError("Ese cierre ya tiene una valuación confirmada: no se pisa.")
        stmts: list = [
            ("UPDATE dbo.GanValuacionCierre SET Vigente = 0 WHERE Ejercicio = ? AND Vigente = 1", (v["ejercicio"],)),
            ("INSERT INTO dbo.GanValuacionCierre (Ejercicio, FechaCierre, Estado, Origen, TcBna, PctGastosVenta, Respaldo, "
             "ConfirmadoPor, FechaConfirmacion, Usuario) OUTPUT INSERTED.IdValuacion "
             "VALUES (?, ?, 'Confirmada', 'InformadoEstudio', ?, ?, ?, ?, SYSDATETIME(), ?)",
             (v["ejercicio"], fecha_cierre, v["tcBna"], v["pctGastosVenta"], RESPALDO_2023, usuario, usuario)),
        ]
        for r in v["renglones"]:
            stmts.append(lambda res, r=r: (
                "INSERT INTO dbo.GanValuacionCierreDetalle (IdValuacion, IdCategoria, Cabezas, KgCab, KgEstimado, PrecioKg, "
                "ValorBruto, ValorNeto, ValorUSD) VALUES (?, ?, ?, ?, 0, ?, ?, ?, ?)",
                (res[1], r["idCategoria"], r["cabezas"], r["kgCab"], r["precioKg"], r["valorBruto"], r["valorNeto"],
                 r["valorUSD"])))
        return execute_write_transaction(stmts)[1]


def main() -> None:
    from src.db.connection import fetch_all
    from src.features.cotizaciones.dolar_gestion import tc_pesos
    from src.features.ganaderia import resultado, valuacion

    ids = {r["n"]: r["i"] for r in fetch_all("SELECT Nombre n, IdCategoria i FROM dbo.GanCategoria")}
    print("Cierres con precios informados al Estudio:", [f"{e}/{str(e + 1)[-2:]}" for e in INFORMADOS])
    print("31/03/2021: el mail informa solo cabezas, sin precios -> queda estimado.")
    for ejercicio in INFORMADOS:
        fecha = valuacion.fecha_cierre(ejercicio)
        v = armar(ejercicio, ids, resultado.pct_gastos(ejercicio), tc_pesos(fecha))
        print(f"\nCierre {fecha:%d/%m/%Y} · % gastos de venta {v['pctGastosVenta'] * 100:.2f} % · TC {v['tcBna']}")
        for r in v["renglones"]:
            print(f"  {r['categoria']:<16} {r['cabezas']:>4} cab · bruto $ {r['valorBruto']:>14,.2f} · "
                  f"neto $ {r['valorNeto']:>14,.2f}  ({r['origen']})")
        print(f"  Total bruto (informado) $ {v['valorBruto']:,.2f} · neto de gastos $ {v['valorNeto']:,.2f}")
        if "--aplicar" in sys.argv:
            print("  Grabado: IdValuacion", grabar(v, fecha, "script 052 T060"))
    if "--aplicar" not in sys.argv:
        print("\nSimulación (usar --aplicar)")


if __name__ == "__main__":
    main()
