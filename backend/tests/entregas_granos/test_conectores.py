"""058: lectura de entregas de cada portal contra respuestas reales grabadas (relevamiento del 22/12/2026)."""
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from src.features.boveda.conectores.cargill import entrega_cargill
from src.features.boveda.conectores.guazzaroni import entrega_guazzaroni
from src.features.boveda.conectores.lartirigoyen import entrega_lartirigoyen

FIX = Path(__file__).with_name("fixtures")


def test_cargill_recepcion_completa():
    movs = json.loads((FIX / "cargill.json").read_text(encoding="utf-8"))
    e = next(entrega_cargill(m) for m in movs if m["transportationId"] == "332024320091")
    assert (e.acopiador, e.ctg, e.fecha, e.campania) == ("cargill", "332024320091", date(2026, 12, 17), "2026/2027")
    assert (e.kg_bruto, e.kg_descarga, e.kg_neto) == (Decimal("38000"), Decimal("21100"), Decimal("20463"))
    assert e.grano == "TRIGO PAN" and e.planta == "Ibarra"
    assert "driverName" not in e.crudo


def test_cargill_ignora_despachos_de_insumos():
    assert entrega_cargill({"movementType": "Despacho", "transportationId": "", "deliveryDate": "12/09/2025",
                            "totalApplied": 5}) is None


def test_guazzaroni_sin_bruto_y_con_mermas():
    datos = json.loads((FIX / "guazzaroni.json").read_text(encoding="utf-8"))
    e = entrega_guazzaroni(datos["datos"]["listado"]["listado"][0])
    assert (e.ctg, e.fecha, e.campania, e.grano) == ("10136905590", date(2026, 12, 17), "26/27", "Trigo")
    assert e.kg_bruto is None and e.kg_descarga == Decimal("29280") and e.kg_neto == Decimal("28632")
    assert e.nro_carta_porte == "00000-00000096" and e.planta == "Guazzaroni planta 57"


def test_lartirigoyen_formato_desconocido_no_se_lee():
    assert entrega_lartirigoyen({"algo": 1}) is None
    e = entrega_lartirigoyen({"ctg": "1", "fecha": "2027-01-05T00:00:00", "kilosNetos": 1000, "especie": "Soja", "cosecha": "2627"})
    assert e.fecha == date(2027, 1, 5) and e.kg_neto == Decimal("1000") and e.campania == "2627"


def test_cargill_sin_neto_con_mermas_usa_descarga_y_marca():
    e = entrega_cargill({"movementType": "Recepcion Deposito", "transportationId": "9", "deliveryDate": "17/12/2026",
                         "totalApplied": None, "netWeight": 21100, "grossWeight": 38000, "productName": "TRIGO PAN"})
    assert e.kg_neto == Decimal("21100") and e.a_revisar


def test_lartirigoyen_no_usa_kilos_aplicados():
    assert entrega_lartirigoyen({"ctg": "1", "fecha": "2027-01-05", "kilosAplicados": 1000}) is None
