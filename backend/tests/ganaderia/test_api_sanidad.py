"""052 T073: contrato de /api/ganaderia/sanidad/{trabajos,observados,actas,facturas-veterinario}.

Datos simulados, sin base: se monkepatchea la capa `veterinaria`. Mismo patrón que test_api_cierre.py."""

import pytest
from fastapi.testclient import TestClient

from src.auth.tokens import crear_token
from src.features.ganaderia import veterinaria
from src.main import app


def _cliente(rol="Administrador"):
    c = TestClient(app)
    c.cookies.set("la_herencia_session", crear_token(id_usuario=0, rol=rol))
    return c


# ---------------------------------------------------------------- facturas del veterinario

def test_facturas_veterinario_lista(monkeypatch):
    monkeypatch.setattr(veterinaria, "facturas_veterinario",
                        lambda: [{"idCompra": 50, "fecha": "2026-05-01", "tipoDocumento": "FC",
                                  "numeroDocumento": "0001-00000123", "importe": 100000.0, "moneda": "ARS"}])
    r = _cliente("Campo").get("/api/ganaderia/sanidad/facturas-veterinario")
    assert r.status_code == 200 and r.json()["items"][0]["idCompra"] == 50


# ---------------------------------------------------------------- trabajos

def test_post_trabajo_ok(monkeypatch):
    monkeypatch.setattr(veterinaria, "crear_trabajo", lambda d, u: 7)
    r = _cliente().post("/api/ganaderia/sanidad/trabajos",
                        json={"fecha": "2026-05-01", "tipo": "IATF", "categoria": 11, "cabezas": 120,
                              "resultadoPositivo": 90, "resultadoNegativo": 30})
    assert r.status_code == 201 and r.json()["idTrabajo"] == 7


def test_post_trabajo_422(monkeypatch):
    def crear(d, u):
        raise ValueError("La factura elegida no es del veterinario.")

    monkeypatch.setattr(veterinaria, "crear_trabajo", crear)
    r = _cliente().post("/api/ganaderia/sanidad/trabajos",
                        json={"fecha": "2026-05-01", "tipo": "Tacto", "cabezas": 5, "idCompra": 50})
    assert r.status_code == 422 and "veterinario" in r.json()["detail"]


def test_get_trabajos_expone_tipos(monkeypatch):
    monkeypatch.setattr(veterinaria, "trabajos", lambda inc=False: [])
    r = _cliente("Lectura").get("/api/ganaderia/sanidad/trabajos")
    assert r.status_code == 200 and "IATF" in r.json()["tipos"]


def test_anular_trabajo_solo_admin():
    assert _cliente("Campo").post("/api/ganaderia/sanidad/trabajos/1/anular",
                                  json={"motivo": "error"}).status_code == 403


def test_anular_trabajo_404(monkeypatch):
    def anular(i, m):
        raise LookupError("El trabajo 1 no existe.")

    monkeypatch.setattr(veterinaria, "anular_trabajo", anular)
    r = _cliente().post("/api/ganaderia/sanidad/trabajos/1/anular", json={"motivo": "x"})
    assert r.status_code == 404


# ---------------------------------------------------------------- observados

def test_post_observado_ok(monkeypatch):
    monkeypatch.setattr(veterinaria, "crear_observado", lambda d, u: 3)
    r = _cliente("Campo").post("/api/ganaderia/sanidad/observados",
                               json={"caravana": "123", "motivo": "Paratuberculosis", "fecha": "2026-05-01"})
    assert r.status_code == 201 and r.json()["idObservado"] == 3


# ---------------------------------------------------------------- actas

def test_actas_previsualizar_422_incompatible(monkeypatch):
    def importar(*a, **k):
        raise veterinaria.ActaIncompatible("El archivo no es un Excel válido.")

    monkeypatch.setattr(veterinaria, "importar_acta", importar)
    r = _cliente().post("/api/ganaderia/sanidad/actas/previsualizar",
                        data={"fecha": "2026-10-26", "establecimiento": "1"},
                        files={"archivo": ("x.txt", b"no excel", "text/plain")})
    assert r.status_code == 422


