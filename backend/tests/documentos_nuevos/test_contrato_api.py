"""Contrato de /api/documentos-nuevos (043, T007) con datos simulados."""

from __future__ import annotations

from hashlib import sha256

import pytest

from src.features.boveda import router as boveda_router

from .conftest import iniciar_sesion


def _doc(repo, **k):
    base = {"origen": "portal", "sha256": "a" * 64, "ruta": r"C:\x\20261013_Allianz.pdf", "tipo": "factura",
            "modulo": "compras", "estado": "cargado_solo", "idContacto": 515, "idRegistro": 2143524139,
            "numero": "260040606375 10", "fecha": "2026-10-13", "total": 0}
    return repo.registrar_documento({**base, **k})[0]


@pytest.fixture(autouse=True)
def _usuario(monkeypatch):
    monkeypatch.setattr(boveda_router, "get_usuario_por_id", lambda i: {"NombreUsuario": "sergio"})


def test_resumen_por_modulo(client, repo_sim):
    _doc(repo_sim)
    _doc(repo_sim, sha256="b" * 64, modulo="sin_clasificar", estado="para_cargar")
    _doc(repo_sim, sha256="c" * 64, estado="ya_estaba")
    iniciar_sesion(client, "Lectura")
    r = client.get("/api/documentos-nuevos/resumen").json()
    assert r == {"compras": 1, "impuestos": 0, "ventas": 0, "granos": 0, "tesoreria": 0, "cuentasCorrientes": 0, "pagos": 0,
                 "sinClasificar": 1, "remitos": 0, "total": 2, "ganaderia": 0}


def test_lista_con_renglones_y_enlace(client, repo_sim):
    _doc(repo_sim)
    iniciar_sesion(client, "Lectura")
    r = client.get("/api/documentos-nuevos/", params={"modulo": "compras"}).json()
    assert r["total"] == 1
    item = r["items"][0]
    assert item["origen"] == "Portal Allianz"
    assert item["tipo"] == "Factura"
    assert item["enlace"] == "/compras/2143524139/editar"
    assert item["archivo"] == "20261013_Allianz.pdf"
    assert item["renglones"][0]["rubro"] == "Seguros Generales"


def test_modulo_invalido(client, repo_sim):
    iniciar_sesion(client, "Administrador")
    assert client.get("/api/documentos-nuevos/", params={"modulo": "x"}).status_code == 400


def test_revisado_baja_el_numero(client, repo_sim):
    i = _doc(repo_sim)
    iniciar_sesion(client, "Administrador")
    assert client.post(f"/api/documentos-nuevos/{i}/revisado").json() == {"ok": True}
    assert client.get("/api/documentos-nuevos/resumen").json()["compras"] == 0
    assert repo_sim.docs[i]["revisadoPor"] == "sergio"
    assert client.post(f"/api/documentos-nuevos/{i}/revisado").status_code == 404


def test_mover_sin_clasificar_queda_auditado(client, repo_sim):
    i = _doc(repo_sim, modulo="sin_clasificar", estado="para_cargar")
    iniciar_sesion(client, "Administrador")
    r = client.post(f"/api/documentos-nuevos/{i}/modulo", json={"modulo": "impuestos"})
    assert r.status_code == 200 and r.json()["modulo"] == "impuestos"
    assert repo_sim.docs[i]["moduloAnterior"] == "sin_clasificar"
    assert repo_sim.docs[i]["moduloCambiadoPor"] == "sergio"


@pytest.mark.parametrize("rol", ["Lectura", "Operador", "Contador"])
def test_escritura_solo_administrador(client, repo_sim, rol):
    i = _doc(repo_sim)
    iniciar_sesion(client, rol)
    assert client.post(f"/api/documentos-nuevos/{i}/revisado").status_code == 403
    assert client.post(f"/api/documentos-nuevos/{i}/modulo", json={"modulo": "ventas"}).status_code == 403
    assert client.get("/api/documentos-nuevos/rutina").status_code == 403


