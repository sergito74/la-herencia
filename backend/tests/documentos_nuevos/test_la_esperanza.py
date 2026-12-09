from contextlib import nullcontext
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest

from src.features.boveda import repository as boveda
from src.features.compras.repository import calcular_totales
from src.features.documentos_nuevos import proceso
from src.features.documentos_nuevos.clasificador import Clasificacion
from src.features.documentos_nuevos.lectores import la_esperanza


TEXTO = """ORIGINAL
A
FACTURA
FIDEICOMISO LA ESPERANZA
COD. 01
Punto de Venta: 00002 Comp. Nro: 00000001
Razón Social: FIDEICOMISO LA ESPERANZA Fecha de Emisión: 01/12/2026
Domicilio Comercial: Domicilio de prueba CUIT: 30708885084
Período Facturado Desde: 01/12/2026 Hasta:01/12/2026 Fecha de Vto. para el pago:09/12/2026
CUIT: 30712114602 Apellido y Nombre / Razón Social:GIAMIGLI DE BOLIVAR S.A.
Condición de venta: Contado
Alicuota
Código Producto / Servicio Cantidad U. medida Precio Unit. % Bonif Subtotal Subtotal c/IVA
IVA
Servicio de Asesoramiento 1,00 unidades 1000,60 0,00 1000,60 21% 1210,73
Servicio de Seguimiento Cultivos 2,00 unidades 250,10 0,00 500,20 21% 605,24
Importe Otros Tributos: $ 0,00
Importe Neto Gravado: $ 1500,80
IVA 27%: $ 0,00
IVA 21%: $ 315,17
Importe Otros Tributos: $ 0,00
Importe Total: $ 1815,97
Pág. 1/1
CAE N°: 12345678901234
Fecha de Vto. de CAE: 11/12/2026
Comprobante Autorizado"""


@pytest.fixture(autouse=True)
def _sin_lotes_del_plan(monkeypatch):
    """Por defecto el plan no aporta lotes: el reparto sale de la última factura."""
    monkeypatch.setattr(la_esperanza, "_lotes_del_plan", lambda fecha: [])


def _pdf(monkeypatch, *textos):
    paginas = [SimpleNamespace(extract_text=lambda t=t: t) for t in textos]
    monkeypatch.setattr(la_esperanza.pdfplumber, "open", lambda _: nullcontext(SimpleNamespace(pages=paginas)))
    return b"%PDF-1.4"


def test_lee_factura_y_sus_copias_sin_duplicar_lineas(monkeypatch):
    pdf = _pdf(monkeypatch, TEXTO, TEXTO.replace("ORIGINAL", "DUPLICADO"),
               TEXTO.replace("ORIGINAL", "TRIPLICADO"))
    factura = la_esperanza.leer(pdf)
    assert factura.numeroDocumento == "00002-00000001"
    assert factura.fecha == date(2026, 12, 1)
    assert factura.vencimientoPago == date(2026, 12, 9)
    assert factura.condicionVenta == "Contado"
    assert [(linea.cantidad, linea.precioUnitario, linea.iva) for linea in factura.lineas] == [
        (1, 1000.60, 21), (2, 250.10, 21),
    ]
    calculado = calcular_totales([linea.model_dump() for linea in factura.lineas], {})
    assert round(calculado["importeTotal"], 2) == factura.total == 1815.97


@pytest.mark.parametrize(("anterior", "distinto"), [
    ("30708885084", "30700000001"),
    ("30712114602", "30700000002"),
    ("Comprobante Autorizado", "Tipo de cambio: $ 1400,00"),
    ("Importe Total: $ 1815,97", "Importe Total: $ 1815,96"),
    ("IVA 21%: $ 315,17", "IVA 21%: $ 315,16"),
    ("1210,73", "1210,74"),
    ("Importe Otros Tributos: $ 0,00", "Importe Otros Tributos: $ 0,01"),
    ("Fecha de Vto. para el pago:09/12/2026", "Fecha de Vto. para el pago:39/12/2026"),
    ("500,20 21%", "500,20\nRenglón quebrado 21%"),
])
def test_rechaza_factura_inconsistente(monkeypatch, anterior, distinto):
    assert la_esperanza.leer(_pdf(monkeypatch, TEXTO.replace(anterior, distinto))) is None


def test_rechaza_pdf_con_dos_facturas_distintas(monkeypatch):
    pdf = _pdf(monkeypatch, TEXTO, TEXTO.replace("Comp. Nro: 00000001", "Comp. Nro: 00000002"))
    assert la_esperanza.leer(pdf) is None