def test_actas_confirmar_reprocesado(monkeypatch):
    capt = {}

    def importar(contenido, fecha, est, nombre, usuario, confirmar):
        capt["confirmar"] = confirmar
        return {"idActa": 200, "idImportacion": 100, "reprocesado": True, "conteos": {"nuevos": 2}}

    monkeypatch.setattr(veterinaria, "importar_acta", importar)
    r = _cliente().post("/api/ganaderia/sanidad/actas/confirmar",
                        data={"fecha": "2026-10-26", "establecimiento": "1"},
                        files={"archivo": ("acta.xlsx", b"PK...", "application/vnd.ms-excel")})
    assert r.status_code == 200 and r.json()["reprocesado"] is True and capt["confirmar"] is True


def test_actas_solo_admin():
    r = _cliente("Campo").post("/api/ganaderia/sanidad/actas/previsualizar",
                               data={"fecha": "2026-10-26", "establecimiento": "1"},
                               files={"archivo": ("a.xlsx", b"x", "application/vnd.ms-excel")})
    assert r.status_code == 403


# ---------------------------------------------------------------- actas manuales (PDF/JPEG escaneado, TEC-024)

def test_acta_manual_pasa_renglones_y_tipo(monkeypatch):
    capt = {}

    def importar(contenido, fecha, est, nombre, usuario, confirmar, *, renglones, tipo_archivo):
        capt.update(renglones=renglones, tipo=tipo_archivo, confirmar=confirmar)
        return {"idActa": 1, "idImportacion": 2, "reprocesado": False, "tipoArchivo": tipo_archivo, "filas": []}

    monkeypatch.setattr(veterinaria, "importar_acta", importar)
    r = _cliente().post("/api/ganaderia/sanidad/actas/manual/confirmar",
                        data={"fecha": "2026-10-26", "establecimiento": "1",
                              "renglones": '[{"categoria": "Vacas", "cabezas": 9}]'},
                        files={"archivo": ("acta.pdf", b"%PDF-1.4", "application/pdf")})
    assert r.status_code == 200 and capt["tipo"] == "pdf" and capt["confirmar"] is True
    assert capt["renglones"] == [{"categoria": "Vacas", "cabezas": 9}]


def test_acta_manual_rechaza_archivo_que_no_es_pdf_ni_jpeg():
    r = _cliente().post("/api/ganaderia/sanidad/actas/manual/previsualizar",
                        data={"fecha": "2026-10-26", "establecimiento": "1", "renglones": "[]"},
                        files={"archivo": ("acta.txt", b"hola", "text/plain")})
    assert r.status_code == 422


def test_acta_manual_solo_admin():
    r = _cliente("Campo").post("/api/ganaderia/sanidad/actas/manual/previsualizar",
                               data={"fecha": "2026-10-26", "establecimiento": "1", "renglones": "[]"},
                               files={"archivo": ("a.pdf", b"x", "application/pdf")})
    assert r.status_code == 403


def test_get_actas_lista_y_contraste(monkeypatch):
    monkeypatch.setattr(veterinaria, "actas", lambda inc=False: [{"idActa": 1, "fecha": "2026-10-26",
                        "tipoArchivo": "pdf", "cabezas": 9, "renglones": 1, "anulado": False}])
    monkeypatch.setattr(veterinaria, "actas_vs_teorica", lambda: [])
    r = _cliente().get("/api/ganaderia/sanidad/actas")
    assert r.status_code == 200 and r.json()["items"][0]["tipoArchivo"] == "pdf"


