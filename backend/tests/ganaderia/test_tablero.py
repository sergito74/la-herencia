"""Tablero anual de Sanidad 2027 — Corte 1 (lectura). Evidencia sintética y aislada.

Monkeypatch de `agenda.tareas` (no toca base ni red): el tablero es solo lectura y se arma en memoria sobre
las filas de la agenda del 053. Cubre el piloto de revisación de toros, las fronteras del panorama, la agenda
vacía, la tarea sin fecha, el año seleccionado distinto del actual y que el tablero no escribe por consultar.
"""

from datetime import date

import pytest

from src.features.ganaderia import agenda, jornadas, muestras, notificaciones, presupuesto, tablero


def _tarea(**kw):
    """Tarea de agenda ya serializada (como la devuelve `agenda.tareas`), con defaults del piloto."""
    base = {
        "idTarea": 1, "tipoRecorrido": "trabajo", "subtipoTrabajo": "RevisiónToros",
        "titulo": "Revisación de toros", "alcance": "propia", "dueno": "La Herencia",
        "categoria": "Toros", "cabezas": 24, "responsable": "Miguel Basterrechea",
        "ejercicio": 2027, "estado": "aprobada", "fechaProgramada": "2027-06-10",
        "fechaEfectiva": None, "ventanaOficialDesde": None, "ventanaOficialHasta": None,
        "atrasada": False,
    }
    base.update(kw)
    return base


@pytest.fixture
def agenda_fake(monkeypatch):
    """Inyecta las filas de la agenda y prohíbe cualquier escritura desde el tablero (R9)."""
    filas = []

    def fake_tareas(*, alcance, rango_programado, id_establecimiento):
        inicio, fin = rango_programado
        items = [t for t in filas if (alcance is None or t["alcance"] == alcance)
                 and (id_establecimiento is None or t.get("idEstablecimiento") == id_establecimiento)
                 and (not t["fechaProgramada"] or inicio <= date.fromisoformat(t["fechaProgramada"]) <= fin)]
        return {"items": list(items), "recordatorios": []}

    monkeypatch.setattr(agenda, "tareas", fake_tareas)
    monkeypatch.setattr(jornadas, "listar_para_tablero", lambda **k: [])
    monkeypatch.setattr(muestras, "avisos_para_tablero", lambda *a, **k: [])
    monkeypatch.setattr(presupuesto, "avisos_faltantes_para_tablero", lambda *a, **k: ([], None))
    monkeypatch.setattr(notificaciones, "enriquecer_avisos_tablero", lambda avisos, **k: avisos)
    for name in ("execute_write", "execute_write_transaction", "execute_insert_returning_id"):
        import src.db.connection as conn
        monkeypatch.setattr(conn, name, lambda *a, **k: pytest.fail("El tablero no debe escribir por consultar."))
    return filas


# ---------------------------------------------------------------- piloto sintético (revisación de toros)

