"""056: cuánto cambia el costo en pesos por cultivo y campaña si las ND/NC de TC del grupo A siguen el reparto de sus
facturas (motor.evaluar_nota_insumo). SOLO LECTURA. Uso: python -m scripts.simular_costo_nd_tc_056 <nd_evidencia.json> <salida.json>"""
import json
import sys
from collections import defaultdict

from src.db.connection import fetch_all
from src.features.imputacion import motor

e = json.load(open(sys.argv[1], encoding="utf-8"))
A = [int(k) for k, v in e.items() if v["facturas"]]
dets = fetch_all(f"""
    SELECT d.IdDetalleCompra id, d.IdCompra c, d.Cantidad * d.[Precio Unitario] *
           CASE WHEN c.Moneda = 'Dolares' THEN ISNULL(c.[Tipo de Cambio], 0) ELSE 1 END AS pesos,
           de.IdCultivo cu, CASE WHEN de.IdCultivo IS NULL OR d.[IdCampaña] = 20 THEN NULL ELSE d.[IdCampaña] END AS ca,
           ISNULL(d.Unidad, '') un
    FROM dbo.Det_Compras d JOIN dbo.Compras c ON c.IdDeuda = d.IdCompra
    LEFT JOIN dbo.DestinoCompras de ON de.IdDestino = d.IdDestino
    WHERE d.IdCompra IN ({','.join(map(str, A))})""")
hoy, nuevo = defaultdict(float), defaultdict(float)
sin_reparto = defaultdict(float)
for d in dets:
    pesos = float(d["pesos"] or 0)
    if abs(pesos) < 0.005:
        continue
    hoy[(d["cu"], d["ca"] if d["cu"] else None)] += pesos
    fr, motivo = motor.evaluar_nota_insumo(d["id"], pesos)
    if not fr:
        nuevo[(d["cu"], d["ca"] if d["cu"] else None)] += pesos  # sin base: queda como está
        sin_reparto[motivo] += pesos
        continue
    for f in fr:
        clave = (None, None) if f.get("esStock") or not f.get("idCultivo") else (f["idCultivo"], f["idCampania"])
        if f.get("esGanaderia"):
            clave = ("ganaderia", None)
        nuevo[clave] += float(f["importe"])
cult = {r["id"]: r["n"] for r in fetch_all("SELECT IdCultivo id, Cultivo n FROM dbo.Cultivos")}
camp = {r["id"]: r["n"] for r in fetch_all("SELECT [IdCampaña] id, [Campaña] n FROM dbo.[Campañas]")}
filas = []
for k in set(hoy) | set(nuevo):
    a, b = round(hoy.get(k, 0), 2), round(nuevo.get(k, 0), 2)
    if abs(b - a) >= 0.01:
        cu, ca = k
        nombre = "Ganadería" if cu == "ganaderia" else (cult.get(cu, str(cu)) if cu else "Sin cultivo (stock / general)")
        filas.append({"cultivo": nombre, "campania": camp.get(ca, "") if ca else "", "hoy": a, "propuesto": b, "diferencia": round(b - a, 2)})
filas.sort(key=lambda f: (f["campania"] or "zz", f["cultivo"]))
json.dump({"filas": filas, "totalHoy": round(sum(hoy.values()), 2), "totalPropuesto": round(sum(nuevo.values()), 2),
           "sinReparto": {k or "": round(v, 2) for k, v in sin_reparto.items()}}, open(sys.argv[2], "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("total hoy", round(sum(hoy.values()), 2), "propuesto", round(sum(nuevo.values()), 2))
print("sin reparto:", {k: round(v, 2) for k, v in sin_reparto.items()})
for f in filas:
    print(f"{f['campania']:>10} {f['cultivo'][:28]:28} hoy {f['hoy']:>14,.2f} prop {f['propuesto']:>14,.2f} dif {f['diferencia']:>14,.2f}")