def test_descargar_archivo_acta(monkeypatch):
    monkeypatch.setattr(veterinaria, "archivo_acta",
                        lambda i: {"tipoArchivo": "pdf", "nombre": "acta.pdf", "contenido": b"%PDF-1.4 x"})
    r = _cliente().get("/api/ganaderia/sanidad/actas/1/archivo")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")


def test_descargar_archivo_acta_404(monkeypatch):
    monkeypatch.setattr(veterinaria, "archivo_acta", lambda i: None)
    assert _cliente().get("/api/ganaderia/sanidad/actas/9/archivo").status_code == 404


# ---------------------------------------------------------------- catálogos y permisos T074 / TEC-025

@pytest.mark.parametrize("rol", ["Administrador", "Campo", "Veterinario", "Lectura"])
def test_get_establecimientos_para_roles_de_sanidad(monkeypatch, rol):
    from src.db import connection

    monkeypatch.setattr(connection, "fetch_all",
                        lambda sql, params=(): [{"id": 1, "nombre": "La Herencia"}, {"id": 2, "nombre": "San Pedro"}])
    r = _cliente(rol).get("/api/ganaderia/establecimientos")
    assert r.status_code == 200
    assert r.json()["items"] == [{"id": 1, "nombre": "La Herencia"}, {"id": 2, "nombre": "San Pedro"}]


def test_productos_lectura_campo_y_edicion_solo_admin(monkeypatch):
    from src.features.ganaderia import controles, router as gan_router, sanidad

    monkeypatch.setattr(gan_router, "usuario_actual", lambda req: "sergio")
    monkeypatch.setattr(controles, "invalidar", lambda: None)
    monkeypatch.setattr(sanidad, "productos", lambda: [{
        "idProducto": 50, "producto": "Aftosa", "tipo": "vacuna",
        "dosisPorCabeza": 2.0, "unidadDosis": "ml", "carenciaDias": 0, "fuenteCarencia": "Prospecto",
        "sinCarencia": False,
    }])
    capt = {}

    def guardar(idp, datos, usuario):
        capt.update(idProducto=idp, datos=datos, usuario=usuario)

    monkeypatch.setattr(sanidad, "guardar_producto", guardar)

    assert _cliente("Campo").get("/api/ganaderia/sanidad/productos").status_code == 200
    payload = {"tipo": "vacuna", "dosisPorCabeza": 2.5, "unidadDosis": "ml",
               "carenciaDias": 15, "fuenteCarencia": "Marbete"}
    assert _cliente("Campo").put("/api/ganaderia/sanidad/productos/50", json=payload).status_code == 403
    r = _cliente("Administrador").put("/api/ganaderia/sanidad/productos/50", json=payload)
    assert r.status_code == 200 and capt["idProducto"] == 50 and capt["datos"]["carenciaDias"] == 15


def test_plan_sanitario_solo_admin(monkeypatch):
    from src.features.ganaderia import controles, router as gan_router, sanidad

    monkeypatch.setattr(gan_router, "usuario_actual", lambda req: "sergio")
    monkeypatch.setattr(controles, "invalidar", lambda: None)
    monkeypatch.setattr(sanidad, "plan", lambda anio: [])
    monkeypatch.setattr(sanidad, "campanias", lambda anio: [])
    monkeypatch.setattr(sanidad, "guardar_plan", lambda anio, d, u: {"ok": True, "renglones": len(d["renglones"]),
                                                                     "campanias": len(d["campanias"])})

    assert _cliente("Campo").get("/api/ganaderia/sanidad/plan/2026").status_code == 403
    body = {"renglones": [{"idCategoria": 10, "mes": 4, "idProducto": 50, "dosisPorCabeza": 2, "obligatoria": True}],
            "campanias": [{"periodo": "otoño", "desde": "2026-04-01", "hasta": "2026-05-31"}]}
    assert _cliente("Campo").put("/api/ganaderia/sanidad/plan/2026", json=body).status_code == 403
    assert _cliente("Administrador").get("/api/ganaderia/sanidad/plan/2026").status_code == 200
    r = _cliente("Administrador").put("/api/ganaderia/sanidad/plan/2026", json=body)
    assert r.status_code == 200 and r.json() == {"ok": True, "renglones": 1, "campanias": 1}


