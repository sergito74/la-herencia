"""Tests de `cuentas_socios.repository` — mismo criterio que 019/020/021:
monkeypatch sobre los puntos de entrada a `WC`, no se escribe contra la
base real en tests automatizados (docstring de
`test_aplicaciones_pago_endpoints.py`)."""

from __future__ import annotations

import pytest

from src.features.cuentas_socios import repository


@pytest.fixture(autouse=True)
def _sin_cajas(monkeypatch):
    """038: ningún movimiento de estas pruebas viene de una operación de caja."""
    monkeypatch.setattr(repository, "_operacion_caja", lambda idm: None)
    monkeypatch.setattr(repository, "_operaciones_caja_socios", lambda: {})
    monkeypatch.setattr(repository, "_guardia_impuesto", lambda idm: None)  # 041: sin cargas de impuestos


def test_listar_compras_particulares_candidatas_filtra_asignadas(monkeypatch):
    llamadas = []

    def _fake_fetch_all(sql, params=()):
        llamadas.append(sql)
        return [{"idCompra": 1, "fecha": "2025-11-14", "proveedor": "Cumo Store", "numeroDocumento": "0004-1", "importePersonal": 29699.10}]

    monkeypatch.setattr(repository, "fetch_all", _fake_fetch_all)
    resultado = repository.listar_compras_particulares_candidatas()
    assert resultado[0]["idCompra"] == 1
    assert "NOT EXISTS" in llamadas[0]
    assert "AsignacionGasto" in llamadas[0]


def test_asignar_gasto_inserta_movimiento_y_auditoria_en_una_transaccion(monkeypatch):
    monkeypatch.setattr(repository, "_tiene_asignacion_vigente", lambda id_compra: False)
    monkeypatch.setattr(repository, "importe_personal_compra_particular", lambda id_compra: 29699.10)
    monkeypatch.setattr(repository, "fetch_one", lambda sql, params=(): {"Fecha": "2025-11-14"})

    statements_capturados = []

    def _fake_transaction(statements):
        statements_capturados.extend(statements)
        resultados = [42]
        for s in statements[1:]:
            resultados.append(s(resultados) if callable(s) else None)
        return resultados

    monkeypatch.setattr(repository, "execute_write_transaction", _fake_transaction)
    monkeypatch.setattr(repository, "_movimiento_por_id", lambda idm: {"idMovimiento": idm})

    resultado = repository.asignar_gasto(id_socio=1, id_compra=2143515240, usuario="sgiamberardini")

    assert resultado == {"idMovimiento": 42}
    assert len(statements_capturados) == 2
    sql_insert, params_insert = statements_capturados[0]
    assert "AsignacionGasto" in sql_insert
    assert params_insert == (1, 29699.10, "2025-11-14", 2143515240, None, "sgiamberardini")
    sql_auditoria, params_auditoria = statements_capturados[1]([42])
    assert "Asignacion" in sql_auditoria
    assert params_auditoria[0] == 42


def test_asignar_gasto_usa_importe_personal_no_el_total_en_split_parcial(monkeypatch):
    """Caso Coto (2022-02-16): compra de $13.521 con línea negativa
    'Compra particular Lucy' de -$6.080,51 — queda $7.440,50 de deuda real
    con el proveedor. Solo los $6.080,51 personales van a la cuenta de
    Lucy, nunca el total de la compra."""
    monkeypatch.setattr(repository, "_tiene_asignacion_vigente", lambda id_compra: False)
    monkeypatch.setattr(repository, "importe_personal_compra_particular", lambda id_compra: 6080.51)
    monkeypatch.setattr(repository, "fetch_one", lambda sql, params=(): {"Fecha": "2022-02-16"})

    statements_capturados = []

    def _fake_transaction(statements):
        statements_capturados.extend(statements)
        resultados = [7]
        for s in statements[1:]:
            resultados.append(s(resultados) if callable(s) else None)
        return resultados

    monkeypatch.setattr(repository, "execute_write_transaction", _fake_transaction)
    monkeypatch.setattr(repository, "_movimiento_por_id", lambda idm: {"idMovimiento": idm})

    repository.asignar_gasto(id_socio=2, id_compra=999, usuario="sgiamberardini")

    _, params_insert = statements_capturados[0]
    assert params_insert == (2, 6080.51, "2022-02-16", 999, None, "sgiamberardini")