def test_sin_sesion_401(client, repo_sim):
    assert client.get("/api/documentos-nuevos/resumen").status_code == 401


def test_precarga_compra_solo_administrador(client, repo_sim):
    url = "/api/documentos-nuevos/1/prefill-compra"
    assert client.get(url).status_code == 401
    iniciar_sesion(client, "Lectura")
    assert client.get(url).status_code == 403


def test_precarga_compra_aviso_inexistente(client, repo_sim, monkeypatch):
    from src.features.documentos_nuevos import repository

    monkeypatch.setattr(repository, "obtener_para_precargar", lambda _: None)
    iniciar_sesion(client, "Administrador")
    assert client.get("/api/documentos-nuevos/1/prefill-compra").status_code == 404


def test_precarga_compra_no_aplica_a_otro_proveedor(client, repo_sim, monkeypatch):
    from src.features.documentos_nuevos import repository

    aviso = {"idContacto": 515, "modulo": "compras", "tipo": "factura"}
    monkeypatch.setattr(repository, "obtener_para_precargar", lambda _: aviso)
    iniciar_sesion(client, "Administrador")
    respuesta = client.get("/api/documentos-nuevos/1/prefill-compra")
    assert respuesta.status_code == 200
    assert respuesta.json() is None


@pytest.mark.parametrize("caso", [
    "valido", "imputacion_incierta", "archivo_reemplazado", "otro_numero", "duplicado", "fuera_de_compras",
])
def test_precarga_compra_valida_el_original_y_la_identidad(client, repo_sim, monkeypatch, tmp_path, caso):
    from src.features.documentos_nuevos import router

    compras = tmp_path / "Compras"
    compras.mkdir()
    ruta = (tmp_path if caso == "fuera_de_compras" else compras) / "factura.pdf"
    contenido = b"%PDF-1.4 factura de prueba"
    ruta.write_bytes(contenido)
    aviso = {
        "idContacto": 562, "modulo": "compras", "tipo": "factura", "ruta": str(ruta),
        "sha256": sha256(b"otro" if caso == "archivo_reemplazado" else contenido).hexdigest(),
        "numero": "0002-00000002" if caso == "otro_numero" else "0002-00000001",
        "fecha": "2026-12-04", "total": 121,
    }
    factura = router.PrecargaCompra(
        idContacto=562, proveedorNombre="Fideicomiso La Esperanza", numeroDocumento="00002-00000001",
        fecha="2026-12-04", condicionVenta="Contado", vencimientoPago="2026-12-04", total=121,
        lineas=[{"productoServicio": "Asesoramiento", "cantidad": 1, "precioUnitario": 100, "iva": 21, "unidad": "UNIDAD"}],
    )
    monkeypatch.setattr(router, "COMPRAS", compras)
    monkeypatch.setattr(router.repository, "obtener_para_precargar", lambda _: aviso)
    monkeypatch.setattr(router.la_esperanza, "leer", lambda datos: factura if datos == contenido else None)
    monkeypatch.setattr(router.boveda_repository, "compra_existente", lambda *_: 81 if caso == "duplicado" else None)
    imputada = factura.model_copy(update={"lineas": [factura.lineas[0].model_copy(update={
        "rubro": "Honorarios Administracion", "centroCosto": "Adm. General", "destino": "General", "campania": "No Aplica",
    })]})
    llamadas = []

    def imputar(leida):
        llamadas.append(leida)
        return None if caso == "imputacion_incierta" else imputada

    monkeypatch.setattr(router.la_esperanza, "imputar", imputar)
    iniciar_sesion(client, "Administrador")
    respuesta = client.get("/api/documentos-nuevos/1/prefill-compra")
    assert respuesta.status_code == 200
    assert respuesta.json() == (imputada.model_dump(mode="json") if caso == "valido" else None)
    assert llamadas == ([factura] if caso in ("valido", "imputacion_incierta") else [])
