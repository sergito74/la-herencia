"""052 T053: lectores de precios de cierre con las páginas guardadas (sin red).

Las fixtures de marzo de 2023 reproducen el PDF que Sergio mandó al Estudio el 10/08/2023.
"""

from datetime import date
from pathlib import Path

import pytest

from src.features.ganaderia import precios_cierre as pc

FIX = Path(__file__).parent / "fixtures"


def _f(nombre: str) -> bytes:
    return (FIX / nombre).read_bytes()


MAPAS = [
    {"idCategoria": 11, "categoria": "Vacas", "fuente": "Cañuelas", "subcategoria": "VACAS Buenas", "kgFijo": None},
    {"idCategoria": 5, "categoria": "Vaquillonas 1-2", "fuente": "Cañuelas", "subcategoria": "VAQUILLONAS EyB M.270/390", "kgFijo": None},
    {"idCategoria": 9, "categoria": "Toritos", "fuente": "Cañuelas", "subcategoria": "MEJ EyB", "kgFijo": None},
    {"idCategoria": 14, "categoria": "Toros", "fuente": "Cañuelas", "subcategoria": "NOVILLOS Mest.EyB 491/520", "kgFijo": 500},
    {"idCategoria": 1, "categoria": "Terneras", "fuente": "ESyC", "subcategoria": "Terneras", "kgFijo": None},
    {"idCategoria": 2, "categoria": "Terneros", "fuente": "ESyC", "subcategoria": "Terneros", "kgFijo": None},
]
KG = {11: 480, 5: 330, 9: 350, 14: 750, 1: 190, 2: 200}  # kg/cab del mail al Estudio


def _bajadas(mes="202303"):
    return (lambda d, h: ("canuelas", _f(f"canuelas_ruca_{mes}.html")),
            lambda modulo, d, h: (f"esyc-{modulo}", _f(f"esyc_{modulo}_{mes}.html")))


def test_reproduce_el_mail_al_estudio_de_marzo_2023():
    bc, be = _bajadas()
    r = pc.leer(date(2023, 3, 31), MAPAS, KG, bc, be)
    assert r["noLeidos"] == []
    assert (r["desde"], r["hasta"]) == (date(2023, 3, 1), date(2023, 3, 31))
    p = {x["categoria"]: x for x in r["precios"]}
    assert p["Vacas"]["precioKg"] == 290.0
    assert p["Vaquillonas 1-2"]["precioKg"] == 490.0
    assert p["Toritos"]["precioKg"] == 445.0
    assert p["Toros"]["precioKg"] == 450.0 and p["Toros"]["precioCabeza"] == 225000.0  # 500 kg de novillo
    assert p["Terneras"]["precioCabeza"] == 87831.0 and p["Terneras"]["rangoPeso"] == "Terneras 190-210 Kg."
    assert p["Terneros"]["precioCabeza"] == 101132.0 and p["Terneros"]["rangoPeso"] == "Terneros 200-230 Kg."
    assert p["Vacas"]["precioCabeza"] == 139200.0  # 480 kg × 290, igual que el mail
    assert {f["fuente"] for f in r["fuentes"]} == {"Cañuelas", "ESyC"} and all(len(f["huella"]) == 64 for f in r["fuentes"])


def test_rangos_esyc_cambian_con_los_anios():
    bc, be = _bajadas("202503")
    r = pc.leer(date(2025, 3, 31), MAPAS, {**KG, 1: 115}, bc, be)
    p = {x["categoria"]: x for x in r["precios"]}
    assert p["Terneras"]["rangoPeso"] == "Terneras 100-130 Kg."  # rango que no existía en 2023


def test_rango_limite_inferior_incluido_superior_excluido():
    filas = pc.parsear_esyc(_f("esyc_ternera_202303.html").decode("utf-8"))
    mapa = {"fuente": "ESyC", "subcategoria": "Terneras"}
    assert pc.precio_categoria(mapa, None, {"Terneras": filas}, 190)["rangoPeso"] == "Terneras 190-210 Kg."
    assert pc.precio_categoria(mapa, None, {"Terneras": filas}, 189.9)["rangoPeso"] == "Terneras 170-190 Kg."


def test_relectura_tiene_la_misma_huella():
    bc, be = _bajadas()
    a = pc.leer(date(2023, 3, 31), MAPAS, KG, bc, be)
    b = pc.leer(date(2023, 3, 31), MAPAS, KG, bc, be)
    assert [f["huella"] for f in a["fuentes"]] == [f["huella"] for f in b["fuentes"]]


