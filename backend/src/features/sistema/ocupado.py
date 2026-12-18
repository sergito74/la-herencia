"""18/12/2026 (Sergio): el sistema no se cierra mientras se sincronizan cuentas.

Cuenta las sincronizaciones en curso de este proceso. Mientras haya alguna: el apagado (lanzador, pantalla, inactividad)
espera a que termine y Windows no suspende la PC (SetThreadExecutionState, en el hilo que vigila la sincronización).
"""

from __future__ import annotations

import contextlib
import sys
import threading
import time

_lock = threading.Lock()
_en_curso = 0

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _no_suspender(activo: bool) -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(
            ES_CONTINUOUS | ES_SYSTEM_REQUIRED if activo else ES_CONTINUOUS)
    except Exception:
        pass


@contextlib.contextmanager
def sincronizando():
    global _en_curso
    with _lock:
        _en_curso += 1
    _no_suspender(True)
    try:
        yield
    finally:
        _no_suspender(False)
        with _lock:
            _en_curso -= 1


def hay_sincronizacion() -> bool:
    return _en_curso > 0


def esperar_libre(maximo_s: float = 1800, paso_s: float = 5) -> bool:
    """Espera a que no haya sincronizaciones (como mucho `maximo_s`). Devuelve si quedó libre."""
    limite = time.monotonic() + maximo_s
    while hay_sincronizacion() and time.monotonic() < limite:
        time.sleep(paso_s)
    return not hay_sincronizacion()
