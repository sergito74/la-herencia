"""052 T093: pruebas unitarias y de contrato del recuento de insumos desde pantalla (T091).

Sin base de datos ni red: simula existencias, kardex y órdenes del período.
Verifica paridad exacta con la planilla Excel, rechazo de productos repetidos (422),
vista previa sin escrituras, normalización de fecha a día calendario, permisos por rol
y disparo del recálculo de imputación después del COMMIT.
"""

from __future__ import annotations

import io
from contextlib import contextmanager
from datetime import date, datetime

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

from src.auth.tokens import crear_token
from src.db import connection
from src.features.remitos import recuento, stock_datos, stock_repo
from src.main import app


def _cliente(rol: str) -> TestClient:
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol=rol))
    return c


def _planilla_xlsx(fecha_texto: str, filas: list[tuple[int, int, str, float, str | None]]) -> bytes:
    """Arma una planilla Excel con el mismo formato que exportacion.recuento_xlsx."""
    wb = Workbook()
    ws = wb.active
    ws.append([f"Fecha del recuento: {fecha_texto}"])
    ws.append(["N°", "Id producto", "Producto", "Cantidad contada", "Observaciones"])
    for n, pid, nombre, contada, obs in filas:
        ws.append([n, pid, nombre, contada, obs])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _simular_escenario(monkeypatch):
    """Escenario sintético con 3 productos: faltante con 2 órdenes, sobrante sin órdenes y sin diferencia."""
    items = [
        {"idProducto": 10, "producto": "Glifosato 48%", "unidadBase": "LTS", "costoPromedio": 4500.0},
        {"idProducto": 20, "producto": "Atrazina 90%", "unidadBase": "KGS", "costoPromedio": 8200.0},
        {"idProducto": 30, "producto": "Aceite agrícola", "unidadBase": "LTS", "costoPromedio": 3100.0},
    ]
    kardex_por_prod = {
        10: [{"fecha": "2026-11-01", "cantidad": 100.0, "saldo": 100.0},
             {"fecha": "2026-11-10", "cantidad": -40.0, "saldo": 60.0}],
        20: [{"fecha": "2026-11-02", "cantidad": 10.0, "saldo": 10.0}],
        30: [{"fecha": "2026-11-03", "cantidad": 25.0, "saldo": 25.0}],
    }
    ordenes_por_prod = {
        10: [
            {"idOrdenInsumo": 101, "idOrdenTrabajo": 501, "fecha": "2026-11-05", "cantidad": 20.0},
            {"idOrdenInsumo": 102, "idOrdenTrabajo": 502, "fecha": "2026-11-10", "cantidad": 10.0},
        ],
        20: [],
        30: [],
    }
    monkeypatch.setattr(stock_repo, "existencias", lambda estado="todos": {"items": items})
    monkeypatch.setattr(recuento, "_kardex_hasta", lambda pid, fecha: kardex_por_prod.get(pid, []))
    monkeypatch.setattr(recuento, "_desde", lambda pid, fecha, movs: None)
    monkeypatch.setattr(recuento, "_ordenes_del_periodo", lambda pid, desde, hasta: list(ordenes_por_prod.get(pid, [])))


