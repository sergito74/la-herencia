"""FastAPI app entrypoint. Mounts feature routers.

Feature routers may expose reads and task-scoped writes to the development
database WC. The shared connection layer prevents writes to the protected
official database during development.
"""

from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from src.auth import permisos
from src.auth.tokens import verificar_token
from src.errors import register_error_handlers
from src.features.auth.router import COOKIE_NAME
from src.features.auth.router import router as auth_router
from src.features.reasignacion_contacto.router import router as reasignacion_contacto_router
from src.features.aplicaciones_pago.router import router as aplicaciones_pago_router
from src.features.arrendamientos.router import router as arrendamientos_router
from src.features.cajas_efectivo.router import router as cajas_efectivo_router
from src.features.compras.router import router as compras_router
from src.features.cuentas_socios.router import router as cuentas_socios_router
from src.features.conciliacion_historico.router import router as conciliacion_historico_router
from src.features.contactos.router import router as contactos_router
from src.features.cuentas_corrientes.router import router as cuentas_corrientes_router
from src.features.cuentas_corrientes.arca_router import router as arca_router
from src.features.descarga_peajes.router import router as descarga_peajes_router
from src.features.documentos.router import router as documentos_router
from src.features.flujo_caja.router import router as flujo_caja_router
from src.features.imputacion.router import router as imputacion_router
from src.features.impuestos.router import router as impuestos_router
from src.features.migracion_cajas_giamigli.router import router as migracion_cajas_giamigli_router
from src.features.ordenes.router import router as ordenes_router
from src.features.pastaje.router import router as pastaje_router
from src.features.planificacion.router import router as planificacion_router
from src.features.conciliacion_tesoreria.router import router as conciliacion_tesoreria_router
from src.features.traspasos_internos_tesoreria.router import router as traspasos_internos_tesoreria_router
from src.features.remitos.router import router as remitos_router
from src.features.resultado_cultivo.router import router as resultado_cultivo_router
from src.features.estimador_costos.router import router as estimador_costos_router
from src.features.remitos.stock_router import router as stock_router
from src.features.remuneraciones.router import router as remuneraciones_router
from src.features.sesion.router import router as sesion_router
from src.features.sistema.router import router as sistema_router, router_lanzador as sistema_lanzador_router
from src.features.tarjetas.router import router as tarjetas_router
from src.features.tarjetas_cuenta.router import router as tarjetas_cuenta_router
from src.features.tarjetas_cuotas.router import router as tarjetas_cuotas_router
from src.features.tarjetas_resumenes.router import router as tarjetas_resumenes_router
from src.features.tesoreria.router import router as tesoreria_router
from src.features.ventas_granos.router import router as ventas_granos_router
from src.features.entregas_granos.router import router as entregas_granos_router
from src.features.ventas_hacienda.router import router as ventas_hacienda_router
from src.features.vinculos.router import router as integridad_vinculos_router
from src.features.facturas_faltantes.router import router as facturas_faltantes_router
from src.features.cotizaciones.router import router as cotizaciones_router
from src.features.boveda.router import router as boveda_router
from src.features.whatsapp.router import router as whatsapp_router
from src.features.documentos_nuevos.router import router as documentos_nuevos_router

# Avisos y errores de la app (bóveda, rutina, conciliaciones) en un archivo que no se pisa al reabrir el sistema:
# la salida del lanzador sí se pisa y se perdía el detalle de las fallas de sincronización (30/10/2026).
_LOGS = Path(__file__).resolve().parents[1] / "logs"
_LOGS.mkdir(exist_ok=True)
_registro = RotatingFileHandler(_LOGS / "backend.log", maxBytes=5_000_000, backupCount=5, encoding="utf-8")
_registro.setLevel(logging.WARNING)
_registro.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
if not any(isinstance(h, RotatingFileHandler) for h in logging.getLogger("src").handlers):
    logging.getLogger("src").addHandler(_registro)

app = FastAPI(
    title="La Herencia API",
    description="API de La Herencia sobre SQL Server WC.",
    version="0.1.0",
)

register_error_handlers(app)


def _despues_del_inicio(nombre: str, fn) -> None:
    """16/12/2026: las tareas de fondo arrancan cuando la pantalla de inicio ya está calculada (máx. 5 min). Todas a la vez
    con el inicio lo llevaban de ~14 s a ~90 s (compiten por la base)."""
    import threading
    import time

    def esperar() -> None:
        from src.features.inicio import service as inicio

        limite = time.time() + 300
        while not inicio._cache.get("fresco") and time.time() < limite:
            time.sleep(2)
        try:
            fn()
        except Exception:
            pass

    threading.Thread(target=esperar, daemon=True, name=f"diferido-{nombre}").start()


@app.on_event("startup")
def _precalcular_inicio() -> None:
    """La pantalla de inicio se calcula apenas arranca el sistema, antes que las tareas de fondo."""
    try:
        from src.features.inicio import service as inicio

        inicio.resumen(forzar=True)
    except Exception:
        pass


@app.on_event("startup")
def _clave_apagado() -> None:
    from src.features.sistema.apagado import crear_clave

    crear_clave()