def test_aviso_de_compra_para_revisar_aunque_otra_factura_tenga_el_mismo_total(monkeypatch, repo_sim):
    c = Clasificacion(True, "factura", "compras", la_esperanza.CUIT, la_esperanza.ID_CONTACTO,
                      fecha=date(2026, 12, 1), numero="00002-00000001", total=Decimal("1815.97"))
    pdf = _pdf(monkeypatch, TEXTO)
    consultas = []

    def compra_existente(*args):
        consultas.append(args)
        return None

    def consulta_incorrecta(*_):
        pytest.fail("La deduplicación de La Esperanza debe usar el número, nunca el importe")

    monkeypatch.setattr(boveda, "compra_existente", compra_existente)
    monkeypatch.setattr(proceso.repository, "compra_por_total", consulta_incorrecta)
    assert proceso.resolver(c, TEXTO, pdf, "factura.pdf") == ("para_cargar", la_esperanza.MOTIVO, None)
    assert consultas == [(la_esperanza.ID_CONTACTO, "00002-00000001", None)]


def test_resolver_busca_compra_por_numero_del_pdf_si_falta_en_el_aviso(monkeypatch, repo_sim):
    c = Clasificacion(True, "factura", "compras", la_esperanza.CUIT, la_esperanza.ID_CONTACTO)
    pdf = _pdf(monkeypatch, TEXTO)

    def compra_existente(id_contacto, numero, ruta):
        assert id_contacto == la_esperanza.ID_CONTACTO and ruta is None
        assert boveda._clave_numero(numero) == boveda._clave_numero("0002-1")
        return 42

    monkeypatch.setattr(boveda, "compra_existente", compra_existente)
    assert proceso.resolver(c, TEXTO, pdf, "factura.pdf") == ("ya_estaba", None, 42)
    assert c.numero == "00002-00000001"


def _historial_sintetico():
    honorarios = {
        "concepto": "Honorarios Administracion", "cantidad": 1, "unidad": "UNIDAD",
        "idRubro": 1, "idCentroCosto": 1, "idDestino": 1, "idCampania": 1,
        "rubro": "Honorarios Administracion", "centroCosto": "Adm. General", "destino": "General",
        "campania": "No Aplica", "campaniaHistorica": "No Aplica",
    }
    seguimiento = {
        "concepto": "Seguimiento Cultivos", "unidad": "HECTAREAS", "idRubro": 2,
        "idCentroCosto": 2, "idCampania": 2, "rubro": "Seguimiento cultivos",
        "centroCosto": "Agricultura", "campania": "2026/2027", "campaniaHistorica": "2026/2027",
    }
    patron = [
        honorarios,
        {**seguimiento, "cantidad": 15, "idDestino": 2, "destino": "Girasol"},
        {**seguimiento, "cantidad": 26.100000381469727, "idDestino": 3, "destino": "Trigo"},
    ]
    return [{**linea, "id": mes, "fecha": date(2026, mes, 1)} for mes in (11,) for linea in patron]


def test_imputa_honorarios_y_reparte_seguimiento_sin_cambiar_el_total(monkeypatch, repo_sim):
    factura = la_esperanza.leer(_pdf(monkeypatch, TEXTO.replace(
        "2,00 unidades 250,10", "1,00 unidades 500,20",
    )))
    historial = _historial_sintetico()
    # El mes que se guarde con la precarga debe seguir sirviendo como antecedente.
    for fila in historial[:3]:
        fila["concepto"] = (
            "Servicio de Asesoramiento" if fila["idRubro"] == 1 else "Servicio de Seguimiento Cultivos"
        )

    def buscar(desde, hasta):
        assert (desde, hasta) == (date(2026, 9, 1), date(2026, 12, 1))
        return historial

    monkeypatch.setattr(la_esperanza, "_historial", buscar)
    monkeypatch.setattr(la_esperanza.compras, "campanias_validas_por_destino", lambda: {1: {1}, 2: {2}, 3: {2}})
    propuesta = la_esperanza.imputar(factura)
    assert [(l.rubro, l.destino, l.campania, l.unidad, l.cantidad) for l in propuesta.lineas] == [
        ("Honorarios Administracion", "General", "No Aplica", "UNIDAD", 1),
        ("Seguimiento cultivos", "Girasol", "2026/2027", "HECTAREAS", 15),
        ("Seguimiento cultivos", "Trigo", "2026/2027", "HECTAREAS", 26.10),
    ]
    totales = calcular_totales([linea.model_dump() for linea in propuesta.lineas], {})
    assert propuesta.origenReparto == "Reparto copiado de la factura del 01/11/2026"
    assert round(totales["subtotalNeto"], 2) == 1500.80
    assert round(totales["ivaCabecera"], 2) == 315.17
    assert round(totales["importeTotal"], 2) == propuesta.total == 1815.97