def test_carga_da_misma_diferencia_y_reparto_que_planilla(monkeypatch):
    """Con los mismos datos, la carga desde pantalla produce exactamente la misma diferencia y el mismo
    reparto entre órdenes que la planilla Excel."""
    _simular_escenario(monkeypatch)
    fecha = date(2026, 11, 20)
    xlsx = _planilla_xlsx("20/11/2026", [
        (1, 10, "Glifosato 48%", 45.0, "Faltan bidones"),
        (2, 20, "Atrazina 90%", 14.0, None),
        (3, 30, "Aceite agrícola", 25.0, None),
    ])

    prev_planilla = recuento.previsualizar(xlsx, fecha)
    prev_carga = recuento.previsualizar_carga(
        fecha,
        [
            {"idProducto": 10, "cantidad": 45.0, "unidad": "LTS", "observaciones": "Faltan bidones"},
            {"idProducto": 20, "cantidad": 14.0, "unidad": "KGS"},
            {"idProducto": 30, "cantidad": 25.0, "unidad": "LTS"},
        ],
        motivo="Recuento de depósito",
    )

    assert prev_carga["fecha"] == prev_planilla["fecha"] == "2026-11-20"
    assert prev_carga["resumen"] == prev_planilla["resumen"] == {
        "faltante": 1, "sobrante": 1, "sinDiferencia": 1, "noEncontrado": 0, "ambiguo": 0
    }
    assert prev_carga["conSinImputar"] == prev_planilla["conSinImputar"] == 1
    assert prev_carga["aRevisar"] == prev_planilla["aRevisar"]

    campos = ("idProducto", "producto", "unidadBase", "sistema", "contada", "diferencia",
              "estado", "ordenes", "sinImputar", "usadoPeriodo", "porcentajeAjuste", "revisar")
    assert len(prev_carga["renglones"]) == len(prev_planilla["renglones"]) == 3
    for r_carga, r_plan in zip(prev_carga["renglones"], prev_planilla["renglones"]):
        for c in campos:
            assert r_carga[c] == r_plan[c], f"Difiere campo {c} en producto {r_carga['idProducto']}"

    # Verifica el reparto proporcional exacto de -15 L entre órdenes de 20 L y 10 L (+10 y +5)
    r10 = prev_carga["renglones"][0]
    assert r10["diferencia"] == -15.0
    assert [(o["idOrdenInsumo"], o["ajuste"]) for o in r10["ordenes"]] == [(101, 10.0), (102, 5.0)]
    assert r10["sinImputar"] == 0.0
    # Sobrante sin órdenes queda sin imputar
    r20 = prev_carga["renglones"][1]
    assert r20["diferencia"] == 4.0 and r20["ordenes"] == [] and r20["sinImputar"] == 4.0


def test_previsualizar_carga_no_escribe(monkeypatch):
    """La vista previa nunca abre transacción de escritura ni ejecuta sentencias de escritura."""
    _simular_escenario(monkeypatch)

    def prohibido(*a, **kw):
        pytest.fail("La vista previa no debe escribir ni abrir transacción de escritura")

    monkeypatch.setattr(recuento, "execute_write_transaction", prohibido)
    monkeypatch.setattr(connection, "ganaderia_transaction", prohibido)

    r = _cliente("Campo").post(
        "/api/stock/existencias/recuento/carga/previsualizar",
        json={
            "fecha": "2026-11-20",
            "motivo": "Control mensual",
            "renglones": [{"idProducto": 10, "cantidad": 45.0, "unidad": "LTS"}],
        },
    )
    assert r.status_code == 200
    datos = r.json()
    assert datos["resumen"]["faltante"] == 1
    assert datos["renglones"][0]["diferencia"] == -15.0


def test_producto_repetido_devuelve_422(monkeypatch):
    """Un producto repetido en la carga se rechaza con 422 tanto en vista previa como al aplicar."""
    def prohibido(*a, **kw):
        pytest.fail("Debe rechazarse antes de consultar o escribir")

    monkeypatch.setattr(recuento, "execute_write_transaction", prohibido)

    body = {
        "fecha": "2026-11-20",
        "motivo": "Recuento físico",
        "renglones": [
            {"idProducto": 10, "cantidad": 40.0, "unidad": "LTS"},
            {"idProducto": 10, "cantidad": 5.0, "unidad": "LTS"},
        ],
    }
    r_prev = _cliente("Campo").post("/api/stock/existencias/recuento/carga/previsualizar", json=body)
    assert r_prev.status_code == 422
    assert "repetidos" in r_prev.json()["detail"].lower()

    r_apl = _cliente("Campo").post("/api/stock/existencias/recuento/carga/aplicar", json=body)
    assert r_apl.status_code == 422
    assert "repetidos" in r_apl.json()["detail"].lower()


