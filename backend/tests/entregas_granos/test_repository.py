"""058: alta y dedup de entregas sin tocar la base (las consultas y escrituras se reemplazan)."""
from datetime import date
from decimal import Decimal

import pytest

from src.features.boveda.conectores import EntregaPortal
from src.features.entregas_granos import repository as repo

CAT = ({"2025/2026": 24, "2026/2027": 32}, {"Trigo": {"idCultivo": 8, "idDestino": 14}, "Maiz": {"idCultivo": 1, "idDestino": 8},
                                            "Soja primera": {"idCultivo": 3, "idDestino": 6}})


def _e(ctg="1", kg="20463", campania="2026/2027", fecha=date(2026, 12, 17), grano="TRIGO PAN"):
    return EntregaPortal(acopiador="cargill", ctg=ctg, fecha=fecha, grano=grano, kg_neto=Decimal(kg), campania=campania,
                         kg_bruto=Decimal("38000"), kg_descarga=Decimal("21100"), planta="Ibarra")


@pytest.fixture
def base(monkeypatch):
    estado = {"existentes": {}, "manual": None, "escrituras": [], "rastro": []}
    monkeypatch.setattr(repo, "_existente", lambda a, c: estado["existentes"].get(c))
    monkeypatch.setattr(repo, "_manual_coincidente", lambda a, e: estado["manual"])
    monkeypatch.setattr(repo, "fetch_all", lambda sql, p=(): estado["rastro"])

    def escribir(pasos):
        resueltos = []
        for p in pasos:
            sql, params = p([999]) if callable(p) else p
            resueltos.append((sql, params))
        estado["escrituras"].append(resueltos)
        return [999]
    monkeypatch.setattr(repo, "execute_write_transaction", escribir)
    return estado


def test_nueva_genera_renglon_y_rastro(base):
    r = repo.registrar_entregas("cargill", [_e()], date(2026, 7, 1), catalogos=CAT)
    assert r["nuevas"] == 1
    (cosecha, rastro), = base["escrituras"]
    assert "Datos Cosecha" in cosecha[0]
    assert cosecha[1] == (date(2026, 12, 17), None, 38000.0, 21100.0, 20463.0, "Ibarra", "Cargill", 14, 32)
    assert rastro[1][-3:] == (999, 0, "revisada")  # sin dudas: queda confirmada sola


def test_misma_ctg_no_se_duplica(base):
    base["existentes"]["1"] = {"id": 5, "idDatoCosecha": 9, "kgNeto": 20463, "estado": "nueva", "vinculada": False}
    r = repo.registrar_entregas("cargill", [_e()], date(2026, 7, 1), catalogos=CAT)
    assert r["existentes"] == 1 and base["escrituras"] == []


def test_kilos_corregidos_por_el_acopiador(base):
    base["existentes"]["1"] = {"id": 5, "idDatoCosecha": 9, "kgNeto": 20000, "estado": "revisada", "vinculada": False}
    r = repo.registrar_entregas("cargill", [_e()], date(2026, 7, 1), catalogos=CAT)
    assert r["actualizadas"] == 1
    pasos = base["escrituras"][0]
    assert pasos[0][1][-2:] == ("revisada", 5)  # ya revisada: se conserva
    assert any("[Datos Cosecha] SET" in s for s, _ in pasos)


def test_coincide_con_carga_manual(base):
    base["manual"] = 250
    r = repo.registrar_entregas("cargill", [_e()], date(2026, 7, 1), catalogos=CAT)
    assert r["vinculadas"] == 1
    (rastro,), = base["escrituras"]
    assert "EntregasPortal" in rastro[0] and rastro[1][-3:] == (250, 1, "revisada")


def test_anterior_a_2026_27_no_se_trae(base):
    r = repo.registrar_entregas("cargill", [_e(campania="2025/2026", fecha=date(2026, 10, 19), grano="MAIZ DURO")],
                                date(2026, 7, 1), catalogos=CAT)
    assert r["fueraDeAlcance"] == 1 and base["escrituras"] == []


def test_anulada_en_portal_borra_solo_lo_generado(base):
    base["rastro"] = [{"id": 7, "ctg": "X", "idDatoCosecha": 40, "vinculada": False},
                      {"id": 8, "ctg": "Y", "idDatoCosecha": 250, "vinculada": True}]
    r = repo.registrar_entregas("cargill", [], date(2026, 7, 1), catalogos=CAT)
    assert r["anuladas"] == 2
    generada, manual = base["escrituras"]
    assert generada[0][0].startswith("DELETE FROM dbo.[Datos Cosecha]") and generada[0][1] == (40,)
    assert all(not s.startswith("DELETE") for s, _ in manual)


def test_soja_va_a_revision(base):
    repo.registrar_entregas("cargill", [_e(grano="SOJA POROTO", fecha=date(2027, 4, 20))], date(2026, 7, 1), catalogos=CAT)
    assert base["escrituras"][0][1][1][-1] == "nueva"


def test_sin_mermas_va_a_revision(base):
    e = _e(); e.a_revisar = True
    repo.registrar_entregas("cargill", [e], date(2026, 7, 1), catalogos=CAT)
    assert base["escrituras"][0][1][1][-1] == "nueva"


def test_sin_cultivo_va_a_revision(base):
    repo.registrar_entregas("cargill", [_e(grano="COLZA")], date(2026, 7, 1), catalogos=CAT)
    assert base["escrituras"][0][1][1][-1] == "nueva"