def test_piloto_revisacion_de_toros_en_junio(agenda_fake):
    """Piloto 1: reloj en junio 2027, revisación aprobada (jun), tacto hecho (abr), aftosa sin fecha (tentativa)."""
    agenda_fake += [
        _tarea(idTarea=1, fechaProgramada="2027-06-10"),  # revisación, aprobada
        _tarea(idTarea=2, tipoRecorrido="trabajo", subtipoTrabajo="Tacto", titulo="Tacto",
               estado="hecha", fechaProgramada="2027-04-20", fechaEfectiva="2027-04-20"),
        _tarea(idTarea=3, tipoRecorrido="campania", subtipoTrabajo=None, titulo="Aftosa 1ª",
               estado="prevista", fechaProgramada=None, ventanaOficialDesde="2027-06-01",
               ventanaOficialHasta="2027-06-30"),
    ]
    t = tablero.tablero(2027, "calendario", hoy=date(2027, 6, 1))

    # Ahora: la revisación de junio aparece con responsable y cabezas; Atrasado vacío; el tacto hecho no figura.
    ids_ahora = [b["idTarea"] for b in t["panorama"]["ahora"]]
    assert 1 in ids_ahora
    assert t["panorama"]["atrasado"] == []
    assert all(b["estado"] != "hecha" for grupo in t["panorama"].values() for b in grupo)

    # La banda ubica cada actividad fechada en su mes (índice 1..12 del eje calendario).
    # El valor interno sigue siendo «RevisiónToros», pero la etiqueta visible es «Revisación de toros».
    revis = next(f for f in t["banda"] if f["actividad"] == "Revisación de toros")
    assert revis["meses"][5]["jornadas"][0]["idTarea"] == 1  # junio = posición 6 → índice 5
    tacto = next(f for f in t["banda"] if f["actividad"] == "Tacto")
    assert tacto["meses"][3]["jornadas"][0]["idTarea"] == 2  # abril = posición 4 → índice 3

    # La campaña sin fecha queda «Por ubicar» y dispara el aviso de lectura a Sergio (FR-T14).
    assert [b["idTarea"] for b in t["porUbicar"]] == [3]
    assert any(a["tipo"] == "ventana-sin-fecha" for a in t["avisos"])
    assert tablero.tablero(2027, hoy=date(2027, 5, 31))["avisos"] == []
    assert tablero.tablero(2027, hoy=date(2027, 7, 1))["avisos"] == []


def test_certeza_independiente_del_estado(agenda_fake):
    """FR-T05/PA-03: una tarea aprobada sin ventana es «tentativo»; con ventana, «oficial»; ejecutada, «confirmado»."""
    agenda_fake += [
        _tarea(idTarea=1, estado="aprobada"),  # tentativo
        _tarea(idTarea=2, estado="aprobada", ventanaOficialDesde="2027-06-01", ventanaOficialHasta="2027-06-30"),
        _tarea(idTarea=3, estado="hecha", fechaEfectiva="2027-06-11"),
    ]
    por_id = {b["idTarea"]: b for f in tablero.tablero(2027, "calendario", hoy=date(2027, 6, 1))["banda"]
              for mes in f["meses"] for b in mes["jornadas"]}
    assert por_id[1]["certeza"] == "tentativo" and por_id[1]["estado"] == "aprobada"
    assert por_id[2]["certeza"] == "oficial"
    assert por_id[3]["certeza"] == "confirmado" and por_id[3]["estado"] == "hecha"


# ---------------------------------------------------------------- fronteras del panorama (TB02)

def test_fronteras_del_panorama(agenda_fake):
    """Cada tarea fechada cae en un solo grupo: atrasado (<hoy), ahora (hoy..+10), proximo (+11..+28)."""
    agenda_fake += [
        _tarea(idTarea=1, fechaProgramada="2027-06-09"),  # ayer → atrasado
        _tarea(idTarea=2, fechaProgramada="2027-06-10"),  # hoy → ahora
        _tarea(idTarea=3, fechaProgramada="2027-06-20"),  # +10 → ahora (borde)
        _tarea(idTarea=4, fechaProgramada="2027-06-21"),  # +11 → proximo (borde)
        _tarea(idTarea=5, fechaProgramada="2027-07-08"),  # +28 → proximo (borde)
        _tarea(idTarea=6, fechaProgramada="2027-07-09"),  # +29 → fuera del panorama
    ]
    p = tablero.tablero(2027, "calendario", hoy=date(2027, 6, 10))["panorama"]
    assert [b["idTarea"] for b in p["atrasado"]] == [1]
    assert [b["idTarea"] for b in p["ahora"]] == [2, 3]
    assert [b["idTarea"] for b in p["proximo"]] == [4, 5]


