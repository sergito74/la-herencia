"""056: propone la factura de cada ND/NC de diferencia de cambio sin factura relacionada. SOLO LECTURA.

Criterios, en orden (el primero que da un resultado único gana):
  1. el texto de la nota nombra la factura ("FC 0392-00000017", "ND 0149-00002157"): mismo proveedor y mismo número;
  2. la nota repite productos: facturas del mismo proveedor, anteriores a la nota, que tienen TODOS sus productos;
     gana la más cercana en fecha si no hay empate (con más de una, se listan todas como posibles);
  3. si no, queda "sin evidencia".
"""
import re
import sys
from collections import defaultdict

from src.db.connection import fetch_all

NUM = re.compile(r"(?:FC|FAC|FACT|ND|NC|FA)\.?\s*[A-Z]?\s*(\d{1,5})\s*-\s*(\d{1,8})", re.I)


def clave_numero(nro):
    partes = re.findall(r"\d+", nro or "")
    return (int(partes[0]), int(partes[-1])) if len(partes) >= 2 else None


UNIDAD = re.compile(r"^(LTS?|LITROS?|KGS?|KILOS?|BOLSAS?|BLS|UN|UNID(ADES)?|DOSIS|TN|TON)\.?\s+")


def texto(s):
    t = re.sub(r"\s+", " ", (s or "").upper()).strip()
    return UNIDAD.sub("", t).strip()


notas = fetch_all("""
    SELECT c.IdDeuda id, c.IdContacto ct, co.[Razon Social] prov, c.Fecha f, c.[Nro Documento] nro, c.[Tipo documento] tipo,
           (SELECT SUM(d.Cantidad*d.[Precio Unitario]) FROM dbo.Det_Compras d WHERE d.IdCompra=c.IdDeuda) total
    FROM dbo.Compras c JOIN dbo.Contactos co ON co.IdContacto=c.IdContacto
    WHERE ISNULL(c.[Ajusta Tipo Cambio],0)=1 AND c.[Tipo documento] IN ('Nota de Débito','Nota de Crédito')
      AND NOT EXISTS (SELECT 1 FROM dbo.CompraDocumentosRelacionados r WHERE r.IdCompra=c.IdDeuda OR r.IdCompraRelacionada=c.IdDeuda)
    ORDER BY co.[Razon Social], c.Fecha""")
ids_ct = sorted({n["ct"] for n in notas})
marcas = ",".join("?" * len(ids_ct))
docs = fetch_all(f"""SELECT c.IdDeuda id, c.IdContacto ct, c.Fecha f, c.[Nro Documento] nro, c.[Tipo documento] tipo, c.Moneda m
                     FROM dbo.Compras c WHERE c.IdContacto IN ({marcas})""", tuple(ids_ct))
det = defaultdict(list)
for r in fetch_all(f"""SELECT d.IdCompra c, d.[Producto/Servicio] p, ISNULL(d.IdFormulado,0) fo FROM dbo.Det_Compras d
                       JOIN dbo.Compras c ON c.IdDeuda=d.IdCompra WHERE c.IdContacto IN ({marcas})""", tuple(ids_ct)):
    det[r["c"]].append((r["fo"], texto(r["p"])))
por_numero = {(d["ct"], clave_numero(d["nro"])): d for d in docs if clave_numero(d["nro"])}
facturas = defaultdict(list)
for d in docs:
    if d["tipo"] == "Factura":
        facturas[d["ct"]].append(d)


def renglones(id_):
    """Cada renglón como sus claves posibles: producto del catálogo y/o texto normalizado."""
    return [frozenset({("f", fo)} if fo else set()) | {("t", p)} for fo, p in det[id_]
            if not re.search(r"DIF(ERENCIA)?\.?\s*(DE\s*)?(T\.?C|TIPO|CAMBIO)", p)]


def productos(id_):
    return set(renglones(id_))


def claves(id_):
    return set().union(*renglones(id_)) if det[id_] else set()


def dia(v):
    return str(v)[:10]


filas = []
for n in notas:
    textos = " ".join(p for _, p in det[n["id"]])
    elegida, posibles, criterio = None, [], "sin evidencia"
    for m in NUM.finditer(textos):
        d = por_numero.get((n["ct"], (int(m.group(1)), int(m.group(2)))))
        if d and d["id"] != n["id"]:
            elegida, criterio = d, f"la nota nombra el comprobante {d['nro'].strip()}"
            break
    if not elegida:
        prods = productos(n["id"])
        if prods:
            previas = sorted((f for f in facturas[n["ct"]] if dia(f["f"]) <= dia(n["f"])), key=lambda f: dia(f["f"]), reverse=True)
            por_prod = {}
            for pr in prods:
                tiene = [f for f in previas if pr & claves(f["id"])]
                if tiene:
                    por_prod[pr] = tiene[0]
            if por_prod and len(por_prod) == len(prods):
                unicas = {f["id"]: f for f in por_prod.values()}
                elegidas = sorted(unicas.values(), key=lambda f: dia(f["f"]))
                elegida, posibles = elegidas[-1], elegidas[:-1]
                criterio = ("mismos productos, factura anterior más cercana" if len(elegidas) == 1
                            else f"mismos productos, repartidos en {len(elegidas)} facturas")
            elif por_prod:
                criterio = f"sin evidencia: {len(prods) - len(por_prod)} de {len(prods)} productos sin factura"
    filas.append((n, elegida, posibles, criterio))

# Segunda pasada: si la nota nombra otra NOTA (no factura), se usa la factura de esa nota (ya relacionada o hallada acá).
por_id = {n["id"]: (e, pos) for n, e, pos, _ in filas}
relacionadas = defaultdict(list)
for r in fetch_all("SELECT r.IdCompra a, r.IdCompraRelacionada b FROM dbo.CompraDocumentosRelacionados r"):
    relacionadas[r["a"]].append(r["b"])
    relacionadas[r["b"]].append(r["a"])
doc_por_id = {d["id"]: d for d in docs}
for i, (n, e, pos, c) in enumerate(filas):
    if e and e["tipo"] != "Factura":
        nombrada = e
        fact = [doc_por_id[x] for x in relacionadas[nombrada["id"]] if x in doc_por_id and doc_por_id[x]["tipo"] == "Factura"]
        if not fact and nombrada["id"] in por_id and por_id[nombrada["id"]][0]:
            ee, pp = por_id[nombrada["id"]]
            fact = [ee] + list(pp)
        fact = [f for f in fact if f["tipo"] == "Factura"]
        if fact:
            filas[i] = (n, fact[0], fact[1:], f"nombra la nota {nombrada['nro'].strip()}, que ajusta esta factura")
        else:
            filas[i] = (n, None, [], f"sin evidencia: nombra la nota {nombrada['nro'].strip()}, que no tiene factura")

salida = open(sys.argv[1], "w", encoding="utf-8")
from collections import Counter
print("Resumen:", Counter(c.split(",")[0] if not c.startswith("la nota") else "la nota nombra el comprobante" for *_, c in filas), file=salida)
for n, e, pos, c in filas:
    print("\t".join(map(str, [n["prov"], dia(n["f"]), n["tipo"], (n["nro"] or "").strip(), round(n["total"] or 0, 2),
                              (e["nro"] or "").strip() + " " + dia(e["f"]) + " " + (e["m"] or "") if e else "-",
                              c, "; ".join((p["nro"] or "").strip() + " " + dia(p["f"]) for p in pos), n["id"], e["id"] if e else ""])),
          file=salida)