def test_post_aplicacion_campo_ok_y_lectura_403(monkeypatch):
    from src.features.ganaderia import controles, router as gan_router, sanidad

    monkeypatch.setattr(gan_router, "usuario_actual", lambda req: "sierra")
    monkeypatch.setattr(controles, "invalidar", lambda: None)
    capt = {}

    def registrar(datos, usuario, confirmar):
        capt.update(datos=datos, usuario=usuario, confirmar=confirmar)
        return {"idAplicacion": 12, "dosis": 20.0, "bajaStock": True}

    monkeypatch.setattr(sanidad, "registrar_aplicacion", registrar)
    body = {"fecha": "2026-11-29", "establecimiento": 2, "idFrasco": 1,
            "detalle": [{"categoria": 10, "dueno": "propio", "cabezas": 10}]}
    assert _cliente("Lectura").post("/api/ganaderia/sanidad/aplicaciones", json=body).status_code == 403
    r = _cliente("Campo").post("/api/ganaderia/sanidad/aplicaciones", json=body)
    assert r.status_code == 201 and r.json()["idAplicacion"] == 12 and capt["datos"]["establecimiento"] == 2


# ---------------------------------------------------------------- TEC-030: plazo histórico y corrección trazable

def test_tec030_put_corregir_carencia_solo_admin_y_trazabilidad(monkeypatch):
    from src.features.ganaderia import controles, router as gan_router, sanidad

    monkeypatch.setattr(gan_router, "usuario_actual", lambda req: "sergio")
    monkeypatch.setattr(controles, "invalidar", lambda: None)
    capt = {}

    def corregir(id_apl, dias, fuente, motivo, usuario):
        capt.update(idAplicacion=id_apl, dias=dias, fuente=fuente, motivo=motivo, usuario=usuario)
        return {
            "idAplicacion": id_apl,
            "idHistorial": 5,
            "carenciaDiasAnterior": 12,
            "fuenteCarenciaAnterior": "Prospecto v1",
            "carenciaDias": dias,
            "fuenteCarencia": fuente,
            "motivo": motivo,
            "usuario": usuario,
            "fechaCorreccion": "2026-11-30T15:00:00",
        }

    monkeypatch.setattr(sanidad, "corregir_carencia_aplicacion", corregir)
    payload = {"carenciaDias": 3, "fuenteCarencia": "Marbete lote S1", "motivo": "Corrección por marbete"}
    assert _cliente("Campo").put("/api/ganaderia/sanidad/aplicaciones/10/carencia", json=payload).status_code == 403
    assert _cliente("Lectura").put("/api/ganaderia/sanidad/aplicaciones/10/carencia", json=payload).status_code == 403

    r = _cliente("Administrador").put("/api/ganaderia/sanidad/aplicaciones/10/carencia", json=payload)
    assert r.status_code == 200
    d = r.json()
    assert d["carenciaDiasAnterior"] == 12 and d["carenciaDias"] == 3 and d["usuario"] == "sergio"
    assert capt["motivo"] == "Corrección por marbete"

    monkeypatch.setattr(sanidad, "corregir_carencia_aplicacion", lambda *a: (_ for _ in ()).throw(ValueError("motivo")))
    assert _cliente("Administrador").put("/api/ganaderia/sanidad/aplicaciones/10/carencia", json=payload).status_code == 422

    monkeypatch.setattr(sanidad, "corregir_carencia_aplicacion", lambda *a: (_ for _ in ()).throw(LookupError("no existe")))
    assert _cliente("Administrador").put("/api/ganaderia/sanidad/aplicaciones/99/carencia", json=payload).status_code == 404


