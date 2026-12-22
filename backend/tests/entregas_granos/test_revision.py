"""058 US2: revisar, corregir y quitar entregas sin tocar la base."""
import pytest

from src.features.entregas_granos import repository as repo


@pytest.fixture
def base(monkeypatch):
    estado = {"entrega": None, "escrituras": [], "uno": {"x": 1, "d": 14}}
    monkeypatch.setattr(repo, "_entrega", lambda i: estado["entrega"])
    monkeypatch.setattr(repo, "fetch_one", lambda sql, p=(): estado["uno"])
    monkeypatch.setattr(repo, "execute_write_transaction", lambda pasos: estado["escrituras"].append(pasos) or [1])
    return estado


def test_quitar_generada_borra_el_renglon(base):
    base["entrega"] = {"id": 1, "idDatoCosecha": 255, "vinculada": False, "estado": "nueva"}
    repo.quitar(1)
    (pasos,), = [base["escrituras"]]
    assert pasos[0] == ("DELETE FROM dbo.[Datos Cosecha] WHERE IdDatoCosecha = ?", (255,))
    assert "'quitada'" in pasos[1][0]


def test_quitar_vinculada_conserva_el_renglon_manual(base):
    base["entrega"] = {"id": 1, "idDatoCosecha": 250, "vinculada": True, "estado": "nueva"}
    repo.quitar(1)
    assert all(not s.startswith("DELETE") for s, _ in base["escrituras"][0])


def test_cambiar_cultivo_actualiza_destino_y_marca_revisada(base):
    base["entrega"] = {"id": 1, "idDatoCosecha": 255, "vinculada": False, "estado": "nueva"}
    repo.cambiar_imputacion(1, 32, 4)
    upd, rev = base["escrituras"][0]
    assert "[IdCampaña] = ?" in upd[0] and "IdDestino = ?" in upd[0] and upd[1] == (32, 14, 255)
    assert "'revisada'" in rev[0]


@pytest.mark.parametrize("entrega,error", [(None, repo.EntregaNoEncontrada),
                                           ({"id": 1, "idDatoCosecha": None, "vinculada": False, "estado": "quitada"},
                                            repo.EntregaNoEditable)])
def test_no_se_edita_lo_que_ya_no_esta(base, entrega, error):
    base["entrega"] = entrega
    with pytest.raises(error):
        repo.confirmar(1)


def test_quitada_no_se_vuelve_a_cargar(monkeypatch):
    from datetime import date
    from decimal import Decimal
    from src.features.boveda.conectores import EntregaPortal
    monkeypatch.setattr(repo, "_existente", lambda a, c: {"id": 1, "idDatoCosecha": None, "kgNeto": 1, "estado": "quitada",
                                                          "vinculada": False})
    monkeypatch.setattr(repo, "fetch_all", lambda sql, p=(): [])
    monkeypatch.setattr(repo, "execute_write_transaction", lambda pasos: pytest.fail("no debe escribir"))
    e = EntregaPortal(acopiador="cargill", ctg="1", fecha=date(2026, 12, 17), grano="TRIGO", kg_neto=Decimal("999"),
                      campania="2026/2027")
    r = repo.registrar_entregas("cargill", [e], date(2026, 7, 1), catalogos=({"2026/2027": 32}, {"Trigo": {"idCultivo": 8, "idDestino": 14}}))
    assert r["existentes"] == 1
