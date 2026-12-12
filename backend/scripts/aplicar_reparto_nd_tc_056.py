"""056: aplica el reparto de las ND/NC de TC del grupo A (con factura relacionada) como Origen 'NotaTC' Aprobada.
El comprobante no se toca. Importe = el que hoy cuenta la vista de costos (con su signo); dólares 0.
Uso: python -m scripts.aplicar_reparto_nd_tc_056 <nd_evidencia.json> [--aplicar]"""
import json
import sys
import uuid

from src.db.connection import execute_write, fetch_all, reconciliation_transaction
from src.features.imputacion import motor
from src.features.resultado_cultivo import costos

e = json.load(open(sys.argv[1], encoding="utf-8"))
A = ",".join(k for k, v in e.items() if v["facturas"])
vista = fetch_all(f"""SELECT c.IdDetalleCompra id, SUM(ABS(c.Pesos) * c.Signo) p, MAX(c.IdDestino) dest
                      FROM dbo.vw_ResultadosCultivo_CostosBase c WHERE c.IdCompra IN ({A}) GROUP BY c.IdDetalleCompra""")
ya = {r["id"] for r in fetch_all("SELECT DISTINCT IdDetalleCompra id FROM dbo.ImputacionPropuestas WHERE Origen='NotaTC'")}
GANADERIA = {r["d"] for r in fetch_all("SELECT IdDestino d FROM dbo.DestinoCompras WHERE Destino LIKE '%anad%'")}
planes, saltados = [], {"ganaderia": 0, "sin reparto": 0, "ya aplicado": 0}
for r in vista:
    pesos = round(float(r["p"] or 0), 2)
    if abs(pesos) < 0.005:
        continue
    if r["id"] in ya:
        saltados["ya aplicado"] += 1; continue
    fr, motivo = motor.evaluar_nota_insumo(r["id"], pesos)
    if not fr:
        saltados["sin reparto"] += 1; continue
    if r["dest"] in GANADERIA or any(f.get("esGanaderia") for f in fr):
        saltados["ganaderia"] += 1; continue
    planes.append((r["id"], fr))
pares = sorted({(f["idCultivo"], f["idCampania"]) for _, fr in planes for f in fr if f.get("idCultivo") and f.get("idCampania")} |
               {(x["cu"], x["ca"]) for x in fetch_all(f"""SELECT DISTINCT de.IdCultivo cu, d.[IdCampaña] ca FROM dbo.Det_Compras d
                   JOIN dbo.DestinoCompras de ON de.IdDestino = d.IdDestino WHERE d.IdCompra IN ({A}) AND de.IdCultivo IS NOT NULL""")})


def foto():
    return {f"{cu}-{ca}": costos.costo_total(cu, ca) for cu, ca in pares}


print("renglones a repartir:", len(planes), "saltados:", saltados, "pares cultivo/campaña:", len(pares))
if "--aplicar" in sys.argv:
    antes = foto()
    with reconciliation_transaction():
        for id_det, fr in planes:
            corrida = str(uuid.uuid4())
            for f in fr:
                execute_write(
                    "INSERT INTO dbo.ImputacionPropuestas (IdCorrida, Origen, IdDetalleCompra, IdLote, IdCultivo, IdCampania, "
                    "IdCentroCosto, EsGanaderia, Importe, Estado, FechaCalculo, FechaAprobacion, UsuarioAprobacion, IdParte) "
                    "VALUES (?, 'NotaTC', ?, ?, ?, ?, ?, 0, ?, 'Aprobada', SYSUTCDATETIME(), SYSUTCDATETIME(), 'Claude056', ?)",
                    (corrida, id_det, f.get("idLote"), f.get("idCultivo") if f.get("idCampania") else None, f.get("idCampania"),
                     f.get("idCentroCosto"), round(f["importe"], 2), f.get("idParte")))
    despues = foto()
    json.dump({"antes": antes, "despues": despues}, open(sys.argv[1].replace(".json", "_fotos.json"), "w"), indent=0)
    dp = sum(despues[k]["pesos"] - antes[k]["pesos"] for k in antes)
    du = sum(abs(despues[k]["dolares"] - antes[k]["dolares"]) for k in antes)
    print(f"cambio total en pesos de cultivos: {dp:,.2f} · cambio en US$ (absoluto): {du:,.2f}")
