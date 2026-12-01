"""Tamiz por rubro (050): cada renglón decide solo, con la prioridad acordada."""

from __future__ import annotations

import pytest

from src.features.imputacion import aprendizaje, progresivo, reparto_plan, repository, tamiz

HERB, FUMIG, VIATICOS, ANALISIS, FLETE_INS, FINANC, SILO, SEGURO = 1, 2, 3, 4, 5, 6, 7, 8
REGLAS = {
    HERB: {"destino": "CultivoStock", "idParte": 3, "regla": None},
    FUMIG: {"destino": "Cultivo", "idParte": 4, "regla": None},
    VIATICOS: {"destino": "Estructura", "idParte": None, "regla": None},
    ANALISIS: {"destino": "Depende", "idParte": None, "regla": "AnalisisLaboratorio"},
    FLETE_INS: {"destino": "CultivoStock", "idParte": 6, "regla": "FleteInsumo"},
    FINANC: {"destino": "Depende", "idParte": None, "regla": "Financiamiento"},
    SILO: {"destino": "Depende", "idParte": None, "regla": "SegunUsoOrden"},
    SEGURO: {"destino": "Cultivo", "idParte": 7, "regla": None},
}
SIN_CTX = {"particular": None, "tieneInsumos": False}


def _r(id_, rubro, producto="x", formulado=None, cultivo=None, campania=None, cantidad=1, precio=100):
    return {"idDetalleCompra": id_, "idRubro": rubro, "producto": producto, "idFormulado": formulado,
            "idCultivo": cultivo, "idCampania": campania, "cantidad": cantidad, "precio": precio}


def test_factura_mixta_cada_renglon_decide_solo():
    renglones = [_r(1, HERB, "Glifosato", formulado=10), _r(2, VIATICOS, "Nafta"), _r(3, FUMIG, cultivo=3, campania=32)]
    ctx = tamiz._contexto(renglones, REGLAS)
    res = [tamiz.clasificar_renglon(r, REGLAS, [], ctx) for r in renglones]
    assert [x["destino"] for x in res] == ["CultivoStock", "Estructura", "Cultivo"]
    assert all(x["estado"] == "Aprobada" for x in res)
    assert res[2]["idCultivo"] == 3 and res[2]["origen"] == "Manual"


def test_insumo_con_imputacion_manual_igual_va_a_stock():
    res = tamiz.clasificar_renglon(_r(1, HERB, formulado=10, cultivo=3, campania=32), REGLAS, [], SIN_CTX)
    assert res["destino"] == "CultivoStock" and res["idCultivo"] is None


def test_insumo_sin_producto_va_a_revision():
    res = tamiz.clasificar_renglon(_r(1, HERB, "GLIFO 20L"), REGLAS, [], SIN_CTX)
    assert res["estado"] == "Pendiente" and "catálogo" in res["motivo"]


def test_labor_sin_campania_o_con_no_aplica_va_a_revision():
    res = tamiz.clasificar_renglon(_r(1, FUMIG, cultivo=3, campania=20), REGLAS, [], SIN_CTX)
    assert res["estado"] == "Pendiente" and res["motivo"] == "Falta campaña"


def test_rubro_general_con_cultivo_y_campania_cargados_gana_lo_manual():
    res = tamiz.clasificar_renglon(_r(1, VIATICOS, cultivo=3, campania=32), REGLAS, [], SIN_CTX)
    assert (res["destino"], res["origen"], res["estado"]) == ("Cultivo", "Manual", "Aprobada")


def test_rubro_sin_regla_va_a_revision():
    res = tamiz.clasificar_renglon(_r(1, 999), REGLAS, [], SIN_CTX)
    assert res["estado"] == "Pendiente" and res["destino"] is None


def test_regla_por_producto_gana_sobre_rubro():
    reglas_prod = [{"idFormulado": 10, "texto": None, "destino": "Ganaderia", "idParte": None}]
    res = tamiz.clasificar_renglon(_r(1, HERB, formulado=10), REGLAS, reglas_prod, SIN_CTX)
    assert res["destino"] == "Ganaderia" and res["origen"] == "Producto"


