"""052 US3 (T052/T054): precios de cierre leídos de páginas públicas, con respaldo y corrección manual.

Fuentes (research R10/R11, autorizadas por Sergio el 27/11/2026, solo lectura y sin login):
- **Cañuelas**: "Precios por Categoría (Clasificación Ruca)", `hacienda1.dll/haciinfo000002`, POST con
  `txtFechaIni`/`txtFechaFin` (dd/mm/aaaa). Se toma la **mediana del mes de cierre** de la subcategoría mapeada.
- **ESyC** (Entre Surcos y Corrales): `ajax-modulo-ternera.php` / `ajax-modulo-ternero.php` con `desde`/`hasta` en
  **ISO** (con dd/mm/aaaa la página devuelve otros datos sin error). Se toma el **promedio por bulto** (precio por
  cabeza) del rango de peso que contiene el kg/cab de la categoría (límite inferior incluido, superior excluido).
El mapeo categoría → fuente vive en `GanPrecioFuenteMapa`. Nunca se usa un precio sin fuente: si una página no se
puede leer, la categoría va a `noLeidos` y se carga a mano con respaldo.
"""

from __future__ import annotations

import hashlib
import html as _html
import re
import urllib.parse
import urllib.request
from datetime import date, datetime

from src.features.ganaderia import fechas

URL_CANUELAS = "https://www.mercadoagroganadero.com.ar/dll/hacienda1.dll/haciinfo000002"
URL_ESYC = "https://www.entresurcosycorralesya.com/ajax-modulo-{modulo}.php"
URL_ESYC_TOROS = "https://www.entresurcosycorralesya.com/ajax-modulo-precio-toros.php"
_UA = {"User-Agent": "Mozilla/5.0"}
_FILA = re.compile(r"(?is)<tr[^>]*>(.*?)</tr>")
_CELDA = re.compile(r"(?is)<t[dh][^>]*>(.*?)</t[dh]>")
_RANGO = re.compile(r"(?:(\d+)\s*-\s*(\d+)|-\s*(\d+)|\+\s*(\d+))\s*Kg", re.I)


class PrecioNoLeido(Exception):
    """La página no tiene el dato o cambió de formato (se informa en palabras de negocio)."""


def _num(texto: str) -> float | None:
    t = (texto or "").strip().replace("$", "").replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def _celdas(html: str) -> list[list[str]]:
    return [[_html.unescape(re.sub(r"<[^>]+>|\s+", " ", c)).strip() for c in _CELDA.findall(f)] for f in _FILA.findall(html)]


# ---------- parseo (funciones puras) ----------

def parsear_canuelas(html: str) -> dict[str, dict]:
    """{subcategoría: {promedio, mediana, cabezas, kgCab}} de la página de Clasificación Ruca."""
    out = {}
    for c in _celdas(html):
        if len(c) < 9 or not c[0] or not re.match(r"[A-Z]", c[0]) or c[0].startswith("Totales"):
            continue
        prom, med = _num(c[3]), _num(c[4])
        if prom is None or med is None:
            continue
        out[c[0]] = {"promedio": prom, "mediana": med, "cabezas": int(_num(c[5]) or 0), "kgCab": _num(c[8])}
    if not out:
        raise PrecioNoLeido("La página de Cañuelas no trae precios para ese período")
    return out


def _rango(nombre: str) -> tuple[float, float] | None:
    m = _RANGO.search(nombre)
    if not m:
        return None
    if m.group(1):
        return float(m.group(1)), float(m.group(2))
    if m.group(3):
        return 0.0, float(m.group(3))
    return float(m.group(4)), float("inf")


def parsear_esyc(html: str) -> list[dict]:
    """[{categoria, cantidad, promKilo, promBulto, desde, hasta}] (columnas: Categoría, Cantidad, Prom. Kilo, Kilo+,
    Kilo-, Prom. Bulto, Bulto+, Bulto-)."""
    out = []
    for c in _celdas(html):
        if len(c) < 8 or not c[0] or c[0].lower().startswith("categor"):
            continue
        r = _rango(c[0])
        bulto, kilo = _num(c[5]), _num(c[2])
        if r is None or bulto is None:
            continue
        out.append({"categoria": c[0], "cantidad": int(_num(c[1]) or 0), "promKilo": kilo, "promBulto": bulto,
                    "desde": r[0], "hasta": r[1]})
    if not out:
        raise PrecioNoLeido("La página de Entre Surcos y Corrales no trae precios para ese período")
    return out


