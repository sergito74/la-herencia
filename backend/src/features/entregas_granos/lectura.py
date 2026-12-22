"""Lectura de entregas dentro de la corrida de la bóveda (058, T018/T019): la sincronización de Cargill, Guazzaroni y
Lartirigoyen —manual o la de la rutina de documentos nuevos— también trae sus entregas."""
from __future__ import annotations

from datetime import date

from src.features.entregas_granos import imputacion, repository

# Inicio de la campaña 2026/27: las entregas anteriores no se traen (decisión de Sergio, 22/12/2026).
DESDE = date(imputacion.ANIO_INICIO_ALCANCE, 7, 1)


def desde_corrida(conector, sesion, id_corrida: int | None) -> str:
    entregas = conector.leer_entregas(sesion, DESDE)
    r = repository.registrar_entregas(conector.codigo, entregas, DESDE, id_corrida)
    partes = []
    if r["nuevas"] or r["vinculadas"]:
        partes.append(f"Entregas de granos nuevas para revisar: {r['nuevas'] + r['vinculadas']}")
    if r["actualizadas"]:
        partes.append(f"Entregas con kilos corregidos por el acopiador: {r['actualizadas']}")
    if r["anuladas"]:
        partes.append(f"Entregas que el acopiador ya no muestra: {r['anuladas']}")
    return " · ".join(partes)
