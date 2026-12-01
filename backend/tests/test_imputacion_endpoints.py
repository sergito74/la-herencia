"""Tests de negocio de aprobación/recálculo del motor de imputación (017)."""

from __future__ import annotations

import pytest

from src.features.imputacion import motor, repository
from src.features.imputacion.repository import CorridaNoVigente


def test_trazabilidad_permite_atender_otra_peticion(monkeypatch):
    import asyncio
    import threading
    from src.features.imputacion import router

    liberar = threading.Event()
    iniciado = threading.Event()

    def consulta_lenta(_):
        iniciado.set()
        assert liberar.wait(2), "El event loop quedó bloqueado por la consulta"
        return []

    monkeypatch.setattr(motor, "trazabilidad_insumo", consulta_lenta)

    async def escenario():
        tarea = asyncio.create_task(router.trazabilidad(1))
        try:
            for _ in range(100):
                if iniciado.is_set():
                    break
                await asyncio.sleep(0.01)
            assert iniciado.is_set()
            assert not tarea.done()
        finally:
            liberar.set()
        assert await tarea == []

    asyncio.run(escenario())


def test_corridas_concurrentes_no_duplican_calculo(monkeypatch):
    import asyncio
    import time
    from src.features.imputacion import router

    guardadas = []
    monkeypatch.setattr(repository, "corrida_vigente", lambda _, origen=None: guardadas[0] if guardadas else None)
    monkeypatch.setattr(motor, "evaluar_insumo", lambda _: (time.sleep(0.03) or [{"importe": 1}], None))
    monkeypatch.setattr(repository, "marcar_stock_sin_consumir_aprobada", lambda filas: filas)
    monkeypatch.setattr(repository, "guardar_corrida", lambda *args: guardadas.append("corrida"))

    async def escenario():
        monkeypatch.setattr(router, "_lock_corridas", asyncio.Lock())
        await asyncio.gather(router._asegurar_corrida(1, "Insumo"), router._asegurar_corrida(1, "Insumo"))

    asyncio.run(escenario())
    assert guardadas == ["corrida"]


def test_aprobar_sin_cambios(monkeypatch):
    llamadas = []
    monkeypatch.setattr(repository, "detalle_compra_de_corrida", lambda idc: 900)
    monkeypatch.setattr(repository, "origen_de_corrida", lambda idc: "Insumo")
    monkeypatch.setattr(repository, "corrida_vigente", lambda idd, origen=None: "corrida-1")
    monkeypatch.setattr(repository, "execute_write_transaction", lambda stmts: llamadas.extend(stmts) or [1] * len(stmts))

    repository.aprobar_corrida("corrida-1")

    assert llamadas, "no se ejecutó ningún statement"
    assert "Aprobada" in llamadas[-1][0]


def test_aprobar_con_correccion_actualiza_referencia(monkeypatch):
    llamadas = []
    monkeypatch.setattr(repository, "detalle_compra_de_corrida", lambda idc: 900)
    monkeypatch.setattr(repository, "origen_de_corrida", lambda idc: "Insumo")
    monkeypatch.setattr(repository, "corrida_vigente", lambda idd, origen=None: "corrida-1")
    monkeypatch.setattr(repository, "execute_write_transaction", lambda stmts: llamadas.extend(stmts) or [1] * len(stmts))
    referencias_guardadas = []
    monkeypatch.setattr(
        repository,
        "actualizar_referencia",
        lambda idp, es_ganaderia, idc, idcamp: referencias_guardadas.append((idp, es_ganaderia, idc, idcamp)),
    )
    monkeypatch.setattr(
        repository,
        "info_fraccion",
        lambda idp: {"idProducto": 500, "esGanaderia": False} if idp == 5 else None,
    )

    repository.aprobar_corrida("corrida-1", correcciones=[{"idPropuesta": 5, "idCultivo": 21, "idCampania": 31}])

    assert referencias_guardadas == [(500, False, 21, 31)]


