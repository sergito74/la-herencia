"""053 Tablero de Sanidad · TB08: pruebas aisladas de presupuesto, faltantes y pedido manual (sin ODBC ni red).

Cubre:
- Cálculo de cantidad prevista = dosis × cabezas, unidad y datos pendientes.
- Compatibilidad estricta de unidades y moneda explícita (ARS / USD sin mezclar).
- Fronteras de 10 y 11 días para aviso de faltantes en el tablero.
- Stock suficiente vs. insuficiente (excluyendo frascos vencidos a la fecha de la jornada).
- Separación hacienda propia vs. terceros (en presupuesto, totales anuales y faltantes).
- Estimado vs. real por jornada (insumos + honorarios) y costo real pendiente.
- Permisos del pedido manual: solo Administrador (Sergio) 201; Campo, Veterinario y Lectura 403.
- Guardia de no-escritura: la consulta, el cálculo y el aviso no crean compras ni escriben nada.
"""

from __future__ import annotations

import contextlib
from datetime import date

import pytest
from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.db import connection
from src.features.ganaderia import agenda, jornadas, muestras, presupuesto, tablero
from src.main import app


def _cliente(rol: str = "Administrador") -> TestClient:
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol=rol))
    return c


# ---------------------------------------------------------------- lógica pura: cantidades, unidades, moneda, stock


def test_cantidad_prevista_dosis_por_cabezas_y_datos_pendientes():
    ok = presupuesto.calcular_item_presupuesto(
        concepto="Vacuna Aftosa",
        tipo_item="insumo",
        cabezas=250,
        dosis_por_cabeza=2.0,
        unidad="ml",
        precio_ref={"precioUnitario": 150.0, "unidad": "ml", "moneda": "ARS", "fuente": "Compra 0001-00001234"},
        stock_disponible=300.0,
        unidad_stock="ml",
        alcance="propia",
        id_producto=10,
    )
    assert ok["cantidadPrevista"] == 500.0
    assert ok["unidad"] == "ml"
    assert ok["costoEstimado"] == 75000.0
    assert ok["moneda"] == "ARS"
    assert ok["esEstimado"] is True
    assert ok["stockDisponible"] == 300.0
    assert ok["faltante"] == 200.0
    assert ok["datosPendientes"] == []

    # Datos incompletos: faltan dosis, cabezas y unidad
    inc = presupuesto.calcular_item_presupuesto(
        concepto="Vacuna Carbunclo",
        tipo_item="insumo",
        cabezas=None,
        dosis_por_cabeza=None,
        unidad=None,
        precio_ref=None,
        alcance="propia",
    )
    assert inc["cantidadPrevista"] is None
    assert inc["costoEstimado"] is None
    assert any("dosis" in p.lower() for p in inc["datosPendientes"])
    assert any("cabezas" in p.lower() for p in inc["datosPendientes"])
    assert any("unidad" in p.lower() for p in inc["datosPendientes"])
    assert any("precio" in p.lower() for p in inc["datosPendientes"])


def test_precio_rechaza_unidad_incompatible_y_moneda_ausente():
    # Unidad incompatible: ml vs dosis (TEC-022: no inventar equivalencias)
    incomp = presupuesto.calcular_item_presupuesto(
        concepto="Antiparasitario",
        tipo_item="insumo",
        cabezas=100,
        dosis_por_cabeza=5.0,
        unidad="ml",
        precio_ref={"precioUnitario": 2.5, "unidad": "dosis", "moneda": "USD", "fuente": "Compra X"},
        stock_disponible=500.0,
        unidad_stock="ml",
        alcance="propia",
        id_producto=20,
    )
    assert incomp["cantidadPrevista"] == 500.0
    assert incomp["costoEstimado"] is None
    assert incomp["faltante"] == 0.0  # stock suficiente (500 vs 500)
    assert any("incompatible" in p.lower() for p in incomp["datosPendientes"])

    # Moneda ausente o no identificada
    sin_mon = presupuesto.calcular_item_presupuesto(
        concepto="Antiparasitario",
        tipo_item="insumo",
        cabezas=100,
        dosis_por_cabeza=5.0,
        unidad="ml",
        precio_ref={"precioUnitario": 2.5, "unidad": "ml", "moneda": None, "fuente": "Compra Y"},
        alcance="propia",
        id_producto=20,
    )
    assert sin_mon["costoEstimado"] is None
    assert any("moneda" in p.lower() for p in sin_mon["datosPendientes"])


# ---------------------------------------------------------------- fronteras 10 vs 11 días, monedas, propios/terceros, no-escritura


