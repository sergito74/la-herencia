"""Contract tests for GET /api/remuneraciones and /api/remuneraciones/pagos.

`Pagos Remuneraciones` is queried independently (no employee filter, no
nested list under a liquidación) — confirmed against real data that
`IdEmpleado` is not a FK into `Contactos` (see research.md).

`POST /api/remuneraciones` (alta de liquidación, 028) es la única
escritura del módulo — ver `tests/test_remuneraciones_alta_router.py`
para su contrato completo (201/400/409). Acá solo se confirma que sigue
sin existir PUT/DELETE/PATCH, y que POST exige sesión autenticada.
"""

from __future__ import annotations

import httpx
import pytest

from src.features.remuneraciones import repository
from src.main import app

FIXTURE_REMUNERACION = {
    "idSalario": 1829633151,
    "empleado": "Juan Pérez",
    "fechaPago": "2019-11-30",
    "periodoLiquidado": "2019-11",
    "importe": 85000.00,
}

FIXTURE_PAGO = {
    "idPago": 501,
    "fecha": "2019-12-02",
    "cuenta": "BNA",
    "caja": None,
    "importe": 85000.00,
}


@pytest.fixture
def client():
    return httpx.ASGITransport(app=app)


async def _get(transport, url):
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as ac:
        return await ac.get(url)


@pytest.mark.anyio
async def test_list_remuneraciones_by_empleado(client, monkeypatch):
    def fake_search(empleado, periodo_liquidado, page, page_size):
        assert empleado == "Juan"
        return [FIXTURE_REMUNERACION], 1

    monkeypatch.setattr(repository, "search_remuneraciones", fake_search)
    from src.features.remuneraciones import pagos
    monkeypatch.setattr(pagos, "pagos_de", lambda ids: {})

    response = await _get(client, "/api/remuneraciones?empleado=Juan")
    assert response.status_code == 200
    body = response.json()
    assert body["items"][0]["empleado"] == "Juan Pérez"
    # 18/11/2026: el listado trae los pagos vinculados a cada liquidación (socio, banco de Giamigli o caja).
    assert body["items"][0]["pagos"] == [] and body["items"][0]["pagado"] == 0


@pytest.mark.anyio
async def test_list_remuneraciones_sin_empleado_identificado(client, monkeypatch):
    monkeypatch.setattr("src.features.remuneraciones.pagos.pagos_de", lambda _: {})
    fixture = dict(FIXTURE_REMUNERACION, empleado=None)

    def fake_search(empleado, periodo_liquidado, page, page_size):
        return [fixture], 1

    monkeypatch.setattr(repository, "search_remuneraciones", fake_search)

    response = await _get(client, "/api/remuneraciones")
    assert response.status_code == 200
    assert response.json()["items"][0]["empleado"] is None


@pytest.mark.anyio
async def test_list_remuneraciones_empty_result(client, monkeypatch):
    def fake_search(empleado, periodo_liquidado, page, page_size):
        return [], 0

    monkeypatch.setattr(repository, "search_remuneraciones", fake_search)

    response = await _get(client, "/api/remuneraciones")
    assert response.status_code == 200
    assert response.json()["items"] == []


@pytest.mark.anyio
async def test_remuneraciones_rejects_put_delete_patch(client):
    async with httpx.AsyncClient(transport=client, base_url="http://test") as ac:
        for method in ("put", "delete", "patch"):
            resp = await ac.request(method, "/api/remuneraciones")
            assert resp.status_code in (404, 405)


@pytest.mark.anyio
async def test_remuneraciones_post_requiere_sesion(client):
    """028: POST "" (alta) es la única escritura del módulo — sin sesión,
    `AuthMiddleware` la rechaza antes de llegar al router (401), nunca
    404/405 como las demás escrituras no soportadas.

    `cookies={}` explícito desactiva la cookie Administrador por defecto
    que inyecta `tests/contract/conftest.py` para el resto de los tests
    de este archivo."""
    async with httpx.AsyncClient(transport=client, base_url="http://test", cookies={}) as ac:
        resp = await ac.post("/api/remuneraciones", json={})
        assert resp.status_code == 401


@pytest.mark.anyio
async def test_list_pagos_remuneracion_independent_listing(client, monkeypatch):
    def fake_search(page, page_size):
        return [FIXTURE_PAGO], 1

    monkeypatch.setattr(repository, "search_pagos_remuneracion", fake_search)

    response = await _get(client, "/api/remuneraciones/pagos")
    assert response.status_code == 200
    body = response.json()
    assert body["items"][0]["idPago"] == 501
    # No debe existir ningún campo de empleado/contacto: no hay FK confiable.
    assert "empleado" not in body["items"][0]
    assert "idEmpleado" not in body["items"][0]


@pytest.mark.anyio
async def test_pagos_remuneracion_empty_result(client, monkeypatch):
    def fake_search(page, page_size):
        return [], 0

    monkeypatch.setattr(repository, "search_pagos_remuneracion", fake_search)

    response = await _get(client, "/api/remuneraciones/pagos")
    assert response.status_code == 200
    assert response.json()["items"] == []


@pytest.mark.anyio
async def test_pagos_remuneracion_rejects_write_methods(client):
    async with httpx.AsyncClient(transport=client, base_url="http://test") as ac:
        for method in ("post", "put", "delete", "patch"):
            resp = await ac.request(method, "/api/remuneraciones/pagos")
            # PUT cae en /{id_salario} y se rechaza por id inválido (422): igual no escribe nada.
            assert resp.status_code in (404, 405, 422)


@pytest.fixture
def anyio_backend():
    return "asyncio"