@pytest.mark.parametrize("causa", ["superficie", "faltantes", "campania", "concepto", "catalogo"])
def test_no_precarga_imputacion_ambigua(monkeypatch, repo_sim, causa):
    texto = TEXTO.replace("2,00 unidades 250,10", "1,00 unidades 500,20")
    historial = _historial_sintetico()
    validas = {1: {1}, 2: {2}, 3: {2}}
    if causa == "superficie":
        historial[-1]["cantidad"] = 0
    elif causa == "faltantes":
        historial = historial[:1]
    elif causa == "campania":
        validas[3] = set()
    elif causa == "concepto":
        texto = texto.replace("Servicio de Asesoramiento", "Arrendamiento")
    elif causa == "catalogo":
        historial[-1]["campaniaHistorica"] = "Otra"
    factura = la_esperanza.leer(_pdf(monkeypatch, texto))
    monkeypatch.setattr(la_esperanza, "_historial", lambda *_: historial)
    monkeypatch.setattr(la_esperanza.compras, "campanias_validas_por_destino", lambda: validas)
    assert la_esperanza.imputar(factura) is None


CATALOGO = {
    "rubros": {la_esperanza.RUBRO_SEGUIMIENTO: "Seguimiento cultivos", la_esperanza.RUBRO_HONORARIOS: "Honorarios Administracion"},
    "centros": {1: "Agricultura", 2: "Ganaderia", 3: "Adm. General"},
    "general": {"id": 1, "n": "General"}, "noAplica": {"id": 1, "n": "No Aplica"},
}


def _lote(id_lote, cultivo, destino, nombre, ha, campania=32, nombre_campania="2026/2027", ganaderia=False):
    return {"idLote": id_lote, "idCultivo": cultivo, "idCampania": campania, "superficie": ha, "idDestino": destino,
            "destino": nombre, "campania": nombre_campania, "esGanaderia": ganaderia}


@pytest.mark.parametrize("fecha, esperado", [
    (date(2026, 12, 4), ("2026/2027", "2026")), (date(2027, 8, 31), ("2026/2027", "2026")),
    (date(2027, 9, 1), ("2027/2028", "2027")),
])
def test_ciclo_de_la_factura(fecha, esperado):
    assert la_esperanza.campanias_del_ciclo(fecha) == esperado


def test_reparte_por_lotes_del_plan_del_plan_y_prefiere_el_plan_a_la_historia(monkeypatch, repo_sim):
    factura = la_esperanza.leer(_pdf(monkeypatch, TEXTO.replace("2,00 unidades 250,10", "1,00 unidades 500,20")))
    lotes = [
        _lote(1, 6, 9, "Girasol", 20.299999237060547), _lote(2, 6, 9, "Girasol", 12.7),
        _lote(3, 5, 10, "Sorgo", 15.63, ganaderia=True),
        _lote(4, 7, 13, "Pastura", 11.6, campania=25, nombre_campania="2026", ganaderia=True),
    ]
    monkeypatch.setattr(la_esperanza, "_lotes_del_plan", lambda fecha: lotes)
    monkeypatch.setattr(la_esperanza, "_catalogo", lambda: CATALOGO)
    monkeypatch.setattr(la_esperanza, "_historial", lambda *_: [])
    monkeypatch.setattr(la_esperanza.compras, "campanias_validas_por_destino", lambda: {1: {1}, 9: {32}, 10: {32}, 13: {25}})
    propuesta = la_esperanza.imputar(factura)
    assert [(l.centroCosto, l.destino, l.campania, l.cantidad) for l in propuesta.lineas] == [
        ("Adm. General", "General", "No Aplica", 1),
        ("Ganaderia", "Sorgo", "2026/2027", 15.63),
        ("Agricultura", "Girasol", "2026/2027", 33.0),
        ("Ganaderia", "Pastura", "2026", 11.6),
    ]
    assert propuesta.origenReparto.startswith("Reparto según el plan agrícola 2026/2027")
    totales = calcular_totales([linea.model_dump() for linea in propuesta.lineas], {})
    assert round(totales["importeTotal"], 2) == propuesta.total == 1815.97


def test_plan_con_campania_invalida_no_imputa(monkeypatch, repo_sim):
    factura = la_esperanza.leer(_pdf(monkeypatch, TEXTO.replace("2,00 unidades 250,10", "1,00 unidades 500,20")))
    monkeypatch.setattr(la_esperanza, "_historial", lambda *_: [])
    monkeypatch.setattr(la_esperanza, "_lotes_del_plan", lambda fecha: [_lote(1, 6, 9, "Girasol", 20)])
    monkeypatch.setattr(la_esperanza, "_catalogo", lambda: CATALOGO)
    monkeypatch.setattr(la_esperanza.compras, "campanias_validas_por_destino", lambda: {1: {1}, 9: set()})
    assert la_esperanza.imputar(factura) is None