def parsear_esyc_toros(html: str) -> dict[str, dict]:
    """{raza: {aVenta, vendidos, promedio}} de "Precios toros" (precio por cabeza de reproductores). Sin filas: {}."""
    out = {}
    for c in _celdas(html):
        if len(c) < 6 or not c[0] or c[0].lower().startswith("categor"):
            continue
        prom = _num(c[3])
        if prom:
            out[c[0]] = {"aVenta": int(_num(c[1]) or 0), "vendidos": int(_num(c[2]) or 0), "promedio": prom}
    return out


def precio_categoria(mapa: dict, canuelas: dict | None, esyc: dict[str, list[dict]] | None, kg_cab: float | None,
                     toros: dict[str, dict] | None = None) -> dict:
    """Precio de una categoría según su mapeo. Devuelve {precioKg, precioCabeza, rangoPeso, detalle}."""
    fuente, sub = mapa["fuente"], mapa["subcategoria"]
    if fuente == "Cañuelas":
        fila = (canuelas or {}).get(sub)
        if not fila:
            raise PrecioNoLeido(f"Cañuelas no publicó «{sub}» en el mes de cierre")
        kg = float(mapa["kgFijo"]) if mapa.get("kgFijo") else kg_cab
        return {"precioKg": fila["mediana"], "precioCabeza": round(fila["mediana"] * kg, 2) if kg else None,
                "rangoPeso": None, "kgFijo": mapa.get("kgFijo"),
                "detalle": f"Mediana de «{sub}» ({fila['cabezas']} cabezas)"
                           + (f" × {float(mapa['kgFijo']):g} kg" if mapa.get("kgFijo") else "")}
    if fuente == "ESyC":
        if not kg_cab:
            raise PrecioNoLeido("Falta el peso por cabeza para elegir el rango de ESyC")
        filas = (esyc or {}).get(sub) or []
        fila = next((f for f in filas if f["desde"] <= kg_cab < f["hasta"]), None)
        if not fila:
            raise PrecioNoLeido(f"ESyC no publicó un rango de {sub.lower()} para {kg_cab:g} kg")
        return {"precioKg": round(fila["promBulto"] / kg_cab, 4), "precioCabeza": fila["promBulto"],
                "rangoPeso": fila["categoria"], "kgFijo": None,
                "detalle": f"Promedio por cabeza de «{fila['categoria']}» ({fila['cantidad']} cabezas) ÷ {kg_cab:g} kg"}
    if fuente == "ESyC-Toros":
        # Subcategoría terminada en "*" = todas las filas que empiezan así (p. ej. "A.ANGUS GRAL.*": negro y colorado),
        # promediadas por cabezas vendidas.
        if sub.endswith("*"):
            filas = [(k, f) for k, f in (toros or {}).items() if k.startswith(sub[:-1]) and f["vendidos"]]
        else:
            filas = [(sub, (toros or {})[sub])] if (toros or {}).get(sub, {}).get("vendidos") else []
        if not filas:
            raise PrecioNoLeido(f"Entre Surcos y Corrales no publicó ventas de «{sub.rstrip('*').strip()}» en el ejercicio")
        if not kg_cab:
            raise PrecioNoLeido("Falta el peso por cabeza de la categoría")
        vendidos = sum(f["vendidos"] for _k, f in filas)
        prom = round(sum(f["promedio"] * f["vendidos"] for _k, f in filas) / vendidos, 2)
        nombres = ", ".join(k for k, _f in filas)
        return {"precioKg": round(prom / kg_cab, 4), "precioCabeza": prom, "rangoPeso": None, "kgFijo": None,
                "detalle": f"Promedio por cabeza de reproductores {nombres} ({vendidos} vendidos)"}
    raise PrecioNoLeido("Precio de carga manual")