def test_validaciones_422_vacio_negativo_motivo_y_unidad(monkeypatch):
    _simular_escenario(monkeypatch)
    monkeypatch.setattr(stock_datos, "unidades_base", lambda: {10: "LTS", 20: "KGS"})
    monkeypatch.setattr(stock_datos, "equivalencias", lambda: {})

    # Sin renglones
    r_vacio = _cliente("Campo").post(
        "/api/stock/existencias/recuento/carga/previsualizar",
        json={"fecha": "2026-11-20", "renglones": []},
    )
    assert r_vacio.status_code == 422

    # Cantidad negativa
    r_neg = _cliente("Campo").post(
        "/api/stock/existencias/recuento/carga/previsualizar",
        json={"fecha": "2026-11-20", "renglones": [{"idProducto": 10, "cantidad": -1, "unidad": "LTS"}]},
    )
    assert r_neg.status_code == 422

    # Motivo vacío al confirmar
    r_mot = _cliente("Campo").post(
        "/api/stock/existencias/recuento/carga/aplicar",
        json={"fecha": "2026-11-20", "motivo": "   ", "renglones": [{"idProducto": 10, "cantidad": 45, "unidad": "LTS"}]},
    )
    assert r_mot.status_code == 422

    # Unidad sin equivalencia
    r_uni = _cliente("Campo").post(
        "/api/stock/existencias/recuento/carga/previsualizar",
        json={"fecha": "2026-11-20", "renglones": [{"idProducto": 10, "cantidad": 2, "unidad": "CAJA"}]},
    )
    assert r_uni.status_code == 422
    assert "equivalencia" in r_uni.json()["detail"].lower()

    # Conversión universal (TN -> KGS)
    r_tn = _cliente("Campo").post(
        "/api/stock/existencias/recuento/carga/previsualizar",
        json={"fecha": "2026-11-20", "renglones": [{"idProducto": 20, "cantidad": 0.014, "unidad": "TN"}]},
    )
    assert r_tn.status_code == 200
    assert r_tn.json()["renglones"][0]["contada"] == 14.0


def test_aplicar_carga_bloqueo_fecha_dia_y_recalculo_post_commit(monkeypatch):
    """FR-024/FR-025: toma el bloqueo `recuento-stock` antes de leer, guarda fecha como día (00:00:00)
    y ejecuta el recálculo progresivo recién después del COMMIT."""
    from src.features.imputacion import progresivo

    _simular_escenario(monkeypatch)
    eventos: list[str] = []
    fechas_sql: list = []

    @contextmanager
    def tx_falsa(op, ejercicio=None):
        assert op == "recuento-stock"
        eventos.append("lock_enter")
        yield
        eventos.append("lock_commit")

    def fake_write(stmts):
        eventos.append("write")
        # La primera sentencia inserta Stock_Recuentos(Fecha, Motivo)
        fechas_sql.append(stmts[0][1][0])
        return [77] + [1] * (len(stmts) - 1)

    def fake_recalcular(fn, ids):
        eventos.append(f"recalcular:{sorted(ids)}")

    monkeypatch.setattr(connection, "ganaderia_transaction", tx_falsa)
    monkeypatch.setattr(recuento, "execute_write_transaction", fake_write)
    monkeypatch.setattr(progresivo, "recalcular_seguro", fake_recalcular)

    out = recuento.aplicar_carga(
        datetime(2026, 11, 20, 18, 35, 12),
        "Recuento físico campo",
        [{"idProducto": 10, "cantidad": 45.0, "unidad": "LTS"}],
    )

    assert out["idRecuento"] == 77
    assert out["fecha"] == "2026-11-20"
    assert out["ajustesOrden"] == 2
    assert out["faltante"] == 1
    assert fechas_sql == [datetime(2026, 11, 20, 0, 0, 0)]
    assert eventos == ["lock_enter", "write", "lock_commit", "recalcular:[10]"]


def test_permisos_carga_recuento_por_rol(monkeypatch):
    """T091/T092: Campo y Administrador pueden previsualizar y aplicar la carga; Lectura y Veterinario reciben 403."""
    _simular_escenario(monkeypatch)
    monkeypatch.setattr(
        recuento,
        "aplicar_carga",
        lambda fecha, motivo, renglones: {
            "idRecuento": 99, "fecha": "2026-11-20", "ajustesOrden": 2, "sinImputar": 0,
            "faltante": 1, "sobrante": 0, "sinDiferencia": 0, "noEncontrado": 0, "ambiguo": 0,
        },
    )
    body = {
        "fecha": "2026-11-20",
        "motivo": "Recuento celular",
        "renglones": [{"idProducto": 10, "cantidad": 45.0, "unidad": "LTS"}],
    }

    for rol in ("Campo", "Administrador"):
        assert _cliente(rol).post("/api/stock/existencias/recuento/carga/previsualizar", json=body).status_code == 200
        assert _cliente(rol).post("/api/stock/existencias/recuento/carga/aplicar", json=body).status_code == 201

    for rol in ("Lectura", "Veterinario"):
        assert _cliente(rol).post("/api/stock/existencias/recuento/carga/previsualizar", json=body).status_code == 403
        assert _cliente(rol).post("/api/stock/existencias/recuento/carga/aplicar", json=body).status_code == 403
