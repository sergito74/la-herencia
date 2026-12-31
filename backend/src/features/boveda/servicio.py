"""Corrida de un portal de la bóveda (042, US2/US3/US4).

- Un portal a la vez: `sp_getapplock` de sesión `boveda-portal-<id>` sobre una
  conexión dedicada; si el proceso muere, SQL Server libera el lock solo.
- Sin autorización vigente no se entra; se vuelve a verificar antes de cada
  descarga, así una revocación detiene la corrida en curso (FR-008).
- Las credenciales se descifran solo acá, como `Secreto`, y se pasan al
  conector; nunca se guardan ni se loguean.
- Credenciales rechazadas: no se reintenta, se marca la credencial y se
  suspende la programación hasta que se cambie la clave (FR-011).
- Un documento se registra solo después de guardar su PDF en la carpeta de
  Compras del ejercicio; si la descarga falla, se reintenta la próxima vez.
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
import traceback
from datetime import date
from pathlib import Path

import pyodbc

from src.db.connection import CONNECTION_STRING, _assert_target_is_wc
from src.features.boveda import carga, cifrado, estado_cuenta, repository
from src.features.boveda.conectores import (
    Credencial, CredencialesRechazadas, PortalCambio, RequiereIntervencion, cargar_conectores,
)
from src.features.descarga_peajes.portales import COMPRAS, carpeta_ejercicio
from src.features.documentos_nuevos import avisos
from src.features.ventas_granos import lector_lpg

log = logging.getLogger(__name__)

# Portales esperando turno en una tanda manual ("Sincronizar seleccionados" / "todos"). Vive en el proceso del
# backend, que es uno solo: alcanza para mostrar "En cola" y para no encolar dos veces el mismo portal.
_cola: list[int] = []
_cola_lock = threading.Lock()


def en_cola() -> list[int]:
    with _cola_lock:
        return list(_cola)


class SinAutorizacion(Exception):
    pass


_SIN_INTERNET = ("ERR_INTERNET_DISCONNECTED", "ERR_NAME_NOT_RESOLVED", "ERR_NETWORK_CHANGED", "ERR_ADDRESS_UNREACHABLE")
_RED = _SIN_INTERNET + ("ERR_CONNECTION", "ERR_TIMED_OUT", "Failed to fetch", "net::ERR_")


def sin_internet(e: BaseException) -> bool:
    return any(s in str(e) for s in _SIN_INTERNET)


def es_falla_de_red(e: BaseException) -> bool:
    """Timeout de Playwright o error de red del navegador: no es una falla del conector."""
    return type(e).__name__ == "TimeoutError" or any(s in str(e) for s in _RED)


def hay_internet() -> bool:
    import socket

    for host in (("1.1.1.1", 443), ("8.8.8.8", 443)):
        try:
            socket.create_connection(host, timeout=5).close()
            return True
        except OSError:
            continue
    return False


def esperar_internet(segundos: int) -> bool:
    """Espera a que vuelva la conexión hasta `segundos`; True si hay internet."""
    fin = time.monotonic() + segundos
    while True:
        if hay_internet():
            return True
        if time.monotonic() >= fin:
            return False
        time.sleep(15)


# --- Lock -------------------------------------------------------------------------

def _recurso(id_portal: int) -> str:
    return f"boveda-portal-{id_portal}"


def tomar_lock(id_portal: int):
    """Conexión dueña del lock del portal, o `None` si otra corrida lo tiene."""
    _assert_target_is_wc()
    conn = pyodbc.connect(CONNECTION_STRING, autocommit=True)
    try:
        cur = conn.cursor()
        cur.execute(
            "SET NOCOUNT ON; DECLARE @r int; EXEC @r = sp_getapplock @Resource = ?, @LockMode = 'Exclusive', "
            "@LockOwner = 'Session', @LockTimeout = 0; SELECT @r", (_recurso(id_portal),),
        )
        while cur.description is None:  # mismo patrón que connection.reconciliation_transaction
            if not cur.nextset():
                raise RuntimeError("El bloqueo del portal no devolvió resultado.")
        r = cur.fetchone()[0]
    except Exception:
        conn.close()
        raise
    if r is None or r < 0:
        conn.close()
        return None
    return conn


def _soltar_lock(conn, id_portal: int | None = None) -> None:
    """Libera el applock explícitamente: con el pooling del driver ODBC, `close()` solo devuelve la
    sesión al pool y el lock seguiría tomado hasta que la conexión se recicle."""
    try:
        if id_portal is not None:
            conn.cursor().execute("EXEC sp_releaseapplock @Resource = ?, @LockOwner = 'Session'", (_recurso(id_portal),))
    except Exception:
        pass
    try:
        conn.close()
    except Exception:
        pass


def _enmascarar(texto: str | None, cred: Credencial | None) -> str | None:
    """Ningún mensaje guardado o logueado lleva usuario ni clave, aunque una excepción los incluya."""
    if not texto or cred is None:
        return texto
    valores = [cred.usuario or "", cred.clave.valor() if cred.clave else ""]
    valores += [v.valor() if hasattr(v, "valor") else "" for v in cred.datos.values()]
    for v in sorted((v for v in valores if v and len(v) >= 3), key=len, reverse=True):
        texto = texto.replace(v, "***")
    return texto


# --- Credencial -------------------------------------------------------------------

def credencial_de(id_credencial: int | None) -> Credencial | None:
    if not id_credencial:
        return None
    blob = repository.leer_clave_cifrada(id_credencial)
    fila = repository.obtener_credencial(id_credencial)
    if not blob or not fila:
        return None
    datos = {}
    for d in repository.leer_datos(id_credencial):
        datos[d["nombre"]] = (cifrado.descifrar(d["valorCifrado"], cifrado.aad_dato(id_credencial, d["nombre"]))
                              if d["secreto"] else d["valorTexto"])
    return Credencial(usuario=fila["usuario"], clave=cifrado.descifrar(blob, cifrado.aad_clave(id_credencial)), datos=datos)


# --- Corrida ----------------------------------------------------------------------

def _verificar_autorizacion(id_portal: int) -> None:
    if repository.autorizacion_vigente(id_portal) is None:
        raise SinAutorizacion("Falta autorización: el sistema no entra a este portal")


VENTAS = COMPRAS.parent / "Ventas"


def _float(v) -> float | None:
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _carpeta(tipo: str, fecha: date) -> Path:
    """Carpeta donde Sergio ya guarda cada clase de documento: liquidaciones de granos en Ventas del
    ejercicio, certificados de retención en Ventas/Retenciones del ejercicio, el resto en Compras."""
    ejercicio = carpeta_ejercicio(fecha).name
    if tipo == "liquidacion":
        return VENTAS / ejercicio
    if tipo == "certificado":
        return VENTAS / f"Retenciones {ejercicio}"
    return COMPRAS / ejercicio


def _destino(carpeta: Path, fecha: date, proveedor: str) -> Path:
    """`AAAAMMDD_Proveedor.pdf` en la carpeta; si existe, " 001", " 002"... Nunca pisa un archivo."""
    base = f"{fecha:%Y%m%d}_{proveedor}"
    ruta, n = carpeta / f"{base}.pdf", 1
    while ruta.exists():
        ruta, n = carpeta / f"{base} {n:03d}.pdf", n + 1
    return ruta


def _archivo_igual(carpeta: Path, sha: str, indice: dict[Path, dict[str, str]]) -> str | None:
    """Archivo idéntico ya guardado a mano en la carpeta (cualquier nombre): se reusa en vez de duplicarlo."""
    if carpeta not in indice:
        indice[carpeta] = {hashlib.sha256(f.read_bytes()).hexdigest(): str(f)
                           for f in carpeta.glob("*.pdf")} if carpeta.exists() else {}
    return indice[carpeta].get(sha)


def _archivo_de_compra(doc) -> str | None:
    """Comprobante ya cargado en Compras con su archivo: se usa ese archivo en vez de guardar otra copia
    (el PDF del portal puede no ser idéntico byte a byte al guardado a mano)."""
    if doc.tipo not in carga.TIPOS_COMPROBANTE or not (doc.numero and doc.id_contacto):
        return None
    id_compra = repository.compra_existente(doc.id_contacto, doc.numero, None)
    ruta = repository.documento_original(id_compra) if id_compra else None
    return ruta if ruta and Path(ruta).exists() else None


def releer_pendientes(id_portal: int, conector) -> dict:
    """17/12/2026: los pendientes guardados sin proveedor (formato o concesionaria que el sistema todavía no conocía)
    se releen desde su PDF con las reglas actuales: si ya están en Compras quedan «ya estaban» y, si no, se cargan
    solos cuando cierran al centavo. Nunca duplica: `carga.cargar` busca antes por proveedor y número y por archivo."""
    res = {"yaEstaban": 0, "cargados": 0}
    rehacer = getattr(conector, "rehacer_documento", None)
    if not rehacer:
        return res
    for fila in repository.pendientes_sin_proveedor(id_portal):
        doc = rehacer(fila)
        if doc is None or not fila["ruta"] or not Path(fila["ruta"]).exists():
            continue
        r = carga.cargar(conector, doc, Path(fila["ruta"]).read_bytes(), fila["ruta"])
        if r["estadoCarga"] == "pendiente" and not r.get("numeroDocumento"):
            continue
        repository.actualizar_relectura(fila["id"], doc.proveedor, {**r, "idContacto": doc.id_contacto})
        if r["estadoCarga"] == "ya_cargado":
            res["yaEstaban"] += 1
        elif r["estadoCarga"] == "cargado_auto":
            res["cargados"] += 1
    return res


def _procesar(portal: dict, conector, cred: Credencial, id_corrida: int) -> dict:
    from playwright.sync_api import sync_playwright

    res = {"nuevos": 0, "existentes": 0, "cargados": 0, "pendientes": 0}
    errores: list[str] = []
    indice: dict[Path, dict[str, str]] = {}
    sesion = None
    with sync_playwright() as pw:
        try:
            repository.avance(id_corrida, "Ingresando al portal…")
            sesion = conector.ingresar(pw, cred)
            repository.avance(id_corrida, "Buscando documentos en el portal…")
            docs = conector.listar_documentos(sesion)
            total = len(docs)
            repository.avance(id_corrida, f"El portal ofrece {total} documentos; revisando cuáles faltan…", 0, total)
            for i, doc in enumerate(docs, start=1):
                _verificar_autorizacion(portal["idPortal"])
                if repository.existe_documento(portal["idPortal"], doc.clave) or repository.existe_equivalente(doc.equivalentes):
                    res["existentes"] += 1
                    if i % 10 == 0 or i == total:
                        repository.avance(id_corrida, f"Revisados {i} de {total} (ya estaban {res['existentes']})", i, total,
                                          **res)
                    continue
                repository.avance(id_corrida, f"Descargando {i} de {total}: {doc.detalle or doc.proveedor}", i - 1, total, **res)
                try:
                    contenido = doc.bajar()
                except Exception as e:
                    log.warning("Bóveda, %s: %s", doc.clave, _enmascarar(str(e), cred))
                    errores.append(f"No se pudo bajar {doc.detalle or 'un documento'}")
                    continue
                if not contenido.startswith(b"%PDF"):
                    errores.append(f"{doc.detalle or doc.clave}: el portal no devolvió un PDF")
                    continue
                sha = hashlib.sha256(contenido).hexdigest()
                fecha = doc.fecha or date.today()
                carpeta = _carpeta(doc.tipo, fecha)
                # 24/11/2026: una LPG (liquidación primaria de granos) va a Ventas de granos con su lector; el resto
                # de las liquidaciones (hacienda) sigue a Ventas de hacienda.
                es_lpg = es_retencion_lpg = False
                if doc.tipo in ("liquidacion", "certificado"):
                    try:
                        texto_pdf = lector_lpg._texto(contenido)
                        es_lpg = doc.tipo == "liquidacion" and lector_lpg.es_lpg(texto_pdf)
                        es_retencion_lpg = doc.tipo == "certificado" and lector_lpg.leer_certificado(texto_pdf) is not None
                    except Exception:
                        pass
                venta = (repository.venta_granos_existente(doc.numero) if es_lpg
                         else repository.venta_hacienda_existente(doc.numero, doc.fecha) if doc.tipo == "liquidacion" else None)
                ruta_venta = venta["ruta"] if venta and venta["ruta"] and Path(venta["ruta"]).exists() else None
                ruta_igual = (repository.existe_sha(sha) or _archivo_igual(carpeta, sha, indice)
                              or _archivo_de_compra(doc) or ruta_venta)
                if ruta_igual:
                    ruta = ruta_igual
                else:
                    destino = _destino(carpeta, fecha, doc.proveedor)
                    destino.parent.mkdir(parents=True, exist_ok=True)
                    destino.write_bytes(contenido)
                    ruta = str(destino)
                if venta:  # liquidación ya cargada a mano en Ventas: se vincula, sin aviso (043)
                    r = {"estadoCarga": "ya_cargado", "motivo": None, "idCompra": None, "idRegistro": venta["idVenta"],
                         "numeroDocumento": doc.numero, "totalImpreso": doc.total}
                elif es_lpg:  # lector de LPG: carga automática y queda para revisar (24/11/2026)
                    extra = getattr(doc, "extra", None) or {}
                    r = lector_lpg.cargar_lpg(contenido, ruta, id_contacto=doc.id_contacto,
                                              dolar_rate=_float(extra.get("dolarRate")), campania_informada=extra.get("cropSeason"))
                    r["idCompra"] = None
                elif es_retencion_lpg:  # certificado de retención de IVA de una LPG: se suma a su venta de granos
                    r = lector_lpg.aplicar_certificado(contenido, ruta)
                    r["idCompra"] = None
                elif conector.codigo.startswith("sancor") and doc.tipo == "factura":
                    # Un PDF de Sancor puede traer una factura por póliza: se cargan todas (30/10/2026).
                    from src.features.documentos_nuevos.lectores import cargar_sancor
                    r = cargar_sancor(contenido, ruta)
                else:
                    r = carga.cargar(conector, doc, contenido, ruta)
                fila = {
                    "idPortal": portal["idPortal"], "clave": doc.clave, "tipo": doc.tipo, "proveedor": doc.proveedor,
                    "idContacto": doc.id_contacto, "fecha": doc.fecha, "moneda": doc.moneda, "ruta": ruta,
                    "sha256": sha, "idCorrida": id_corrida, **r,
                }
                id_doc = repository.insertar_documento(fila)
                tipo_aviso = "liquidacion_granos" if es_lpg else ("retencion_granos" if es_retencion_lpg and r.get("idRegistro") else doc.tipo)
                avisos.desde_portal(portal["idPortal"], id_doc, tipo_aviso, fila)  # aviso en el módulo (043)
                res["nuevos"] += 1
                if r["estadoCarga"] == "cargado_auto":
                    res["cargados"] += 1
                elif r["estadoCarga"] == "pendiente":
                    res["pendientes"] += 1
                repository.avance(id_corrida, f"Procesados {i} de {total}", i, total, **res)
            if hasattr(conector, "sincronizar_remitos"):  # 01/12/2026: remitos sin factura (Bayá Casal)
                _verificar_autorizacion(portal["idPortal"])
                repository.avance(id_corrida, "Leyendo los remitos pendientes de facturar…", total, total, **res)
                try:
                    rem = conector.sincronizar_remitos(sesion, portal["idPortal"])
                    partes = []
                    if rem["remitosCargados"]:
                        partes.append(f"Remitos cargados para revisar: {', '.join(rem['remitosCargados'])}")
                    if rem["remitosParaCargar"]:
                        partes.append(f"Remitos para cargar a mano: {', '.join(rem['remitosParaCargar'])}")
                    res["remitos"] = " · ".join(partes)
                except Exception as e:  # noqa: BLE001 — no corta el estado de cuenta
                    log.exception("Bóveda, remitos de %s", portal.get("nombre"))
                    errores.append(f"No se pudieron leer los remitos: {_enmascarar(str(e), cred)}")
            if conector.tiene_estado_cuenta:
                _verificar_autorizacion(portal["idPortal"])
                repository.avance(id_corrida, "Leyendo el estado de cuenta…", total, total, **res)
                for foto in conector.estado_cuenta(sesion):
                    estado_cuenta.guardar(portal["idPortal"], id_corrida, portal["idContacto"], foto)
            if hasattr(conector, "leer_entregas"):  # 058: entregas de grano del acopiador → Datos Cosecha
                _verificar_autorizacion(portal["idPortal"])
                repository.avance(id_corrida, "Leyendo las entregas de granos…", total, total, **res)
                try:
                    from src.features.entregas_granos import lectura
                    res["entregas"] = lectura.desde_corrida(conector, sesion, id_corrida)
                except Exception as e:  # noqa: BLE001 — no corta la corrida
                    log.exception("Bóveda, entregas de %s", portal.get("nombre"))
                    errores.append(f"No se pudieron leer las entregas de granos: {_enmascarar(str(e), cred)}")
            if hasattr(conector, "leer_contratos"):  # 059: contratos con precio fijado → valuación de lo no liquidado
                try:
                    from src.features.entregas_granos import contratos
                    contratos.desde_corrida(conector, sesion)
                except Exception as e:  # noqa: BLE001 — no corta la corrida
                    log.exception("Bóveda, contratos de %s", portal.get("nombre"))
                    errores.append(f"No se pudieron leer los contratos: {_enmascarar(str(e), cred)}")
        finally:
            if sesion is not None:
                try:
                    conector.cerrar(sesion)
                except Exception:
                    pass
    res["errores"] = errores
    return res


def ejecutar(id_portal: int, origen: str, usuario: str | None, lock, id_corrida: int) -> str:
    """Corre un portal teniendo ya el lock y la corrida creada. Devuelve el estado final."""
    portal = repository.portal_para_correr(id_portal)
    cred = None
    estado, mensaje, res = "error", None, {"nuevos": 0, "existentes": 0, "cargados": 0, "pendientes": 0}
    try:
        repository.avance(id_corrida, "Preparando…")
        conector = cargar_conectores().get(portal["codigoConector"]) if portal else None
        if conector is None:
            estado, mensaje = "error", "Esta cuenta todavía no tiene sincronización automática"
            return estado
        _verificar_autorizacion(id_portal)
        cred = credencial_de(portal["idCredencial"])
        if cred is None:
            estado, mensaje = "sin_credenciales", "Faltan usuario o contraseña del portal"
            return estado
        if not COMPRAS.exists():
            estado, mensaje = "error", f"No está disponible la carpeta de Compras ({COMPRAS})"
            return estado
        # Corte de internet o portal que no responde (03/11/2026: timeouts y ERR_INTERNET_DISCONNECTED): se reintenta
        # una vez tras una pausa; si sigue, se informa como problema de conexión y no como falla del sistema.
        for intento in (1, 2):
            try:
                res = _procesar(portal, conector, cred, id_corrida)
                break
            except Exception as e:
                if not es_falla_de_red(e) or intento == 2:
                    raise
                log.info("Bóveda, portal %s: falla de red (%s), se reintenta", id_portal, type(e).__name__)
                repository.avance(id_corrida, "El portal no respondió; se reintenta en un momento…")
                time.sleep(30)
        releer_pendientes(id_portal, conector)
        errores = res.pop("errores")
        remitos = res.pop("remitos", "")
        entregas = res.pop("entregas", "")
        estado = "error" if errores else "ok"
        mensaje = " · ".join([*errores, *([remitos] if remitos else []), *([entregas] if entregas else [])]) or None
        if portal.get("idCredencial"):  # ingresó: la credencial sirve
            repository.credencial_aceptada(portal["idCredencial"])
    except SinAutorizacion as e:
        estado, mensaje = "sin_autorizacion", str(e)
    except CredencialesRechazadas:
        estado, mensaje = "credenciales_rechazadas", "El portal rechazó usuario o contraseña: actualizarla en Portales"
        repository.marcar_rechazada(portal["idCredencial"])
        repository.suspender(id_portal, "Credenciales rechazadas: cambiar la contraseña para reanudar")
        repository.auditar("suspension", "sistema", id_portal=id_portal, detalle="credenciales rechazadas")
    except RequiereIntervencion as e:
        estado, mensaje = "requiere_intervencion", f"El portal pide verificación humana (captcha o código): {e}"
    except PortalCambio as e:
        estado, mensaje = "portal_cambio", f"El portal cambió su página: {e}"
    except cifrado.ClaveMaestraNoDisponible as e:
        estado, mensaje = "error", str(e)
    except Exception as e:
        log.warning("Bóveda, portal %s: %s", id_portal, _enmascarar(traceback.format_exc(), cred))
        if es_falla_de_red(e):
            estado = "error"
            mensaje = ("Sin conexión a internet: se vuelve a intentar en la próxima" if sin_internet(e)
                       else "El portal no respondió (conexión lenta o portal caído): se vuelve a intentar en la próxima")
            return estado
        # El detalle técnico queda en el log; la pantalla solo informa en palabras simples.
        # El detalle técnico queda en el log; la pantalla solo informa en palabras simples.
        estado, mensaje = "error", "No se pudo completar la sincronización; se vuelve a intentar en la próxima"
    finally:
        repository.cerrar_corrida(id_corrida, estado, mensaje=_enmascarar(mensaje, cred), **res)
        repository.auditar("corrida", usuario, id_portal=id_portal, detalle=f"{origen} #{id_corrida}: {estado}")
        _soltar_lock(lock, id_portal)
    return estado


def correr_portal(id_portal: int, origen: str, usuario: str | None) -> tuple[int, str]:
    """Corrida sincrónica (planificador). Devuelve `(idCorrida, estado)`."""
    lock = tomar_lock(id_portal)
    if lock is None:
        return repository.crear_corrida(id_portal, origen, usuario, "salteada", "Había otra corrida en curso"), "salteada"
    try:
        repository.marcar_incompletas(id_portal)
        id_corrida = repository.crear_corrida(id_portal, origen, usuario)
    except Exception:
        _soltar_lock(lock, id_portal)
        raise
    try:
        return id_corrida, ejecutar_vigilado(id_portal, origen, usuario, id_corrida)
    finally:
        _soltar_lock(lock, id_portal)


# --- Proceso vigilado (04/11/2026) ---------------------------------------------
# Los portales se colgaban sin fin (Playwright esperando a una página o a Chrome que no responde) y trababan la
# rutina entera. Ahora cada corrida es un proceso aparte: si no avanza en SIN_AVANCE segundos o pasa de LIMITE_TOTAL,
# se mata con su navegador y la corrida queda cerrada con un aviso en palabras simples.
SIN_AVANCE = 2 * 60
# Esperas largas pero normales, avisadas por el conector con su paso: hasta este tiempo sin cortar.
# 11/11/2026: ARCA tarda en el ingreso (varias redirecciones de hasta 90 s) y Sancor arma la lista de documentos con una
# consulta por póliza sin avisar avance; con 2 minutos se cortaban casi siempre.
ESPERAS_LARGAS: dict[str, int] = {"Ingresando al portal": 6 * 60, "Buscando documentos en el portal": 10 * 60}
LIMITE_TOTAL = 15 * 60
_LOG_TRABAJADOR = Path(__file__).resolve().parents[3] / "logs" / "boveda-trabajador.log"


def _matar_arbol(pid: int) -> None:
    import subprocess

    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    # Chrome común (Allianz/Movistar) puede quedar suelto de su padre: se cierra por su perfil propio.
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    "Get-CimInstance Win32_Process -Filter \"Name='chrome.exe'\" | "
                    "Where-Object { $_.CommandLine -like '*boveda-perfiles*' } | "
                    "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"],
                   capture_output=True)


def ejecutar_vigilado(id_portal: int, origen: str, usuario: str | None, id_corrida: int) -> str:
    """Corre `trabajador` en un proceso aparte y lo vigila. Devuelve el estado final de la corrida.
    Mientras corre, el sistema no se apaga ni la PC se suspende (18/12/2026)."""
    from src.features.sistema import ocupado

    with ocupado.sincronizando():
        return _ejecutar_vigilado(id_portal, origen, usuario, id_corrida)


def _ejecutar_vigilado(id_portal: int, origen: str, usuario: str | None, id_corrida: int) -> str:
    import subprocess
    import sys

    _LOG_TRABAJADOR.parent.mkdir(parents=True, exist_ok=True)
    backend = Path(__file__).resolve().parents[3]
    with open(_LOG_TRABAJADOR, "ab") as salida:
        proc = subprocess.Popen(
            [sys.executable, "-m", "src.features.boveda.trabajador", str(id_portal), str(id_corrida), origen,
             usuario or ""],
            cwd=str(backend), stdout=salida, stderr=salida,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        inicio = ultimo_cambio = time.monotonic()
        huella = None
        motivo = None
        while proc.poll() is None:
            time.sleep(5)
            ahora = time.monotonic()
            try:
                c = repository.obtener_corrida(id_corrida) or {}
                nueva = (c.get("paso"), c.get("avanceHecho"), c.get("nuevos"), c.get("existentes"))
            except Exception:
                nueva = huella
            if nueva != huella:
                huella, ultimo_cambio = nueva, ahora
            tolerancia = next((seg for pre, seg in ESPERAS_LARGAS.items() if str(huella[0] if huella else "").startswith(pre)),
                              SIN_AVANCE)
            if ahora - ultimo_cambio > tolerancia:
                motivo = f"El portal dejó de responder ({huella[0] or 'sin avance'}): se cortó y se reintenta en la próxima"
            elif ahora - inicio > LIMITE_TOTAL:
                motivo = f"La sincronización pasó de {LIMITE_TOTAL // 60} minutos: se cortó y se reintenta en la próxima"
            if motivo:
                log.warning("Bóveda, portal %s: corrida %s cortada: %s", id_portal, id_corrida, motivo)
                _matar_arbol(proc.pid)
                try:
                    proc.wait(30)
                except Exception:
                    pass
                break
    c = repository.obtener_corrida(id_corrida) or {}
    if c.get("estado") == "en_curso":  # cortada, o el proceso murió sin cerrarla
        repository.cerrar_corrida(id_corrida, "error", mensaje=motivo or "La sincronización se interrumpió: se reintenta en la próxima",
                                  nuevos=c.get("nuevos") or 0, existentes=c.get("existentes") or 0,
                                  cargados=c.get("cargados") or 0, pendientes=c.get("pendientes") or 0)
        repository.auditar("corrida", usuario, id_portal=id_portal, detalle=f"{origen} #{id_corrida}: cortada")
        return "error"
    return c.get("estado") or "error"


def correr_varios_en_segundo_plano(ids: list[int], usuario: str | None) -> list[int]:
    """Tanda manual: uno por vez en un solo hilo, para no abrir varios navegadores a la vez. No encola un portal
    que ya está en cola o corriendo. Devuelve los que se encolaron."""
    with _cola_lock:
        nuevos = [i for i in dict.fromkeys(ids) if i not in _cola and repository.corrida_en_curso(i) is None]
        _cola.extend(nuevos)

    def serie():
        for id_portal in nuevos:
            try:
                correr_portal(id_portal, "manual", usuario)
            except Exception:
                log.exception("Bóveda: falló la corrida manual del portal %s", id_portal)
            finally:
                with _cola_lock:
                    if id_portal in _cola:
                        _cola.remove(id_portal)

    if nuevos:
        threading.Thread(target=serie, daemon=True, name="boveda-corrida-tanda").start()
    return nuevos
