"""052 T070: aviso de carencia (período de retiro) al vender una categoría todavía en retiro.

Datos sintéticos y aislados: sin base real ni red. Se mockean el mapeo de tipo→categoría del stock y las
lecturas (`fetch_all`) y escrituras (`execute_write_transaction`) del repositorio.
"""

import contextlib
from datetime import date

import pytest

from src.features.ganaderia import stock
from src.features.ventas_hacienda import repository


def _mock_mapa(monkeypatch, mapa):
    monkeypatch.setattr(stock, "categoria_de_tipo_hacienda", lambda: mapa)


def _mock_fetch(monkeypatch, pesos_tipicos=None, carencia_rows=None, capturar=None):
    """`avisos_carencia` consulta dos veces: PesoTipicoKg por categoría y las aplicaciones en carencia.
    Despacha según el SQL para que cada prueba controle ambas lecturas sin tocar la base."""
    pesos = pesos_tipicos or {}
    filas = carencia_rows or []

    def _fetch_all(sql, params=None):
        if "GanCategoria" in sql and "PesoTipicoKg" in sql:
            return [{"i": c, "p": p} for c, p in pesos.items()]
        if capturar is not None:
            capturar["sql"] = sql
            capturar["params"] = params
        return filas

    monkeypatch.setattr(repository, "fetch_all", _fetch_all)


def _renglon(id_tipo, **extra):
    """Renglón mínimo que SÍ mueve cabezas (salida real) salvo que la prueba lo cambie."""
    return {"idTipoProducto": id_tipo, "cantidad": 2, "unidadMedida": "Cabezas", "pesoTotal": 0, **extra}


# ------------------------------------------------------------------ avisos_carencia (lectura pura mockeada)

def test_avisos_carencia_arma_el_aviso_con_fecha_y_categoria(monkeypatch):
    _mock_mapa(monkeypatch, {10: 5})
    _mock_fetch(monkeypatch, pesos_tipicos={5: 300.0}, carencia_rows=[
        {"idAplicacion": 1, "fecha": date(2026, 1, 1), "idCategoria": 5, "categoria": "Terneros",
         "idProducto": 999, "producto": "Ivermectina", "carenciaDias": 30, "fuenteCarencia": "Prospecto"},
    ])
    avisos = repository.avisos_carencia(date(2026, 1, 15), [_renglon(10)])
    assert len(avisos) == 1
    a = avisos[0]
    assert a["tipo"] == "carencia"
    assert a["categoria"] == "Terneros"
    assert a["carenciaDias"] == 30
    assert a["fechaAplicacion"] == "2026-01-01"
    assert a["finCarencia"] == "2026-01-31"  # fecha + carencia
    assert "Terneros" in a["texto"] and "2026-01-15" in a["texto"]


def test_avisos_carencia_vacio_si_el_tipo_no_mapea_a_categoria(monkeypatch):
    _mock_mapa(monkeypatch, {})  # ningún tipo mapea

    def _no_debe_consultar(sql, params=None):
        # El peso típico sí se lee; la consulta de carencia no debe llegar.
        if "GanCategoria" in sql and "PesoTipicoKg" in sql:
            return []
        raise AssertionError("No debe consultar la carencia si no hay categorías")  # pragma: no cover

    monkeypatch.setattr(repository, "fetch_all", _no_debe_consultar)
    assert repository.avisos_carencia(date(2026, 1, 15), [_renglon(77)]) == []


def test_avisos_carencia_filtra_categorias_del_renglon(monkeypatch):
    """Solo se consultan las categorías realmente vendidas (las que mapean)."""
    _mock_mapa(monkeypatch, {10: 5, 11: 6})
    visto = {}
    _mock_fetch(monkeypatch, pesos_tipicos={5: 300.0, 6: 350.0}, capturar=visto)
    repository.avisos_carencia(date(2026, 3, 1), [_renglon(10), _renglon(99)])
    # categoría 5 (del tipo 10) + dos veces el corte de fecha; el tipo 99 no mapea y no aporta categoría
    assert 5 in visto["params"] and 6 not in visto["params"]