# ---------- descarga (red) ----------

def bajar_canuelas(desde: date, hasta: date) -> tuple[str, bytes]:
    datos = urllib.parse.urlencode({"txtFechaIni": desde.strftime("%d/%m/%Y"), "txtFechaFin": hasta.strftime("%d/%m/%Y")})
    req = urllib.request.Request(URL_CANUELAS, data=datos.encode(), headers=_UA)
    return URL_CANUELAS, urllib.request.urlopen(req, timeout=120).read()


def bajar_esyc(modulo: str, desde: date, hasta: date) -> tuple[str, bytes]:
    if modulo not in ("ternera", "ternero"):
        raise ValueError(modulo)
    url = URL_ESYC.format(modulo=modulo) + "?" + urllib.parse.urlencode({"desde": desde.isoformat(), "hasta": hasta.isoformat()})
    return url, urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=120).read()


def bajar_esyc_toros(desde: date, hasta: date) -> tuple[str, bytes]:
    url = URL_ESYC_TOROS + "?" + urllib.parse.urlencode({"desde": desde.isoformat(), "hasta": hasta.isoformat()})
    return url, urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=120).read()


_MODULO_ESYC = {"Terneras": "ternera", "Terneros": "ternero"}


def leer(fecha_cierre: date, mapas: list[dict], kg_por_categoria: dict[int, float],
         bajar_c=bajar_canuelas, bajar_e=bajar_esyc, bajar_t=bajar_esyc_toros) -> dict:
    """Lee las páginas del mes de cierre y arma el precio de cada categoría mapeada (sin grabar).

    Los toros reproductores de ESyC se venden por temporada: se toma la ventana del ejercicio (abril a marzo).
    Si la fuente principal no tiene el dato, se usa la alternativa del mapeo (toritos: por peso con MEJ EyB).

    Devuelve {fuentes: [{fuente, url, contenido, huella}], precios: [...], noLeidos: [...]}."""
    desde, hasta = fechas.mes_de_cierre(fecha_cierre)
    fuentes, canuelas, esyc, toros, errores = [], None, {}, None, {}
    if any("Cañuelas" in (m["fuente"], m.get("fuenteAlternativa")) for m in mapas):
        try:
            url, crudo = bajar_c(desde, hasta)
            canuelas = parsear_canuelas(crudo.decode("latin-1"))
            fuentes.append({"fuente": "Cañuelas", "url": url, "contenido": crudo, "huella": hashlib.sha256(crudo).hexdigest()})
        except Exception as exc:  # red caída o formato cambiado: se informa por categoría
            errores["Cañuelas"] = exc
    for sub in sorted({m["subcategoria"] for m in mapas if m["fuente"] == "ESyC"}):
        try:
            url, crudo = bajar_e(_MODULO_ESYC.get(sub, ""), desde, hasta)
            esyc[sub] = parsear_esyc(crudo.decode("utf-8", "replace"))
            fuentes.append({"fuente": "ESyC", "url": url, "contenido": crudo, "huella": hashlib.sha256(crudo).hexdigest(),
                            "sub": sub})
        except Exception as exc:
            errores[f"ESyC:{sub}"] = exc
    if any(m["fuente"] == "ESyC-Toros" for m in mapas):
        from src.features.ganaderia import periodos

        ej_desde = periodos.rango(periodos.anio_inicio(fecha_cierre), "ejercicio")[0]
        try:
            url, crudo = bajar_t(ej_desde, hasta)
            toros = parsear_esyc_toros(crudo.decode("utf-8", "replace"))
            fuentes.append({"fuente": "ESyC-Toros", "url": url, "contenido": crudo,
                            "huella": hashlib.sha256(crudo).hexdigest()})
        except Exception as exc:
            errores["ESyC-Toros"] = exc
    precios, no_leidos = [], []
    for m in mapas:
        kg = kg_por_categoria.get(m["idCategoria"])
        intentos = [(m["fuente"], m["subcategoria"])]
        if m.get("fuenteAlternativa"):
            intentos.append((m["fuenteAlternativa"], m.get("subcategoriaAlternativa")))
        p, motivo = None, None
        for n, (fuente, sub) in enumerate(intentos):
            clave = fuente if fuente in ("Cañuelas", "ESyC-Toros") else f"ESyC:{sub}"
            if clave in errores:
                motivo = motivo or _causa(fuente, errores[clave])
                continue
            try:
                mapa = {**m, "fuente": fuente, "subcategoria": sub, "kgFijo": m.get("kgFijo") if n == 0 else None}
                p = precio_categoria(mapa, canuelas, esyc, kg, toros)
            except PrecioNoLeido as exc:
                motivo = motivo or str(exc)
                continue
            p.update({"fuente": fuente, "subcategoria": sub, "alternativa": n > 0})
            if n > 0:
                p["detalle"] += f" (sin precio en la fuente principal: {motivo})"
            break
        if p is None:
            no_leidos.append({"idCategoria": m["idCategoria"], "categoria": m["categoria"],
                              "mensaje": f"{motivo}. Cargalo a mano con su respaldo."})
            continue
        precios.append({**p, "idCategoria": m["idCategoria"], "categoria": m["categoria"], "fechaDato": hasta})
    return {"desde": desde, "hasta": hasta, "fuentes": fuentes, "precios": precios, "noLeidos": no_leidos}