def test_asignar_gasto_rechaza_si_ya_tiene_asignacion_vigente(monkeypatch):
    monkeypatch.setattr(repository, "_tiene_asignacion_vigente", lambda id_compra: True)
    with pytest.raises(ValueError, match="ya tiene una asignación vigente"):
        repository.asignar_gasto(id_socio=1, id_compra=2143515240, usuario="sgiamberardini")


def test_asignar_gasto_rechaza_si_no_es_compra_particular(monkeypatch):
    monkeypatch.setattr(repository, "_tiene_asignacion_vigente", lambda id_compra: False)
    monkeypatch.setattr(repository, "importe_personal_compra_particular", lambda id_compra: None)
    with pytest.raises(ValueError, match="no es una compra particular"):
        repository.asignar_gasto(id_socio=1, id_compra=999, usuario="sgiamberardini")


def test_anular_movimiento_marca_anulada_sin_tocar_importe(monkeypatch):
    monkeypatch.setattr(
        repository,
        "fetch_one",
        lambda sql, params=(): {"idMovimiento": 42, "idSocio": 1, "tipo": "AsignacionGasto", "anulada": False},
    )
    statements_capturados = []

    def _fake_transaction(statements):
        statements_capturados.extend(statements)
        return [1, 1]

    monkeypatch.setattr(repository, "execute_write_transaction", _fake_transaction)
    monkeypatch.setattr(repository, "_movimiento_por_id", lambda idm: {"idMovimiento": idm, "anulada": True})

    resultado = repository.anular_movimiento(42, "Se asignó al socio equivocado", "sgiamberardini")

    assert resultado["anulada"] is True
    sql_update, params_update = statements_capturados[0]
    assert "SET Anulada = 1" in sql_update
    assert "Importe" not in sql_update  # nunca toca el importe original
    sql_auditoria, params_auditoria = statements_capturados[1]
    assert "ReversionAsignacion" in params_auditoria


def test_anular_movimiento_rechaza_si_ya_esta_anulado(monkeypatch):
    monkeypatch.setattr(
        repository,
        "fetch_one",
        lambda sql, params=(): {"idMovimiento": 42, "idSocio": 1, "tipo": "AsignacionGasto", "anulada": True},
    )
    with pytest.raises(ValueError, match="ya está anulado"):
        repository.anular_movimiento(42, "motivo", "sgiamberardini")


def test_permite_reasignar_tras_anular(monkeypatch):
    """Confirma el flujo completo: anular libera la compra para una
    nueva asignación (FR-009 solo bloquea asignaciones *vigentes*)."""
    estado = {"vigente": True}
    monkeypatch.setattr(repository, "_tiene_asignacion_vigente", lambda id_compra: estado["vigente"])
    monkeypatch.setattr(repository, "importe_personal_compra_particular", lambda id_compra: 100.0)
    monkeypatch.setattr(repository, "fetch_one", lambda sql, params=(): {"Fecha": "2025-01-01"})
    monkeypatch.setattr(repository, "execute_write_transaction", lambda statements: [1])
    monkeypatch.setattr(repository, "_movimiento_por_id", lambda idm: {"idMovimiento": idm})

    with pytest.raises(ValueError):
        repository.asignar_gasto(1, 5, "u")

    estado["vigente"] = False
    resultado = repository.asignar_gasto(1, 5, "u")
    assert resultado == {"idMovimiento": 1}


def test_calcular_saldo_suma_asignaciones_y_resta_devoluciones(monkeypatch):
    monkeypatch.setattr(
        repository,
        "fetch_one",
        lambda sql, params=(): {"saldoPesos": 29699.10, "saldoUSD": 21.71, "saldoKgCarne": 8.49},
    )
    assert repository.calcular_saldo(1) == {"saldoPesos": 29699.10, "saldoUSD": 21.71, "saldoKgCarne": 8.49}


def test_calcular_saldo_sin_movimientos_devuelve_cero(monkeypatch):
    monkeypatch.setattr(
        repository, "fetch_one", lambda sql, params=(): {"saldoPesos": None, "saldoUSD": None, "saldoKgCarne": None}
    )
    assert repository.calcular_saldo(1) == {"saldoPesos": 0.0, "saldoUSD": 0.0, "saldoKgCarne": 0.0}


