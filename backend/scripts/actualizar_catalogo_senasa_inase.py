"""Actualiza el catálogo de insumos con los padrones públicos vigentes, 2026-10-15.

El catálogo (`vw_ProductosBase`) es una copia vieja heredada del Access:
fitosanitarios hasta el registro SENASA 41629 y solo 890 cultivares de INASE.
Este script agrega lo que falta, sin tocar lo existente:

1. **Fitosanitarios** (dbo.Formulados), desde el Registro Nacional de
   Terapéutica Vegetal de SENASA (API pública del vademécum). El Id es el N°
   de registro. Los biológicos ("42811 BIO") usan el número sin el sufijo,
   salvo que choque con otro producto. La API pública no informa la aptitud;
   se deduce del principio activo, por voto de los productos ya cargados con
   el mismo activo, y si no hay ninguno queda "SD - Sin clasificar".
2. **Semillas** (dbo.Semillas), desde el Catálogo Nacional de Cultivares de
   INASE. El Id es 100.000.000 + N° de registro INASE (convención heredada).
   Tipo 3 = inscripto también en RNPC, 1 = solo RNC.

Fertilizantes queda afuera: SENASA ahora numera "ST-F-100040", que no
corresponde con los números heredados de dbo.Fertilizantes.

Es idempotente (inserta solo los Ids que no están en la vista) y hace un
respaldo verificado antes de grabar.

Uso (desde backend/):  .venv/Scripts/python.exe -m scripts.actualizar_catalogo_senasa_inase [--aplicar]
"""

from __future__ import annotations

import json
import re
import sys
import urllib.request
from collections import Counter, defaultdict
from datetime import date

from src.db.connection import execute_write_transaction, fetch_all

SENASA = ("https://aps2.senasa.gov.ar/adt_api/api/productosAgroquimicosFormulados/search/"
          "publicSearchProductosFormuladosDTO?page={}&size=2000&sort=numeroInscripcion,desc")
INASE = ("https://gestion.inase.gob.ar/registroCultivares/publico/catalogo/servicio?draw=1&start={}&length=100"
         "&columns%5B1%5D%5Bdata%5D=numero_registro&order%5B0%5D%5Bcolumn%5D=1&order%5B0%5D%5Bdir%5D=asc")
OFFSET_SEMILLAS = 100_000_000
SIN_CLASIFICAR = "SD"
# Biológicos sin antecedente en el catálogo: aptitud por el organismo.
APTITUD_BIO = [("BEAUVERIA", "IN"), ("METARHIZIUM", "IN"), ("THURINGIENSIS", "IN"), ("BACULOVIRUS", "IN"),
               ("TRICHODERMA", "FU"), ("BACILLUS", "FU"), ("STREPTOMYCES", "FU"), ("PSEUDOMONAS", "FU")]