# -------- TEC-021: un renglón que no es salida de animales no dispara el retiro

def test_avisos_carencia_ignora_renglon_en_pesos(monkeypatch):
    """Un ajuste en pesos (gasto, no hacienda) que comparte tipo con una categoría en carencia no avisa."""
    _mock_mapa(monkeypatch, {10: 5})

    def _no_debe_consultar_carencia(sql, params=None):
        if "GanCategoria" in sql and "PesoTipicoKg" in sql:
            return [{"i": 5, "p": 300.0}]
        raise AssertionError("Un renglón en Pesos no debe disparar la consulta de carencia")  # pragma: no cover

    monkeypatch.setattr(repository, "fetch_all", _no_debe_consultar_carencia)
    renglon = {"idTipoProducto": 10, "cantidad": -5000, "unidadMedida": "Pesos", "pesoTotal": 0}
    assert repository.avisos_carencia(date(2026, 1, 15), [renglon]) == []


def test_avisos_carencia_ignora_renglon_sin_cabezas(monkeypatch):
    """Un renglón en cero (sin cantidad ni peso) no mueve cabezas y no dispara el retiro."""
    _mock_mapa(monkeypatch, {10: 5})

    def _no_debe_consultar_carencia(sql, params=None):
        if "GanCategoria" in sql and "PesoTipicoKg" in sql:
            return [{"i": 5, "p": 300.0}]
        raise AssertionError("Un renglón sin cabezas no debe disparar la consulta de carencia")  # pragma: no cover

    monkeypatch.setattr(repository, "fetch_all", _no_debe_consultar_carencia)
    renglon = {"idTipoProducto": 10, "cantidad": 0, "unidadMedida": "Cabezas", "pesoTotal": 0}
    assert repository.avisos_carencia(date(2026, 1, 15), [renglon]) == []


def test_avisos_carencia_ignora_devolucion_de_animales(monkeypatch):
    """Una devolución/ajuste con cabezas negativas no es una salida y no dispara el retiro."""
    _mock_mapa(monkeypatch, {10: 5})

    def _no_debe_consultar_carencia(sql, params=None):
        if "GanCategoria" in sql and "PesoTipicoKg" in sql:
            return [{"i": 5, "p": 300.0}]
        raise AssertionError("Una devolución no debe disparar la consulta de carencia")  # pragma: no cover

    monkeypatch.setattr(repository, "fetch_all", _no_debe_consultar_carencia)
    renglon = {"idTipoProducto": 10, "cantidad": -3, "unidadMedida": "Cabezas", "pesoTotal": 0}
    assert repository.avisos_carencia(date(2026, 1, 15), [renglon]) == []


def test_avisos_carencia_ignora_renglon_importe_negativo_cantidad_positiva(monkeypatch):
    """Devolución/ajuste de precio: cantidad positiva pero precio (y por lo tanto importe) negativo.
    Con la semántica de stock (importe < 0 devuelve/ajusta, no vende) no es salida y no dispara el retiro."""
    _mock_mapa(monkeypatch, {10: 5})

    def _no_debe_consultar_carencia(sql, params=None):
        if "GanCategoria" in sql and "PesoTipicoKg" in sql:
            return [{"i": 5, "p": 300.0}]
        raise AssertionError("Un renglón de importe negativo no debe disparar la consulta de carencia")  # pragma: no cover

    monkeypatch.setattr(repository, "fetch_all", _no_debe_consultar_carencia)
    renglon = {"idTipoProducto": 10, "cantidad": 2, "unidadMedida": "Cabezas", "pesoTotal": 0,
               "precioUnitarioA": -1000}
    assert repository.avisos_carencia(date(2026, 1, 15), [renglon]) == []