@app.on_event("startup")
def _precalentar_saldos() -> None:
    """Deja listo el cálculo bimonetario de las cuentas al arrancar (tarda unos segundos): la primera cuenta no espera."""
    import threading

    def precalentar() -> None:
        try:
            from src.features.auditoria_cuentas import bimonetaria

            bimonetaria.cargar_cuentas([])
            bimonetaria._vista_en_memoria()
        except Exception:
            pass  # sin base todavía: se calcula al primer pedido

    threading.Thread(target=precalentar, daemon=True, name="precalentar-saldos").start()


@app.on_event("startup")
def _precalentar_ganaderia() -> None:
    """052: el costo de los forrajes por campaña es lento; se deja calculado al arrancar para que el resultado ganadero abra rápido."""
    import os
    import threading

    if os.environ.get("LA_HERENCIA_SIN_PLANIFICADOR") == "1":
        return

    def precalentar() -> None:
        try:
            from src.features.ganaderia import costos

            costos.precalentar()
        except Exception:
            pass

    _despues_del_inicio("ganaderia", precalentar)


@app.on_event("startup")
def _arrancar_planificador_boveda() -> None:
    """Corridas programadas de la bóveda de portales (042): solo mientras la aplicación está abierta."""
    import os

    if os.environ.get("LA_HERENCIA_SIN_PLANIFICADOR") != "1":
        from src.features.boveda import planificador

        _despues_del_inicio("planificador", planificador.arrancar)


@app.on_event("startup")
def _arrancar_verificacion_externa() -> None:
    """050 (17/11/2026): verificación externa semanal de los costos (portal de Bayá Casal y ARCA contra el sistema)."""
    import os

    if os.environ.get("LA_HERENCIA_SIN_PLANIFICADOR") != "1":
        from src.features.imputacion import verificacion_externa

        _despues_del_inicio("verificacion_externa", verificacion_externa.arrancar)


@app.on_event("startup")
def _arrancar_conciliacion_ley_25413() -> None:
    """19/11/2026: los movimientos Ley 25.413 se concilian solos (al abrir y una vez por día; también tras cada extracto)."""
    import os

    if os.environ.get("LA_HERENCIA_SIN_PLANIFICADOR") != "1":
        from src.features.tesoreria import auto_conciliacion

        _despues_del_inicio("auto_conciliacion", auto_conciliacion.arrancar)


@app.on_event("startup")
def _arrancar_informes_estudio() -> None:
    """18/11/2026: el sistema mantiene solos los informes de bancos y tarjetas del Estudio en Dropbox (regenera los que
    cambiaron, cada 3 horas mientras está abierto)."""
    import os

    if os.environ.get("LA_HERENCIA_SIN_PLANIFICADOR") != "1":
        from src.features.tesoreria import informes_tarjetas

        _despues_del_inicio("informes_tarjetas", informes_tarjetas.arrancar)


@app.on_event("startup")
def _arrancar_despachador_push_sanidad() -> None:
    """TB09 (03/12/2026): despacha avisos del Tablero de Sanidad por Web Push solo si hay claves VAPID configuradas."""
    import os

    if os.environ.get("LA_HERENCIA_SIN_PLANIFICADOR") != "1":
        from src.features.ganaderia import notificaciones

        _despues_del_inicio("notificaciones", notificaciones.arrancar_despachador_push)

# El frontend Next.js corre en un origen distinto (localhost:3000/3001) en
# desarrollo. Sin esto, el navegador bloquea toda llamada a /api/* por
# CORS aunque el backend responda 200 — nunca se detectó porque las
# verificaciones previas usaban curl (mismo origen que el servidor) en
# vez de un fetch real desde el navegador. GET (lectura, mayoría de la
# API) + PATCH/POST/PUT/DELETE (escrituras reales, siempre acotadas a `WC`
# — ver `execute_write`/`_assert_target_is_wc` en `src/db/connection.py`).
# PUT/DELETE quedaron afuera de la lista original (agregados recién en
# 006-carga-compras) — el navegador bloqueaba su preflight (OPTIONS) en
# silencio, sin llegar nunca al backend, por eso la edición/eliminación de
# compras fallaba con un error genérico sin detalle (2026-09-17).
_allowed_origins = os.environ.get(
    "LA_HERENCIA_CORS_ORIGINS",
    "http://127.0.0.1:3000,http://127.0.0.1:3001,http://localhost:3000,http://localhost:3001",
).split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_methods=["GET", "PATCH", "POST", "PUT", "DELETE"],
    allow_headers=["*"],
    allow_credentials=True,
    expose_headers=["X-Avisos", "Content-Disposition"],
)