# Activos sin antecedente (nombre nuevo o escrito distinto), clasificados a mano
# con la etiqueta/ficha del producto (revisión 2026-10-15). Se busca por subcadena.
APTITUD_ACTIVO = [
    # Herbicidas
    ("BENTAZON", "HE"), ("BIXLOZONE", "HE"), ("BROMOXINIL", "HE"), ("CIALOFOP", "HE"), ("CLOPYRALID", "HE"),
    ("DIQUAT", "HE"), ("EPYRIFENACIL", "HE"), ("FENOXAPROP", "HE"), ("FLUAZIFOP", "HE"), ("HALOXIFOP", "HE"),
    ("ISOXABEN", "HE"), ("TEMBOTRIONE", "HE"), ("METAMITRON", "HE"), ("METPROXYBICYCLON", "HE"),
    ("PIROXSULAM", "HE"), ("QUIZALOFOP", "HE"), ("TIAFENACIL", "HE"), ("TRIFLUDIMOXAZIN", "HE"),
    # Insecticidas
    ("AFIDOPYROPEN", "IN"), ("CIPERMETRINA", "IN"), ("ALFAMETRINA", "IN"), ("BUPROFEZIN", "IN"),
    ("GRANULOVIRUS", "IN"), ("SWINGLEA", "IN"), ("FLUXAMETAMIDE", "IN"), ("ISARIA", "IN"), ("ISOCYCLOSERAM", "IN"),
    ("LAMBDA-CIALOTRINA", "IN"), ("PIMETROZIN", "IN"), ("PIRIPROXIFEN", "IN"), ("PYRIDALIL", "IN"), ("RIANODINA", "IN"),
    # Fungicidas
    ("ARBOL DE TE", "FU"), ("AMISULBROM", "FU"), ("BICARBONATO DE SODIO", "FU"), ("ZOXAMIDA", "FU"), ("ETABOXAM", "FU"),
    ("OXATIAPIPROLIN", "FU"), ("MEFENTRIFLUCONAZOLE", "FU"), ("PENFLUFEN", "FU"), ("PIDIFLUMETOFEN", "FU"),
    ("PIRACLOSTROBIN", "FU"), ("PIRIMETANIL", "FU"), ("SALES CCA", "FU"),
    # Nematicidas
    ("CYCLOBUTRIFLURAM", "NE"), ("FLUAZAINDOLIZINE", "NE"), ("METAN SODIO", "NE"), ("QUILLAY", "NE"),
    # Fitorreguladores (incluye antibrotantes y retardadores de maduración)
    ("AMINOETOXIVINILGLICINA", "FR"), ("CLORPROPHAM", "FR"), ("DIMETILNAFTALENO", "FR"), ("CICLOPROPENO", "FR"),
    ("PACLOBUTRAZOL", "FR"), ("PROHEXADIONE", "FR"), ("TRINEXAPAC", "FR"),
    # Feromonas
    ("DODECADIEN", "FO"), ("DODECENIL", "FO"), ("TETRADECENIL", "FO"), ("LAVANDULIL", "FO"), ("RESCALURE", "FO"),
    # Coadyuvantes y correctores
    ("PALMISTE", "AC"), ("HEPTAMETILTRISILOXANO", "CA"), ("ACIDOS FOSFONICOS", "CA"), ("METILFOSF", "CA"),
    ("ESTERES Y JABONES", "CA"), ("POLIGLICEROL", "CA"),
]
# Productos sin activo informado por SENASA: por marca.
APTITUD_MARCA = {"CHEMICLOR EC": "IN", "BIOTRINSIC D3 WD": "FU", "CERDANA-D": "FU"}


def _get_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "X-Requested-With": "XMLHttpRequest"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.load(r)


def descargar_senasa() -> list[dict]:
    out, page = [], 0
    while True:
        d = _get_json(SENASA.format(page))
        out += d["_embedded"]["productosAgroquimicosFormulados"]
        page += 1
        if page >= d["page"]["totalPages"]:
            return out


def descargar_inase() -> list[dict]:
    out, start = [], 0
    while True:  # el servicio devuelve vacío si se piden más de 100 por página
        d = _get_json(INASE.format(start))
        out += d["aaData"]
        start += 100
        if not d["aaData"] or start >= d["iTotalDisplayRecords"]:
            return out


def _activos(texto: str) -> list[tuple[str, str]]:
    """'FLUMIOXAZIN <b>4,8%</b>, IMAZETAPIR <b>7%</b>' -> [('FLUMIOXAZIN', '4,8'), ('IMAZETAPIR', '7')]."""
    return [(n.strip(" ,").upper(), c.replace("%", "").strip())
            for n, c in re.findall(r"([^<]+?)\s*<b>([^<]*)</b>", texto or "")]


def _votos_aptitud() -> dict[str, Counter]:
    votos: dict[str, Counter] = defaultdict(Counter)
    for r in fetch_all("SELECT [INGREDIENTE ACTIVO] AS ia, APTITUDES AS ap FROM dbo.Formulados WHERE APTITUDES IS NOT NULL"):
        for ia in re.split(r"\s*\+\s*", (r["ia"] or "").upper()):
            if ia.strip():
                votos[ia.strip()][r["ap"]] += 1
    return votos


def _aptitud(activos: list[tuple[str, str]], votos: dict[str, Counter], marca: str = "") -> str:
    total = Counter()
    for nombre, _ in activos:
        total.update(votos.get(nombre, Counter()))
    if total:
        return total.most_common(1)[0][0]
    return _aptitud_por_texto(" ".join(n for n, _ in activos), marca)


def _aptitud_por_texto(texto: str, marca: str = "") -> str:
    texto = texto.upper().replace("Á", "A").replace("Ó", "O")
    return (next((ap for clave, ap in APTITUD_ACTIVO + APTITUD_BIO if clave in texto), None)
            or APTITUD_MARCA.get(marca.strip().upper(), SIN_CLASIFICAR))


def _fecha(s: str | None):
    return date.fromisoformat(s) if s else None


