"""056: evidencia documental nota de diferencia de cambio -> factura. SOLO LECTURA (Sergio 11/12/2026: nada por productos).

Fuentes: (1) PDF de la nota; (2) aplicaciones bajadas de portales (Bayá 29/10, extranet Lartirigoyen 28/10);
(3) cuenta de Bayá con aplicaciones: el pago al que está pegada la nota nombra la factura; (4) cadena nota -> nota.
Uso (desde backend/): python -m scripts.evidencia_nd_tc_056 <nd_refs.json> <salida.json> [escaneadas_leidas.json]
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

from src.db.connection import fetch_all

RAIZ = Path(__file__).resolve().parents[2]
refs_pdf = json.load(open(sys.argv[1], encoding="utf-8"))
notas = {r["id"]: r for r in fetch_all("""
    SELECT c.IdDeuda id, c.IdContacto ct, co.[Razon Social] prov, c.[Nro Documento] nro, c.Fecha f
    FROM dbo.Compras c JOIN dbo.Contactos co ON co.IdContacto=c.IdContacto
    WHERE ISNULL(c.[Ajusta Tipo Cambio],0)=1 AND c.[Tipo documento] IN ('Nota de Débito','Nota de Crédito')
      AND NOT EXISTS (SELECT 1 FROM dbo.CompraDocumentosRelacionados r WHERE r.IdCompra=c.IdDeuda OR r.IdCompraRelacionada=c.IdDeuda)""")}
cts = sorted({n["ct"] for n in notas.values()})
docs = {r["id"]: r for r in fetch_all(f"""SELECT IdDeuda id, IdContacto ct, [Nro Documento] nro, [Tipo documento] tipo, Fecha f, Moneda m
                                          FROM dbo.Compras WHERE IdContacto IN ({','.join(map(str, cts))})""")}
por_num = defaultdict(list)
for d in docs.values():
    nums = re.findall(r"\d+", d["nro"] or "")
    if nums:
        por_num[(d["ct"], int(nums[-1]))].append(d)
relacion = defaultdict(set)
for r in fetch_all("SELECT IdCompra a, IdCompraRelacionada b FROM dbo.CompraDocumentosRelacionados"):
    relacion[r["a"]].add(r["b"]); relacion[r["b"]].add(r["a"])

evid = defaultdict(dict)  # nota -> {id_doc: fuente}


def agregar(nota, id_doc, fuente):
    if id_doc in docs and id_doc != nota:
        evid[nota].setdefault(id_doc, fuente)


# (1) PDF
for k, v in refs_pdf.items():
    for idf in v.get("facturas", {}):
        agregar(int(k), int(idf), "PDF de la nota")
# (0) el renglón de la nota (copiado del comprobante o de la extranet) nombra el comprobante: "Diferencia de cambio FC 0149-00008848"
for r in fetch_all(f"SELECT IdCompra c, [Producto/Servicio] p FROM dbo.Det_Compras WHERE IdCompra IN ({','.join(map(str, notas))})"):
    for m in re.finditer(r"(?:FC|FAC|ND|NC)\.?\s*A?\s*(\d{4,5})\s*-\s*(\d{8})", r["p"] or "", re.I):
        for d in por_num.get((notas[r["c"]]["ct"], int(m.group(2))), []):
            if int(re.findall(r"\d+", d["nro"])[0]) == int(m.group(1)):
                agregar(r["c"], d["id"], "renglón de la nota")
# (1b) PDF escaneados, leídos a ojo (11/12/2026): números de comprobante que cita cada nota
if len(sys.argv) > 3:
    for k, nros in json.load(open(sys.argv[3], encoding="utf-8")).items():
        ct = notas[int(k)]["ct"]
        for nro in nros:
            pv, num = (int(x) for x in re.findall(r"\d+", nro))
            for d in por_num.get((ct, num), []):
                if int(re.findall(r"\d+", d["nro"])[0]) == pv:
                    agregar(int(k), d["id"], "PDF escaneado de la nota (leído a ojo)")
# (2a) extranet Lartirigoyen
lart = json.load(open(RAIZ / "specs/036-revision-sistematica-cuentas/lartirigoyen-aplicaciones-20261028.json", encoding="utf-8"))
for x in lart["aplicaciones"]:
    if x["origen"] == "comp-compra":
        for a, b in ((x["idMovimiento"], x["idDeuda"]), (x["idDeuda"], x["idMovimiento"])):
            if a in notas:
                agregar(a, b, f"extranet Lartirigoyen ({x.get('segun', '')})")
# (2b) aplicaciones del portal de Bayá: FC y ND aplicadas en el mismo comprobante
BAYA = 226
def baya(comp):
    m = re.match(r"(FC|ND|NC)\s+\d+\s+(\d+)", comp)
    return (m.group(1), int(m.group(2))) if m else None
for x in json.load(open(RAIZ / "backups/baya-aplicaciones-20261029/aplicaciones.json", encoding="utf-8")):
    comps = [baya(o["comp"]) for o in x["aplicacion"] + x["origen"]]
    fcs = [n for t, n in filter(None, comps) if t == "FC"]
    for t, n in filter(None, comps):
        if t in ("ND", "NC"):
            for nota in por_num.get((BAYA, n), []):
                if nota["id"] in notas:
                    for fn in fcs:
                        for f in por_num.get((BAYA, fn), []):
                            agregar(nota["id"], f["id"], f"portal Bayá: aplicación {x['nro']} ({x['observaciones'][:40]})")
# (3) cuenta de Bayá: la nota va pegada al pago que nombra las facturas
filas = json.load(open(RAIZ / "backups/baya-aplicaciones-20261029/cuenta-con-aplicaciones.json", encoding="utf-8"))
for i, f in enumerate(filas):
    m = re.match(r"(ND|NC)\s+\d+\s+(\d+)", f[1] or "")
    if not m or "Cambio" not in (f[2] or ""):
        continue
    j = i - 1
    while j >= 0 and filas[j][1] == f[1]:
        j -= 1
    if j < 0:
        continue
    concepto = filas[j][2] or ""
    nums = []
    for g in re.finditer(r"[Ff][Cc]\.?\s*([\d/ ]+)", concepto):
        base = None
        for p in re.findall(r"\d+", g.group(1)):
            if len(p) >= 5:
                base = p; nums.append(int(p))
            elif base:  # "316792/796/797"
                nums.append(int(base[:len(base) - len(p)] + p))
    for nota in por_num.get((BAYA, int(m.group(2))), []):
        if nota["id"] in notas:
            for n in nums:
                for fac in por_num.get((BAYA, n), []):
                    agregar(nota["id"], fac["id"], f"portal Bayá: pago '{concepto[:45]}' del {filas[j][0]}")
# (4) cadena: lo nombrado que es otra nota hereda sus facturas (ya relacionadas o halladas acá)
for _ in range(3):
    for nota, ev in list(evid.items()):
        if any(docs[i]["tipo"] == "Factura" and not ev[i].startswith("vía") for i in ev):
            continue  # nombra facturas directamente: la cadena no agrega nada
        for id_doc, fuente in list(ev.items()):
            if docs[id_doc]["tipo"] != "Factura":
                for f in relacion[id_doc] | set(evid.get(id_doc, {})):
                    if f in docs and docs[f]["tipo"] == "Factura":
                        agregar(nota, f, f"vía {docs[id_doc]['tipo'].lower()} {(docs[id_doc]['nro'] or '').strip()} ({fuente})")

salida = {}
for nid, n in notas.items():
    facs = {i: s for i, s in evid.get(nid, {}).items() if docs[i]["tipo"] == "Factura"}
    salida[nid] = {"prov": n["prov"], "fecha": str(n["f"])[:10], "nro": (n["nro"] or "").strip(),
                   "facturas": [{"id": i, "nro": (docs[i]["nro"] or "").strip(), "fecha": str(docs[i]["f"])[:10],
                                 "moneda": docs[i]["m"], "fuente": s} for i, s in facs.items()]}
json.dump(salida, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
con = [v for v in salida.values() if v["facturas"]]
print(f"{len(con)} de {len(salida)} notas con evidencia documental")
from collections import Counter
print(Counter(v["prov"][:22] for v in salida.values() if not v["facturas"]))