def test_analisis_laboratorio_por_palabra_clave():
    suelo = tamiz.clasificar_renglon(_r(1, ANALISIS, "Análisis de suelo", cultivo=1, campania=32), REGLAS, [], SIN_CTX)
    hacienda = tamiz.clasificar_renglon(_r(2, ANALISIS, "Brucelosis rodeo"), REGLAS, [], SIN_CTX)
    otro = tamiz.clasificar_renglon(_r(3, ANALISIS, "Análisis varios"), REGLAS, [], SIN_CTX)
    assert (suelo["destino"], suelo["idParte"]) == ("Cultivo", 8)
    assert hacienda["destino"] == "Ganaderia"
    assert otro["estado"] == "Pendiente"


def test_flete_de_insumos_acompania_a_los_insumos_de_la_factura():
    renglones = [_r(1, HERB, formulado=10), _r(2, FLETE_INS, "Flete")]
    ctx = tamiz._contexto(renglones, REGLAS)
    assert ctx["tieneInsumos"] is True
    res = tamiz.clasificar_renglon(renglones[1], REGLAS, [], ctx)
    assert res["estado"] == "Aprobada" and res["idParte"] == 6


def test_flete_aparte_queda_pendiente():
    res = tamiz.clasificar_renglon(_r(1, FLETE_INS, "Flete"), REGLAS, [], SIN_CTX)
    assert res["estado"] == "Pendiente"


def test_financiamiento_sin_relacion_ni_historia_va_a_revision_y_silobolsa_segun_uso():
    assert tamiz.clasificar_renglon(_r(1, FINANC), REGLAS, [], SIN_CTX)["estado"] == "Pendiente"
    fin = {**SIN_CTX, "financiaDestino": {"destino": "Cultivo", "idParte": 1, "idCultivo": 3, "idCampania": 32}}
    assert tamiz.clasificar_renglon(_r(1, FINANC), REGLAS, [], fin)["idCultivo"] == 3
    silo = tamiz.clasificar_renglon(_r(2, SILO, "Silobolsa 9 pies"), REGLAS, [], SIN_CTX)
    assert silo["estado"] == "Pendiente" and "indicar el uso" in silo["motivo"]  # el uso no está en las órdenes


def test_compra_particular_total_no_se_imputa():
    renglones = [_r(1, HERB, formulado=10, precio=100), _r(2, VIATICOS, "Compra particular", precio=-100)]
    ctx = tamiz._contexto(renglones, REGLAS)
    assert ctx["particular"] == "total"
    assert all(tamiz.clasificar_renglon(r, REGLAS, [], ctx)["destino"] == "NoImputa" for r in renglones)


def test_tamizar_compra_fuera_de_alcance_no_hace_nada(monkeypatch):
    monkeypatch.setattr(tamiz.repo, "compra_en_alcance", lambda i: False)
    assert tamiz.tamizar_compra(5) == []


def test_tamizar_compra_guarda_una_clasificacion_por_renglon(monkeypatch, contexto_tamiz):
    guardado = []
    monkeypatch.setattr(tamiz.repo, "compra_en_alcance", lambda i: True)
    monkeypatch.setattr(tamiz.repo, "renglones_de_compra", lambda i: [_r(1, HERB, formulado=10), _r(2, SEGURO)])
    monkeypatch.setattr(tamiz.repo, "reglas_rubro", lambda: REGLAS)
    monkeypatch.setattr(tamiz.repo, "reglas_producto", lambda: [])
    monkeypatch.setattr(tamiz.repo, "guardar_clasificaciones", lambda c, usuario=None: guardado.extend(c))
    monkeypatch.setattr(tamiz.repo, "renglones_marcados", lambda i: None)  # compra nueva: entera
    res = tamiz.tamizar_compra(5)
    assert len(res) == 2 and len(guardado) == 2
    assert res[1]["estado"] == "Pendiente"


