"""Cerrar La Herencia sin matar procesos a mano (11/12/2026).

Los servidores arrancan con la tarea programada "La Herencia - arranque" (otra sesión de Windows), así que desde el
escritorio no se pueden cerrar sus procesos ("Acceso denegado"). El backend sí puede cerrarse a sí mismo y al frontend,
que corren con la misma cuenta: cierra el frontend (puerto 3000), responde y termina su propio proceso.

Lo pide el acceso directo "Cerrar La Herencia" (con una clave que solo se puede leer en esta PC) o el administrador
desde la pantalla.
"""

from __future__ import annotations

import os
import secrets
import subprocess
import threading
import time
from pathlib import Path

ARCHIVO_CLAVE = Path(__file__).resolve().parents[4] / "launcher" / ".run" / "apagar.clave"
PUERTO_FRONTEND = 3000


def crear_clave() -> None:
    """Al arrancar: clave nueva en launcher/.run (no se versiona ni sale de esta PC)."""
    try:
        ARCHIVO_CLAVE.parent.mkdir(parents=True, exist_ok=True)
        ARCHIVO_CLAVE.write_text(secrets.token_urlsafe(32), encoding="ascii")
    except OSError:
        pass


def clave_valida(clave: str | None) -> bool:
    try:
        return bool(clave) and secrets.compare_digest(clave, ARCHIVO_CLAVE.read_text(encoding="ascii").strip())
    except OSError:
        return False


def _pids_en_puerto(puerto: int) -> set[int]:
    salida = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, timeout=10).stdout
    pids = set()
    for linea in salida.splitlines():
        partes = linea.split()
        if len(partes) >= 5 and partes[1].endswith(f":{puerto}") and partes[3] == "LISTENING" and partes[4] != "0":
            pids.add(int(partes[4]))
    return pids


def _cerrar() -> None:
    for pid in _pids_en_puerto(PUERTO_FRONTEND):
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=15)
    try:
        ARCHIVO_CLAVE.unlink()
    except OSError:
        pass
    os._exit(0)


def apagar() -> None:
    """Cierra todo un instante después, para que la respuesta llegue antes. Si se están sincronizando cuentas, espera
    a que terminen (18/12/2026: un cierre a mitad de la sincronización dejaba cuentas sin sincronizar)."""
    from src.features.sistema import ocupado

    def _cuando_libre() -> None:
        time.sleep(0.5)
        ocupado.esperar_libre()
        _cerrar()

    threading.Thread(target=_cuando_libre, daemon=True, name="apagado").start()
