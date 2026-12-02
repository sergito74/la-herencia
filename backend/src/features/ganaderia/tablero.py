"""Tablero anual de Sanidad 2027 — Corte 1 (extensión 053): capa de LECTURA sobre la agenda.

El tablero no persiste nada propio en este corte. Reorganiza las tareas que ya devuelve `agenda.tareas()`
(FR-T01/FR-T02/FR-T03) en tres vistas:

- **panorama**: tres grupos derivados de la fecha programada respecto de una fecha de referencia —
  «atrasado» (vencidas no hechas), «ahora» (hoy a 10 días) y «proximo» (11 a 28 días). Una tarea fechada
  cae en un solo grupo; las hechas no figuran (el tablero muestra lo que queda por hacer).
- **banda**: una fila por actividad y los 12 meses del eje elegido (año calendario ene–dic, o ejercicio
  ganadero abril–marzo como agrupación de reporte). Cada tarea es una burbuja con su certeza derivada y el
  estado del 053. Sin volcar dosis por fila.
- **avisos** y **porUbicar**: la ventana oficial abierta sin fecha programada dispara un aviso de lectura
  dirigido a Sergio (FR-T14); los registros sin mes verificable se listan como «Por ubicar» sin reinterpretar
  su ejercicio histórico.

El eje calendario/ejercicio se DERIVA de `FechaProgramada` (spec §5): no se consulta ni se toca la columna
`GanTarea.Ejercicio`, que conserva su etiqueta histórica. Todo el agrupado se hace en memoria sobre las pocas
filas del piloto (R2); el tablero no escribe por consultar (R9). Lenguaje de negocio, sin ids ni términos
internos (FR-015).
"""

from __future__ import annotations

from datetime import date, timedelta

from src.features.ganaderia import agenda, periodos

# Fronteras del panorama (TB02). «ahora» = hoy a 10 días; «proximo» = 11 a 28 días (las próximas cuatro semanas).
DIAS_AHORA = 10
DIAS_PROXIMO = 28

MODOS = ("calendario", "ganadero")


def _actividad(t: dict) -> str:
    """Actividad para agrupar la banda (FR-T02): por actividad, no por producto ni categoría."""
    if t["tipoRecorrido"] == "trabajo" and (t.get("subtipoTrabajo") or "").strip():
        return t["subtipoTrabajo"].strip()
    if t["tipoRecorrido"] == "destete":
        return "Destete"
    return (t.get("titulo") or "").strip() or "Sin actividad"


def _certeza(t: dict) -> str:
    """Certeza DERIVADA en el corte 1 (sin jornada persistida, FR-T05): independiente del estado del 053.

    - «confirmado» si ya quedó una fecha efectiva (se ejecutó);
    - «oficial» si tiene cargada la ventana oficial de campaña;
    - «tentativo» en los demás casos.
    """
    if t.get("fechaEfectiva"):
        return "confirmado"
    if t.get("ventanaOficialDesde"):
        return "oficial"
    return "tentativo"


def _anio_de(fecha_iso: str, modo: str, ejercicio: int) -> bool:
    """¿La fecha cae en el año/ejercicio seleccionado? Derivado de la fecha, sin columnas ambiguas (§5)."""
    f = agenda._d(fecha_iso)
    if modo == "ganadero":
        return periodos.anio_inicio(f, "ejercicio") == ejercicio
    return f.year == ejercicio


def _burbuja(t: dict) -> dict:
    """Una tarea como burbuja de la banda/panorama, en lenguaje de negocio (sin jornada todavía)."""
    return {
        "idTarea": t["idTarea"],
        "idJornada": None,  # el corte 1 no agrupa jornadas: una burbuja por tarea
        "titulo": t["titulo"],
        "tipoRecorrido": t["tipoRecorrido"],
        "actividad": _actividad(t),
        "certeza": _certeza(t),
        "estado": t["estado"],
        "alcance": t["alcance"],
        "dueno": t.get("dueno"),
        "cabezas": t.get("cabezas"),
        "responsable": t.get("responsable"),
        "fechaProgramada": t.get("fechaProgramada"),
        "ventanaOficialDesde": t.get("ventanaOficialDesde"),
        "ventanaOficialHasta": t.get("ventanaOficialHasta"),
        "atrasada": t.get("atrasada", False),
    }


def _meses_eje(modo: str, ejercicio: int) -> list[tuple[int, int]]:
    if modo == "ganadero":
        return periodos.meses(ejercicio, "ejercicio")
    return [(ejercicio, m) for m in range(1, 13)]