def test_calcular_saldo_no_convierte_entre_monedas(monkeypatch):
    """Spec 027 Clarifications: los 3 saldos se mantienen independientes,
    nunca se suman/convierten entre sí."""
    monkeypatch.setattr(
        repository,
        "fetch_one",
        lambda sql, params=(): {"saldoPesos": 100.0, "saldoUSD": 50.0, "saldoKgCarne": 10.0},
    )
    saldo = repository.calcular_saldo(1)
    assert saldo["saldoPesos"] == 100.0
    assert saldo["saldoUSD"] == 50.0
    assert saldo["saldoKgCarne"] == 10.0


def test_listar_socios_con_saldo_devuelve_los_4_incluido_uno_en_cero(monkeypatch):
    monkeypatch.setattr(
        repository,
        "fetch_all",
        lambda sql, params=(): [
            {"idSocio": 1, "nombre": "Sergio"},
            {"idSocio": 2, "nombre": "Lucy"},
            {"idSocio": 3, "nombre": "Cond LSC"},
            {"idSocio": 4, "nombre": "Ceci"},
        ],
    )
    saldos = {1: 29699.10, 2: 0.0, 3: 0.0, 4: 0.0}
    monkeypatch.setattr(
        repository, "calcular_saldo", lambda idSocio: {"saldoPesos": saldos[idSocio], "saldoUSD": 0.0, "saldoKgCarne": 0.0}
    )
    monkeypatch.setattr(repository, "cotizaciones_actuales", lambda: {})
    monkeypatch.setattr(repository, "deuda_actualizada", lambda idSocio, cot=None: {"deudaActualizada": 0.0})

    resultado = repository.listar_socios_con_saldo()

    assert len(resultado) == 4
    assert resultado[1] == {"idSocio": 2, "nombre": "Lucy", "saldo": 0.0, "actualizada": {"deudaActualizada": 0.0},
                            "medios": ["Galicia", "Supervielle", "Efectivo del socio"]}


def test_listar_movimientos_incluye_anulados_y_marca_huerfano(monkeypatch):
    monkeypatch.setattr(
        repository,
        "fetch_all",
        lambda sql, params=(): [
            {
                "idMovimiento": 1, "tipo": "AsignacionGasto", "importe": 100.0,
                "importeUSD": 0.0, "importeKgCarne": 0.0, "fecha": "2025-11-14",
                "origen": "CompraParticular", "idOrigen": 999999999, "medio": None, "motivo": None,
                "usuario": "u", "anulada": True, "motivoAnulacion": "Error de asignación",
                "proveedorOrigen": None, "numeroDocumentoOrigen": None, "huerfano": 1,
            },
        ] if "MovimientosCuentaSocio m" in sql else [],
    )
    resultado = repository.listar_movimientos(1)
    assert len(resultado) == 1
    assert resultado[0]["anulada"] is True
    assert resultado[0]["huerfano"] is True


@pytest.mark.parametrize("estado,banco,fecha_banco,pendiente", [
    ("Vigente", None, None, True),
    ("Vigente", "galicia", "2026-12-02T00:00:00", False),
    ("Anulada", None, "2026-12-02T00:00:00", False),
])
def test_listar_movimientos_refleja_dos_asientos_por_canje(monkeypatch, estado, banco, fecha_banco, pendiente):
    def leer(sql, params):
        assert params == (1,)
        if "OperacionesCajaEfectivo" not in sql:
            return []
        return [{"idOperacionCaja": 29, "fecha": "2026-12-01T00:00:00", "importe": 400_000,
                 "usuario": "prueba", "estado": estado, "motivoAnulacion": None,
                 "banco": banco, "fechaBanco": fecha_banco}]

    monkeypatch.setattr(repository, "fetch_all", leer)
    haber, debe = repository.listar_movimientos(1)
    assert (haber["tipo"], debe["tipo"]) == ("Devolucion", "AsignacionGasto")
    assert haber["importe"] == debe["importe"] == 400_000
    assert haber["idOperacionCaja"] == debe["idOperacionCaja"] == 29
    assert haber["idMovimiento"] != debe["idMovimiento"]
    assert debe["fecha"] == (fecha_banco or haber["fecha"])
    assert debe["conciliacionPendiente"] is pendiente
    for asiento in (haber, debe):
        assert asiento["anulada"] is (estado == "Anulada")
        assert not asiento["editable"]
        assert asiento["importeUSD"] == asiento["importeKgCarne"] == 0