def _causa(fuente: str, exc: Exception) -> str:
    nombre = "Cañuelas" if fuente == "Cañuelas" else "Entre Surcos y Corrales"
    if isinstance(exc, PrecioNoLeido):
        return str(exc)
    return f"No se pudo leer la página de {nombre}"


# ---------- grabación (dentro de ganaderia_transaction("valuacion", ejercicio)) ----------

def mapas_vigentes() -> list[dict]:
    from src.db.connection import fetch_all

    return fetch_all(
        "SELECT m.IdCategoria AS idCategoria, c.Nombre AS categoria, m.Fuente AS fuente, m.Subcategoria AS subcategoria, "
        "m.Medida AS medida, m.KgFijo AS kgFijo, m.FuenteAlternativa AS fuenteAlternativa, "
        "m.SubcategoriaAlternativa AS subcategoriaAlternativa FROM dbo.GanPrecioFuenteMapa m "
        "JOIN dbo.GanCategoria c ON c.IdCategoria = m.IdCategoria WHERE m.Fuente <> 'Manual' ORDER BY c.Orden")


def firma_insumos(mapas: list[dict], kg_por_categoria: dict[int, float | None]) -> str:
    """FR-024: firma estable de los insumos decisorios (mapeo de fuentes y kg/cabeza por categoría).

    Se calcula antes de descargar las páginas y se vuelve a calcular bajo el bloqueo; si cambió, la lectura
    descargada quedó obsoleta y no debe grabarse. El kg se redondea para no reaccionar al ruido de punto flotante.
    """
    import json

    m = sorted(mapas, key=lambda x: x.get("idCategoria") or 0)
    kg = {str(k): (None if v is None else round(float(v), 3)) for k, v in kg_por_categoria.items()}
    return json.dumps({"mapas": m, "kg": kg}, sort_keys=True, default=str)


def _mismo_precio(actual: dict, p: dict, id_fuente: int | None) -> bool:
    """¿El precio vigente leído ya es idéntico al recién calculado? (misma fuente, rango e importes)."""
    def eq(a, b, nd):
        if a is None or b is None:
            return a is None and b is None
        return round(float(a), nd) == round(float(b), nd)

    return (actual["f"] == id_fuente and (actual["rp"] or None) == (p["rangoPeso"] or None)
            and eq(actual["pk"], p["precioKg"], 4) and eq(actual["pc"], p["precioCabeza"], 2))


