"""054: pruebas sobre los datos reales de WC (solo lectura; la foto de prueba se borra al terminar).
Cubre T014 (avance), T019 (foto), T022 (pendiente), T028 (informe PDF/Excel) y T034 (guardar/reabrir)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.main import app

SOJA1, MAIZ, GIRASOL, PASTURA, CAMP = 3, 1, 6, 7, 32
CORTE = "2026-12-10"

try:
    from src.db.connection import fetch_one
    fetch_one("SELECT 1 AS x")
except Exception:  # pragma: no cover - sin base no se corre
    pytest.skip("Sin conexión a WC", allow_module_level=True)

client = TestClient(app)
client.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol="Administrador"))


def _q(idc=SOJA1, **extra):
    return {"idCultivo": idc, "idCampania": CAMP, "fechaCorte": CORTE, **extra}


def test_solo_cultivos_en_curso():
    camps = client.get("/api/estimador-costos/campanias", params={"idCultivo": SOJA1}).json()
    assert [c["campania"] for c in camps] == ["2026/2027"]
    assert client.get("/api/estimador-costos/foto", params={**_q(), "idCampania": 24}).status_code == 422


def test_avance_soja_primera():
    av = client.get("/api/estimador-costos/avance", params=_q()).json()
    estados = {e["codigo"]: e["estado"] for e in av["etapas"]}
    for c in ("SJ1-01", "SJ1-02", "SJ1-05", "SJ1-06"):
        assert estados[c] == "cumplida", c
    assert estados["SJ1-07"] == "condicional"


def test_foto_soja_primera_caso_referencia():
    f = client.get("/api/estimador-costos/foto", params=_q()).json()
    assert f["total"] == pytest.approx(34868, rel=0.02)  # 14/12/2026: + insecticida complementario R5-R6 de referencia
    assert f["bloques"]["B"]["dolares"] == pytest.approx(711, rel=0.05)
    cuotas = [r for r in f["renglones"] if r["bloque"] == "C" and "cuota" in (r["origen"]["texto"] or "").lower()]
    assert cuotas, "faltan las cuotas pendientes del seguimiento"


def test_foto_girasol_b_razonable():
    f = client.get("/api/estimador-costos/foto", params=_q(GIRASOL)).json()
    assert f["bloques"]["B"]["dolares"] < 5000  # antes: us$ 2,2 M por precio por tonelada × kg


def test_sin_condicionales_suma_menos():
    con = client.get("/api/estimador-costos/foto", params=_q()).json()["total"]
    sin = client.get("/api/estimador-costos/foto", params=_q(incluirCondicionales="false")).json()["total"]
    assert sin < con


def test_pastura_y_fecha_futura():
    assert client.get("/api/estimador-costos/foto", params=_q(PASTURA)).status_code in (404, 422)
    assert client.get("/api/estimador-costos/foto", params={**_q(), "fechaCorte": "2099-01-01"}).status_code == 422


def test_informe_pdf_y_excel():
    pdf = client.get("/api/estimador-costos/informe.pdf", params=_q())
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    xls = client.get("/api/estimador-costos/informe.xlsx", params=_q())
    assert xls.status_code == 200 and xls.content[:2] == b"PK"


def test_guardar_reabrir_y_borrar_foto():
    r = client.post("/api/estimador-costos/fotos", json={"idCultivo": SOJA1, "idCampania": CAMP, "fechaCorte": CORTE,
                                                         "comentario": "prueba automática"})
    assert r.status_code == 201
    id_foto = r.json()["idFoto"]
    try:
        inf = client.get("/api/estimador-costos/informe", params={"idFoto": id_foto}).json()
        assert inf["resumen"]["total"] == pytest.approx(34868, rel=0.02)  # 14/12/2026: + insecticida complementario R5-R6 de referencia
    finally:
        assert client.delete(f"/api/estimador-costos/fotos/{id_foto}").status_code == 204
    assert fetch_one("SELECT COUNT(*) AS n FROM dbo.EstimadorCostoFoto WHERE IdFoto = ?", (id_foto,))["n"] == 0


def test_aseguradora_girasol_igual_al_plano():
    from datetime import date

    from src.features.estimador_costos import foto, informe_aseguradora as ia
    a = ia.armar(foto.calcular(GIRASOL, CAMP, date(2026, 12, 10)))
    assert [(l["lote"], l["superficie"]) for l in a["lotes"]] == [
        ("1B1", 18.2), ("3C", 8.2), ("6", 11.4), ("6A", 10.5), ("6B", 3.5), ("6C", 6.1), ("8A", 12.1)]
    assert (a["porHa"], a["total"], a["cobertura"]) == (400, 28000, "Granizo y viento")
    r = client.get("/api/estimador-costos/aseguradora.pdf", params=_q(GIRASOL))
    assert r.status_code == 200 and r.content[:4] == b"%PDF"
