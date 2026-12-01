"""Ejecuta pytest para la auditoría 052 con usuario sintético y red externa y ODBC bloqueados."""

import socket
import sys
from unittest.mock import patch

import pyodbc
import pytest


conectar_socket = socket.socket.connect
intentos_externos = 0


def solo_loopback(sock, destino):
    # El bucle de eventos de Windows usa un socket interno en loopback.
    global intentos_externos
    if isinstance(destino, tuple) and destino[0] in {"127.0.0.1", "::1"}:
        return conectar_socket(sock, destino)
    intentos_externos += 1
    raise AssertionError("Red externa deshabilitada")


with (
    patch.object(pyodbc, "connect", side_effect=AssertionError("ODBC deshabilitado")) as odbc,
    patch.object(socket.socket, "connect", new=solo_loopback),
    patch("src.features.boveda.router.get_usuario_por_id", return_value={"NombreUsuario": "Auditoría 052"}),
):
    codigo = pytest.main(["-q", "--tb=short", "--disable-warnings", "-p", "no:cacheprovider", *sys.argv[1:]])
    print(f"Intentos de conexión ODBC: {odbc.call_count}. Red externa: {intentos_externos}.")
    raise SystemExit(codigo or bool(odbc.call_count) or bool(intentos_externos))