def _huella_importacion(ejercicio: int, lectura: dict) -> str:
    """Clave de idempotencia por ejercicio y contenido: las huellas SHA-256 de las páginas leídas.

    No depende del orden de descarga (se ordenan) ni del kg/mapeo (que el router revalida bajo el bloqueo antes
    de llamar). Un cambio real en una página cambia su huella; el mismo HTML en otro ejercicio da otra clave.
    """
    from src.features.ganaderia import importaciones

    return importaciones.huella(
        (f"{ejercicio}\n" + "\n".join(sorted(f["huella"] for f in lectura["fuentes"]))).encode())


def guardar_lectura(ejercicio: int, lectura: dict, usuario: str | None) -> dict:
    """Graba fuentes y precios leídos. No pisa precios corregidos a mano. Llamar con el bloqueo tomado.

    FR-026/TEC-015: releer las mismas páginas es idempotente. Lo primero bajo el bloqueo es consultar la huella por
    ejercicio y contenido en `GanImportacion`: si esa lectura ya se grabó, se devuelve su respuesta original con
    `idImportacion` y `reprocesado = True` *antes de cualquier escritura*, así una relectura —incluso después de leer
    otra página distinta o de una corrección a mano— nunca vuelve a pisar precios. La primera vez se graba todo
    (dedup del respaldo por `Huella`, sin fila de precio nueva si la vigente ya es idéntica) y se devuelve
    `reprocesado = False` con el `idImportacion` recién creado. El mismo HTML en otro ejercicio es otra importación.
    """
    from src.db.connection import execute_write_transaction, fetch_all, fetch_one
    from src.features.ganaderia import importaciones

    himport = _huella_importacion(ejercicio, lectura)
    original = importaciones.buscar_original("Precios", himport)
    if original is not None:
        # Esta misma lectura (ejercicio + contenido) ya quedó grabada: no se escribe nada.
        return original

    ids_fuente: dict[str, int] = {}
    for f in lectura["fuentes"]:
        clave = f["fuente"] if f["fuente"] in ("Cañuelas", "ESyC-Toros") else f"ESyC:{f.get('sub')}"
        previa = fetch_one("SELECT IdFuente AS id FROM dbo.GanPrecioCierreFuente WHERE Fuente = ? AND Huella = ?",
                           (f["fuente"], f["huella"]))
        if previa:  # la misma página ya leída: no se duplica el respaldo
            ids_fuente[clave] = previa["id"]
            continue
        ids_fuente[clave] = execute_write_transaction([(
            "INSERT INTO dbo.GanPrecioCierreFuente (Fuente, Url, FechaDesde, FechaHasta, FechaLectura, Huella, Contenido, "
            "Usuario) OUTPUT INSERTED.IdFuente VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (f["fuente"], f["url"], lectura["desde"], lectura["hasta"], datetime.now(), f["huella"], f["contenido"], usuario))])[0]
    manuales = {r["c"] for r in fetch_all("SELECT IdCategoria c FROM dbo.GanPrecioCierre WHERE Ejercicio = ? AND Vigente = 1 "
                                          "AND CorregidoAMano = 1", (ejercicio,))}
    vigentes = {r["c"]: r for r in fetch_all(
        "SELECT IdCategoria c, IdFuente f, PrecioKg pk, PrecioCabeza pc, RangoPeso rp FROM dbo.GanPrecioCierre "
        "WHERE Ejercicio = ? AND Vigente = 1 AND CorregidoAMano = 0", (ejercicio,))}
    leidos, nuevos = [], set()
    for p in lectura["precios"]:
        if p["idCategoria"] in manuales:
            continue
        leidos.append(p["categoria"])
        clave = p["fuente"] if p["fuente"] in ("Cañuelas", "ESyC-Toros") else f"ESyC:{p['subcategoria']}"
        id_fuente = ids_fuente.get(clave)
        actual = vigentes.get(p["idCategoria"])
        if actual and _mismo_precio(actual, p, id_fuente):
            continue  # ya está vigente idéntico: no se crea una fila nueva (idempotente)
        execute_write_transaction([
            ("UPDATE dbo.GanPrecioCierre SET Vigente = 0 WHERE Ejercicio = ? AND IdCategoria = ? AND Vigente = 1",
             (ejercicio, p["idCategoria"])),
            ("INSERT INTO dbo.GanPrecioCierre (Ejercicio, IdCategoria, RangoPeso, PrecioKg, PrecioCabeza, FechaDato, IdFuente, "
             "Usuario) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
             (ejercicio, p["idCategoria"], p["rangoPeso"], p["precioKg"], p["precioCabeza"], p["fechaDato"],
              id_fuente, usuario)),
        ])
        nuevos.add(p["categoria"])
    resultado = {"leidos": leidos, "conservadosManuales": len(manuales), "noLeidos": lectura["noLeidos"]}
    filas, i = [], 0
    for p in lectura["precios"]:
        i += 1
        if p["idCategoria"] in manuales:
            filas.append({"fila": i, "estado": "existente", "fundamento": "Precio cargado a mano, se conserva"})
        elif p["categoria"] in nuevos:
            filas.append({"fila": i, "estado": "nueva", "fundamento": "Precio leído de la página"})
        else:
            filas.append({"fila": i, "estado": "existente", "fundamento": "Ya estaba vigente con el mismo valor"})
    for n in lectura["noLeidos"]:
        i += 1
        filas.append({"fila": i, "estado": "incompleta", "fundamento": n["mensaje"]})
    id_importacion = execute_write_transaction(
        [importaciones.statement_registro("Precios", himport, None, filas, resultado, usuario)])[0]
    return {**resultado, "idImportacion": id_importacion, "reprocesado": False}


def corregir_precio(ejercicio: int, id_categoria: int, precio_kg: float, fecha_dato: date, motivo: str | None,
                    respaldo: bytes | None, nombre_respaldo: str | None, usuario: str | None) -> None:
    """T054: corrección o carga manual. Con precio leído exige motivo; sin lectura exige respaldo."""
    from src.db.connection import execute_write_transaction, fetch_one

    if precio_kg is None or precio_kg <= 0:
        raise ValueError("El precio por kg tiene que ser mayor a cero.")
    if fechas.normalizar_fecha(fecha_dato) is None:
        raise ValueError("La fecha del precio no es válida.")
    actual = fetch_one("SELECT IdFuente AS f FROM dbo.GanPrecioCierre WHERE Ejercicio = ? AND IdCategoria = ? AND Vigente = 1",
                       (ejercicio, id_categoria))
    leido = bool(actual and actual["f"])
    if leido and not (motivo or "").strip():
        raise ValueError("Para corregir un precio leído de la página, indicá el motivo.")
    id_fuente = actual["f"] if actual else None
    if respaldo:
        h = hashlib.sha256(respaldo).hexdigest()
        previa = fetch_one("SELECT IdFuente AS id FROM dbo.GanPrecioCierreFuente WHERE Fuente = 'Manual' AND Huella = ?", (h,))
        id_fuente = previa["id"] if previa else execute_write_transaction([(
            "INSERT INTO dbo.GanPrecioCierreFuente (Fuente, Url, FechaDesde, FechaHasta, FechaLectura, Huella, Contenido, Nota, "
            "Usuario) OUTPUT INSERTED.IdFuente VALUES ('Manual', NULL, ?, ?, ?, ?, ?, ?, ?)",
            (fecha_dato, fecha_dato, datetime.now(), h, respaldo, nombre_respaldo, usuario))])[0]
    elif not leido:
        raise ValueError("Sin lectura de la página, adjuntá el respaldo del precio.")
    execute_write_transaction([
        ("UPDATE dbo.GanPrecioCierre SET Vigente = 0 WHERE Ejercicio = ? AND IdCategoria = ? AND Vigente = 1",
         (ejercicio, id_categoria)),
        ("INSERT INTO dbo.GanPrecioCierre (Ejercicio, IdCategoria, PrecioKg, FechaDato, IdFuente, CorregidoAMano, "
         "MotivoCorreccion, Usuario) VALUES (?, ?, ?, ?, ?, 1, ?, ?)",
         (ejercicio, id_categoria, precio_kg, fecha_dato, id_fuente, (motivo or "").strip() or None, usuario)),
    ])
