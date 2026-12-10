"""054 estimador de costos: lógica pura, sin base de datos."""
from datetime import date

import pytest

from src.features.estimador_costos import datos, plantillas, seguimiento, siembra
from src.features.estimador_costos.foto import _dec, _miles


def test_plantillas_validas_y_sin_pastura():
    cultivos = {c["cultivo"] for c in plantillas.cultivos_con_plantilla()}
    assert {"Soja primera", "Maiz", "Girasol", "Trigo"} <= cultivos
    for c in plantillas.cultivos_con_plantilla():
        p = plantillas.cargar(c["idCultivo"])
        assert p["etapas"], c
    with pytest.raises(ValueError):
        plantillas.cargar(7)  # pastura: fuera de alcance


def test_sorgo_no_asegurable():
    sorgo = [c for c in plantillas.cultivos_con_plantilla() if c["cultivo"] == "Sorgo"]
    assert sorgo and sorgo[0]["asegurable"] is False


@pytest.mark.parametrize("compra,orden,factor", [
    ("TON", "KGS", 1 / 1000), ("KGS", "KGS", 1.0), ("Litros", "LTS", 1.0), ("Kilos", "TON", 1000.0),
    ("TON", "LTS", None), (None, "KGS", None), ("ARS", "UNI", None),
])
def test_factor_unidad(compra, orden, factor):
    assert datos.factor_unidad(compra, orden) == factor


def test_ciclo_seguimiento():
    assert seguimiento.ciclo("2026/2027") == (date(2026, 9, 1), date(2027, 8, 31))


def test_seguimiento_cuotas_pendientes_a_la_ultima():
    lineas = [{"rubroNombre": seguimiento.RUBRO, "idCompra": i + 1, "fecha": date(2026, 9 + i, 5), "montoDolares": 160 + i,
               "comprobante": f"FC {i}"} for i in range(4)]
    r = seguimiento.resumen(lineas, "2026/2027")
    assert (r["facturadas"], r["pendientes"]) == (4, 8)
    assert r["pendientesUsd"] == pytest.approx(8 * 163)


def _o(labor, ejec=None, pedido=None):
    return {"labor": labor, "ejecucion": ejec, "pedido": pedido}


def test_fecha_siembra_prioridades():
    f = siembra.fecha_siembra([_o(3, date(2026, 11, 2))], [], "2026/2027", "11-15")
    assert f["fuente"] == "orden" and f["real"]
    f = siembra.fecha_siembra([_o(3, None, date(2026, 11, 28))], [{"fecha": date(2026, 12, 3)}], "2026/2027", "11-15")
    assert f["fecha"] == date(2026, 11, 28) and f["real"]
    f = siembra.fecha_siembra([_o(3, None, date(2026, 11, 28))], [], "2026/2027", "11-15", date(2026, 12, 10))
    assert f["fuente"] == "orden planificada" and not f["real"] and f["fecha"] == date(2026, 12, 10)
    f = siembra.fecha_siembra([], [], "2026/2027", "11-15")
    assert f["fecha"] == date(2026, 11, 15) and not f["real"]


def test_formatos_locales():
    assert _dec(1234.5) == "1.234,50"
    assert _miles(13000) == "13.000"


def test_aseguradora_suma_y_cobertura():
    from src.features.estimador_costos import informe_aseguradora as ia
    assert ia.suma_asegurada_ha(387.39) == 400 and ia.suma_asegurada_ha(400) == 400
    assert ia.suma_asegurada_ha(373.14) == 391  # 400 supera el 5 %: tope 373,14 × 1,05 = 391,80, sin centavos
    assert ia.suma_asegurada_ha(549.86) == 550
    assert ia.cobertura("Girasol") == "Granizo y viento" and ia.cobertura("Soja primera") == "Granizo"
    assert ia.gms(-36.100564, "S") == "36° 6'2.03\"S"


def test_control_por_principio_activo():
    assert datos.activos_de_control({"GLIFOSATO", "CLETODIM"}, "residual") == []
    assert datos.activos_de_control({"S-METOLACLORO", "PARAQUAT DICLORURO"}, "residual") == ["S-METOLACLORO"]
    assert datos.activos_de_control({"S-METOLACLORO", "PARAQUAT DICLORURO"}, "quemado") == ["PARAQUAT DICLORURO"]