def test_fronteras_10_y_11_dias_monedas_propios_terceros_y_sin_escrituras(monkeypatch):
    """Verifica ventana exacta de 10 días (10 avisa, 11 no avisa), ARS y USD separados, propios/terceros y 0 escrituras."""
    for name in ("execute_write", "execute_write_transaction", "execute_insert_returning_id"):
        monkeypatch.setattr(connection, name, lambda *a, **k: pytest.fail("No debe escribir al consultar/calcular."))

    hoy = date(2027, 6, 1)
    jornadas_fake = [
        # J1: propia, a EXACTAMENTE 10 días (2027-06-11), insumo en ARS con faltante (260×2=520 vs stock 300 → faltan 220)
        {
            "idJornada": 1, "titulo": "Aftosa 1ª · Jornada 1", "actividad": "Aftosa 1ª",
            "alcance": "propia", "dueno": "La Herencia", "ejercicio": 2027,
            "fechaTentativa": "2027-06-11", "certeza": "oficial", "estadoJornada": "planificada",
            "responsable": "Sierra", "cabezasPrevistas": 260, "cabezasPreparadas": None,
            "cabezasEjecutadas": 0, "saldoCampania": 260, "actaPendiente": False,
            "tareas": [{"idTarea": 101, "titulo": "Aftosa 1ª", "tipoRecorrido": "campania", "estado": "aprobada", "cabezasPrevistas": 260}],
        },
        # J2: propia, a EXACTAMENTE 11 días (2027-06-12), mismo insumo insuficiente → NO entra en ventana de aviso
        {
            "idJornada": 2, "titulo": "Aftosa 1ª · Jornada 2", "actividad": "Aftosa 1ª",
            "alcance": "propia", "dueno": "La Herencia", "ejercicio": 2027,
            "fechaTentativa": "2027-06-12", "certeza": "tentativo", "estadoJornada": "planificada",
            "responsable": "Sierra", "cabezasPrevistas": 200, "cabezasPreparadas": None,
            "cabezasEjecutadas": 0, "saldoCampania": 200, "actaPendiente": False,
            "tareas": [{"idTarea": 102, "titulo": "Aftosa 1ª J2", "tipoRecorrido": "campania", "estado": "prevista", "cabezasPrevistas": 200}],
        },
        # J3: terceros, a 5 días (2027-06-06), insumo en USD → separado en terceros y NO dispara alerta de compra propia
        {
            "idJornada": 3, "titulo": "Desparasitación Vecino", "actividad": "Desparasitación",
            "alcance": "terceros", "dueno": "Vecino SA", "ejercicio": 2027,
            "fechaTentativa": "2027-06-06", "certeza": "confirmado", "estadoJornada": "planificada",
            "responsable": "Sierra", "cabezasPrevistas": 100, "cabezasPreparadas": None,
            "cabezasEjecutadas": 0, "saldoCampania": None, "actaPendiente": False,
            "tareas": [{"idTarea": 103, "titulo": "Desparasitación", "tipoRecorrido": "aplicacion", "estado": "aprobada", "cabezasPrevistas": 100}],
        },
        # J4: propia, ejecutada con honorario real verificado en USD y sin factura de insumo → costo real parcial/verificado
        {
            "idJornada": 4, "titulo": "Revisación de toros", "actividad": "RevisiónToros",
            "alcance": "propia", "dueno": "La Herencia", "ejercicio": 2027,
            "fechaTentativa": "2027-06-02", "certeza": "confirmado", "estadoJornada": "ejecutada",
            "responsable": "Miguel Basterrechea", "cabezasPrevistas": 24, "cabezasPreparadas": 24,
            "cabezasEjecutadas": 24, "saldoCampania": None, "actaPendiente": False,
            "tareas": [{"idTarea": 104, "titulo": "Revisación de toros", "tipoRecorrido": "trabajo", "estado": "hecha", "cabezasPrevistas": 24}],
        },
    ]

    tareas_fake = [
        {"idTarea": 101, "tipoRecorrido": "campania", "subtipoTrabajo": None, "titulo": "Aftosa 1ª",
         "alcance": "propia", "dueno": "La Herencia", "cabezas": 260, "ejercicio": 2027,
         "estado": "aprobada", "fechaProgramada": "2027-06-11", "fechaEfectiva": None,
         "ventanaOficialDesde": None, "ventanaOficialHasta": None, "atrasada": False},
        {"idTarea": 102, "tipoRecorrido": "campania", "subtipoTrabajo": None, "titulo": "Aftosa 1ª J2",
         "alcance": "propia", "dueno": "La Herencia", "cabezas": 200, "ejercicio": 2027,
         "estado": "prevista", "fechaProgramada": "2027-06-12", "fechaEfectiva": None,
         "ventanaOficialDesde": None, "ventanaOficialHasta": None, "atrasada": False},
        {"idTarea": 103, "tipoRecorrido": "aplicacion", "subtipoTrabajo": None, "titulo": "Desparasitación",
         "alcance": "terceros", "dueno": "Vecino SA", "cabezas": 100, "ejercicio": 2027,
         "estado": "aprobada", "fechaProgramada": "2027-06-06", "fechaEfectiva": None,
         "ventanaOficialDesde": None, "ventanaOficialHasta": None, "atrasada": False},
        {"idTarea": 104, "tipoRecorrido": "trabajo", "subtipoTrabajo": "RevisiónToros", "titulo": "Revisación de toros",
         "alcance": "propia", "dueno": "La Herencia", "cabezas": 24, "ejercicio": 2027,
         "estado": "hecha", "fechaProgramada": "2027-06-02", "fechaEfectiva": "2027-06-02",
         "ventanaOficialDesde": None, "ventanaOficialHasta": None, "atrasada": False},
    ]

    monkeypatch.setattr(agenda, "tareas", lambda **k: {"items": list(tareas_fake), "recordatorios": []})
    monkeypatch.setattr(jornadas, "listar_para_tablero", lambda **k: list(jornadas_fake))
    monkeypatch.setattr(muestras, "avisos_para_tablero", lambda *a, **k: [])
    monkeypatch.setattr(presupuesto, "_necesidades_de_tareas", lambda ids: {
        101: [{"idNecesidad": 1, "idTarea": 101, "concepto": "Vacuna Aftosa", "cantidadEstimada": None, "unidad": "dosis", "nota": None}],
        102: [{"idNecesidad": 2, "idTarea": 102, "concepto": "Vacuna Aftosa", "cantidadEstimada": None, "unidad": "dosis", "nota": None}],
        103: [{"idNecesidad": 3, "idTarea": 103, "concepto": "Ivermectina", "cantidadEstimada": None, "unidad": "ml", "nota": None}],
        104: [{"idNecesidad": 4, "idTarea": 104, "concepto": "Honorarios veterinario", "cantidadEstimada": 1, "unidad": "visita", "nota": None}],
    })
    monkeypatch.setattr(presupuesto, "_productos_sanitarios_por_nombre", lambda: (
        {
            "vacunaaftosa": {"idProducto": 10, "producto": "Vacuna Aftosa", "dosisPorCabeza": 2.0, "unidadDosis": "dosis"},
            "ivermectina": {"idProducto": 20, "producto": "Ivermectina", "dosisPorCabeza": 5.0, "unidadDosis": "ml"},
        },
        {
            10: {"idProducto": 10, "producto": "Vacuna Aftosa", "dosisPorCabeza": 2.0, "unidadDosis": "dosis"},
            20: {"idProducto": 20, "producto": "Ivermectina", "dosisPorCabeza": 5.0, "unidadDosis": "ml"},
        },
    ))
    # Stock: 300 dosis vigentes de Vacuna Aftosa (insuficiente para 520 y 400); 1 frasco vencido el 2027-06-05 NO cuenta
    monkeypatch.setattr(presupuesto, "_frascos_activos", lambda: [
        {"idFrasco": 1, "idProducto": 10, "vencimiento": "2027-12-31", "dosisDisponibles": 300.0},
        {"idFrasco": 2, "idProducto": 10, "vencimiento": "2027-06-05", "dosisDisponibles": 500.0},
    ])
    monkeypatch.setattr(presupuesto, "_precios_referencia_productos", lambda ids: {
        10: {"precioUnitario": 1000.0, "unidad": "dosis", "moneda": "ARS", "fuente": "Compra 0001-00000010"},
        20: {"precioUnitario": 2.0, "unidad": "ml", "moneda": "USD", "fuente": "Compra 0001-00000020"},
    })
    monkeypatch.setattr(presupuesto, "_precios_referencia_honorarios", lambda subtipos: {
        "RevisiónToros": {"precioUnitario": 400.0, "unidad": "visita", "moneda": "USD", "fuente": "Factura vet 0002-00000100"},
    })
    monkeypatch.setattr(presupuesto, "_ejecuciones_de_jornadas", lambda ids: {
        4: [{"idEjecucion": 50, "idJornada": 4, "idTarea": 104, "fechaEjecucion": "2027-06-02",
             "cabezasEjecutadas": 24, "idTrabajo": 700, "idAplicacion": None}],
    })
    monkeypatch.setattr(presupuesto, "_costos_reales_aplicaciones", lambda ids: {})
    monkeypatch.setattr(presupuesto, "_costos_reales_trabajos", lambda ids: {
        700: {"porMoneda": {"USD": 450.0}, "pendientes": []},
    })

    tab = tablero.tablero(2027, "calendario", hoy=hoy)

    # 1. Frontera 10 vs 11 días: SOLO J1 (a 10 días) dispara aviso faltante-insumo; J2 (a 11 días) NO; J3 (terceros) NO.
    avisos_falt = [a for a in tab["avisos"] if a["tipo"] == "faltante-insumo"]
    assert len(avisos_falt) == 1
    assert avisos_falt[0]["idJornada"] == 1
    assert avisos_falt[0]["faltante"] == 220.0
    assert avisos_falt[0]["diasHasta"] == 10
    assert avisos_falt[0]["requierePedidoManual"] is True

    # 2. Resumen anual: ARS y USD estrictamente separados, propios vs. terceros separados
    anual = tab["presupuesto"]["resumenAnual"]
    assert anual["monedas"] == ["ARS", "USD"]
    # Propia ARS: J1 (520 × 1000 = 520000) + J2 (400 × 1000 = 400000) = 920000 estimado, 0 real
    assert anual["propia"]["ARS"]["estimado"] == 920000.0
    assert anual["propia"]["ARS"]["real"] == 0.0
    # Propia USD: J4 honorarios estimado 400.0, real 450.0
    assert anual["propia"]["USD"]["estimado"] == 400.0
    assert anual["propia"]["USD"]["real"] == 450.0
    assert anual["propia"]["USD"]["honorariosReal"] == 450.0
    # Terceros USD: J3 (100 × 5 × 2 = 1000.0) estimado, 0 real; sin ARS en terceros
    assert anual["terceros"]["USD"]["estimado"] == 1000.0
    assert "ARS" not in anual["terceros"]

    # 3. Estado del costo real por jornada
    por_j = {j["idJornada"]: j for j in tab["presupuesto"]["jornadas"]}
    assert por_j[1]["estadoCostoReal"] == "pendiente"
    assert por_j[4]["estadoCostoReal"] == "verificado"
    assert por_j[4]["comparacionPorMoneda"][0]["diferencia"] == 50.0