def test_avisos_carencia_avisa_en_venta_real_mezclada_con_ajuste(monkeypatch):
    """Mezcla de salida real + ajuste en pesos de la misma categoría: el aviso se conserva por la salida."""
    _mock_mapa(monkeypatch, {10: 5})
    _mock_fetch(monkeypatch, pesos_tipicos={5: 300.0}, carencia_rows=[
        {"idAplicacion": 1, "fecha": date(2026, 1, 1), "idCategoria": 5, "categoria": "Terneros",
         "idProducto": 999, "producto": "Ivermectina", "carenciaDias": 30, "fuenteCarencia": "Prospecto"},
    ])
    renglones = [
        _renglon(10),  # salida real de animales
        {"idTipoProducto": 10, "cantidad": -1000, "unidadMedida": "Pesos", "pesoTotal": 0},  # ajuste en pesos
    ]
    avisos = repository.avisos_carencia(date(2026, 1, 15), renglones)
    assert len(avisos) == 1 and avisos[0]["categoria"] == "Terneros"


# ------------------------------------------------------------------ _resolver_motivo_carencia

def test_resolver_sin_avisos_ignora_el_motivo(monkeypatch):
    monkeypatch.setattr(repository, "avisos_carencia", lambda f, l: [])
    assert repository._resolver_motivo_carencia(date(2026, 1, 1), [], "lo que sea") is None


def test_resolver_con_avisos_sin_motivo_bloquea(monkeypatch):
    avisos = [{"tipo": "carencia", "texto": "en retiro"}]
    monkeypatch.setattr(repository, "avisos_carencia", lambda f, l: avisos)
    with pytest.raises(repository.CarenciaRequiereMotivo) as exc:
        repository._resolver_motivo_carencia(date(2026, 1, 1), [], "   ")
    assert exc.value.avisos == avisos


def test_resolver_con_avisos_y_motivo_devuelve_el_motivo_normalizado(monkeypatch):
    monkeypatch.setattr(repository, "avisos_carencia", lambda f, l: [{"tipo": "carencia"}])
    assert repository._resolver_motivo_carencia(date(2026, 1, 1), [], "  urgencia comercial  ") == "urgencia comercial"


# ------------------------------------------------------------------ integración alta/edición

def _sin_validacion(monkeypatch):
    monkeypatch.setattr(repository, "validar_venta", lambda *a, **k: [])
    monkeypatch.setattr(repository, "_sincronizar_stock", lambda idv: None)
    # TEC-023: el chequeo de carencia + la escritura corren bajo `ganaderia_transaction("sanidad")`; sin ODBC
    # se reemplaza el contexto por uno nulo para poder ejercitar el alta/edición en un test aislado.
    monkeypatch.setattr(repository, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())


def _cabecera():
    return {"idConsignatario": 1, "idEstablecimiento": 1, "idTipoDocumento": 1,
            "numeroDocumento": "1", "fecha": date(2026, 1, 15)}


def test_create_venta_bloquea_sin_motivo(monkeypatch):
    _sin_validacion(monkeypatch)
    monkeypatch.setattr(repository, "avisos_carencia", lambda f, l: [{"tipo": "carencia"}])

    def _no_escribir(stmts):  # pragma: no cover
        raise AssertionError("No debe escribir si falta el motivo de carencia")

    monkeypatch.setattr(repository, "execute_write_transaction", _no_escribir)
    with pytest.raises(repository.CarenciaRequiereMotivo):
        repository.create_venta(_cabecera(), [{"idTipoProducto": 10, "idComprador": 2, "cantidad": 1,
                                               "precioUnitarioA": 100}], [], motivo_carencia=None)


def test_create_venta_con_motivo_guarda_el_motivo_en_la_misma_transaccion(monkeypatch):
    _sin_validacion(monkeypatch)
    monkeypatch.setattr(repository, "avisos_carencia", lambda f, l: [{"tipo": "carencia"}])
    capturado = {}

    def _fake_write(stmts):
        capturado["stmts"] = stmts
        # el último statement es el del motivo: es un builder que usa el IdVenta de la cabecera (results[0])
        sql, params = stmts[-1]([77])
        capturado["motivo_stmt"] = (sql, params)
        return [77]

    monkeypatch.setattr(repository, "execute_write_transaction", _fake_write)
    idv = repository.create_venta(_cabecera(), [{"idTipoProducto": 10, "idComprador": 2, "cantidad": 1,
                                                "precioUnitarioA": 100}], [], motivo_carencia="urgencia")
    assert idv == 77
    sql, params = capturado["motivo_stmt"]
    assert "GanVentaCarenciaMotivo" in sql and params == (77, "urgencia")