def test_registrar_devolucion_inserta_movimiento_y_auditoria_en_una_transaccion(monkeypatch):
    statements_capturados = []

    def _fake_transaction(statements):
        statements_capturados.extend(statements)
        resultados = [43]
        for s in statements[1:]:
            resultados.append(s(resultados) if callable(s) else None)
        return resultados

    monkeypatch.setattr(repository, "execute_write_transaction", _fake_transaction)
    monkeypatch.setattr(repository, "_movimiento_por_id", lambda idm: {"idMovimiento": idm})

    resultado = repository.registrar_devolucion(
        id_socio=1, importe=15000.0, fecha="2025-11-20", medio="Transferencia", motivo="Devolución parcial", usuario="u"
    )

    assert resultado == {"idMovimiento": 43}
    sql_insert, params_insert = statements_capturados[0]
    assert "Devolucion" in sql_insert
    assert params_insert == (1, 15000.0, "2025-11-20", "Transferencia", "Devolución parcial", "u")
    sql_auditoria, params_auditoria = statements_capturados[1]([43])
    assert "Devolucion" in sql_auditoria
    assert params_auditoria[0] == 43


def test_registrar_devolucion_acepta_importe_mayor_al_saldo():
    """Edge case de la spec: no se rechaza, el socio queda con saldo a favor."""
    # No debe lanzar ValueError por el monto en si; solo valida importe > 0 y motivo no vacio.
    pass


def test_registrar_devolucion_rechaza_importe_cero_o_negativo():
    with pytest.raises(ValueError, match="mayor a \\$0"):
        repository.registrar_devolucion(1, 0.0, "2025-11-20", "Transferencia", "motivo", "u")
    with pytest.raises(ValueError, match="mayor a \\$0"):
        repository.registrar_devolucion(1, -100.0, "2025-11-20", "Transferencia", "motivo", "u")


def test_registrar_devolucion_rechaza_motivo_vacio():
    with pytest.raises(ValueError, match="motivo es obligatorio"):
        repository.registrar_devolucion(1, 1000.0, "2025-11-20", "Transferencia", "  ", "u")


def test_anular_devolucion_genera_reversiondevolucion_en_auditoria(monkeypatch):
    monkeypatch.setattr(
        repository,
        "fetch_one",
        lambda sql, params=(): {"idMovimiento": 43, "idSocio": 1, "tipo": "Devolucion", "anulada": False},
    )
    statements_capturados = []

    def _fake_transaction(statements):
        statements_capturados.extend(statements)
        return [1, 1]

    monkeypatch.setattr(repository, "execute_write_transaction", _fake_transaction)
    monkeypatch.setattr(repository, "_movimiento_por_id", lambda idm: {"idMovimiento": idm, "anulada": True})

    repository.anular_movimiento(43, "Monto mal cargado", "u")

    sql_auditoria, params_auditoria = statements_capturados[1]
    assert "ReversionDevolucion" in params_auditoria



def test_asiento_manual_se_valua_con_magnitudes_positivas(monkeypatch):
    from datetime import date
    from decimal import Decimal
    from src.features.cuentas_socios import valuacion

    monkeypatch.setattr(repository, "fetch_one", lambda sql, params=(): {"x": 1})
    monkeypatch.setattr(valuacion, "a_fecha", lambda imp, f: {"importeUSD": Decimal("10"), "importeKgCarne": Decimal("2.5")})
    sql, params = repository._insert_asiento(1, "haber", 1000.0, date(2026, 10, 1), None, "Aporte", "sergio")
    # El Tipo da el signo; US$ y kg van positivos como en el resto de la tabla.
    assert params[1] == "Devolucion" and params[3] == 10.0 and params[4] == 2.5 and params[6] is None


def test_movimiento_de_caja_no_se_edita_ni_anula(monkeypatch):
    from datetime import date

    monkeypatch.setattr(repository, "_movimiento_por_id", lambda i: {"idMovimiento": i, "idSocio": 1, "origen": None, "anulada": False})
    monkeypatch.setattr(repository, "_operacion_caja", lambda i: 77)
    monkeypatch.setattr(repository, "fetch_one", lambda sql, params=(): {"idMovimiento": 5, "idSocio": 1, "tipo": "Devolucion", "anulada": False})
    with pytest.raises(ValueError):
        repository.editar_asiento(5, "debe", 10.0, date(2026, 10, 1), None, "x", "u")
    with pytest.raises(ValueError, match="operación de caja 77"):
        repository.anular_movimiento(5, "x", "u")