def main(aplicar: bool) -> None:
    ids = {int(r["id"]) for r in fetch_all("SELECT CAST(IdProducto AS bigint) AS id FROM dbo.vw_ProductosBase")}
    stmts: list = []

    if not fetch_all("SELECT 1 AS x FROM dbo.[Tipo formulado] WHERE IdTipo = ?", (SIN_CLASIFICAR,)):
        stmts.append(("INSERT INTO dbo.[Tipo formulado] (IdTipo, Tipo) VALUES (?, ?)", (SIN_CLASIFICAR, "Sin clasificar")))

    # 17/12/2026: un formulado identico a uno ya cargado con otro numero (misma marca, firma,
    # activos, concentracion y clase) no se agrega: se unificaron 4 pares asi y no deben volver.
    def _clave(m, e, ia, ct, c):
        return tuple(re.sub(r"[\s.]", "", (x or "").upper()) for x in (m, e, ia, ct, c))
    existentes = {_clave(r["m"], r["e"], r["ia"], r["ct"], r["c"]) for r in fetch_all(
        "SELECT [MARCA COMERCIAL] AS m, EMPRESA AS e, [INGREDIENTE ACTIVO] AS ia, CAST(CT AS nvarchar(50)) AS ct,"
        " CAST(CONCENTRACION AS nvarchar(200)) AS c FROM dbo.Formulados")}

    # 17/12/2026: SENASA a veces pasa un numero a otra marca/firma (p. ej. 39377 MYCLOSTAR de Agri Star
    # hoy es AGROMIC 25 EC de NGC). Si la marca de un numero ya cargado cambio, se actualizan
    # marca, firma, activos y clase. Diferencias solo de espacios, puntos o "%" no cuentan.
    cargados_f = {int(r["n"]): r for r in fetch_all(
        "SELECT NroReg_int AS n, [MARCA COMERCIAL] AS m, EMPRESA AS e FROM dbo.Formulados WHERE NroReg_int IS NOT NULL")}
    # Los que ya usamos (compras, remitos, ordenes) conservan el nombre con que se compraron.
    usados_f = {int(r["i"]) for r in fetch_all(
        "SELECT CAST(IdFormulado AS bigint) AS i FROM dbo.Det_Compras WHERE IdFormulado IS NOT NULL"
        " UNION SELECT CAST(IdFormulado AS bigint) FROM dbo.Remitos_Detalles WHERE IdFormulado IS NOT NULL"
        " UNION SELECT CAST(IdFormulado AS bigint) FROM dbo.Ordenes_Detalles WHERE IdFormulado IS NOT NULL"
        " UNION SELECT CAST(IdProducto AS bigint) FROM dbo.Ordenes_Trabajo_Insumos WHERE IdProducto IS NOT NULL")}
    _norm = lambda x: re.sub(r"[^0-9A-Z]", "", (x or "").upper())
    renombrados = []

    votos = _votos_aptitud()
    nuevos_f, choques, aptitudes = [], [], Counter()
    for p in sorted(descargar_senasa(), key=lambda x: x["numeroInscripcion"]):
        m = re.fullmatch(r"(\d+)(?:\s*BIO)?", p["numeroInscripcion"].strip())
        if not m:
            choques.append(p["numeroInscripcion"])
            continue
        nro = int(m.group(1))
        if nro in ids:
            if not p["numeroInscripcion"].strip().isdigit():
                choques.append(p["numeroInscripcion"])
                continue
            viejo = cargados_f.get(nro)
            if (viejo and nro not in usados_f and p["nombreFirma"] and "\ufffd" not in p["marca"] + p["nombreFirma"]
                    and _norm(viejo["m"]) != _norm(p["marca"])):
                act = _activos(p["sustanciasActivas"])
                renombrados.append((nro, viejo["m"], viejo["e"], p["marca"].strip(), p["nombreFirma"]))
                stmts.append((
                    "UPDATE dbo.Formulados SET [MARCA COMERCIAL] = ?, EMPRESA = ?, [INGREDIENTE ACTIVO] = ?,"
                    " CT = ?, CONCENTRACION = ? WHERE NroReg_int = ?",
                    (p["marca"].strip(), p["nombreFirma"], " + ".join(n for n, _ in act) or None,
                     p["claseToxicologica"], " + ".join(c for _, c in act) or None, nro)))
            continue
        ids.add(nro)
        activos = _activos(p["sustanciasActivas"])
        clave = _clave(p["marca"], p["nombreFirma"], " + ".join(n for n, _ in activos),
                       p["claseToxicologica"], " + ".join(c for _, c in activos))
        if clave in existentes:
            continue
        existentes.add(clave)
        ap = _aptitud(activos, votos, p["marca"])
        aptitudes[ap] += 1
        nuevos_f.append((p["marca"].strip(), nro, ap))
        stmts.append((
            "INSERT INTO dbo.Formulados (APTITUDES, EMPRESA, [Nº REG], [MARCA COMERCIAL], [INGREDIENTE ACTIVO],"
            " CT, CONCENTRACION, NroReg_int) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (ap, p["nombreFirma"], float(nro), p["marca"].strip(), " + ".join(n for n, _ in activos) or None,
             p["claseToxicologica"], " + ".join(c for _, c in activos) or None, nro)))

    # Los ya cargados como "Sin clasificar" se reclasifican si ahora hay regla.
    reclasif = Counter()
    for r in fetch_all("SELECT NroReg_int AS nro, [INGREDIENTE ACTIVO] AS ia, [MARCA COMERCIAL] AS m"
                       " FROM dbo.Formulados WHERE APTITUDES = ?", (SIN_CLASIFICAR,)):
        ap = _aptitud_por_texto(r["ia"] or "", r["m"] or "")
        if ap != SIN_CLASIFICAR:
            reclasif[ap] += 1
            stmts.append(("UPDATE dbo.Formulados SET APTITUDES = ? WHERE NroReg_int = ? AND APTITUDES = ?",
                          (ap, r["nro"], SIN_CLASIFICAR)))
    print(f"Reclasificados desde 'Sin clasificar': {sum(reclasif.values())} {dict(reclasif)}")

    nuevos_s = []
    hoy = date.today()
    # 16/12/2026: un cultivar ya cargado con otro número (p. ej. DON MARIO 40R21 propio, 200000000, unificado con el
    # INASE 19094) no se vuelve a agregar: misma especie y nombre = mismo producto.
    ya_cargados = {(" ".join((r["e"] or "").upper().split()), " ".join((r["c"] or "").upper().split()))
                   for r in fetch_all("SELECT Especie AS e, Cultivar AS c FROM dbo.Semillas")}
    for c in descargar_inase():
        nro = OFFSET_SEMILLAS + int(c["numero_registro"])
        clave = (" ".join((c["especie"] or "").upper().split()), " ".join((c["nombre_definitivo"] or "").upper().split()))
        if nro in ids or clave in ya_cargados:
            continue
        ya_cargados.add(clave)
        ids.add(nro)
        validez = _fecha(c["validez_rnpc"])
        nuevos_s.append((c["nombre_definitivo"], c["especie"]))
        stmts.append((
            "INSERT INTO dbo.Semillas ([Nro Registro], Especie, [Condicion Genetica], [Nombre Botanico], Cultivar, Tipo,"
            " Caracteristica, [G Especie], [Inscripcion RNC], [Inscripcion RNPC], [Validez RNPC], Vigencia, Pais,"
            " Solicitante, Representante, [Evento de Transformacion]) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (nro, c["especie"], c["condicion_genetica"], c["nombre_cientifico"], c["nombre_definitivo"],
             3.0 if c["inscripcion_rnpc"] else 1.0, c["caracteristicas"] or None, c["grupo_especie"],
             _fecha(c["inscripcion_rnc"]), _fecha(c["inscripcion_rnpc"]), validez,
             "S" if validez and validez >= hoy else None, c["cod_pais"],
             c["solicitante_rnc"] or c["solicitante_rnpc"] or None, c["representante_rnc"] or c["representante_rnpc"] or None,
             c["evento_transgenico"])))

    print(f"Fitosanitarios nuevos: {len(nuevos_f)}  aptitudes: {dict(aptitudes.most_common())}")
    print(f"  no cargados (número ya usado o sin formato): {len(choques)} {choques[:10]}")
    print(f"Fitosanitarios con marca cambiada en SENASA: {len(renombrados)}")
    for nro, m0, e0, m1, e1 in renombrados:
        print(f"  {nro}: {m0} ({e0}) -> {m1} ({e1})".encode("ascii", "replace").decode())
    print(f"Cultivares nuevos: {len(nuevos_s)}  especies: {dict(Counter(e for _, e in nuevos_s).most_common(8))}")
    for marca, nro, ap in nuevos_f:
        if "EBC" in marca.upper() and "FLUMI" in marca.upper():
            print(f"  ej.: {nro} {marca} [{ap}]")

    if not aplicar:
        print("\nSimulación: no se grabó nada. Correr con --aplicar.")
        return
    from src.features.vinculos.backup import backup_verificado
    print(f"Respaldo verificado: {backup_verificado('catalogo-senasa-inase')}")
    execute_write_transaction(stmts)
    print(f"Grabado: {len(stmts)} filas.")


if __name__ == "__main__":
    main("--aplicar" in sys.argv)