def test_create_venta_sin_carencia_no_guarda_motivo(monkeypatch):
    _sin_validacion(monkeypatch)
    monkeypatch.setattr(repository, "avisos_carencia", lambda f, l: [])
    capturado = {}
    monkeypatch.setattr(repository, "execute_write_transaction",
                        lambda stmts: capturado.setdefault("stmts", stmts) or [5])
    repository.create_venta(_cabecera(), [{"idTipoProducto": 10, "idComprador": 2, "cantidad": 1,
                                          "precioUnitarioA": 100}], [], motivo_carencia="ignorado")
    # ningún statement toca GanVentaCarenciaMotivo
    assert not any("GanVentaCarenciaMotivo" in (s[0] if isinstance(s, tuple) else "") for s in capturado["stmts"])


def test_update_venta_reemplaza_el_motivo(monkeypatch):
    _sin_validacion(monkeypatch)
    monkeypatch.setattr(repository, "avisos_carencia", lambda f, l: [{"tipo": "carencia"}])
    capturado = {}
    monkeypatch.setattr(repository, "execute_write_transaction",
                        lambda stmts: capturado.setdefault("stmts", stmts))
    repository.update_venta(55, _cabecera(), [{"idTipoProducto": 10, "idComprador": 2, "cantidad": 1,
                                              "precioUnitarioA": 100}], [], motivo_carencia="revacunación tardía")
    textos = [s[0] for s in capturado["stmts"] if isinstance(s, tuple)]
    # se borra el motivo anterior y se inserta el nuevo
    assert any("DELETE FROM dbo.GanVentaCarenciaMotivo" in t for t in textos)
    inserts = [s for s in capturado["stmts"] if isinstance(s, tuple) and "INSERT INTO dbo.GanVentaCarenciaMotivo" in s[0]]
    assert inserts and inserts[0][1] == (55, "revacunación tardía")


# -------- TEC-023: el bloqueo sanitario envuelve chequeo+escritura; la sincronización queda fuera del lock

@contextlib.contextmanager
def _lock_que_registra(eventos):
    eventos.append("lock_enter")
    try:
        yield
    finally:
        eventos.append("lock_exit")


def _preparar_orden(monkeypatch, eventos):
    monkeypatch.setattr(repository, "validar_venta", lambda *a, **k: [])
    monkeypatch.setattr(repository, "avisos_carencia",
                        lambda f, l: eventos.append("chequeo_carencia") or [{"tipo": "carencia"}])
    monkeypatch.setattr(repository, "ganaderia_transaction",
                        lambda *a, **k: _lock_que_registra(eventos))
    monkeypatch.setattr(repository, "execute_write_transaction",
                        lambda stmts: eventos.append("escritura") or [88])
    monkeypatch.setattr(repository, "_sincronizar_stock",
                        lambda idv: eventos.append("sincronizar"))


def test_update_venta_sincroniza_fuera_del_lock(monkeypatch):
    eventos = []
    _preparar_orden(monkeypatch, eventos)
    repository.update_venta(55, _cabecera(), [{"idTipoProducto": 10, "idComprador": 2, "cantidad": 1,
                                              "precioUnitarioA": 100}], [], motivo_carencia="revacunación")
    # El chequeo de carencia y la escritura ocurren DENTRO del lock; recién al salir se sincroniza el stock.
    assert eventos == ["lock_enter", "chequeo_carencia", "escritura", "lock_exit", "sincronizar"]


def test_create_venta_sincroniza_fuera_del_lock(monkeypatch):
    eventos = []
    _preparar_orden(monkeypatch, eventos)
    repository.create_venta(_cabecera(), [{"idTipoProducto": 10, "idComprador": 2, "cantidad": 1,
                                          "precioUnitarioA": 100}], [], motivo_carencia="urgencia")
    assert eventos == ["lock_enter", "chequeo_carencia", "escritura", "lock_exit", "sincronizar"]