# Endpoints exentos de autenticación (016-autenticacion, FR-001): el propio
# login, el chequeo de salud del launcher y la documentación automática
# (no exponen datos de WC). `/api/sesion/*` tampoco: es solo el heartbeat de
# pestañas en memoria que usa el launcher/watcher (launcher/LaHerencia.ps1)
# para el auto-apagado — corre antes de cualquier login (incluso en /login)
# y nunca tuvo ni tiene acceso a WC (src/features/sesion/router.py). Sin
# este exento, el propio launcher no podía arrancar: `POST /api/sesion/inicio`
# quedaba bloqueado con 401 apenas se agregó el middleware (016), regresión
# no detectada porque nunca se probó el arranque completo del launcher
# después de esa feature (hallazgo 2026-09-24).
_AUTH_EXEMPT_PATHS = {"/api/auth/login", "/health", "/docs", "/openapi.json"}
_AUTH_EXEMPT_PREFIXES = ("/api/sesion/",)
_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _respuesta_con_cors(request: Request, status_code: int, content: dict) -> JSONResponse:
    """401/403 cortados acá arriba, antes de llegar al router: sin esto el
    navegador los trata como error de CORS (respuesta sin
    Access-Control-Allow-Origin) en vez de mostrar el 401/403 real —
    "no encuentra nada" en vez de "sesión vencida" (2026-09-24)."""
    response = JSONResponse(status_code=status_code, content=content)
    origin = request.headers.get("origin")
    if origin in _allowed_origins:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
    return response


class AuthMiddleware(BaseHTTPMiddleware):
    """Exige una sesión válida en toda la API salvo `_AUTH_EXEMPT_PATHS`/`_AUTH_EXEMPT_PREFIXES`.

    Además rechaza con 403 las escrituras (POST/PUT/PATCH/DELETE) de
    usuarios con rol `Lectura` (FR-006), sin llegar a invocar el endpoint.
    """

    async def dispatch(self, request: Request, call_next):
        if (
            request.method == "OPTIONS"
            or request.url.path in _AUTH_EXEMPT_PATHS
            or request.url.path.startswith(_AUTH_EXEMPT_PREFIXES)
        ):
            return await call_next(request)

        token = request.cookies.get(COOKIE_NAME)
        payload = verificar_token(token) if token else None
        if payload is None:
            return _respuesta_con_cors(request, 401, {"detail": "Sesión inválida o expirada"})

        if request.method in _WRITE_METHODS and payload.get("rol") == "Lectura":
            return _respuesta_con_cors(request, 403, {"detail": "Rol de solo lectura"})
        # 052 T049: Campo y Veterinario solo usan su área (lista fija en src/auth/permisos.py).
        if not permisos.permitido(payload.get("rol"), request.method in _WRITE_METHODS, request.url.path):
            return _respuesta_con_cors(request, 403, {"detail": "Esta sección no está habilitada para tu usuario"})

        request.state.usuario = payload
        return await call_next(request)


app.add_middleware(AuthMiddleware)

app.include_router(auth_router)
from src.features.inicio.router import router as inicio_router  # noqa: E402
app.include_router(inicio_router)
from src.features.buscar.router import router as buscar_router  # noqa: E402
app.include_router(buscar_router)
app.include_router(reasignacion_contacto_router)
app.include_router(aplicaciones_pago_router)
from src.features.integracion_pagos.router import router as integracion_pagos_router  # noqa: E402
app.include_router(integracion_pagos_router)
app.include_router(arrendamientos_router)
app.include_router(cajas_efectivo_router)
app.include_router(pastaje_router)
app.include_router(compras_router)
app.include_router(conciliacion_tesoreria_router)
app.include_router(cuentas_socios_router)
app.include_router(conciliacion_historico_router)
app.include_router(contactos_router)
app.include_router(cuentas_corrientes_router)
app.include_router(arca_router)
app.include_router(descarga_peajes_router)
app.include_router(boveda_router)
app.include_router(whatsapp_router)
app.include_router(documentos_nuevos_router)
app.include_router(documentos_router)
app.include_router(flujo_caja_router)
app.include_router(imputacion_router)
app.include_router(impuestos_router)
app.include_router(migracion_cajas_giamigli_router)
app.include_router(remitos_router)
app.include_router(ordenes_router)
app.include_router(planificacion_router)
app.include_router(resultado_cultivo_router)
app.include_router(estimador_costos_router)
app.include_router(stock_router)
from src.features.trabajos_eventuales.router import router as trabajos_eventuales_router

app.include_router(trabajos_eventuales_router)
app.include_router(remuneraciones_router)
app.include_router(sesion_router)
app.include_router(sistema_lanzador_router)
app.include_router(sistema_router)
app.include_router(tarjetas_router)
app.include_router(tarjetas_cuenta_router)
app.include_router(tarjetas_cuotas_router)
app.include_router(tarjetas_resumenes_router)
app.include_router(tesoreria_router)
app.include_router(traspasos_internos_tesoreria_router)
app.include_router(ventas_granos_router)
app.include_router(entregas_granos_router)
app.include_router(ventas_hacienda_router)
app.include_router(integridad_vinculos_router)
app.include_router(facturas_faltantes_router)
app.include_router(cotizaciones_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}

from src.features.ordenes_pago.router import router as ordenes_pago_router
from src.features.ganaderia.router import router as ganaderia_router  # noqa: E402
app.include_router(ordenes_pago_router)
from src.features.simulador.router import router as simulador_router
app.include_router(simulador_router)
app.include_router(ganaderia_router)