def test_formato_cambiado_va_a_no_leidos_con_mensaje_de_negocio():
    r = pc.leer(date(2023, 3, 31), MAPAS, KG, lambda d, h: ("u", b"<html>mantenimiento</html>"),
                lambda m, d, h: ("u", b"<html></html>"))
    assert r["precios"] == [] and len(r["noLeidos"]) == len(MAPAS)
    assert all("a mano" in n["mensaje"] for n in r["noLeidos"])
    assert not any("Exception" in n["mensaje"] or "html" in n["mensaje"] for n in r["noLeidos"])


def test_red_caida_en_una_fuente_no_frena_la_otra():
    def falla(*a):
        raise OSError("sin conexión")

    _bc, be = _bajadas()
    r = pc.leer(date(2023, 3, 31), MAPAS, KG, falla, be)
    assert {x["categoria"] for x in r["precios"]} == {"Terneras", "Terneros"}
    assert {n["categoria"] for n in r["noLeidos"]} == {"Vacas", "Vaquillonas 1-2", "Toritos", "Toros"}
    assert "Cañuelas" in r["noLeidos"][0]["mensaje"]


def test_subcategoria_no_publicada():
    with pytest.raises(pc.PrecioNoLeido):
        pc.precio_categoria({"fuente": "Cañuelas", "subcategoria": "NO EXISTE"},
                            pc.parsear_canuelas(_f("canuelas_ruca_202303.html").decode("latin-1")), None, 400)


# --- Toritos reproductores (Sergio, 27/11/2026) -----------------------------------------------------

TORITOS = {"idCategoria": 9, "categoria": "Toritos", "fuente": "ESyC-Toros", "subcategoria": "A.ANGUS GRAL.*",
           "kgFijo": None, "fuenteAlternativa": "Cañuelas", "subcategoriaAlternativa": "MEJ EyB"}


def test_toritos_reproductores_a_su_precio_por_cabeza():
    ventana = []

    def toros(d, h):
        ventana.append((d, h))
        return "esyc-toros", _f("esyc_toros_202409_202503.html")

    r = pc.leer(date(2025, 3, 31), [TORITOS], {9: 350}, lambda d, h: ("c", _f("canuelas_ruca_202503.html")),
                lambda m, d, h: ("e", b""), toros)
    p = r["precios"][0]
    assert ventana == [(date(2024, 4, 1), date(2025, 3, 31))]  # ventana del ejercicio: las ventas son por temporada
    assert p["fuente"] == "ESyC-Toros" and p["alternativa"] is False
    assert p["precioCabeza"] == 3510700.0 and p["precioKg"] == round(3510700 / 350, 4)


def test_toritos_sin_precio_de_reproductor_se_valuan_por_peso_con_mej():
    r = pc.leer(date(2023, 3, 31), [TORITOS], {9: 350}, lambda d, h: ("c", _f("canuelas_ruca_202303.html")),
                lambda m, d, h: ("e", b""), lambda d, h: ("t", _f("esyc_toros_202303_vacio.html")))
    p = r["precios"][0]
    assert r["noLeidos"] == []
    assert p["fuente"] == "Cañuelas" and p["alternativa"] is True and p["subcategoria"] == "MEJ EyB"
    assert p["precioKg"] == 445.0 and p["precioCabeza"] == 155750.0  # 445 x 350 kg de la categoría
    assert "sin precio en la fuente principal" in p["detalle"]


def test_toritos_sin_ninguna_fuente_va_a_carga_manual():
    def falla(*a):
        raise OSError("sin conexión")

    r = pc.leer(date(2023, 3, 31), [TORITOS], {9: 350}, falla, falla, falla)
    assert r["precios"] == [] and "a mano" in r["noLeidos"][0]["mensaje"]


def test_angus_general_negro_y_colorado_promedian_por_vendidos():
    toros = {"A.ANGUS GRAL. NEGRO": {"vendidos": 30, "promedio": 3_000_000.0},
             "A.ANGUS GRAL. COLORADO": {"vendidos": 10, "promedio": 4_000_000.0},
             "A.ANGUS PP. NEGRO": {"vendidos": 99, "promedio": 9_000_000.0}}  # pedigrí: no entra
    p = pc.precio_categoria({"fuente": "ESyC-Toros", "subcategoria": "A.ANGUS GRAL.*"}, None, None, 350, toros)
    assert p["precioCabeza"] == 3_250_000.0 and "COLORADO" in p["detalle"] and "PP." not in p["detalle"]