def test_linea_particular_resta_en_el_destino_del_resto_de_la_factura():
    renglones = [_r(1, VIATICOS, "Almacen", precio=300), _r(2, VIATICOS, "Compra particular", precio=-100)]
    ctx = tamiz._contexto(renglones, REGLAS)
    assert ctx["particular"] == "parcial"
    res = [tamiz.clasificar_renglon(r, REGLAS, [], ctx) for r in renglones]
    assert [x["destino"] for x in res] == ["Estructura", "Estructura"]
    assert all(x["estado"] == "Aprobada" for x in res)


def test_linea_particular_con_renglones_de_cultivo_va_a_revision():
    renglones = [_r(1, FUMIG, cultivo=3, campania=32, precio=300), _r(2, VIATICOS, "Gasto particular", precio=-100)]
    ctx = tamiz._contexto(renglones, REGLAS)
    assert tamiz.clasificar_renglon(renglones[1], REGLAS, [], ctx)["estado"] == "Pendiente"


def test_error_del_tamiz_no_impide_guardar_la_compra(monkeypatch):
    def falla(i):
        raise RuntimeError("base caída")
    monkeypatch.setattr(tamiz.repo, "compra_en_alcance", falla)
    tamiz.tamizar_al_guardar(5)  # no levanta


def test_correccion_a_cultivo_exige_campania_real(monkeypatch):
    monkeypatch.setattr(progresivo, "imputar_renglon", lambda _: None)
    with pytest.raises(ValueError):
        tamiz.corregir_renglon(1, "Cultivo", 4, 3, 20, False, None)
    guardado = []
    monkeypatch.setattr(tamiz.repo, "guardar_clasificaciones", lambda c, u=None: guardado.extend(c))
    res = tamiz.corregir_renglon(1, "Cultivo", 4, 3, 32, False, "sergio")
    assert res["estado"] == "Aprobada" and guardado[0]["origen"] == "Manual"


def test_campania_vigente_por_anio_agricola():
    from datetime import date
    assert tamiz.campania_vigente(date(2026, 8, 15)) == "2026/2027"
    assert tamiz.campania_vigente(date(2026, 3, 10)) == "2025/2026"


from datetime import date as _date

CTX_DED = {**SIN_CTX, "fecha": _date(2026, 11, 10), "campaniasPorNombre": {"2026/2027": 32, "2027/2028": 34},
           "cultivos": {1: "Soja", 3: "Maiz", 5: "Trigo"}, "cultivosPorCampania": {32: [1, 3], 33: [5]}}


def test_labor_sin_campania_propone_la_vigente_pero_queda_pendiente():
    res = tamiz.clasificar_renglon(_r(1, FUMIG, cultivo=3), REGLAS, [], CTX_DED)
    assert res["estado"] == "Pendiente" and res["idCampania"] == 32 and "2026/2027" in res["motivo"]


def test_seguro_en_mayo_propone_la_campania_siguiente():
    ctx = {**CTX_DED, "fecha": _date(2027, 5, 20)}
    res = tamiz.clasificar_renglon(_r(1, SEGURO, "Seguro granizo", cultivo=5), REGLAS, [], ctx)
    assert res["idCampania"] == 34 and "siguiente" in res["motivo"]


def test_cultivo_por_texto_del_renglon_con_campania_cargada_se_aprueba():
    res = tamiz.clasificar_renglon(_r(1, FUMIG, "Fumigacion maiz lote 5", campania=32), REGLAS, [], CTX_DED)
    assert res["estado"] == "Aprobada" and res["idCultivo"] == 3


def test_cultivo_unico_con_ordenes_en_la_campania():
    res = tamiz.clasificar_renglon(_r(1, FUMIG, "Aplicacion", campania=33), REGLAS, [], CTX_DED)
    assert res["estado"] == "Aprobada" and res["idCultivo"] == 5


def test_varios_cultivos_posibles_van_a_revision_con_opciones():
    res = tamiz.clasificar_renglon(_r(1, FUMIG, "Aplicacion", campania=32), REGLAS, [], CTX_DED)
    assert res["estado"] == "Pendiente" and "Maiz, Soja" in res["motivo"]


