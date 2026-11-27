"""052 T020: forrajes por período, pastura por lote con baja anticipada y venta de cultivos ganaderos (sin base)."""

from src.features.ganaderia import costos, forrajes, reservas
from src.features.resultado_cultivo import resultado as rc


def test_pastura_por_lote_reparte_por_superficie_y_conserva_el_total():
    c = forrajes.cuotas_pastura(4000.0, 40.0, 2021, 4, 0, {31: 30.0, 32: 10.0}, {31: None, 32: None}, "Pastura", "2021")
    assert sorted({x["periodo"] for x in c}) == [2021, 2022, 2023, 2024]
    assert forrajes.resumen_por_lote(c) == {31: 3000.0, 32: 1000.0}
    assert all(x["rubro"] == "Amortización pasturas" for x in c)


def test_pastura_rota_en_el_anio_2_carga_las_cuotas_pendientes_como_baja():
    c = forrajes.cuotas_pastura(4000.0, 40.0, 2021, 4, 0, {12: 20.0}, {12: 2022}, "Pastura", "2021")
    assert [(x["periodo"], x["rubro"], round(x["pesos"], 2)) for x in c] == [
        (2021, "Amortización pasturas", 1000.0), (2022, "Baja de pastura", 3000.0)]
    assert round(sum(x["pesos"] for x in c), 2) == 4000.0  # invariante: no se pierde ni se duplica costo


def test_cultivo_agricola_despues_de_la_vida_util_no_genera_baja():
    c = forrajes.cuotas_pastura(4000.0, 40.0, 2015, 4, 0, {12: 20.0}, {12: 2022}, "Pastura", "2015")
    assert {x["rubro"] for x in c} == {"Amortización pasturas"} and len(c) == 4


def test_primer_pastoreo_corre_el_inicio_con_el_desfase():
    c = forrajes.cuotas_pastura(400.0, 4.0, 2026, 4, 1, {21: 10.0}, {21: None}, "Pastura", "2026")
    assert [x["periodo"] for x in c] == [2027, 2028, 2029, 2030]


def test_sin_lotes_en_el_plan_amortiza_por_campania():
    c = forrajes.cuotas_pastura(400.0, 4.0, 2016, 4, 0, {}, {}, "Pastura", "2016")
    assert [(x["periodo"], x["pesos"], x["idLote"]) for x in c] == [(2016 + k, 100.0, None) for k in range(4)]


def test_venta_de_cultivo_ganadero_va_al_periodo_de_su_costo():
    ventas = [{"idCultivo": 2, "cultivo": "Maiz diferido", "campania": "2020/2021", "pesos": 684405.85, "usd": 7031.81},
              {"idCultivo": 9, "cultivo": "Avena", "campania": "2011", "pesos": 13156.3, "usd": 3278.0}]
    reglas = {2: {"s": 1}, 9: {"s": 0}}
    r = forrajes.ingresos_por_periodo(ventas, reglas)
    assert [(x["cultivo"], x["periodo"], x["rubro"]) for x in r] == [
        ("Maiz diferido", 2021, "Venta de forraje o grano"), ("Avena", 2011, "Venta de forraje o grano")]


def _forrajes_simulados(monkeypatch, costos_por, ventas=(), lotes=None, rota=None):
    """costos.forrajes con todas sus fuentes simuladas: campañas, reglas, costo por cultivo y lotes."""
    campanias = [{"id": 1, "nombre": "2025/2026"}, {"id": 2, "nombre": "2026"}]
    reglas = [{"c": 2, "t": "Consumo", "a": 1, "s": 1}, {"c": 5, "t": "Consumo", "a": 1, "s": 0},
              {"c": 7, "t": "Amortiza", "a": 4, "s": 0}, {"c": 9, "t": "Consumo", "a": 1, "s": 0}]
    monkeypatch.setattr(costos, "_campanias", lambda: campanias)
    monkeypatch.setattr(costos, "fetch_all", lambda *a, **k: reglas)
    monkeypatch.setattr(rc, "cultivos_ganaderos", lambda: {2, 5, 7, 9})
    monkeypatch.setattr(rc, "_cultivos_con_datos", lambda idcamp: [c for (c, k) in costos_por if k == idcamp])
    monkeypatch.setattr(costos, "_resultado_cultivo_cache", lambda idc, idcamp, fn: costos_por[(idc, idcamp)])
    monkeypatch.setattr(reservas, "_registro", lambda: ({}, {}))
    monkeypatch.setattr(reservas, "registro_de", lambda idc, idcamp, cache: (None, []))
    monkeypatch.setattr(forrajes, "lotes_de_pastura", lambda idcamp: lotes or {})
    monkeypatch.setattr(forrajes, "primer_agricola_por_lote", lambda l, a0, g: rota or {})
    monkeypatch.setattr(forrajes, "ventas_cultivos_ganaderos", lambda: list(ventas))
    return costos.forrajes(2024, 2030)


def _c(nombre, pesos, silo=0.0):
    return {"cultivo": nombre, "costoTotalPesos": pesos, "costoTotalDolares": pesos / 1000,
            "costoSiloGanaderiaPesos": silo, "costoSiloGanaderiaDolares": silo / 1000}


def test_avena_de_marzo_va_al_ejercicio_de_su_campania_y_maiz_diferido_al_siguiente(monkeypatch):
    # Avena de la campaña "2026" sembrada en marzo de 2026 (ejercicio 2025 por fecha): el costo va al ejercicio de
    # su campaña (abr 2026 – mar 2027), donde se pastorea. El maíz diferido 2025/26 se consume en el ejercicio siguiente.
    r = _forrajes_simulados(monkeypatch, {(9, 2): _c("Avena", 500.0), (2, 1): _c("Maiz diferido", 800.0)})
    assert {(x["rubro"], x["periodo"]) for x in r} == {("Avena", 2026), ("Maiz diferido", 2026)}


def test_sorgo_cosechado_para_silo_sigue_en_ganaderia(monkeypatch):
    r = _forrajes_simulados(monkeypatch, {(5, 1): _c("Sorgo", 900.0, silo=300.0)})
    rubros = {x["rubro"]: x["pesos"] for x in r}
    assert rubros["Sorgo"] == 900.0 and rubros["Maíz silo"] == 300.0  # el silo es reserva, el cultivo sigue ganadero


def test_avena_cosechada_y_vendida_como_semilla_es_ingreso_ganadero(monkeypatch):
    ventas = [{"idCultivo": 9, "cultivo": "Avena", "campania": "2026", "pesos": 1200.0, "usd": 1.2}]
    r = _forrajes_simulados(monkeypatch, {(9, 2): _c("Avena", 500.0)}, ventas=ventas)
    ingreso = [x for x in r if x.get("grupo") == "Ventas"]
    assert [(x["rubro"], x["periodo"], x["pesos"]) for x in ingreso] == [("Venta de forraje o grano", 2026, 1200.0)]
    assert any(x["rubro"] == "Avena" and x["pesos"] == 500.0 for x in r)  # el costo no pasa a Agricultura


def test_pastura_rota_en_el_anio_2_desde_costos(monkeypatch):
    r = _forrajes_simulados(monkeypatch, {(7, 2): _c("Pastura", 4000.0)}, lotes={21: 10.0}, rota={21: 2027})
    assert [(x["periodo"], x["rubro"]) for x in r] == [(2026, "Amortización pasturas"), (2027, "Baja de pastura")]