def test_aprobar_corrida_no_vigente_lanza_error(monkeypatch):
    monkeypatch.setattr(repository, "detalle_compra_de_corrida", lambda idc: 900)
    monkeypatch.setattr(repository, "origen_de_corrida", lambda idc: "Insumo")
    monkeypatch.setattr(repository, "corrida_vigente", lambda idd, origen=None: "corrida-2")

    with pytest.raises(CorridaNoVigente):
        repository.aprobar_corrida("corrida-1")


def test_cambio_fuente_genera_corrida_nueva_sin_pisar_aprobada(monkeypatch):
    monkeypatch.setattr(repository, "nombres_cultivos", lambda: {20: "Soja"})
    monkeypatch.setattr(repository, "nombres_campanias", lambda: {30: "2026/2027"})
    guardadas = []
    monkeypatch.setattr(motor, "calcular_propuesta_insumo", lambda idd: [{"importe": 100.0, "idCultivo": 20, "idCampania": 30}])
    monkeypatch.setattr(repository, "corrida_vigente", lambda idd, origen=None: "corrida-vieja-aprobada")
    monkeypatch.setattr(
        repository,
        "guardar_corrida",
        lambda origen, idd, fracciones: guardadas.append((origen, idd, fracciones)) or "corrida-nueva",
    )
    monkeypatch.setattr(repository, "marcar_stock_sin_consumir_aprobada", lambda fs: fs)

    nueva = motor.recalcular_si_corresponde(900)

    assert nueva == "corrida-nueva"
    assert len(guardadas) == 1
    origen, idd, fracciones = guardadas[0]
    assert origen == "Insumo" and idd == 900
    assert all(f.get("estado", "Pendiente") == "Pendiente" for f in fracciones)


def test_aprobar_corrida_guarda_usuario(monkeypatch):
    llamadas = []
    monkeypatch.setattr(repository, "detalle_compra_de_corrida", lambda idc: 900)
    monkeypatch.setattr(repository, "origen_de_corrida", lambda idc: "Insumo")
    monkeypatch.setattr(repository, "corrida_vigente", lambda idd, origen=None: "corrida-1")
    monkeypatch.setattr(repository, "execute_write_transaction", lambda stmts: llamadas.extend(stmts) or [1])

    repository.aprobar_corrida("corrida-1", usuario="sergio")

    sql, params = llamadas[0]
    assert "UsuarioAprobacion" in sql and "UPDLOCK" in sql
    assert params == ("sergio", "corrida-1", 900, "Insumo")


def test_aprobar_corrida_que_dejo_de_ser_vigente_se_rechaza(monkeypatch):
    """Un recálculo entre la lectura y la aprobación: el UPDATE condicionado no toca filas y se rechaza."""
    import pytest
    from src.features.imputacion.repository import CorridaNoVigente

    monkeypatch.setattr(repository, "detalle_compra_de_corrida", lambda idc: 900)
    monkeypatch.setattr(repository, "origen_de_corrida", lambda idc: "Insumo")
    monkeypatch.setattr(repository, "corrida_vigente", lambda idd, origen=None: "corrida-1")
    monkeypatch.setattr(repository, "execute_write_transaction", lambda stmts: [0])
    with pytest.raises(CorridaNoVigente):
        repository.aprobar_corrida("corrida-1", usuario="sergio")


def test_aprobar_lote_procesa_cada_corrida_independiente(monkeypatch):
    from src.features.imputacion import router
    from src.features.imputacion.repository import CorridaNoVigente
    from src.features.imputacion.schemas import AprobarLoteIn

    def fake_aprobar(id_corrida, correcciones=None, usuario=None):
        if id_corrida == "mala":
            raise CorridaNoVigente("ya no es vigente")

    monkeypatch.setattr(repository, "aprobar_corrida", fake_aprobar)

    class FakeState:
        usuario = None

    class FakeRequest:
        state = FakeState()

    import asyncio

    resultado = asyncio.run(router.aprobar_lote(AprobarLoteIn(idCorridas=["buena-1", "mala", "buena-2"]), FakeRequest()))

    assert resultado.aprobadas == 2
    assert resultado.fallidas == 1
    assert [r.ok for r in resultado.resultados] == [True, False, True]