def _panorama(burbujas: list[dict], hoy: date) -> dict:
    """Agrupa las tareas fechadas no hechas en un solo grupo cada una (TB02)."""
    limite_ahora = hoy + timedelta(days=DIAS_AHORA)
    limite_proximo = hoy + timedelta(days=DIAS_PROXIMO)
    grupos: dict[str, list[dict]] = {"ahora": [], "proximo": [], "atrasado": []}
    for b in burbujas:
        if b["estado"] == "hecha" or not b["fechaProgramada"]:
            continue
        f = agenda._d(b["fechaProgramada"])
        if f < hoy:
            grupos["atrasado"].append(b)
        elif f <= limite_ahora:
            grupos["ahora"].append(b)
        elif f <= limite_proximo:
            grupos["proximo"].append(b)
    for items in grupos.values():
        items.sort(key=lambda b: b["fechaProgramada"])
    return grupos


def _banda(burbujas: list[dict], modo: str, ejercicio: int) -> list[dict]:
    """Una fila por actividad × 12 meses del eje; burbuja por tarea fechada del período (FR-T02)."""
    meses = _meses_eje(modo, ejercicio)
    indice = {(a, m): i + 1 for i, (a, m) in enumerate(meses)}  # 1..12 en orden del eje
    filas: dict[str, dict[int, list[dict]]] = {}
    proxima: dict[str, str] = {}  # actividad → primera fecha programada (para ordenar filas)
    for b in burbujas:
        fecha = b["fechaProgramada"]
        if not fecha:
            continue
        f = agenda._d(fecha)
        pos = indice.get((f.year, f.month))
        if pos is None:  # fechada en el período pero fuera del eje elegido: no debería pasar tras el filtro
            continue
        act = b["actividad"]
        filas.setdefault(act, {}).setdefault(pos, []).append(b)
        if act not in proxima or fecha < proxima[act]:
            proxima[act] = fecha
    orden = sorted(filas, key=lambda a: (proxima.get(a, "9999"), a))  # lo inminente arriba
    salida = []
    for act in orden:
        celdas = filas[act]
        salida.append({
            "actividad": act,
            "meses": [{"mes": pos, "jornadas": sorted(celdas.get(pos, []), key=lambda b: b["fechaProgramada"])}
                      for pos in range(1, 13)],
        })
    return salida


def tablero(ejercicio: int, modo: str = "calendario", alcance: str | None = None,
            hoy: date | None = None, *, id_establecimiento: int | None = None) -> dict:
    """Vista de lectura del tablero (Corte 1). No escribe nada (R9).

    - `ejercicio`: año calendario (modo «calendario») o año de inicio del ejercicio ganadero (modo «ganadero»).
    - `modo`: eje de la banda; ambos se derivan de la fecha programada (§5).
    - `alcance`: filtro propias/terceros (reusa el filtro del 053); None = todas.
    - `hoy`: fecha de referencia del panorama (inyectable para el piloto sintético; por defecto, el día).
    """
    if modo not in MODOS:
        raise ValueError("Elegí el modo del tablero: año calendario o ejercicio ganadero.")
    if not 1 <= ejercicio <= 9998:
        raise ValueError("Elegí un año válido para el tablero.")
    hoy = hoy or date.today()

    # TB01: lectura acotada reutilizando la agenda del 053. No se filtra por la columna Ejercicio (etiqueta
    # histórica): el año/ejercicio se deriva de la fecha. Se preservan los permisos y el alcance propias/terceros.
    rango = (periodos.rango(ejercicio, "ejercicio") if modo == "ganadero"
             else (date(ejercicio, 1, 1), date(ejercicio, 12, 31)))
    datos = agenda.tareas(alcance=alcance, rango_programado=rango,
                         id_establecimiento=id_establecimiento)
    burbujas = [_burbuja(t) for t in datos["items"]]

    # Registros sin mes verificable: «Por ubicar», sin reinterpretar su ejercicio (TB01). La ventana oficial
    # abierta sin fecha dispara un aviso de lectura a Sergio (FR-T14).
    por_ubicar, avisos = [], []
    del_periodo = []
    for b in burbujas:
        if not b["fechaProgramada"]:
            if b["estado"] != "hecha":
                por_ubicar.append(b)
            inicio, fin = b["ventanaOficialDesde"], b["ventanaOficialHasta"]
            if (b["estado"] != "hecha" and inicio and fin and rango[0] <= hoy <= rango[1]
                    and agenda._d(inicio) <= hoy <= agenda._d(fin)):
                avisos.append({"tipo": "ventana-sin-fecha",
                               "texto": f"La campaña «{b['titulo']}» tiene ventana oficial abierta sin fecha "
                                        f"programada. Revisá la fecha para avisar a tiempo."})
            continue
        if _anio_de(b["fechaProgramada"], modo, ejercicio):
            del_periodo.append(b)

    return {
        "ejercicio": ejercicio,
        "modo": modo,
        "alcance": alcance,
        "hoy": hoy.isoformat(),
        "panorama": _panorama(del_periodo, hoy),
        "banda": _banda(del_periodo, modo, ejercicio),
        "porUbicar": por_ubicar,
        "avisos": avisos,
    }