def test_tec030_get_aplicaciones_sin_carencia_y_historial(monkeypatch):
    from src.features.ganaderia import sanidad

    monkeypatch.setattr(sanidad, "aplicaciones", lambda inc=False, solo=False: [
        {"idAplicacion": 7, "fecha": "2026-05-01", "establecimiento": 1, "idFrasco": 2, "idProducto": 50,
         "producto": "Ivermectina", "carenciaDias": None, "fuenteCarencia": None, "sinCarencia": True,
         "anulado": False, "nota": None, "usuario": "sierra"}
    ])
    monkeypatch.setattr(sanidad, "historial_carencia_aplicacion", lambda i: [
        {"idHistorial": 5, "idAplicacion": i, "carenciaDiasAnterior": 12, "fuenteCarenciaAnterior": "Prospecto",
         "carenciaDiasNueva": 3, "fuenteCarenciaNueva": "Marbete", "motivo": "Ajuste", "usuario": "sergio",
         "fechaCorreccion": "2026-11-30T15:00:00"}
    ])

    r1 = _cliente("Lectura").get("/api/ganaderia/sanidad/aplicaciones", params={"soloSinCarencia": True})
    assert r1.status_code == 200 and r1.json()["items"][0]["sinCarencia"] is True

    r2 = _cliente("Lectura").get("/api/ganaderia/sanidad/aplicaciones/10/carencia/historial")
    assert r2.status_code == 200 and r2.json()["items"][0]["carenciaDiasAnterior"] == 12


def test_tec030_avisos_carencia_usa_aplicacion_y_expone_desconocido_historico(monkeypatch):
    from datetime import date
    from src.features.ganaderia import sanidad, stock
    from src.features.ventas_hacienda import repository as vh_repo

    sql_visto = {}

    def fake_fetch_all(sql, params=()):
        if "FROM dbo.GanCategoria" in sql:
            return [{"i": 10, "p": 450.0}]
        sql_visto["sql"] = sql
        return [
            {"idAplicacion": 1, "fecha": date(2026, 5, 1), "idCategoria": 10, "categoria": "Vacas",
             "idProducto": 5000, "producto": "Antiparasitario", "carenciaDias": 12, "fuenteCarencia": "Prospecto v1"},
            {"idAplicacion": 2, "fecha": date(2026, 4, 20), "idCategoria": 10, "categoria": "Vacas",
             "idProducto": 5001, "producto": "Histórico", "carenciaDias": None, "fuenteCarencia": None},
        ]

    monkeypatch.setattr(stock, "categoria_de_tipo_hacienda", lambda: {3: 10})
    monkeypatch.setattr(vh_repo, "fetch_all", fake_fetch_all)

    avisos = vh_repo.avisos_carencia(
        date(2026, 5, 9),
        [{"idTipoProducto": 3, "cantidad": 10, "unidadMedida": "Cabezas", "pesoTotal": 4500, "precioUnitarioA": 1000}],
    )
    assert "a.CarenciaDias" in sql_visto["sql"] and "p.CarenciaDias" not in sql_visto["sql"]
    assert len(avisos) == 2
    assert avisos[0]["tipo"] == "carencia" and avisos[0]["carenciaDias"] == 12 and avisos[0]["fuenteCarencia"] == "Prospecto v1"
    assert avisos[1]["tipo"] == "carencia_desconocida" and avisos[1]["datoIncompleto"] is True
    assert avisos[1]["carenciaDias"] is None and avisos[1]["finCarencia"] is None

    # Aviso sanitario para aplicaciones históricas sin carencia
    av_san = sanidad._avisos(
        [], [], [], [], date(2026, 5, 9), 30, 30,
        aplicaciones_sin_carencia_rows=[{"idAplicacion": 2, "fecha": "2026-04-20", "producto": "Histórico"}],
    )
    assert len(av_san) == 1 and av_san[0]["tipo"] == "aplicacion_sin_carencia"