def test_fronteras_marzo_abril_y_diciembre_enero_en_ejercicio_ganadero(agenda_fake):
    """Modo ejercicio ganadero (abr–mar): abril 2027 abre el eje; marzo 2028 lo cierra; enero 2027 queda fuera."""
    agenda_fake += [
        _tarea(idTarea=1, subtipoTrabajo="Destete", titulo="Destete", fechaProgramada="2027-04-01"),
        _tarea(idTarea=2, subtipoTrabajo="Destete", titulo="Destete", fechaProgramada="2028-03-31"),
        _tarea(idTarea=3, subtipoTrabajo="Destete", titulo="Destete", fechaProgramada="2027-01-15"),
    ]
    banda = tablero.tablero(2027, "ganadero", hoy=date(2027, 4, 1))["banda"]
    fila = next(f for f in banda if f["actividad"] == "Destete")
    assert fila["meses"][0]["jornadas"][0]["idTarea"] == 1   # abril = primer mes del ejercicio
    assert fila["meses"][11]["jornadas"][0]["idTarea"] == 2  # marzo = último mes del ejercicio
    ids = [b["idTarea"] for mes in fila["meses"] for b in mes["jornadas"]]
    assert 3 not in ids  # enero 2027 pertenece al ejercicio 2026/27, no al 2027/28


# ---------------------------------------------------------------- bordes: vacía, sin fecha, otro año

def test_agenda_vacia(agenda_fake):
    t = tablero.tablero(2027, "calendario", hoy=date(2027, 6, 10))
    assert t["banda"] == [] and t["porUbicar"] == [] and t["avisos"] == []
    assert all(grupo == [] for grupo in t["panorama"].values())


def test_tarea_sin_fecha_no_entra_al_panorama_ni_a_la_banda(agenda_fake):
    agenda_fake += [_tarea(idTarea=1, fechaProgramada=None, ventanaOficialDesde=None)]
    t = tablero.tablero(2027, "calendario", hoy=date(2027, 6, 10))
    assert t["banda"] == []
    assert all(grupo == [] for grupo in t["panorama"].values())
    assert [b["idTarea"] for b in t["porUbicar"]] == [1]
    assert t["avisos"] == []  # sin ventana oficial no hay aviso


def test_anio_seleccionado_distinto_del_actual(agenda_fake):
    """Año 2028 con reloj en 2027: solo entran las tareas de 2028; el panorama queda relativo a hoy."""
    agenda_fake += [
        _tarea(idTarea=1, fechaProgramada="2027-06-10"),  # 2027 → fuera del eje 2028
        _tarea(idTarea=2, fechaProgramada="2028-05-10"),  # 2028 → en el eje
    ]
    t = tablero.tablero(2028, "calendario", hoy=date(2027, 6, 1))
    ids_banda = [b["idTarea"] for f in t["banda"] for mes in f["meses"] for b in mes["jornadas"]]
    assert ids_banda == [2]
    # La tarea de 2028 no cae en las cuatro semanas desde junio 2027: panorama vacío.
    assert all(grupo == [] for grupo in t["panorama"].values())


def test_filtro_propias_terceros(agenda_fake):
    agenda_fake += [
        _tarea(idTarea=1, alcance="propia"),
        _tarea(idTarea=2, alcance="terceros", dueno="Vecino"),
    ]
    solo_terceros = tablero.tablero(2027, "calendario", alcance="terceros", hoy=date(2027, 6, 1))
    ids = [b["idTarea"] for f in solo_terceros["banda"] for mes in f["meses"] for b in mes["jornadas"]]
    assert ids == [2]


def test_modo_invalido(agenda_fake):
    with pytest.raises(ValueError, match="modo del tablero"):
        tablero.tablero(2027, "semestre")


def test_filtro_establecimiento(agenda_fake):
    agenda_fake += [_tarea(idTarea=1, idEstablecimiento=10), _tarea(idTarea=2, idEstablecimiento=20)]
    res = tablero.tablero(2027, hoy=date(2027, 6, 1), id_establecimiento=10)
    assert [b["idTarea"] for b in res["panorama"]["ahora"]] == [1]