# ---------------------------------------------------------------- permisos del pedido manual (PA-08)


def test_permisos_pedido_manual_solo_sergio_admin(monkeypatch):
    """Campo, Veterinario y Lectura reciben 403 al intentar generar pedido; Administrador (Sergio) recibe 201 sin crear compras."""
    monkeypatch.setattr(connection, "ganaderia_transaction", lambda *a, **k: contextlib.nullcontext())
    monkeypatch.setattr(presupuesto, "_productos_sanitarios_por_nombre", lambda: (
        {"vacunaaftosa": {"idProducto": 10, "producto": "Vacuna Aftosa", "dosisPorCabeza": 2.0, "unidadDosis": "dosis"}},
        {10: {"idProducto": 10, "producto": "Vacuna Aftosa", "dosisPorCabeza": 2.0, "unidadDosis": "dosis"}},
    ))
    monkeypatch.setattr(presupuesto, "_precios_referencia_productos", lambda ids: {
        10: {"precioUnitario": 1000.0, "unidad": "dosis", "moneda": "ARS", "fuente": "Compra 0001-00000010"},
    })
    monkeypatch.setattr(presupuesto, "_tabla_existe", lambda n: False)

    payload = {
        "idJornada": 1,
        "items": [{"concepto": "Vacuna Aftosa", "cantidad": 220, "unidad": "dosis"}],
        "nota": "Pedido de prueba",
        "registrarConstancia": False,
    }

    assert _cliente("Campo").post("/api/ganaderia/sanidad/pedidos", json=payload).status_code == 403
    assert _cliente("Veterinario").post("/api/ganaderia/sanidad/pedidos", json=payload).status_code == 403
    assert _cliente("Lectura").post("/api/ganaderia/sanidad/pedidos", json=payload).status_code == 403

    r_admin = _cliente("Administrador").post("/api/ganaderia/sanidad/pedidos", json=payload)
    assert r_admin.status_code == 201
    body = r_admin.json()
    assert body["estado"] == "borrador_manual"
    assert body["creoCompra"] is False
    assert body["envioComunicacion"] is False
    assert body["totalesEstimadosPorMoneda"] == {"ARS": 220000.0}
    assert "Vacuna Aftosa" in body["textoResumen"]