def test_factura_vieja_solo_clasifica_los_renglones_marcados(monkeypatch, contexto_tamiz):
    guardado = []
    monkeypatch.setattr(tamiz.repo, "compra_en_alcance", lambda i: True)
    monkeypatch.setattr(tamiz.repo, "renglones_de_compra", lambda i: [_r(1, HERB, formulado=10), _r(2, SEGURO, cultivo=3, campania=32)])
    monkeypatch.setattr(tamiz.repo, "reglas_rubro", lambda: REGLAS)
    monkeypatch.setattr(tamiz.repo, "reglas_producto", lambda: [])
    monkeypatch.setattr(tamiz.repo, "renglones_marcados", lambda i: {1})
    monkeypatch.setattr(tamiz.repo, "guardar_clasificaciones", lambda c, usuario=None: guardado.extend(c))
    res = tamiz.tamizar_compra(5)
    assert [c["idDetalleCompra"] for c in res] == [1] and len(guardado) == 1



def test_historia_decide_el_destino_por_el_texto():
    from src.features.imputacion import aprendizaje as ap
    m = ap.Modelo()
    for _ in range(5):
        m.observar(VIATICOS, "HONORARIOS SANGRADO BRUCELOSIS", None, None, 2)
        m.observar(VIATICOS, "HONORARIOS Y CERTIFICACION BALANCE", None, None, 3)
    ctx = {**SIN_CTX, "modelo": m}
    gan = tamiz.clasificar_renglon(_r(1, VIATICOS, "Honorarios sangrado brucelosis"), REGLAS, [], ctx)
    adm = tamiz.clasificar_renglon(_r(2, VIATICOS, "Honorarios y certificacion balance 2025"), REGLAS, [], ctx)
    assert gan["destino"] == "Ganaderia" and gan["origen"] == "Historia"
    assert adm["destino"] == "Estructura"


def test_rubro_sin_regla_aprende_de_la_historia():
    from src.features.imputacion import aprendizaje as ap
    m = ap.Modelo()
    for _ in range(5):
        m.observar(999, "PASTAJE", None, None, 2)
    ctx = {**SIN_CTX, "modelo": m}
    igual = tamiz.clasificar_renglon(_r(1, 999, "Pastaje"), REGLAS, [], ctx)
    assert igual["destino"] == "Ganaderia" and igual["estado"] == "Aprobada"
    # Texto parecido (no idéntico): sugiere y pregunta (Sergio 17/11/2026).
    parecido = tamiz.clasificar_renglon(_r(1, 999, "Pastaje novillos"), REGLAS, [], ctx)
    assert parecido["destino"] == "Ganaderia" and parecido["estado"] == "Pendiente" and "Ganadería" in parecido["motivo"]


def test_centro_por_cultivo_forrajero():
    from src.features.imputacion import aprendizaje as ap
    m = ap.Modelo()
    for _ in range(6):
        m.observar(1, "GLIFOSATO", 7, 32, 2)
        m.observar(1, "GLIFOSATO", 3, 32, 1)
    assert m.centro_de_cultivo(7) == 2 and m.centro_de_cultivo(3) == 1


@pytest.fixture
def contexto_tamiz(monkeypatch):
    monkeypatch.setattr(aprendizaje, "modelo", lambda: None)
    monkeypatch.setattr(tamiz.repo, "destino_financiado", lambda _: None)
    monkeypatch.setattr(tamiz.repo, "anulada", lambda _: False)
    monkeypatch.setattr(repository, "en_reparto_por_ordenes", lambda _: False)
    monkeypatch.setattr(tamiz.repo, "campania_por_nombre", lambda _: None)
    monkeypatch.setattr(tamiz.repo, "cultivos", lambda: {})
    monkeypatch.setattr(tamiz.repo, "cultivos_con_ordenes", lambda _: {})
    monkeypatch.setattr(reparto_plan, "superficie_por_cultivo", lambda _: {})
    monkeypatch.setattr(tamiz.repo, "renglones_corregidos_a_mano", lambda _: set())
